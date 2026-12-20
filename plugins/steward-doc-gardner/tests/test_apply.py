"""apply and undo: what is written, what is refused, what was changed past the script."""

import hashlib
import json
import os
import shutil
import stat
import unittest

from helpers import GardnerTestCase

NOTE = "docs/research/2026-10-31-wiring.md"
NOTE_TEXT = "# Wiring\n\nVerified by grep: no pack verb. Pack argv shapes are not yet in the allow-list.\n"
GUIDE = "docs/guide.md"
GUIDE_TEXT = """# Guide

Packs are not yet in the allow-list.

## Findings of 2026-10-31

Packs are not yet in the allow-list.

### Details

The hosts folder holds no pack module.

## Use

Run `tool --old`.

## Checked

Seen on 31 October 2026: no pack verb.
"""


class ApplyCase(GardnerTestCase):
    def setUp(self):
        super().setUp()
        self.write(NOTE, NOTE_TEXT)
        self.write(GUIDE, GUIDE_TEXT)
        self.write("README.md", "# R\n\nRun `tool --old`.\n")
        self.start()

    def correct(self, name=GUIDE):
        self.edit(name, "`tool --old`", "`tool --new`")

    def assertRefused(self, name, *parts):
        """apply refuses this one copy, says why, and the real doc keeps its bytes."""
        before = self.read(name) if os.path.isfile(os.path.join(self.root, name)) else None
        self.apply(code=1)
        self.assertOneLine("Refused", name, *parts)
        self.assertNotIn(name, self.listed("Written"))
        if before is not None:
            self.assertEqual(self.read(name), before)


class WriteTests(ApplyCase):
    def test_the_case_this_plugin_exists_for(self):
        self.edit(GUIDE, "# Guide\n\nPacks are not yet in", "# Guide\n\nPacks are in")
        self.apply()
        self.assertEqual(self.read(GUIDE).decode(), GUIDE_TEXT.replace("not yet in", "in", 1))
        self.assertEqual(self.read(NOTE).decode(), NOTE_TEXT)
        self.assertEqual(self.listed("Written"), [GUIDE])
        self.assertIn("\n-Packs are not yet in the allow-list.\n+Packs are in the allow-list.\n", self.out)
        self.assertIn(os.path.basename(self.run_dir), self.out)
        self.assertIn("Records held back: 1 (date in the path 1)", self.out)
        self.assertIn("Dated sections held back: 2", self.out)

    def test_twice_and_after_a_mend(self):
        self.correct()
        self.apply()
        self.assertIn("+Run `tool --new`.", self.out)
        self.apply()
        self.assertNotIn("+Run", self.out)
        self.assertEqual(self.listed("Written"), [GUIDE])
        self.edit(GUIDE, "--new", "--newer")
        self.correct("README.md")
        self.apply()
        self.assertEqual(self.listed("Written"), ["README.md", GUIDE])
        self.assertIn(b"--newer", self.read(GUIDE))
        self.edit(GUIDE, "--newer", "--old")
        self.apply()
        self.assertEqual(self.read(GUIDE).decode(), GUIDE_TEXT)
        self.assertEqual(self.listed("Written"), ["README.md"])

    def test_one_refusal_does_not_hold_back_the_others(self):
        self.write("README.md", "", self.new)
        self.correct()
        self.apply(code=1)
        self.assertEqual(self.listed("Written"), [GUIDE])
        self.assertOneLine("Refused", "README.md", "empty")

    def test_the_bytes_and_the_mode_stay(self):
        text = b"# T\r\n\r\nold caf\xe9 \r\nno newline"
        path = self.write("bin.md", text)
        os.chmod(path, 0o640)
        self.start()
        self.edit("bin.md", b"old", b"new")
        self.apply()
        self.assertEqual(self.read("bin.md"), text.replace(b"old", b"new"))
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o640)
        self.assertEqual(sorted(os.listdir(self.root)), [".git", ".steward", "README.md", "bin.md", "docs"])
        self.undo()
        self.assertEqual(self.read("bin.md"), text)

    def test_nothing_to_do(self):
        self.apply()
        self.assertIn("Written: none", self.out)
        self.assertIn("Refused: none", self.out)

    def test_without_git(self):
        shutil.rmtree(self.root + "/.git")
        self.start()
        self.correct()
        self.apply()
        self.assertEqual(self.listed("Written"), [GUIDE])


    def test_links_that_are_still_broken(self):
        self.write("README.md", "# R\n\n[a](gone.md)\n[b](docs/use.md)\n\n## 2026-10-31\n\n[c](gone.md)\n")
        self.start()
        self.edit("README.md", "docs/use.md", "docs/guide.md")
        self.apply()
        self.assertEqual(self.listed("Links still broken"), ["README.md:3  gone.md"])
        self.edit("README.md", "[a](gone.md)", "a")
        self.apply()
        self.assertIn("\nLinks still broken: none\n", self.out)


