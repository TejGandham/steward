"""`start`: which files and markers count, where they come from, which packs are the repo's."""

import os
import re
import time
import unittest

from helpers import AGENTS, CLAUDE, KaizenTestCase, MARK, PACK, SKILL, marker

NOT_COMMITTED = "origin: not committed"


class CommentTests(KaizenTestCase):
    def counts(self, name, text):
        self.write(name, text)
        self.start()
        os.unlink(self.path(name))
        return "bill.2" in self.evidence()

    def test_signs_that_open_a_comment(self):
        for name, text in {
            "a.py": f"x = 1  # {marker()}", "a.ts": f"go(); // {marker()}", "a.c": f"/* {marker()} */",
            "b.c": f"/*\n * {marker()}\n */", "c.c": f"int a; /* first\n   {marker()}\n*/", "a.sql": f"-- {marker()}",
            "a.lisp": f"; {marker()}", "a.tex": f"% {marker()}", "a.html": f"<p>x</p> <!-- {marker()} -->",
            "b.html": f"<!--\n{marker()}\n-->", "a.j2": f"{{# {marker()} #}}",
            "b.py": f"x = 'it'  # it's fine: {marker(reason='can' + chr(39) + 't be done')}",
            "c.py": f'x = "#"  # {marker()}', "a.cbl": f"      * {marker()}", "d.c": f"x=1/* {marker()} */",
        }.items():
            with self.subTest(text=text):
                self.assertTrue(self.counts(name, text + "\n"))

    def test_text_that_is_not_a_comment(self):
        for name, text in {
            "a.py": f"print({marker()})", "b.c": f"/* a */ {marker()}", "c.html": f"<!-- a --> {marker()}",
            "a.yml": f"url: https://x.test/ {marker()}", "c.py": f"a * {marker()}",
        }.items():
            with self.subTest(text=text):
                self.assertFalse(self.counts(name, text + "\n"))
                self.assertIn("not in a comment", self.left_out())

    def test_marker_in_a_string(self):
        for text in (f'x = "# {marker()}"', f"x = f'# {marker()}\\n'", f"x = `// {marker()}`",
                     f"# write `{marker()}` there", f'go(); log("{marker()}")'):
            with self.subTest(text=text):
                self.assertFalse(self.counts("a.ts", text + "\n"))
                self.assertIn("in quotes", self.left_out())

    def test_html_comment_in_prose(self):
        for text in (f"Text <!-- {marker()} --> text", f"<!--\n\n    {marker()}\n-->",
                     f"```\ncode\n```\n<!-- {marker()} -->", f"```x``` is code\n\n<!-- {marker()} -->", f"- a\n  ```\n  b\n  ```\n\n<!-- {marker()} -->"):
            with self.subTest(text=text):
                self.assertTrue(self.counts("a.md", text + "\n"))

    def test_html_comment_in_a_code_block(self):
        for text in (f"```html\n<!-- {marker()} -->\n```", f"~~~\n```\n<!-- {marker()} -->\n~~~",
                     f"Text\n\n    <!-- {marker()} -->", f"Write `<!-- {marker()} -->` there",
                     f"- ```\n  <!-- {marker()} -->\n  ```"):
            with self.subTest(text=text):
                self.assertFalse(self.counts("a.md", text + "\n"))

    def test_files_that_are_made_to_be_slow(self):
        runs = " ".join("`" * n for n in range(1, 900))
        self.write("a.ts", f"go({marker()});\n" * 5000)
        self.write("a.md", f"{runs} <!-- x -->\n" * 2)
        self.write("b.ts", "/* " * 100_000 + f"{marker()}\n")
        quotes = '"' + '\\"' * 1200 + marker("a.1", "x") * 100
        self.write("c.py", f"{quotes}\n" + "/*{#<!--" * 300 + marker("a.1", "x") * 100 + "\n")
        self.commit(f"Quotes\n\n{quotes}\n{quotes}{marker('a.1', 'x') * 100}")
        began = time.monotonic()
        self.start()
        self.assertLess(time.monotonic() - began, 10)
        self.assertIn("b.ts:1, commit ", self.left_out()["in a line over 5,000 characters"])

    def test_reason_ends_with_the_comment(self):
        self.write("a.c", f"/* {marker(reason='first')} */ go();\n")
        self.write("a.html", f"<!-- {marker(reason='second')} --> text\n")
        self.write("a.j2", f"{{# {marker(reason='third')} #}} text\n")
        self.write("a.py", f"# {marker(reason='fourth')} {marker('bill.1', 'fifth')}\r\n")
        self.start()
        for reason in ("first", "second", "third", "fourth"):
            self.assertIn(f'reason: "{reason}"\n', self.evidence()["bill.2"])
        self.assertIn('reason: "fifth"\n', self.evidence()["bill.1"])

    def test_same_line_twice_in_one_file_is_two_places(self):
        self.write("a.py", f"# {marker()}\n" * 2 + ("\n" * 8 + f"# {marker()}\n") * 2 + "\n" * 8)
        self.start()
        self.assertTrue(self.evidence()["bill.2"].startswith("4 markers"), self.out)

    def test_same_reason_in_other_surroundings_is_another_marker(self):
        self.write("a.py", f"a = 1\n# {marker()}\n")
        self.write("b.py", f"b = 1\n# {marker()}\n")
        self.start()
        self.assertTrue(self.evidence()["bill.2"].startswith("2 markers"), self.out)


