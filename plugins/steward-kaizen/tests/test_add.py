"""`add`: one line at the right place, an id that is new, and every refusal."""

import importlib.util
import os
import shutil
import stat
import sys
import unittest
from unittest import mock

from helpers import AGENTS, CLAUDE, KaizenTestCase, LAST, PACK, RULE, SCRIPT, SKILL, marker

LINE = f"- [ ] bill.3 — {RULE}\n"


class AddTests(KaizenTestCase):
    def test_only_one_line_is_added_to_every_copy(self):
        self.write(CLAUDE, SKILL)
        self.write(AGENTS, SKILL)
        os.chmod(self.path(AGENTS), 0o640)
        self.start()
        self.add()
        wanted = SKILL.replace(LAST, LAST + LINE).encode()
        self.assertEqual((self.read(CLAUDE), self.read(AGENTS)), (wanted, wanted))
        self.assertEqual(stat.S_IMODE(os.stat(self.path(AGENTS)).st_mode), 0o640)
        self.assertEqual(os.listdir(os.path.dirname(self.path(CLAUDE))), ["SKILL.md"])
        for text in (LINE, CLAUDE, AGENTS):
            self.assertIn(text, self.out)

    def test_windows_line_endings_stay(self):
        pack = SKILL.replace("\n", "\r\n")
        self.write(CLAUDE, pack)
        self.start()
        self.add()
        self.assertEqual(self.read(CLAUDE), SKILL.replace(LAST, LAST + LINE).replace("\n", "\r\n").encode())
        self.check()

    def test_checklist_at_the_end_without_a_final_newline(self):
        pack = SKILL[:SKILL.index(LAST)] + LAST.rstrip("\n")
        self.write(CLAUDE, pack)
        self.start()
        self.add()
        self.assertEqual(self.read(CLAUDE), (pack + "\n" + LINE.rstrip("\n")).encode())
        self.add("Second.")
        self.check()

    def test_a_comment_in_the_frontmatter_that_looks_like_the_checklist(self):
        self.write(CLAUDE, SKILL.replace("description:", "## Review checklist\ndescription:"))
        self.start()
        self.add()
        self.assertIn(LAST + f"- [ ] bill.3 — {RULE}\n", self.read(CLAUDE).decode("utf-8"))

    def test_line_in_another_section_that_looks_like_a_rule(self):
        pack = SKILL + "- [ ] bill.1 — An example.\n"
        self.write(CLAUDE, pack)
        self.start()
        self.add()
        self.assertEqual(self.read(CLAUDE), pack.replace(LAST, LAST + LINE).encode())

    def test_the_script_sets_the_id(self):
        self.write(CLAUDE, SKILL)
        self.start()
        self.add("- [ ] bill.77 — First.")
        self.add("- [ ] <id> — Second.")
        self.assertIn(f"{LAST}- [ ] bill.3 — First.\n- [ ] bill.4 — Second.\n".encode(), self.read(CLAUDE))
        self.check()

    def test_the_lesson_of_an_operator_needs_no_git_and_no_markers(self):
        self.write(CLAUDE, SKILL)
        self.start()
        self.assertIn("No markers in the files.", self.out)
        self.add()
        self.assertIn("no complete git history", self.out)
        self.commit()
        self.start()
        self.add("Second.")
        self.assertNotIn("no complete git history", self.out)