class RefusalTests(ApplyCase):
    def test_a_record(self):
        self.write(NOTE, NOTE_TEXT.replace("not yet ", ""), self.new)
        self.assertRefused(NOTE, "record", "date in the path")

    def test_a_new_doc(self):
        self.write("docs/extra.md", root=self.new)
        self.assertRefused("docs/extra.md", "new")
        self.assertFalse(os.path.exists(self.root + "/docs/extra.md"))

    def test_an_empty_or_missing_copy(self):
        self.write("README.md", " \n", self.new)
        self.assertRefused("README.md", "empty")
        os.remove(self.new + "/README.md")
        self.assertRefused("README.md", "missing")

    def test_a_link(self):
        os.remove(self.new + "/README.md")
        os.symlink(self.write("x.md", root=self.tmp), self.new + "/README.md")
        self.assertRefused("README.md", "link")

    def test_a_copy_below_a_linked_folder(self):
        os.rename(self.new + "/docs", self.tmp + "/docs")
        os.symlink(self.tmp + "/docs", self.new + "/docs")
        self.edit("guide.md", "--old", "--new", self.tmp + "/docs")
        self.apply(code=1)
        self.assertIn(GUIDE, self.names("Refused"))
        self.assertEqual(self.read(GUIDE).decode(), GUIDE_TEXT)

    def test_a_pipe_does_not_hang(self):
        os.remove(self.new + "/README.md")
        os.mkfifo(self.new + "/README.md")
        self.assertRefused("README.md", "file")

    def test_a_real_doc_that_now_lies_outside_the_root(self):
        self.correct()
        os.rename(self.root + "/docs", self.tmp + "/docs")
        os.symlink(self.tmp + "/docs", self.root + "/docs")
        self.apply(code=1)
        self.assertOneLine("Refused", GUIDE, "link")
        self.assertEqual(self.read("guide.md", self.tmp + "/docs").decode(), GUIDE_TEXT)

    def test_a_real_doc_that_became_a_link_or_went_away(self):
        self.correct("README.md")
        os.rename(self.root + "/README.md", self.tmp + "/R.md")
        self.apply(code=1)
        self.assertOneLine("Refused", "README.md", "missing")
        self.assertFalse(os.path.exists(self.root + "/README.md"))
        os.symlink(self.tmp + "/R.md", self.root + "/README.md")
        self.apply(code=1)
        self.assertOneLine("Refused", "README.md", "link")
        self.assertTrue(os.path.islink(self.root + "/README.md"))

    def test_a_folder_that_cannot_be_written(self):
        self.correct()
        self.correct("README.md")
        os.chmod(self.root + "/docs", 0o500)
        self.addCleanup(os.chmod, self.root + "/docs", 0o700)
        self.assertRefused(GUIDE, "cannot be written")
        self.assertEqual(self.listed("Written"), ["README.md"])
        self.assertEqual(list(json.loads(self.read("written.json", self.run_dir))), ["README.md"])