class FileTests(KaizenTestCase):
    def test_git_decides_which_files_count(self):
        self.write(".gitignore", "ignored.py\n")
        for name in ("tracked.py", "gone.py"):
            self.write(name, f"# {marker(reason=name)}\n")
        self.commit()
        os.unlink(self.path("gone.py"))
        for name in ("new.py", "ignored.py", "vendor/kept.py"):
            self.write(name, f"# {marker(reason=name)}\n")
        self.start()
        self.assertIn("listed by git", self.out)
        block = self.evidence()["bill.2"]
        for name, there in {"tracked.py": 1, "new.py": 1, "vendor/kept.py": 1, "gone.py": 0, "ignored.py": 0}.items():
            self.assertEqual(f"    {name}:1\n" in block, bool(there), name)

    def test_walk_without_git(self):
        seen = ("src/a.py", ".claude/skills/tool/run.py", ".github/skills/x.py")
        unseen = (".hidden/a.py", ".claude/a.py", ".github/workflows/a.yml", "node_modules/a.js", "x/vendor/a.go",
                  "dist/a.js", "build/a.js", "target/a.rs", "env/lib/a.py", ".git/a.py")
        for name in seen + unseen:
            self.write(name, f"# {marker(reason=name)}\n")
        self.write("env/pyvenv.cfg", "")
        self.start()
        self.assertIn("listed by a walk", self.out)
        block = self.evidence()["bill.2"]
        self.assertEqual([name for name in seen + unseen if f"    {name}:1\n" in block], list(seen))
        self.assertIn("origin: unknown (no git)", block)
        self.assertIn("from 0 commits", block)

    def test_links_are_not_followed(self):
        outside = os.path.join(self.tmp, "outside")
        os.mkdir(outside)
        with open(os.path.join(outside, "a.py"), "w") as f:
            f.write(f"# {marker()}\n")
        os.symlink(outside, self.path("folder"))
        os.symlink(os.path.join(outside, "a.py"), self.path("file.py"))
        self.start()
        self.assertEqual(self.evidence(), {})
        self.commit()
        self.start()
        self.assertEqual(self.evidence(), {})

    def test_tracked_folder_replaced_by_a_link(self):
        self.write("folder/a.py", f"# {marker()}\n")
        self.commit()
        os.rename(self.path("folder"), os.path.join(self.tmp, "moved"))
        os.symlink(os.path.join(self.tmp, "moved"), self.path("folder"))
        self.start()
        self.assertEqual(self.evidence(), {})

    def test_binary_and_large_files_are_skipped_and_counted(self):
        self.write("a.bin", f"# {marker()}\n".encode() + b"\0")
        self.write("big.py", f"# {marker()}\n" + "#" * 1_000_000)
        self.write("edge.py", (f"# {marker()}\n" + "#" * 1_000_000)[:1_000_000])
        self.start()
        self.assertIn("1 binary", self.out)
        self.assertIn("1 over 1 MB", self.out)
        self.assertTrue(self.evidence()["bill.2"].startswith("1 marker "))

    def test_names_with_spaces_newlines_and_other_bytes(self):
        names = ["a b.py", "new\nline.py", "a[1].py"]
        for name in names:
            self.write(name, f"# {marker(reason=repr(name))}\n")
        with open(os.path.join(os.fsencode(self.root), b"bad\xff.py"), "wb") as f:
            f.write(f"# {marker()}".encode() + b" \xfe\n")
        commit = self.commit()
        self.start()
        block = self.evidence()["bill.2"]
        for shown in ("a b.py:1", '"new\\nline.py":1', "a[1].py:1", '"bad\\udcff.py":1'):
            self.assertIn(f"    {shown}\n", block)
        self.assertIn('reason: "the gateway sets the key \\udcfe"', block)
        self.assertEqual(block.count(f"origin: {commit} "), 4, block)

    def test_data_is_printed_quoted_short_and_on_one_line(self):
        odd = 'say "a\x1b[0m \\n b'
        self.write("a.py", f"# {marker(reason='x' * 400)}\n# {marker('bill.1', odd)}\n")
        self.start()
        self.assertIn('reason: "' + "x" * 299 + '…"\n', self.out)
        self.assertIn('reason: "say \\"a\\x1b[0m \\\\n b"\n', self.out)

    def test_an_agent_in_a_git_hook(self):
        self.write("a.py", f"# {marker()}\n")
        self.commit()
        self.env["GIT_DIR"] = os.path.join(self.tmp, "nowhere")
        self.start()
        self.assertIn("listed by git", self.out)