class IdTests(KaizenTestCase):
    def assert_next(self, number):
        self.start()
        self.add()
        self.assertIn(f"- [ ] bill.{number} — ", self.out)

    def test_a_retired_id(self):
        self.write(CLAUDE, SKILL)
        self.write("docs/retired-rules.txt", "# none of these\nother.50 other-stack-pack\nbill.7 billing-stack-pack\n")
        self.assert_next(8)

    def test_a_retired_id_in_a_checklist_line(self):
        self.write(CLAUDE, SKILL)
        self.write("retired-rules.txt", "- [ ] bill.7 — An old rule\n")
        self.assert_next(8)

    def test_an_id_of_another_pack_with_this_prefix(self):
        self.write(CLAUDE, SKILL)
        self.write("packs/old-billing-stack-pack/SKILL.md", SKILL.replace("bill.2", "bill.6"))
        self.assert_next(7)

    def test_an_id_from_before_the_pack_got_another_name(self):
        self.write(".claude/skills/payments-stack-pack/SKILL.md", SKILL.replace("bill.2", "bill.4"))
        self.commit()
        shutil.rmtree(self.path(".claude"))
        self.write(CLAUDE, SKILL)
        self.commit()
        self.assert_next(5)

    def test_no_number_left(self):
        self.write(CLAUDE, SKILL)
        self.write("a.py", f"# {marker('bill.999999')}\n")
        self.start()
        self.add(code=1)
        self.assertIn("bill.999999", self.err)
        self.assertNotIn("1000000", self.err)

    def test_an_id_that_only_git_history_knows(self):
        self.write(AGENTS, SKILL.replace("bill.2", "bill.9"))
        self.commit()
        os.unlink(self.path(AGENTS))
        self.write(CLAUDE, SKILL)
        self.commit()
        self.assert_next(10)

    def test_an_id_in_history_that_git_holds_for_binary(self):
        self.write(".gitattributes", "*.md binary\n*.txt -diff\n")
        self.write(CLAUDE, SKILL.replace("bill.2", "bill.5"))
        self.commit()
        self.write(CLAUDE, SKILL)
        self.commit()
        self.assert_next(6)

    def test_an_id_on_another_branch_when_this_one_has_no_commit(self):
        self.write(CLAUDE, SKILL.replace("bill.2", "bill.6"))
        self.commit()
        self.git("checkout", "-q", "--orphan", "new")
        self.write(CLAUDE, SKILL)
        self.assert_next(7)

    def test_a_retired_id_in_a_folder_that_git_ignores(self):
        self.git("init", "-q")
        self.write(".gitignore", ".claude/\n")
        for number, folder in enumerate((".claude/skills/billing-stack-pack", ".claude/skills", ".claude"), 7):
            with self.subTest(folder=folder):
                self.write(CLAUDE, SKILL)
                self.write(f"{folder}/retired-rules.txt", f"bill.{number} x\n")
                self.assert_next(number + 1)

    def test_a_retired_id_in_a_file_with_a_zero_byte(self):
        self.write(CLAUDE, SKILL)
        self.write("retired-rules.txt", b"bill.7 x\n\0\n")
        self.assert_next(8)

    def test_an_id_of_a_branch_that_was_merged_away(self):
        self.write(CLAUDE, SKILL)
        self.commit()
        self.git("checkout", "-q", "-b", "side")
        self.edit(CLAUDE, LAST, LAST + "- [ ] bill.11 — Gone.\n")
        self.commit()
        self.edit(CLAUDE, "- [ ] bill.11 — Gone.\n", "")
        self.commit()
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "side")
        self.git("branch", "-q", "-d", "side")
        self.assert_next(12)

    def test_an_id_on_a_branch_that_is_not_merged(self):
        self.write(CLAUDE, SKILL)
        self.commit()
        self.git("checkout", "-q", "-b", "side")
        self.edit(CLAUDE, LAST, LAST + "- [ ] bill.3 — Theirs.\n")
        self.commit()
        self.git("checkout", "-q", "main")
        self.assert_next(4)

    def test_an_id_that_only_the_history_of_retired_rules_knows(self):
        self.write(CLAUDE, SKILL)
        self.write("retired-rules.txt", "bill.6 billing-stack-pack\n")
        self.commit()
        os.unlink(self.path("retired-rules.txt"))
        self.commit()
        self.assert_next(7)

    def test_an_id_that_only_a_marker_knows(self):
        self.write(CLAUDE, SKILL)
        self.write("a.py", f"# {marker('bill.5')}\n")
        self.assert_next(6)

    def test_an_id_that_only_a_commit_message_knows(self):
        self.write(CLAUDE, SKILL)
        self.commit(f"Pay\n\n{marker('bill.6')}")
        self.assert_next(7)

    def test_an_id_that_was_added_and_taken_out_in_this_run(self):
        self.write(CLAUDE, SKILL)
        self.start()
        self.add()
        self.edit(CLAUDE, LINE, "")
        self.add("Second.")
        self.assertIn("- [ ] bill.4 — Second.", self.out)

    def test_ids_of_a_longer_prefix_do_not_count(self):
        self.write(CLAUDE, SKILL)
        self.write("a.py", f"# {marker('mybill.9')}\n")
        self.assert_next(3)


