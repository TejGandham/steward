"""Commands that the gate file names in `before`."""

import os
import sys
import unittest

from helpers import SCRIPT, GateTestCase

sys.path.insert(0, os.path.dirname(SCRIPT))
import pack_gate_shell as shell  # noqa: E402

OPEN_DENIED = [
    "git push", "git push origin main", "cd x && git push", "git -C . push", "git -c a=b push",
    "git --no-pager -C . -c a=b push", "/usr/bin/git push", "FOO=1 ./deploy.sh", "env A=1 ./deploy.sh",
    "env -i A=1 ./deploy.sh", "env -u A ./deploy.sh", "sudo -u me ./deploy.sh", "time -p git push",
    "sudo env A=1 time bash ./deploy.sh", "bash ./deploy.sh", "bash -x ./deploy.sh", "sh deploy.sh",
    "cd x; ./deploy.sh | tee log", "cd x\n./deploy.sh", "if git push; then echo; fi", "! git push",
    "(cd x && git push)", "{ git push; }", "2>&1 git push", ">log git push", "git \\\n  push",
    "git 'push'", '"git" push', "git push 2>&1 | tail -3", "git push # now",
    "cat <<'E' > b.md\ntext\nE\ngit push",
    'out="$(git push 2>&1)"', "out=$(git push)", 'echo "done: `git push`"', "echo `git push`",
    'echo "$(cd x && echo "$(git push)")"', "cat <<E\n$(git push)\nE", "echo $( (git push) )",
    "timeout 60 git push", "timeout -k 5 60 git push", "timeout --signal=KILL 60 bash ./deploy.sh",
    "nice -n 5 git push", "nice git push", "nohup git push &", "command git push", "exec git push",
    "stdbuf -oL git push", "stdbuf -o L git push", "setsid git push", "xargs git push < args",
    "xargs -n 1 git push", "eval git push", "eval 'git push'", 'eval "cd x && git push"',
    "sudo timeout 60 env A=1 git push",
    "eval \"echo '$(git push)'\"", 'eval "# $(git push)"', "A=$(git push) eval ls", 'eval ls > "$(git push)"',
    "eval cat <<E\n$(git push)\nE", "eval '$(git push)'", 'eval "git push origin $(git branch)"',
    'cat <<"$(x)"\nb\n$(x)\ngit push',
]
NOT_THE_COMMAND = [
    "git pushx", "git status", "echo git push", "git commit -m 'then git push'",
    'git commit -m "then\ngit push\n"', "cat <<'E' > b.md\ngit push\nE", "cat <<-E > b.md\n\tgit push\n\tE",
    'cat <<"A B" > b.md\ngit push\nA B', "ls # ./deploy.sh", "ls # it's\necho ok", "echo a\\;git push",
    "cat deploy.sh", "git log --grep push", "echo $((1<<2))", "cat <<<x", "echo $'it\\'s git push'",
    "cp deploy.sh x", "git stash push", "echo a#b",
    "echo 'git push'", 'grep "git push" notes.md', "echo '$(git push)'", "echo '`git push`'",
    "cat <<'E'\n$(git push)\nE", 'echo "\\$(git push)"', 'echo "\\`git push\\`"', 'echo "$((1+2)) git push"',
    "timeout 60 git status", "eval 'echo git push'",
]
COMBINED = [
    "make && ./deploy.sh", "git commit -m 'a b' && git push", "echo a\ngit push", "echo a; git push",
    "echo a & git push", "true || git push", "echo y | git push", "git push && git push",
    "cat <<E > app.py\nx\nE\ngit push", "for x in a; do git push; done", "echo $((1<<2)); git push",
    "cd x && make && git push", "echo a 2>&1 && git push", "A=1; git push", 'make && echo "$(git push)"',
    'out="$(make && git push)"', "x=$(make); git push", "echo y | xargs git push", "eval 'make; git push'",
]


class OpenFileTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.r = self.started()
        self.write(self.r, "app.py", "a = 2\n")

    def test_denied(self):
        for command in OPEN_DENIED:
            with self.subTest(command):
                self.assertEqual(self.bash(self.r, command), "deny")

    def test_not_the_command(self):
        for command in NOT_THE_COMMAND:
            with self.subTest(command):
                self.assertEqual(self.bash(self.r, command), "ok")

    def test_nested_eval_is_read_once_per_level(self):
        command = "ls"
        for _ in range(30):
            command = 'eval "$(%s)"' % command
        self.assertEqual(self.bash(self.r, command), "ok")
        self.assertEqual(self.bash(self.r, command.replace("ls", "git push")), "deny")

    def test_text_that_cannot_be_read_needs_its_own_call(self):
        deep = "git push"
        for _ in range(1200):
            deep = "echo $(%s)" % deep
        for command in ("eval 'git push\n\"'", "eval " * 1100 + "git push", deep, "git push '"):
            with self.subTest(command[:40]):
                self.assertEqual(self.bash(self.r, command), "deny")
                self.assertEqual(self.bash(self.r, command.replace("push", "pull")), "ok")

    def test_text_that_cannot_be_read_hides_no_command(self):
        names = ["git push", "./deploy.sh"]
        for tail in ("\neval \"'\"", "\n'", "\n" + "eval " * 1100 + "ls"):
            for command in OPEN_DENIED + COMBINED if len(tail) < 20 else ["git -C . push", "bash deploy.sh"]:
                with self.subTest(command, tail=tail[:10]):
                    self.assertEqual(shell.find_before(command + tail, names, self.r, self.r), "combined")

    def test_the_message_asks_for_the_review(self):
        self.bash(self.r, "git push")
        self.assertTrue(self.printed("review"))
        self.assertTrue(self.printed("accept"))
        self.assertFalse(self.printed("pause"))
        self.assertIn(self.r + "/app.py", self.message)

    def test_checked_in_subagents_and_on_codex(self):
        self.assertEqual(self.bash(self.r, "git push", agent_id="a1"), "deny")
        self.assertEqual(self.bash(self.r, "git push", harness="codex"), "deny")

    def test_only_accept_or_a_review_opens_it(self):
        self.ok(self.cli(self.r, "pause", "a question"))
        self.assertEqual(self.bash(self.r, "git push"), "deny")
        self.assertEqual(self.stop(self.r), "told")
        for i in range(4):
            self.stop(self.r, active=i > 0)
        self.assertEqual(self.bash(self.r, "git push"), "deny")
        self.accept(self.r, "app.py")
        self.assertEqual(self.bash(self.r, "git push"), "ok")

    def test_a_denied_command_does_not_count_as_a_block(self):
        for _ in range(4):
            self.bash(self.r, "git push")
        self.assertEqual([self.stop(self.r, active=i > 0) for i in range(4)], ["block"] * 3 + ["told"])

    def test_script_reached_from_another_folder(self):
        os.makedirs(self.r + "/sub")
        self.write(self.r, "deploy.sh", "")
        self.assertEqual(self.bash(self.r + "/sub", "../deploy.sh"), "deny")
        self.assertEqual(self.bash(self.r, "cd sub && ../deploy.sh"), "deny")
        self.assertEqual(self.bash(self.tmp, self.r + "/deploy.sh"), "deny")

    def test_open_file_in_another_folder_of_the_session(self):
        clean = self.repo("clean")
        self.assertEqual(self.bash(clean, "git push"), "deny")
        self.assertIn(self.r + "/app.py", self.message)

    def test_folder_that_does_not_name_the_command(self):
        other = self.started("other", before=None)
        self.write(other, "app.py", "a = 3\n")
        self.accept(self.r, "app.py")
        self.assertEqual(self.bash(self.r, "git push"), "ok")


class UnusualPathTests(GateTestCase):
    """A path that cannot be followed never skips the check."""

    def test_still_denied(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        for name, path in (("deep", "/".join(["a"] * 1500)), ("deep absolute", "/a" * 1500), ("nul", "x/\0y"),
                           ("nul word", "\0"), ("nul home", "~\0/x"), ("long", "x/" + "y" * 100000)):
            for command in ("git push " + path, "git push > " + path, "cd " + path + " && git push"):
                with self.subTest(name, command=command[:20]):
                    self.assertEqual(self.bash(r, command), "deny")

    def test_nested_too_deeply(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.bash(r, "git push " + "$(" * 3000 + ")" * 3000), "deny")

    def test_a_named_folder_that_cannot_be_stored(self):
        r, other = self.started(), self.repo("other")
        self.write(r, "app.py", "a = 2\n")
        os.chmod(self.state + "/sessions", 0o500)
        self.addCleanup(os.chmod, self.state + "/sessions", 0o700)
        self.assertEqual(self.bash(r, "git push " + other), "deny")


class NothingOpenTests(GateTestCase):
    def test_alone_or_combined(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.ok(self.review(r, "app.py"))
        for command in ("git push", "cd x && git push", "git push && echo done",
                        'out="$(git push 2>&1)"', "timeout 60 git push", "eval 'git push'",
                        'git push origin "$(git branch --show-current)"', 'cd "$(git rev-parse --show-toplevel)" && git push',
                        "git push -o \"$(cat <<'E'\nit's a \"note\" (1)\nE\n)\""):
            with self.subTest(command):
                self.assertEqual(self.bash(r, command), "ok")
        for command in COMBINED:
            with self.subTest(command):
                self.assertEqual(self.bash(r, command), "deny")
                self.assertIn("shell call of its own", self.message)
                self.assertFalse(self.printed("review"))

    def test_no_file_is_read_for_other_commands(self):
        r = self.started()
        before = {n: os.stat(os.path.join(self.state, "sessions", n)).st_mtime_ns
                  for n in os.listdir(self.state + "/sessions")}
        os.chmod(r + "/app.py", 0)
        self.assertEqual(self.bash(r, "ls"), "ok")
        after = {n: os.stat(os.path.join(self.state, "sessions", n)).st_mtime_ns
                 for n in os.listdir(self.state + "/sessions")}
        self.assertEqual(before, after)

    def test_without_before(self):
        r = self.started(before=None)
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.bash(r, "make && git push"), "ok")


if __name__ == "__main__":
    unittest.main()