class OriginTests(KaizenTestCase):
    def test_a_reformatting_commit_does_not_change_the_origin(self):
        self.write("a.py", f"a = 1\n# {marker()}\nb = 2\n")
        first = self.commit("Add the marker")
        self.write("a.py", f"a = 1\nif a:\n    b = 2  # {marker()}\n")
        self.commit("Reformat")
        self.start()
        self.assertIn(f'origin: {first} 2026-01-01 "Add the marker"', self.evidence()["bill.2"])

    def test_a_renamed_file_does_not_change_the_origin(self):
        self.write("a.py", f"a = 1\nb = 2\n# {marker()}\n")
        first = self.commit()
        os.rename(self.path("a.py"), self.path("b.py"))
        self.commit()
        self.start()
        self.assertIn(f"origin: {first} ", self.evidence()["bill.2"])

    def test_a_marker_that_came_with_the_rename(self):
        code = "".join(f"line_{n} = {n}\n" for n in range(20))
        self.write("a.py", code)
        self.commit()
        os.unlink(self.path("a.py"))
        self.write("b.py", code + f"# {marker()}\n")
        second = self.commit()
        self.start()
        self.assertIn(f"origin: {second} ", self.evidence()["bill.2"])

    def origins(self):
        return re.findall(r"origin: (\S+(?: committed)?)", self.evidence()["bill.2"])

    def test_one_marker_that_was_taken_out_and_came_back(self):
        marked, plain = f"a = 1\n# {marker()}\n", "a = 1\n"
        for text in (marked, plain):
            self.write("a.py", text)
            self.commit()
        self.write("a.py", marked)
        self.start()
        self.assertEqual(self.origins(), ["not committed"])
        third = self.commit()
        self.start()
        self.assertEqual(self.origins(), [third])

    def test_a_reason_that_is_the_start_of_another(self):
        longer = f"# {marker(reason='legacy client')}\n"
        self.write("a.py", longer)
        self.commit()
        self.write("a.py", f"{longer}\n\n\n\n/* {marker(reason='legacy')} */\n")
        second = self.commit()
        self.start()
        self.assertIn(f'reason: "legacy"\n    origin: {second} ', self.out)

    def test_a_marker_that_came_and_went_very_often(self):
        for number in range(101):
            self.write("a.py", f"# {marker()}\n" * (number % 2 + 1))
            self.git("add", "-A") if self.commits else self.commit()
            self.git("commit", "-q", "--allow-empty", "-m", "Change")
        self.start()
        self.assertIn("origin: unknown (changed in over 100 commits)", self.evidence()["bill.2"])

    def test_a_repo_that_ignores_all_its_files(self):
        self.git("init", "-q")
        self.write(".gitignore", "*\n")
        self.write("a.py", f"# {marker()}\n")
        self.start()
        self.assertIn("listed by a walk", self.out)
        self.assertEqual(self.origins(), ["not committed"])

    def test_the_same_marker_from_two_commits_in_one_file(self):
        one, two = f"a = 1\n# {marker()}\nb = 2\n", f"c = 3\n# {marker()}\nd = 4\n"
        self.write("a.py", one)
        first = self.commit()
        self.write("a.py", one + "\n" * 9 + two)
        second = self.commit()
        os.rename(self.path("a.py"), self.path("b.py"))
        self.commit()
        self.write("b.py", one + "\n" * 9 + two + "\n" * 9 + f"# {marker()}\n")
        self.start()
        self.assertEqual(self.origins(), [first, second, "not committed"])
        self.assertIn("bill.2: 3 markers from 2 commits", self.out)

    def test_the_same_marker_from_two_branches_in_one_file(self):
        middle = "\n".join(f"x{n} = {n}" for n in range(20))
        self.write("a.py", f"{middle}\n")
        self.commit()
        self.git("checkout", "-q", "-b", "side")
        self.write("a.py", f"{middle}\n# {marker()}\n")
        one = self.commit()
        self.git("checkout", "-q", "main")
        self.write("a.py", f"# {marker()}\n{middle}\n")
        two = self.commit()
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "side")
        self.start()
        self.assertEqual(sorted(self.origins()), sorted([one, two]))

    def test_the_same_marker_that_was_taken_out_and_came_back(self):
        twice = f"# {marker()}\n" * 2
        self.write("a.py", twice)
        first = self.commit()
        self.write("a.py", f"# {marker()}\n")
        self.commit()
        self.write("a.py", twice)
        third = self.commit()
        self.start()
        self.assertEqual(self.origins(), [first, third])

    def test_a_file_name_that_reads_as_a_pattern(self):
        self.write("a.py", f"a = 1\n# {marker()}\n")
        self.commit()
        self.write("*.py", f"b = 1\n# {marker()}\n")
        second = self.commit()
        self.start()
        self.assertIn(f"origin: {second} ", self.evidence()["bill.2"])

    def test_root_below_the_top_of_the_git_repo(self):
        self.write("sub/a.py", f"a = 1\nb = 2\n# {marker()}\n")
        first = self.commit()
        os.rename(self.path("sub/a.py"), self.path("sub/b.py"))
        self.commit()
        self.root = self.path("sub")
        self.start()
        self.assertIn(f"origin: {first} ", self.evidence()["bill.2"])
        self.assertIn("    b.py:3\n", self.out)

    def test_not_committed(self):
        self.write("a.py", "a = 1\n")
        self.commit()
        self.write("a.py", f"# {marker()}\n")
        self.write("new.py", f"b = 1\n# {marker()}\n")
        self.start()
        block = self.evidence()["bill.2"]
        self.assertEqual(block.count(NOT_COMMITTED), 2)
        self.assertTrue(block.startswith("2 markers from 0 commits"))

    def test_repo_without_a_commit(self):
        self.write("a.py", f"# {marker()}\n")
        self.git("init", "-q")
        self.start()
        self.assertIn(NOT_COMMITTED, self.evidence()["bill.2"])

    def test_shallow_clone(self):
        self.write("a.py", f"# {marker()}\n")
        self.commit()
        self.commit()
        clone = os.path.join(self.tmp, "clone")
        self.git("clone", "-q", "--depth", "1", "file://" + self.root, clone)
        self.root = clone
        self.start()
        self.assertIn("origin: unknown (shallow clone)", self.evidence()["bill.2"])

    def test_marker_made_in_a_merge_is_unknown(self):
        self.write("a.py", "a = 1\n")
        self.commit()
        self.git("checkout", "-q", "-b", "side")
        self.commit()
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-commit", "side")
        self.write("a.py", f"a = 1\n# {marker()}\n")
        self.commit()
        self.start()
        self.assertIn("origin: unknown (git does not say)", self.evidence()["bill.2"])

    def test_commit_messages_are_listed_apart(self):
        self.write("a.py", "a = 1\n")
        commit = self.commit(f"Add a\n\n{marker()}\nMark it `{marker()}`, as in {MARK}(<id>): <reason>")
        self.git("checkout", "-q", "-b", "other")
        self.commit(f"Elsewhere\n\n{marker(reason='on another branch')}")
        self.git("checkout", "-q", "main")
        self.git("branch", "-q", "side")
        self.git("checkout", "-q", "side")
        self.commit("Side")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", marker(reason="in a merge"), "side")
        self.start()
        self.assertEqual(self.evidence(), {})
        self.assertIn(f'- bill.2: "the gateway sets the key" in {commit} 2026-01-01\n', self.out)
        self.assertNotIn("on another branch", self.out)
        self.assertNotIn("in a merge", self.out)
        self.assertEqual(self.left_out(), {"in quotes": f"commit {commit}", "not a rule id": f"commit {commit}"})

    def test_lookups_have_a_limit(self):
        self.write("a.py", "".join(f"# {marker(reason=f'reason {n}')}\n" for n in range(201)))
        self.commit()
        self.start()
        self.assertEqual(self.out.count("only the first 200 are looked up"), 1)


