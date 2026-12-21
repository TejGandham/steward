"""What happens when the main agent ends a turn."""

import hashlib
import json
import os
import shutil
import unittest

from helpers import CONFIG, PACK, GateTestCase


class ChangedFileTests(GateTestCase):
    def test_nothing_changed(self):
        self.assertEqual(self.stop(self.started()), "ok")

    def test_edit_review_and_edit_again(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.stop(r), "block")
        self.ok(self.review(r, "app.py"))
        self.assertEqual(self.stop(r), "ok")
        self.write(r, "app.py", "a = 3\n")
        self.assertEqual(self.stop(r), "block")

    def test_new_file(self):
        r = self.started()
        self.write(r, "new/x.py", "n = 1\n")
        self.assertEqual(self.stop(r), "block")

    def test_rename_and_delete_are_not_asked_about(self):
        r = self.started()
        self.write(r, "x.py", "n = 1\n")
        self.ok(self.review(r, "x.py"))
        os.rename(r + "/x.py", r + "/y.py")
        self.assertEqual(self.stop(r), "ok")
        os.rename(r + "/app.py", r + "/main.py")
        self.assertEqual(self.stop(r), "ok")
        os.remove(r + "/y.py")
        self.assertEqual(self.stop(r), "ok")

    def test_file_outside_the_patterns(self):
        r = self.started(files=["**/*.py", "!vendor/**"])
        self.write(r, "notes.md", "x")
        self.write(r, "vendor/a/b.py", "x")
        self.write(r, "node_modules/b.py", "x")
        self.write(r, ".steward/b.py", "x")
        self.assertEqual(self.stop(r), "ok")

    def test_reviewed_content_in_another_folder(self):
        r, other = self.started(), self.started("other")
        self.write(r, "app.py", "a = 2\n")
        self.ok(self.review(r, "app.py"))
        self.assertEqual(self.stop(r), "ok")
        self.write(other, "lib.py", "a = 2\n")
        self.assertEqual(self.stop(other, session="s2"), "ok")

    def test_review_before_the_first_finish(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.ok(self.review(r, "app.py"))
        self.assertEqual(self.stop(r), "ok")

    def test_same_size_edit_with_a_new_date(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        os.utime(r + "/app.py", ns=(10**18, 10**18))
        self.assertEqual(self.stop(r), "block")
        self.ok(self.review(r, "app.py"))
        self.assertEqual(self.stop(r), "ok")
        self.write(r, "app.py", "a = 3\n")
        os.utime(r + "/app.py", ns=(10**18 + 1, 10**18 + 1))
        self.assertEqual(self.stop(r), "block")

    def test_review_for_one_pack_does_not_settle_another(self):
        r = self.started(packs={PACK: {"files": ["**/*.py"]}, "b-stack-pack": {"files": ["*.py"]}})
        self.write(r, "app.py", "a = 2\n")
        self.ok(self.review(r, "app.py"))
        self.assertEqual(self.stop(r), "block")
        self.assertIn("b-stack-pack", self.message)
        self.assertNotIn(PACK, self.message)


class NotReviewedNowTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.r = self.started()
        self.write(self.r, "app.py", "a = 2\n")

    def test_pause_lets_one_finish_through(self):
        self.ok(self.cli(self.r, "pause", "a question"))
        self.assertEqual(self.stop(self.r), "told")
        self.assertIn("steward-pack-gate: app.py not reviewed (paused: a question)", self.message)
        self.assertEqual(self.stop(self.r), "block")

    def test_unused_pause_does_not_stay(self):
        os.remove(self.r + "/app.py")
        self.ok(self.cli(self.r, "pause", "a question"))
        self.assertEqual(self.stop(self.r), "ok")
        self.write(self.r, "app.py", "a = 2\n")
        self.assertEqual(self.stop(self.r), "block")

    def test_accept_covers_that_version_only(self):
        self.accept(self.r, "app.py")
        self.assertEqual(self.stop(self.r), "ok")
        self.write(self.r, "app.py", "a = 3\n")
        self.assertEqual(self.stop(self.r), "block")

    def test_limit_of_three_blocks_in_a_turn(self):
        got = [self.stop(self.r, active=i > 0) for i in range(4)]
        self.assertEqual(got, ["block"] * 3 + ["told"])
        self.assertIn("app.py not reviewed (asked three times)", self.message)
        self.assertEqual(self.stop(self.r), "block")

    def test_blocks_of_another_plugin_do_not_count(self):
        os.remove(self.r + "/app.py")
        self.assertEqual(self.stop(self.r), "ok")
        self.write(self.r, "app.py", "a = 2\n")
        self.assertEqual([self.stop(self.r, active=True) for _ in range(4)], ["block"] * 3 + ["told"])

    def test_background_tasks(self):
        for kind in ("subagent", "workflow", "teammate"):
            self.assertEqual(self.stop(self.r, background_tasks=[{"type": kind}]), "told", kind)
        self.assertEqual(self.stop(self.r, background_tasks=[{"type": "shell"}]), "block")

    def test_finish_of_a_subagent_is_ignored(self):
        self.assertEqual(self.stop(self.r, agent_id="a1"), "ok")
        self.assertEqual(self.stop(self.r), "block")

    def test_codex_sends_no_agent_id_and_is_checked(self):
        self.assertEqual(self.stop(self.r, harness="codex"), "block")


class SoftModeTests(GateTestCase):
    def test_asks_once_for_each_version_and_never_denies(self):
        r = self.started(mode="soft")
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual([self.stop(r), self.stop(r, active=True), self.stop(r)], ["block", "told", "told"])
        self.assertEqual(self.bash(r, "git push"), "ok")
        self.assertEqual(self.bash(r, "make && git push"), "ok")
        self.write(r, "app.py", "a = 3\n")
        self.assertEqual(self.stop(r), "block")

    def test_a_version_already_asked_about_is_not_asked_again_with_others(self):
        r = self.started(mode="soft")
        self.write(r, "app.py", "a = 2\n")
        self.write(r, "b.py", "b = 2\n")
        self.assertEqual(self.stop(r), "block")
        self.ok(self.review(r, "b.py"))
        self.assertEqual(self.stop(r), "told")
        self.write(r, "c.py", "c = 2\n")
        self.assertEqual(self.stop(r), "block")
        self.assertIn("c.py", self.message)
        self.assertNotIn("app.py", self.message)


class SessionTests(GateTestCase):
    def test_edit_while_closed_is_the_new_starting_point(self):
        r = self.repo()
        self.write(r, "other.py", "o = 1\n")
        self.hook(r, "session-start", source="startup")
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.stop(r), "block")
        self.write(r, "other.py", "person\n")
        self.write(r, "added.py", "person, new file\n")
        self.hook(r, "session-start", source="resume")
        self.assertEqual(self.stop(r), "block")
        self.assertIn("app.py", self.message)
        self.assertNotIn("other.py", self.message)
        self.assertNotIn("added.py", self.message)

    def test_open_file_stays_open_when_it_moves_or_changes_while_closed(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.write(r, "b.py", "b = 2\n")
        self.stop(r)
        os.rename(r + "/app.py", r + "/moved.py")
        self.write(r, "b.py", "b = 3\n")
        self.hook(r, "session-start", source="resume")
        self.assertEqual(self.stop(r), "block")
        self.assertIn("moved.py", self.message)
        self.assertIn("b.py", self.message)

    def test_resume_covers_every_folder_of_the_session(self):
        a, b = self.started("a"), self.repo("b")
        self.edit(a, b + "/app.py")
        self.write(b, "app.py", "a = 2\n")
        self.stop(a)
        self.write(b, "lib.py", "person\n")
        self.hook(a, "session-start", source="resume")
        self.assertEqual(self.stop(a), "block")
        self.assertIn("app.py", self.message)
        self.assertNotIn("lib.py", self.message)

    def test_compaction_and_a_second_start_change_nothing(self):
        for source in ("compact", "startup", "clear", "resume"):
            with self.subTest(source):
                r = self.started("repo-" + source)
                self.write(r, "app.py", "a = 2 # %s\n" % source)
                self.stop(r)
                self.hook(r, "session-start", source=source)
                self.assertEqual(self.stop(r), "block")

    def test_compaction_before_the_first_finish(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.hook(r, "session-start", source="compact")
        self.assertEqual(self.stop(r), "block")

    def test_new_session_starts_from_the_files_as_they_are(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.stop(r), "block")
        self.hook(r, "session-start", session="s2", source="fork")
        self.assertEqual(self.stop(r, session="s2"), "ok")

    def test_hooks_trusted_in_the_middle_of_a_session(self):
        r = self.repo()
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.stop(r), "ok")
        self.write(r, "app.py", "a = 3\n")
        self.assertEqual(self.stop(r), "block")

    def test_pattern_added_in_the_middle_of_a_session(self):
        r = self.repo()
        self.write(r, "m.go", "1")
        self.hook(r, "session-start")
        self.configure(r, files=["**/*.py", "**/*.go"])
        self.assertEqual(self.stop(r), "ok")
        self.write(r, "m.go", "2")
        self.assertEqual(self.stop(r), "block")

    def test_pattern_added_does_not_hide_an_open_file(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.configure(r, files=["**/*.py", "**/*.go"])
        self.assertEqual(self.stop(r), "block")

    def test_session_start_of_a_subagent_is_ignored(self):
        r = self.repo()
        self.hook(r, "session-start", agent_id="a1")
        self.assertFalse(os.path.exists(self.state))

    def test_unusual_session_id(self):
        r = self.repo()
        self.hook(r, "session-start", session="../../x y/é")
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.stop(r, session="../../x y/é"), "block")
        self.assertEqual(sorted(os.listdir(self.env["XDG_STATE_HOME"])), ["steward-pack-gate"])


class ManyFoldersTests(GateTestCase):
    def test_edit_in_a_second_folder(self):
        a, b = self.started("a"), self.repo("b")
        self.assertEqual(self.edit(a, b + "/app.py"), "ok")
        self.write(b, "app.py", "a = 2\n")
        self.assertEqual(self.stop(a), "block")
        self.assertIn(b + "/app.py", self.message)

    def test_both_folders_in_one_message_and_one_limit(self):
        a, b = self.started("a"), self.repo("b")
        self.write(a, "app.py", "a = 2\n")
        got = [self.stop(a)]
        self.edit(a, b + "/app.py")
        self.write(b, "app.py", "a = 3\n")
        got += [self.stop(a, active=True) for _ in range(3)]
        self.assertEqual(got, ["block"] * 3 + ["told"])
        self.assertIn(a + "/app.py", self.message)
        self.assertIn(b + "/app.py", self.message)

    def test_one_pause_covers_the_whole_finish(self):
        a, b = self.started("a"), self.repo("b")
        self.edit(a, b + "/app.py")
        self.write(a, "app.py", "a = 2\n")
        self.write(b, "app.py", "a = 3\n")
        self.ok(self.cli(self.tmp, "pause", "--in", b, "a question"))
        self.assertEqual(self.stop(a), "told")
        self.assertEqual(self.stop(a), "block")

    def test_session_outside_any_gated_folder(self):
        b, outside = self.repo("b"), os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        self.hook(outside, "session-start")
        self.assertEqual(self.stop(outside), "ok")
        self.assertFalse(os.path.exists(self.state))
        self.bash(outside, "cd ../b && sed -i s/1/2/ app.py")
        self.write(b, "app.py", "a = 2\n")
        self.assertEqual(self.stop(outside), "block")

    def test_first_touch_never_replaces_stored_fingerprints(self):
        a, b = self.started("a"), self.repo("b")
        self.edit(a, b + "/app.py")
        self.write(b, "app.py", "a = 2\n")
        self.edit(a, b + "/app.py")
        self.assertEqual(self.stop(a), "block")

    def test_the_nearest_gate_file_counts(self):
        outer = self.repo("outer")
        inner = self.repo("outer/wt", files=["lib/**"])
        self.hook(outer, "session-start")
        self.write(inner, "app.py", "a = 2\n")
        self.assertEqual(self.stop(outer), "ok")
        self.edit(outer, inner + "/lib/x.py")
        self.write(inner, "lib/x.py", "x = 1\n")
        self.assertEqual(self.stop(outer), "block")
        self.assertIn(inner + "/lib/x.py", self.message)

    def test_a_removed_folder_or_gate_file_is_forgotten(self):
        a, b = self.started("a"), self.repo("b")
        self.edit(a, b + "/app.py")
        self.write(b, "app.py", "a = 2\n")
        os.remove(b + "/.steward/pack-gate.json")
        self.assertEqual(self.stop(a), "ok")


class TouchedPathTests(GateTestCase):
    """Each call names the folder in its own way, before the edit happens."""

    def check(self, **fields):
        b = self.repo("b")
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside, exist_ok=True)
        self.hook(outside, "pre-tool", **fields)
        self.write(b, "app.py", "a = 2\n")
        self.assertEqual(self.stop(outside), "block", fields)

    def command(self, text, tool="Bash"):
        self.check(tool_name=tool, tool_input={"command": text.replace("@", self.tmp)})

    def test_edit_tools(self):
        self.check(tool_name="Write", tool_input={"file_path": self.tmp + "/b/deep/new/x.py"})

    def test_relative_edit_path(self):
        self.check(tool_name="Edit", tool_input={"file_path": "../b/app.py"})

    def test_notebook(self):
        self.check(tool_name="NotebookEdit", tool_input={"notebook_path": self.tmp + "/b/n.ipynb"})

    def test_cd(self):
        self.command("cd ../b && make")

    def test_path_after_cd(self):
        self.command("cd .. && touch b/app.py")

    def test_git_dash_c(self):
        self.command("git -C @/b merge feature")

    def test_word(self):
        self.command("sed -i s/1/2/ '@/b/app.py'")

    def test_option_value(self):
        self.command("tool --out=@/b/app.py")

    def test_new_file_by_redirect(self):
        self.command("echo hi >@/b/new.py")

    def test_subagent(self):
        self.check(tool_name="Edit", tool_input={"file_path": "../b/app.py"}, agent_id="a1")


class CodexPatchTests(TouchedPathTests):
    harness = "codex"

    def patch(self, *lines):
        return "\n".join(["*** Begin Patch", *lines, "*** End Patch"])

    def test_patch_lines(self):
        for line in ("*** Add File: ../b/new.py", "*** Update File: ../b/app.py",
                     "*** Delete File: ../b/app.py",
                     "*** Update File: x.py\n*** Move to: " + self.tmp + "/b/y.py"):
            for key in ("command", "input", "patch"):
                with self.subTest(line=line, key=key):
                    self.env["XDG_STATE_HOME"] = os.path.join(self.tmp, str(abs(hash(line + key))))
                    self.write(os.path.join(self.tmp, "b"), "app.py", "a = 1\n")
                    self.check(tool_name="apply_patch", tool_input={key: self.patch(line)})

    def test_patch_given_to_the_shell(self):
        self.command("apply_patch <<'EOF'\n" + self.patch("*** Update File: @/b/app.py") + "\nEOF")


class CopilotTests(TouchedPathTests):
    """Copilot sends an edit as a patch string. A subagent's calls carry its own
    session id, and the main session's id in parent_agent_id."""

    harness = "copilot"
    SUB = {"session": "sub1", "agent_id": "sub1", "parent_agent_id": "s1"}

    def patch(self, line: str) -> str:
        return "*** Begin Patch\n%s\n*** End Patch\n" % line.replace("@", self.tmp)

    def test_patch_string(self) -> None:
        for line in ("*** Add File: ../b/new.py", "*** Update File: @/b/app.py"):
            with self.subTest(line):
                self.env["XDG_STATE_HOME"] = os.path.join(self.tmp, str(abs(hash(line))))
                self.check(tool_name="Edit", tool_input=self.patch(line))

    def test_edit_and_write_objects(self) -> None:
        self.check(tool_name="Edit", tool_input={"path": "../b/app.py", "old_str": "1", "new_str": "2"})
        self.env["XDG_STATE_HOME"] = os.path.join(self.tmp, "write")
        self.check(tool_name="Write", tool_input={"path": self.tmp + "/b/new.py", "file_text": "b = 1\n"})

    def test_subagent(self) -> None:
        self.check(tool_name="Edit", tool_input=self.patch("*** Update File: ../b/app.py"), **self.SUB)

    def test_subagent_before_command_answers_to_the_main_session(self) -> None:
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.bash(r, "git push", **self.SUB), "deny")

    def test_subagent_finish_is_not_checked(self) -> None:
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.stop(r, **self.SUB), "ok")
        self.assertEqual(self.stop(r), "block")