class DatedSectionTests(ApplyCase):
    def check(self, name, old, new, heading=None):
        """Edit a fresh copy; with a heading apply must refuse and name it, else it must write."""
        self.start()
        self.edit(name, old, new)
        if heading:
            self.assertRefused(name, '"%s"' % heading)
        else:
            self.apply()
            self.assertEqual(self.names("Written"), [name])
            self.undo()

    def test_refused(self):
        dated = "Findings of 2026-10-31"
        checked = "## Checked\n\nSeen on 31 October 2026: no pack verb.\n"
        findings = GUIDE_TEXT[GUIDE_TEXT.index("## Find"):GUIDE_TEXT.index("## Use")]
        for case, (old, new, heading) in {
            "text under a dated heading": ("2026-10-31\n\nPacks are not yet", "2026-10-31\n\nPacks are", dated),
            "a subsection of it": ("holds no pack module", "holds a pack module", dated),
            "a new subsection of it": ("### Details", "### More\n\nx\n\n### Details", dated),
            "the heading": ("Findings of 2026-10-31", "Findings", dated),
            "text with a date": ("no pack verb", "a pack verb", "Checked"),
            "more text after it": (checked, checked + "\nNow it is there.\n", "Checked"),
            "removed": (checked, "", "Checked"),
            "moved past another dated one": (GUIDE_TEXT, GUIDE_TEXT.replace(checked, "").replace(
                findings, checked + "\n" + findings), "Checked"),
            "moved past an undated one": (GUIDE_TEXT, GUIDE_TEXT.replace(findings, "").replace(
                "## Checked", findings + "## Checked"), dated),
            "hidden in a code block": (checked, "```\n" + checked + "```\n", "Checked"),
            "made a subsection of a dated one": ("## Use", "### Use", dated),
        }.items():
            with self.subTest(case):
                self.check(GUIDE, old, new, heading)

    def test_allowed(self):
        for case, (old, new) in {
            "a new dated section at the end": ("no pack verb.\n", "no pack verb.\n\n## 2026-12-20\n\nx\n"),
            "a new dated section before": ("## Use", "## Seen 2026-12-20\n\nx\n\n## Use"),
            "an undated section removed": ("## Use\n\nRun `tool --old`.\n\n", ""),
            "an undated heading": ("## Use", "## How to use it"),
        }.items():
            with self.subTest(case):
                self.check(GUIDE, old, new)

    def test_the_order_and_the_number_of_dated_sections(self):
        one, two = "## 2026-10-30\n\nsame\n\n", "## 2026-10-31\n\nsame\n\n"
        for old, new, heading in ((one + two, two + one, "2026-10-31"), (one + one + two, one + two, "2026-10-30")):
            with self.subTest(new):
                self.write("log.md", "# Log\n\n" + old)
                self.check("log.md", old, new, heading)

    def test_a_section_the_run_added_does_not_fail_the_next_apply(self):
        self.edit(GUIDE, "## Use", "## Seen 2026-12-20\n\nx\n\n## Use")
        self.apply()
        self.edit(GUIDE, "\nx\n", "\ny\n")
        self.apply()
        self.assertIn(b"\ny\n", self.read(GUIDE))

    def test_many_edited_sections_stay_fast_and_the_reason_short(self):
        self.write("log.md", "# Log\n\n" + "".join("## 2026-10-31\n\nx%d\n\n" % i for i in range(30_000)))
        self.start()
        self.edit("log.md", "\nx", "\ny")
        self.assertRefused("log.md", '"2026-10-31"', "and 29990 more")
        self.assertLess(len(self.out), 3000)

    def test_what_is_a_section(self):
        date = "2026-10-31"
        for name, text, heading in [
            ("a.md", "T\n===\n\nold\n\nFound %s\n-----\n\nEDIT\n" % date, "Found " + date),
            ("b.md", "## Log %s\n\n- item\n---\nEDIT\n" % date, "Log " + date),
            ("b1.md", "## Log %s\n\nWe chose:\n- item\n---\nEDIT\n" % date, "Log " + date),
            ("b2.md", "## Log %s\n\nWe chose:\n> quote\nand more\n---\nEDIT\n" % date, "Log " + date),
            ("b3.md", "## Log %s\n\n<div>\nx\n---\nEDIT\n" % date, "Log " + date),
            ("b4.md", "## Log %s\n\nNext\npart\n---\n\nEDIT\n" % date, None),
            ("b5.md", "15.03.2026 Log\n===\n\n### Sub\n\nEDIT\n", "15.03.2026 Log"),
            ("b6.md", "  Log %s\n===\n\n### Sub\n\nEDIT\n" % date, "Log " + date),
            ("b7.md", "**Log %s**\n===\n\n### Sub\n\nEDIT\n" % date, "**Log %s**" % date),
            ("b8.md", "---\ntext: |\n  ```\n---\n## Log %s\n\nEDIT\n\n```\nx\n```\n" % date, "Log " + date),
            ("b9.md", "## Log %s\n\n```\nEDIT\n```\n" % date, "Log " + date),
            ("c.md", "# T\n\n```\n# %s\n```\n\nEDIT\n" % date, None),
            ("d.md", "# T\n\n~~~~\n```\n%s\n~~~\n~~~~\n\nEDIT\n" % date, None),
            ("e.md", "# T\n\n```\nnever closed %s\n\nEDIT\n" % date, "T"),
            ("f.md", "# Log %s\n\n```\n# not a heading\n```\n\nEDIT\n" % date, "Log " + date),
            ("g.md", "EDIT in %s\n\n# T\n" % date, "text before the first heading"),
            ("h.md", "---\nlastmod: %s\n---\nEDIT\n\n# T\n" % date, None),
            ("i.md", "EDIT, in %s.\n" % date, "whole doc"),
            ("j.txt", "# T\n\nEDIT\n\n# Log\n\n%s\n" % date, "whole doc"),
            ("k.rst", "T\n=\n\nx\n\nLog %s\n--------------\n\nSub\n~~~\n\nEDIT\n" % date, "Log " + date),
            ("l.rst", "T\n=\n\nEDIT\n\nLog\n---\n\n%s\n" % date, None),
            ("m.adoc", "= T\n\n== Log %s\n\n=== Sub\n\nEDIT\n" % date, "Log " + date),
            ("n.adoc", "= T\n\n----\n%s\n----\n\nEDIT\n" % date, None),
            ("n2.adoc", "= T\n\n```foo``` x\n\n== Log %s\n\nEDIT\n\n```\nx\n```\n" % date, "Log " + date),
            ("o.md", "# T\n\nEDIT, Oct 31st, 2026\n", "T"),
            ("p.md", "# T\n\nEDIT, 31\nOctober 2026\n", "T"),
            ("q.md", "# T\n\nEDIT, version 2026-99-31 of 12026-10-31\n", None),
            ("r.md", "#hashtag\n\n# Log %s\n\n    # code\n\nEDIT\n" % date, "Log " + date),
            ("s.md", "\ufeff# Log %s\n\nEDIT\n" % date, "Log " + date),
            ("u.md", "# T\n\n## Log of %s ##\n\nEDIT\n" % date, "Log of " + date),
            ("v.adoc", "Title\n-----\n\nx %s\n\nOther\n-----\n\nEDIT\n" % date, "whole doc"),
            ("w.rst", "=====\nTitle\n=====\n\nLog %s\n==============\n\nEDIT\n\nNext\n====\n" % date, "Log " + date),
            ("x.md", "# T\n\n```\n%s\n    ```\n```\n\nEDIT\n" % date, None),
            ("y.rst", "==============\nLog %s\n==============\n\nSub\n===\n\nEDIT\n" % date, "Log " + date),
            ("t.md", "# T\r\n\r\n## Log %s\r\n\r\nEDIT\r\n" % date, "Log " + date),
        ]:
            with self.subTest(name):
                self.write(name, text)
                self.check(name, "EDIT", "edited", heading)
                os.remove(os.path.join(self.root, name))