class RefusalTests(KaizenTestCase):
    def setUp(self):
        super().setUp()
        self.write(CLAUDE, SKILL)
        self.write(AGENTS, SKILL)

    def assert_refused(self, message, rule=RULE, pack=PACK):
        before = self.read(CLAUDE), self.read(AGENTS)
        self.add(rule, pack, code=1)
        self.assertIn(message, self.err)
        self.assertEqual((self.read(CLAUDE), self.read(AGENTS)), before)

    def test_text_of_the_rule(self):
        self.start()
        for rule, message in {
            "": "is empty", "  ": "is empty", "- [ ] bill.3 —  ": "is empty", "One.\nTwo.": "one line",
            "One.\u2028Two.": "one line", "One.\x1b[0m": "one line",
            "Narrows bill.2: not for retries.": "names bill.2",
            "As Other.7 says, but for refunds.": "names Other.7",
            "Every charge call passes an idempotency key.": "already has this rule",
        }.items():
            with self.subTest(rule=rule):
                self.assert_refused(message, rule)

    def test_a_pack_that_is_not_the_repos(self):
        outside = os.path.join(self.tmp, "ledger-stack-pack", "SKILL.md")
        os.mkdir(os.path.dirname(outside))
        with open(outside, "w", encoding="utf-8") as f:
            f.write(SKILL.replace("billing", "ledger"))
        self.start(outside)
        self.assert_refused("is not a pack of this repo", pack="ledger-stack-pack")
        self.assert_refused("is not a pack of this repo", pack="far-stack-pack")

    def test_a_pack_that_breaks_the_contract(self):
        for old, new in (("name: billing-stack-pack", "name: other-stack-pack"), ("description:", "about:"),
                         ("## Applies when", "## When"), ("## Review checklist", "## Checklist"),
                         ("The work changes files under `services/billing`.\n", ""),
                         ("- [ ] bill.2", "- [x] bill.2"), ("- [ ] bill.2", "- [ ] pay.2"),
                         ("- [ ] bill.2", "- [ ] bill.1"), ("---\nname", "name"),
                         ("## Patterns", "## Review checklist"), ("## Patterns", "## Applies when")):
            with self.subTest(new=new):
                text = SKILL.replace(old, new)
                self.assertNotEqual(text, SKILL)
                self.write(CLAUDE, text)
                self.write(AGENTS, text)
                self.start()
                self.assert_refused("breaks the pack contract")

    def test_a_pack_that_would_reach_3500_bytes(self):
        room = 3500 - len((SKILL + LINE).encode())
        for spare, code in ((0, 1), (1, 0)):
            with self.subTest(spare=spare):
                for name in (CLAUDE, AGENTS):
                    self.write(name, SKILL + "x" * (room - spare))
                self.start()
                if code:
                    self.assert_refused("it has 3500 bytes")
                else:
                    self.add()
                    self.assertEqual(len(self.read(CLAUDE)), 3499)

    def test_packs_that_changed_since_start(self):
        self.start()
        self.edit(CLAUDE, "smallest", "largest")
        self.assert_refused("rule bill.1 was changed")

    def test_line_that_is_missing_from_one_copy(self):
        self.start()
        self.add()
        self.edit(CLAUDE, LINE, "")
        self.assert_refused("missing from some of the copies", "Second.")

    def test_a_copy_that_fails_late_undoes_the_copies_before_it(self):
        spec = importlib.util.spec_from_file_location("kaizen", SCRIPT)
        kaizen = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, kaizen=kaizen):
            spec.loader.exec_module(kaizen)
        one, two = self.path(CLAUDE), self.path(AGENTS)
        old = {one: SKILL.encode(), two: SKILL.encode()}
        replace = os.replace

        def failing(source, target):
            if target == two:
                raise PermissionError(target)
            replace(source, target)

        with mock.patch.object(kaizen.os, "replace", failing), self.assertRaises(PermissionError):
            kaizen.write_all({one: b"new", two: b"new"}, old)
        self.assertEqual((self.read(CLAUDE), self.read(AGENTS)), tuple(old.values()))
        self.assertEqual([os.listdir(os.path.dirname(path)) for path in old], [["SKILL.md"]] * 2)

        def failing_for_good(source, target):
            if target == two or self.read(CLAUDE) == b"new":
                raise PermissionError(target)
            replace(source, target)

        with mock.patch.object(kaizen.os, "replace", failing_for_good), self.assertRaises(kaizen.Unusable) as raised:
            kaizen.write_all({one: b"new", two: b"new"}, old)
        self.assertIn(one, str(raised.exception))
        self.assertNotIn(two + ",", str(raised.exception))

    @unittest.skipIf(os.geteuid() == 0, "root can write everywhere")
    def test_all_copies_are_written_or_none(self):
        self.start()
        folder = os.path.dirname(self.path(AGENTS))
        os.chmod(folder, 0o555)
        try:
            self.assert_refused("none was changed")
        finally:
            os.chmod(folder, 0o755)
        self.assertEqual(os.listdir(os.path.dirname(self.path(CLAUDE))), ["SKILL.md"])
        self.check()
        self.add()
        self.assertIn("bill.3", self.out)


if __name__ == "__main__":
    unittest.main()