class PackTests(KaizenTestCase):
    def test_rule_text_comes_from_the_repo_or_a_given_pack(self):
        self.write(CLAUDE, SKILL)
        outside = os.path.join(self.tmp, "plugin", "ledger-stack-pack", "SKILL.md")
        os.makedirs(os.path.dirname(outside))
        with open(outside, "w", encoding="utf-8") as f:
            f.write(SKILL.replace("billing", "ledger").replace("bill.", "led."))
        self.write("a.py", f"# {marker()}\n# {marker('led.1')}\n# {marker('far.1')}\n")
        self.start(outside)
        blocks = self.evidence()
        self.assertIn('in billing-stack-pack: "Every charge call passes an idempotency key."', blocks["bill.2"])
        self.assertIn('in ledger-stack-pack: "Amounts are integers', blocks["led.1"])
        self.assertIn("text not given", blocks["far.1"])
        self.assertIn("read-only, outside the repo: ledger-stack-pack", self.out)

    def test_a_repo_pack_replaces_a_given_pack_of_the_same_name(self):
        self.write(CLAUDE, SKILL)
        self.write("a.py", f"# {marker()}\n")
        outside = os.path.join(self.tmp, PACK, "SKILL.md")
        os.mkdir(os.path.dirname(outside))
        with open(outside, "w", encoding="utf-8") as f:
            f.write(SKILL.replace("Every charge", "Each charge"))
        self.start(outside)
        self.assertIn("replaces it", self.out)
        self.assertNotIn("Each charge", self.out)

    def test_the_four_project_skill_folders(self):
        for folder in (".claude", ".agents", ".github", ".pi", ".codex", "sub/.claude"):
            self.write(f"{folder}/skills/{PACK}/SKILL.md", SKILL)
        self.start()
        self.assertIn("- billing-stack-pack: " + ", ".join(
            f"{folder}/skills/{PACK}/SKILL.md" for folder in (".claude", ".agents", ".github", ".pi")) + "\n", self.out)

    def test_a_pack_elsewhere_in_the_repo_is_named_by_path(self):
        pack = self.write(f"plugins/x/skills/{PACK}/SKILL.md", SKILL)
        self.write("a.py", f"# {marker()}\n")
        self.start()
        self.assertIn(f"unless --pack names them:\n- plugins/x/skills/{PACK}/SKILL.md\n", self.out)
        self.assertIn("text not given", self.out)
        self.start(pack)
        self.assertNotIn("elsewhere", self.out)
        self.add()
        self.assertIn(b"bill.3", self.read(f"plugins/x/skills/{PACK}/SKILL.md"))

    def test_packs_themselves_do_not_count(self):
        self.write(CLAUDE, SKILL + f"<!-- {marker()} -->\n")
        self.write(f".claude/skills/{PACK}/references/a.py", f"# {marker()}\n")
        self.start()
        self.assertEqual(self.evidence(), {})
        self.assertIn("in a stack pack", self.left_out())

    def test_copies_that_are_links_to_one_file_count_once(self):
        self.write(AGENTS, SKILL)
        os.mkdir(self.path(".claude"))
        os.symlink("../.agents/skills", self.path(".claude/skills"))
        self.start()
        self.add()
        self.assertEqual(self.read(AGENTS).count(b"bill.3"), 1)
        self.assertTrue(os.path.islink(self.path(".claude/skills")))
        self.check()

    def test_a_link_with_another_name(self):
        self.write(AGENTS, SKILL)
        os.makedirs(self.path(".claude/skills"))
        os.symlink(f"../../.agents/skills/{PACK}", self.path(".claude/skills/old-stack-pack"))
        self.start()
        self.assertNotIn("old-stack-pack", self.out)
        self.add()
        self.check()

    def test_a_pack_file_that_is_a_link(self):
        self.write("docs/billing.md", SKILL)
        os.makedirs(self.path(f".claude/skills/{PACK}"))
        os.symlink("../../../docs/billing.md", self.path(CLAUDE))
        self.start()
        self.add()
        self.assertIn(b"bill.3", self.read("docs/billing.md"))
        self.assertTrue(os.path.islink(self.path(CLAUDE)))
        self.check()

    def test_a_pack_behind_a_link_out_of_the_repo_is_not_the_repos(self):
        outside = os.path.join(self.tmp, "shared", PACK)
        os.makedirs(outside)
        with open(os.path.join(outside, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write(SKILL)
        os.makedirs(self.path(".claude/skills"))
        os.symlink(outside, self.path(f".claude/skills/{PACK}"))
        self.start()
        self.assertIn("read-only, outside the repo: billing-stack-pack", self.out)
        self.add(code=1)
        self.assertIn("is not a pack of this repo", self.err)

    def test_copies_that_differ_are_named(self):
        self.write(CLAUDE, SKILL)
        self.write(AGENTS, SKILL + "More.\n")
        self.start()
        self.assertIn("The copies differ", self.out)
        self.check()
        self.add(code=1)
        self.assertIn("copies of billing-stack-pack differed", self.err)

    def test_a_pack_that_breaks_the_contract_is_named(self):
        self.write(CLAUDE, SKILL.replace("## Applies when", "## When"))
        self.start()
        self.assertIn("breaks the pack contract, so add refuses it: it has 0 sections named 'Applies when'", self.out)


class RunFolderTests(KaizenTestCase):
    def test_git_does_not_see_the_run_folder(self):
        self.write("a.py", "a = 1\n")
        self.commit()
        self.start()
        self.assertEqual(os.path.dirname(self.run_folder), self.path(".steward/kaizen"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_start_removes_runs_older_than_seven_days(self):
        self.start()
        old = self.run_folder
        self.start()
        young = self.run_folder
        self.write(".steward/kaizen/mine/note", "")
        for folder, days in ((old, 8), (young, 6), (self.path(".steward/kaizen/mine"), 30)):
            then = time.time() - days * 86400
            os.utime(folder, (then, then))
        self.start()
        self.assertEqual([os.path.exists(p) for p in (old, young, self.path(".steward/kaizen/mine"))],
                         [False, True, True])

    def test_run_folder_behind_a_link(self):
        outside = os.path.join(self.tmp, "outside")
        os.mkdir(outside)
        os.symlink(outside, self.path(".steward"))
        self.start(code=2)
        self.assertEqual(os.listdir(outside), [])

    def test_wrong_use(self):
        self.run_script("start", self.path("nowhere"), code=2)
        self.run_script("start", self.root, "--pack", self.path("nowhere/SKILL.md"), code=2)
        self.run_script("start", self.root, "--pack", self.write("notes.md", SKILL), code=2)
        self.run_script(code=2)
        self.assertFalse(os.path.exists(self.path(".steward")))


if __name__ == "__main__":
    unittest.main()