class PastTheScriptTests(ApplyCase):
    title = "Changed on disk past this script"

    def test_a_record_edited_by_hand(self):
        for text in (NOTE_TEXT.replace("not yet ", ""), None):
            with self.subTest(text):
                path = self.write(NOTE, text or NOTE_TEXT)
                text or os.remove(path)
                self.apply(code=1)
                self.assertOneLine(self.title, NOTE, "date in the path")

    def test_a_dated_section_edited_by_hand(self):
        self.edit(GUIDE, "no pack verb", "a pack verb", self.root)
        self.apply(code=1)
        self.assertOneLine(self.title, GUIDE, '"Checked"')
        self.assertIn(b"a pack verb", self.read(GUIDE))

    def test_it_is_named_beside_a_correction(self):
        self.correct("README.md")
        self.edit(NOTE, "not yet ", "", self.root)
        self.edit(GUIDE, "holds no pack", "holds a pack", self.root)
        self.apply(code=1)
        self.assertEqual(self.listed("Written"), ["README.md"])
        self.assertEqual(self.names(self.title), [GUIDE, NOTE])
        self.assertIn('"Findings of 2026-10-31"', self.out)

    def test_both_when_no_copy_changed(self):
        self.edit(NOTE, "not yet ", "", self.root)
        self.edit(GUIDE, "no pack verb", "a pack verb", self.root)
        self.apply(code=1)
        self.assertEqual(self.names(self.title), [GUIDE, NOTE])
        self.assertIn("Written: none", self.out)
        self.assertIn("Refused: none", self.out)

    def test_after_the_run_wrote_the_doc(self):
        self.correct()
        self.apply()
        self.edit(GUIDE, "no pack verb", "a pack verb", self.root)
        self.apply(code=1)
        self.assertOneLine(self.title, GUIDE, '"Checked"')

    def test_a_living_doc_that_is_gone(self):
        os.remove(os.path.join(self.root, GUIDE))
        self.apply(code=1)
        self.assertEqual(self.names(self.title), [GUIDE])