class HookContractTests(GateTestCase):
    def test_unknown_harness_or_mode(self) -> None:
        for args in ((), ("claude",), ("gemini", "stop"), ("claude", "finish"), ("claude", "stop", "x")):
            done = self.run_script(*args, stdin="{}")
            self.assertEqual((done.returncode, done.out), (2, ""), args)

    def test_bad_payloads(self):
        self.repo()
        for mode in ("session-start", "pre-tool", "stop"):
            for text in (b"", b"not json", b"[]", b"null", b"\xff\xfe", b'{"cwd": 5, "session_id": []}',
                         b'{"session_id": "s", "cwd": "/no/such/folder", "tool_input": 3}',
                         b'{"session_id": "s", "cwd": "/tmp", "tool_input": {"command": ["git"]}}'):
                done = self.run_script("claude", mode, stdin=text)
                self.assertEqual((done.returncode, done.out, done.err), (0, "", ""), (mode, text))

    def test_state_folder_not_writable(self):
        r = self.repo()
        self.write(self.tmp, "file", "x")
        env = dict(self.env, XDG_STATE_HOME=self.tmp + "/file")
        self.assertEqual(self.hook(r, "session-start", env=env), "ok")
        self.assertEqual(self.stop(r, env=env), "ok")

    def test_damaged_state_never_blocks(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        folder = self.state + "/sessions"
        for name in os.listdir(folder):
            self.write(folder, name, "{")
        self.assertEqual(self.stop(r), "ok")
        self.write(r, "app.py", "a = 3\n")
        self.assertEqual(self.stop(r), "block")


class SwitchTests(GateTestCase):
    def test_file_then_variable(self) -> None:
        for harness, (folder, _) in CONFIG.items():
            with self.subTest(harness):
                self.harness = harness
                r = self.started(harness)
                self.write(r, "app.py", "a = '%s'\n" % harness)
                off = dict(self.env, STEWARD_PACK_GATE="off")
                self.assertEqual(self.stop(r, env=off), "ok")
                self.assertEqual(self.bash(r, "git push", env=off), "ok")
                switch = self.write(self.env[folder], "steward-pack-gate/gate", "on\n")
                self.assertEqual(self.stop(r, env=off), "block")
                self.write(self.env[folder], "steward-pack-gate/gate", " OFF \n")
                self.assertEqual(self.stop(r), "ok")
                os.remove(switch)
                self.assertEqual(self.stop(r), "block")

    def test_default_config_folders(self) -> None:
        env = {k: v for k, v in self.env.items() if k not in [v for v, _ in CONFIG.values()]}
        for harness, (_, folder) in CONFIG.items():
            r = self.started("d-" + harness)
            self.write(r, "app.py", "a = '%s'\n" % harness)
            self.write(env["HOME"], folder + "/steward-pack-gate/gate", "off")
            self.assertEqual(self.stop(r, harness=harness, env=env), "ok")


class HousekeepingTests(GateTestCase):
    def age(self, path, days):
        when = os.stat(path).st_mtime - days * 86400
        os.utime(path, (when, when))

    def test_old_files_are_removed_at_session_start(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.accept(r, "app.py")
        self.stop(r)
        self.hook(r, "session-start", session="s2")
        settled = [os.path.join(self.state, "settled", n) for n in os.listdir(self.state + "/settled")]
        sessions = [os.path.join(self.state, "sessions", n) for n in os.listdir(self.state + "/sessions")]
        self.assertEqual((len(settled), len(sessions)), (1, 2))
        self.age(settled[0], 89)
        for path in sessions:
            self.age(path, 29)
        self.hook(r, "session-start", session="s3")
        self.assertTrue(all(map(os.path.exists, settled + sessions)))
        self.age(settled[0], 2)
        for path in sessions:
            self.age(path, 2)
        self.hook(r, "session-start", session="s3")
        self.assertFalse(any(map(os.path.exists, settled + sessions)))

    def test_old_tickets_are_removed_when_the_inbox_is_emptied(self):
        r = self.started()
        ticket, fresh = self.ticket(r, "app.py"), self.ticket(r, "app.py")
        self.age(ticket, 1.1)
        self.stop(r)
        self.assertEqual((os.path.exists(ticket), os.path.exists(fresh)), (False, True))

    def test_inbox_ignores_itself_and_is_emptied_by_any_hook(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.accept(r, "app.py")
        inbox = r + "/.steward/inbox"
        with open(inbox + "/.gitignore", encoding="utf-8") as f:
            self.assertEqual(f.read(), "*\n")
        self.bash(r, "ls")
        self.assertEqual(os.listdir(inbox), [".gitignore"])
        self.assertEqual(self.stop(r), "ok")

    def test_damaged_inbox_files_are_dropped(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        for i, text in enumerate(("{", "[]", '{"pack": 1, "files": 2}', '{"pack": "p", "files": {"a": 1}}')):
            self.write(r, ".steward/inbox/record-%012d.json" % i, text)
        self.write(r, ".steward/inbox/pause-000000000001.json", "[]")
        self.assertEqual(self.stop(r), "block")
        self.assertFalse([n for n in os.listdir(r + "/.steward/inbox") if n.startswith(("record", "pause"))])

    def old(self, folder, name, text="precious"):
        path = self.write(folder, name, text)
        self.age(path, 400)
        return path

    def test_foreign_files_survive(self):
        r = self.started()
        inbox, sessions, settled = r + "/.steward/inbox", self.state + "/sessions", self.state + "/settled"
        kept = [self.old(inbox, n) for n in ("notes.txt", "ticket-mine.json", "record-x.json", "open-list.txt")]
        kept += [self.old(sessions, "notes.json"), self.old(settled, "notes.json")]
        gone = [self.old(inbox, n) for n in ("ticket-0123456789ab.json", "open-0123456789ab.txt", ".tmp-abcd_123")]
        gone += [self.old(sessions, ".tmp-abcd_123"), self.old(settled, "a" * 64 + ".json")]
        self.stop(r)
        self.hook(r, "session-start", session="s2")
        self.assertEqual([p for p in kept if not os.path.exists(p)], [])
        self.assertEqual([p for p in gone if os.path.exists(p)], [])

    def test_links_and_folders_inside_the_inbox_are_left_alone(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        accepted = json.dumps({"pack": PACK, "files": {"app.py": hashlib.sha256(b"a = 2\n").hexdigest()}})
        target = self.old(self.tmp, "elsewhere/record.json", accepted)
        os.makedirs(r + "/.steward/inbox/ticket-0123456789ab.json")
        for name in ("record-0123456789ab.json", "ticket-ba9876543210.json", "pause-0123456789ab.json"):
            os.symlink(target, r + "/.steward/inbox/" + name)
        self.assertEqual(self.stop(r), "block")
        self.assertEqual(len(os.listdir(r + "/.steward/inbox")), 4)
        with open(target, encoding="utf-8") as f:
            self.assertEqual(f.read(), accepted)

    def check_linked(self, link, inbox):
        """`link` in the repo leads to a folder elsewhere that holds `inbox`."""
        r = self.repo()
        elsewhere = self.tmp + "/elsewhere"
        shutil.move(r + "/.steward", elsewhere) if link == ".steward" else os.makedirs(elsewhere)
        os.symlink(elsewhere, os.path.join(r, link))
        names = ("ticket-0123456789ab.json", "record-0123456789ab.json", "pause-0123456789ab.json",
                 "accept-0123456789ab.json", "open-0123456789ab.txt", ".tmp-abcd_123")
        kept = [self.old(elsewhere + inbox, name, '{"reason": "x"}') for name in names]
        self.hook(r, "session-start")
        for i in range(25):
            self.write(r, "f%d.py" % i, str(i))
        self.assertEqual(self.bash(r, "ls"), "ok")
        self.assertEqual(self.stop(r), "block")
        for args in (("review", PACK, self.skill, "f1.py"), ("accept", PACK, "why", "f1.py"), ("pause", "why"),
                     ("record", ".steward/inbox/ticket-0123456789ab.json")):
            done = self.cli(r, *args, stdin="{}")
            self.assertEqual((done.returncode, done.out), (1, ""), args)
            self.assertIn("real folder", done.err)
        self.assertEqual([p for p in kept if not os.path.exists(p)], [])
        self.assertEqual(sorted(os.listdir(elsewhere + inbox)), sorted(names))

    def test_linked_steward_folder(self):
        self.check_linked(".steward", "/inbox")

    def test_linked_inbox(self):
        self.check_linked(".steward/inbox", "")

    def test_state_is_json_with_the_folder_first(self):
        r = self.started()
        (name,) = os.listdir(self.state + "/sessions")
        with open(os.path.join(self.state, "sessions", name), encoding="utf-8") as f:
            self.assertEqual(json.loads(f.readline()), r)


if __name__ == "__main__":
    unittest.main()
