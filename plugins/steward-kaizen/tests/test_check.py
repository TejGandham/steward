"""`check`: fails for every change to a pack that `add` did not make, and for a damaged run."""

import hashlib
import json
import os
import shutil
import unittest

from helpers import AGENTS, CLAUDE, KaizenTestCase, LAST, PACK, RULE, SKILL


class CheckTests(KaizenTestCase):
    def setUp(self):
        super().setUp()
        self.write(CLAUDE, SKILL)
        self.write(AGENTS, SKILL)
        self.start()

    def assert_fails(self, message):
        self.check(code=1)
        self.assertIn(message, self.err)

    def test_passes_when_nothing_changed(self):
        self.assertIn("- none", self.check())

    def test_passes_after_add_alone(self):
        self.add()
        self.add("Second.")
        self.assertIn(f"- billing-stack-pack: - [ ] bill.3 — {RULE}\n", self.check())

    def test_passes_after_an_added_line_was_taken_out(self):
        self.add()
        for name in (CLAUDE, AGENTS):
            self.write(name, SKILL)
        self.assertNotIn(RULE, self.check())
        self.assertIn("- none\n", self.out)

    def test_parts_that_a_hand_changed(self):
        for old, new, message in (
                ("smallest currency unit", "currency unit", "rule bill.1 was changed"),
                (LAST, "", "rule bill.2 was removed"),
                (LAST, LAST + "- [ ] bill.3 — Mine.\n", "rule bill.3 was not written by add"),
                ("files under `services/billing`.\n\n", "files under `services/billing/new`.\n\n",
                 'the section "Applies when" was changed'),
                ("Rules for billing code", "Rules for new billing code", "the description was changed"),
                ("Keep the currency", "Drop the currency", 'the section "Patterns" was changed'),
                ("## Review checklist\n", "## Checklist\n", "rule bill.1 was removed"),
                (LAST, LAST + "\n", "text outside the rules")):
            with self.subTest(message=message):
                self.edit(CLAUDE, old, new)
                self.assert_fails(f"billing-stack-pack ({CLAUDE}): {message}")
                self.write(CLAUDE, SKILL)
                self.check()

    def test_change_of_line_endings(self):
        self.write(CLAUDE, SKILL.replace("\n", "\r\n"))
        self.assert_fails("text outside the rules")

    def test_added_line_that_a_hand_changed(self):
        self.add()
        for name in (CLAUDE, AGENTS):
            self.edit(name, RULE, RULE + " Not for retries.")
        self.assert_fails("rule bill.3 was not written by add")

    def test_hand_edit_beside_an_added_line(self):
        self.add()
        self.edit(AGENTS, "smallest", "largest")
        self.assert_fails(f"({AGENTS}): rule bill.1 was changed")

    def test_removed_pack(self):
        shutil.rmtree(self.path(f".claude/skills/{PACK}"))
        self.assert_fails(f"({CLAUDE}): the pack was removed")

    def test_pack_replaced_by_a_link(self):
        os.unlink(self.path(CLAUDE))
        os.symlink(self.path(AGENTS), self.path(CLAUDE))
        self.assert_fails(f"({CLAUDE}): the pack is now a link")

    def test_new_pack(self):
        self.write(".pi/skills/ledger-stack-pack/SKILL.md", SKILL)
        self.assert_fails("ledger-stack-pack (.pi/skills/ledger-stack-pack/SKILL.md): the pack is new")

    def test_line_taken_out_of_one_copy(self):
        self.add()
        self.write(CLAUDE, SKILL)
        self.assert_fails("missing from some of the copies")

    def test_copies_that_differed_at_start_are_still_compared(self):
        self.write(AGENTS, SKILL + "More.\n")
        self.start()
        self.check()
        self.edit(AGENTS, "More.", "Less.")
        self.assert_fails('the section "Patterns" was changed')


class DamagedRunTests(KaizenTestCase):
    def setUp(self):
        super().setUp()
        self.write(CLAUDE, SKILL)
        self.start()
        self.state = os.path.join(self.run_folder, "state.json")

    def assert_unusable(self):
        self.check(code=2)
        self.assertIn("Error: ", self.err)
        self.add(code=2)
        self.assertEqual(self.read(CLAUDE), SKILL.encode())

    def test_state_that_cannot_be_read(self):
        with open(self.state, encoding="utf-8") as f:
            text = f.read()
        for damaged in ("", "{}", "[]", text[:40], '{"given": [], "packs": {"a": {}}}',
                        '{"given": [], "packs": {"a": {"files": {}, "added": []}}}',
                        text.replace('"added": []', '"added": ["x"]')):
            with self.subTest(state=damaged):
                with open(self.state, "w", encoding="utf-8") as f:
                    f.write(damaged)
                self.assert_unusable()
        os.unlink(self.state)
        self.assert_unusable()

    def test_state_that_names_a_file_outside_the_repo(self):
        outside = os.path.join(self.tmp, "SKILL.md")
        with open(outside, "w", encoding="utf-8") as f:
            f.write(SKILL)
        with open(self.state, encoding="utf-8") as f:
            text = f.read()
        for name in (outside, "../SKILL.md"):
            with self.subTest(name=name):
                with open(self.state, "w", encoding="utf-8") as f:
                    f.write(text.replace(f'"{CLAUDE}"', f'"{name}"'))
                self.assert_unusable()

    def test_damaged_copy_of_a_pack(self):
        copy = next(name for name in os.listdir(self.run_folder) if len(name) == 64)
        with open(os.path.join(self.run_folder, copy), "a", encoding="utf-8") as f:
            f.write("x")
        self.assert_unusable()

    def test_copy_that_is_not_in_the_run_folder(self):
        pipe = os.path.join(self.tmp, "pipe")
        os.mkfifo(pipe)
        with open(self.state, encoding="utf-8") as f:
            text = f.read()
        copy = next(name for name in os.listdir(self.run_folder) if len(name) == 64)
        with open(self.state, "w", encoding="utf-8") as f:
            f.write(text.replace(copy, pipe))
        self.assert_unusable()
        with open(self.state, "w", encoding="utf-8") as f:
            f.write(text)
        os.unlink(os.path.join(self.run_folder, copy))
        os.symlink(pipe, os.path.join(self.run_folder, copy))
        self.assert_unusable()

    def test_copy_that_is_no_pack(self):
        data = b"no pack\n"
        name = hashlib.sha256(data).hexdigest()
        with open(os.path.join(self.run_folder, name), "wb") as f:
            f.write(data)
        self.write("x-stack-pack/SKILL.md", data)
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump({"given": [], "packs": {PACK: {"files": {"x-stack-pack/SKILL.md": name},
                                                     "added": [f"- [ ] bill.3 — {RULE}"]}}}, f)
        self.write("x-stack-pack/SKILL.md", data + f"- [ ] bill.3 — {RULE}\n".encode())
        self.assert_unusable()

    def test_run_behind_a_link(self):
        run = self.run_folder
        self.run_folder = os.path.join(self.tmp, "other", ".steward", "kaizen", "run")
        os.makedirs(os.path.dirname(self.run_folder))
        os.symlink(run, self.run_folder)
        self.assert_unusable()

    def test_folder_that_is_no_run(self):
        run = self.run_folder
        self.run_folder = self.path(".claude")
        self.assert_unusable()
        self.run_folder = shutil.copytree(run, self.path("a/b/c"))
        self.assert_unusable()


if __name__ == "__main__":
    unittest.main()