class OperatorTests(ApplyCase):
    def test_an_edit_during_the_run_survives(self):
        self.correct()
        self.edit(GUIDE, "## Use", "## Usage", self.root)
        mine = self.read(GUIDE)
        self.assertRefused(GUIDE, "changed on disk")
        self.undo()
        self.assertEqual(self.read(GUIDE), mine)

    def test_an_edit_of_a_doc_without_a_correction_is_listed(self):
        self.edit(GUIDE, "## Use", "## Usage", self.root)
        self.apply()
        self.assertEqual(self.listed("Other docs that changed outside the run"), [GUIDE])

    def test_an_edit_after_apply_survives(self):
        self.correct()
        self.correct("README.md")
        self.apply()
        self.edit(GUIDE, "## Use", "## Usage", self.root)
        mine = self.read(GUIDE)
        self.apply()
        self.assertEqual(self.listed("Other docs that changed outside the run"), [GUIDE])
        self.edit(GUIDE, "--new", "--newer")
        self.assertRefused(GUIDE, "changed on disk")
        self.undo(code=1)
        self.assertEqual(self.read(GUIDE), mine)
        self.assertEqual(self.listed("Put back"), ["README.md"])
        self.assertOneLine("Left as it is", GUIDE)
        self.assertEqual(self.read("README.md"), b"# R\n\nRun `tool --old`.\n")

    def test_a_correction_the_operator_took_back_is_not_written_again(self):
        self.correct()
        self.apply()
        self.write(GUIDE, GUIDE_TEXT)
        self.apply()
        self.assertEqual(self.read(GUIDE).decode(), GUIDE_TEXT)
        self.assertEqual(self.listed("Other docs that changed outside the run"), [GUIDE])
        self.undo()

    def test_undo(self):
        self.correct()
        self.apply()
        self.undo()
        self.assertEqual(self.read(GUIDE).decode(), GUIDE_TEXT)
        self.undo()
        self.assertIn("Put back: none", self.out)

    def test_a_correction_made_in_the_real_doc_too_is_refused(self):
        self.correct()
        self.edit(GUIDE, "`tool --old`", "`tool --new`", self.root)
        self.assertRefused(GUIDE, "changed on disk")

    def test_a_crash_between_the_note_and_the_write(self):
        self.correct()
        self.apply()
        self.edit(GUIDE, "--new", "--newer")
        before = self.read(GUIDE)
        os.chmod(self.root + "/docs", 0o500)
        self.apply(code=1)
        os.chmod(self.root + "/docs", 0o700)
        self.assertEqual(self.read(GUIDE), before)
        self.apply()
        self.assertIn(b"--newer", self.read(GUIDE))


class DamagedRunTests(ApplyCase):
    def test_a_damaged_run_is_an_error(self):
        self.correct()
        before = self.read(GUIDE)
        keep = self.tmp + "/keep"
        shutil.copytree(self.run_dir, keep)

        def broken(name, text):
            return lambda: self.write(name, text, self.run_dir)

        state = json.loads(self.read("run.json", self.run_dir))
        outside = json.dumps({**state, "records": {"../x.md": next(iter(state["records"].values()))}})
        for case, damage in {
            "no manifest": lambda: os.remove(self.run_dir + "/run.json"),
            "cut manifest": broken("run.json", "{"),
            "other manifest": broken("run.json", "[]"),
            "manifest without records": broken("run.json", json.dumps({"living": state["living"]})),
            "path outside the root": broken("run.json", outside),
            "no write log": lambda: os.remove(self.run_dir + "/written.json"),
            "other write log": broken("written.json", "[1]"),
            "an old copy changed": broken("old/README.md", "x"),
            "an old copy gone": lambda: os.remove(self.run_dir + "/old/README.md"),
            "no copies": lambda: shutil.rmtree(self.new),
        }.items():
            with self.subTest(case):
                shutil.rmtree(self.run_dir)
                shutil.copytree(keep, self.run_dir)
                damage()
                self.apply(code=2)
                self.assertIn(self.run_dir, self.err)
                self.assertEqual(self.read(GUIDE), before)

    def test_a_run_that_names_other_files_is_refused(self):
        for name in (".git/hooks/post-commit", ".claude/rules.md", "src/app.py"):
            with self.subTest(name):
                self.write(name, "old\n")
                state = json.loads(self.read("run.json", self.run_dir))
                state["living"] = {name: {"sha": hashlib.sha256(b"old\n").hexdigest(), "dated": 0}}
                self.write("run.json", json.dumps(state), self.run_dir)
                self.write("old/" + name, "old\n", self.run_dir)
                self.write("new/" + name, "new\n", self.run_dir)
                self.apply(code=2)
                self.assertEqual(self.read(name), b"old\n")

    def test_a_linked_run_is_refused(self):
        os.rename(self.run_dir + "/run.json", self.tmp + "/run.json")
        os.symlink(self.tmp + "/run.json", self.run_dir + "/run.json")
        self.apply(code=2)
        os.replace(self.tmp + "/run.json", self.run_dir + "/run.json")
        self.correct()
        link = os.path.dirname(self.run_dir) + "/link"
        os.symlink(self.run_dir, link)
        self.gardner("apply", link, code=2)
        self.gardner("undo", link, code=2)
        self.gardner("apply", self.tmp, code=2)

    def test_a_relative_path_to_the_run(self):
        self.correct()
        self.gardner("apply", os.path.relpath(self.run_dir, self.root) + "/")
        self.assertEqual(self.listed("Written"), [GUIDE])


if __name__ == "__main__":
    unittest.main()
