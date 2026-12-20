"""The commands an agent runs: review, record, pause and accept."""

import json
import os
import re
import unittest

from helpers import PACK, PASS, SKILL, GateTestCase


class RecordTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.r = self.started()
        self.write(self.r, "app.py", "a = 2\n")

    def refused(self, verdicts, *words):
        done = self.review(self.r, "app.py", verdicts=verdicts)
        self.assertEqual((done.returncode, done.out), (1, ""))
        for word in words:
            self.assertIn(word, done.err)
        self.assertEqual(self.stop(self.r), "block")

    def test_refused_verdicts(self):
        self.refused({"py.1": "miss", "py.2": "pass"}, "py.1", "review")
        self.refused({"py.1": "pass"}, "py.2")
        self.refused({**PASS, "py.9": "pass"}, "py.9")
        for value in ("override", "override:", "override:  ", "n/a", "n/a: ", "n/a: <reason>", "ok", "Pass",
                      "", None, True, ["pass"], "miss: app.py:1"):
            with self.subTest(value=value):
                self.refused({"py.1": "pass", "py.2": value}, "py.2")

    def test_accepted_verdicts(self):
        self.ok(self.review(self.r, "app.py", verdicts={"py.1": "override: needed here", "py.2": "n/a: no defs"}))
        self.assertEqual(self.stop(self.r), "ok")

    def test_bad_input(self):
        ticket = self.ticket(self.r, "app.py")
        for text in ("", "{", "[]", '"pass"'):
            done = self.cli(self.r, "record", ticket, stdin=text)
            self.assertEqual(done.returncode, 1)
            self.assertTrue(done.err.strip())
        for path in (self.r + "/.steward/inbox/ticket-no.json", self.r + "/app.py", self.r):
            self.assertEqual(self.cli(self.r, "record", path, stdin=json.dumps(PASS)).returncode, 1)
        self.ok(self.cli(self.r, "record", ticket, stdin=json.dumps(PASS)))
        self.assertEqual(self.cli(self.r, "record", ticket, stdin=json.dumps(PASS)).returncode, 1)

    def test_edit_during_the_review_is_not_covered(self):
        ticket = self.ticket(self.r, "app.py")
        self.write(self.r, "app.py", "a = 3\n")
        done = self.ok(self.cli(self.r, "record", ticket, stdin=json.dumps(PASS)))
        self.assertIn("app.py", done.out)
        self.assertEqual(self.stop(self.r), "block")

    def test_printed_record_command(self):
        done = self.ok(self.cli(self.r, "review", PACK, self.skill, "app.py"))
        self.assertIn("py.1", done.out)
        command = done.out[done.out.index("python3 "):]
        command = re.match(r".*?\nVERDICTS\n", command, re.S).group(0)
        self.assertEqual(self.shell(command).returncode, 1)
        ran = self.shell(command.replace("<verdict>", "pass"))
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.stop(self.r), "ok")


class ReviewTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.r = self.started()

    def fails(self, *args, word=""):
        done = self.cli(self.r, *args)
        self.assertEqual((done.returncode, done.out), (1, ""), args)
        self.assertIn(word, done.err)

    def test_bad_checklists(self):
        good = "- [ ] py.1 — One.\n"
        cases = {
            "": "no rule",
            "Some text.\n": "no rule",
            good + "- [ ] No id here.\n": "line 11",
            good + "- [ ] py.1 — Again.\n": "line 11",
            good + "- [ ] PY.2 — Upper.\n": "line 11",
            good + "- [ ] py.2 - Hyphen.\n": "line 11",
            good + "- [ ] py.2 —\n": "line 11",
            good + "- [x] py.2 — Ticked.\n": "line 11",
            good + "- [ ] js.2 — Other prefix.\n": "line 11",
            good + "* [ ] py.2 — Star.\n": "line 11",
        }
        head = SKILL[:SKILL.index("- [ ] py.1")]
        for body, word in cases.items():
            with self.subTest(body):
                skill = self.write(self.tmp, "bad/SKILL.md", head + body)
                self.fails("review", PACK, skill, "app.py", word=word)
        skill = self.write(self.tmp, "bad/SKILL.md", "## Do\n" + good)
        self.fails("review", PACK, skill, "app.py", word="Review checklist")
        self.fails("review", PACK, self.tmp + "/none/SKILL.md", "app.py", word="SKILL.md")

    def test_only_the_checklist_section_counts(self):
        skill = self.write(self.tmp, "x/SKILL.md", SKILL + "Closing words.\n### Notes\n- plain item\n"
                           "## Later\n- [ ] zz — not a rule\n")
        done = self.ok(self.cli(self.r, "review", PACK, skill, "app.py"))
        self.assertIn("py.2", done.out)
        self.assertNotIn("zz", done.out)

    def test_wrong_arguments(self):
        self.fails("review")
        self.fails("review", PACK, self.skill)
        self.fails("review", "x-stack-pack", self.skill, "app.py", word=PACK)
        self.fails("review", PACK, self.skill, "none.py", word="none.py")
        self.write(self.r, "a.md", "x")
        self.fails("review", PACK, self.skill, "a.md", word="a.md")
        self.fails("review", PACK, self.skill, self.tmp, word="pack-gate.json")
        self.fails("accept", PACK, "why")
        self.fails("accept", PACK, " ", "app.py", word="reason")
        self.fails("accept", PACK, "<reason>", "app.py", word="reason")
        self.fails("pause", word="pause")
        self.fails("pause", "", word="reason")
        self.fails("pause", "--in", self.tmp, "why", word="pack-gate.json")
        self.fails("record")
        other = self.repo("other")
        self.fails("review", PACK, self.skill, "app.py", other + "/app.py", word="one gated folder")

    def test_a_folder_stands_for_its_gated_files(self):
        for name in ("lib/a.py", "lib/deep/b.py", "lib/c.md", "lib/node_modules/d.py", "e.py"):
            self.write(self.r, name, "x = '%s'\n" % name)
        self.ok(self.review(self.r, "lib"))
        self.assertEqual(self.stop(self.r), "block")
        self.assertIn("/e.py", self.message)
        self.assertNotIn("lib/", self.message)
        self.accept(self.r, self.r)
        self.assertEqual(self.stop(self.r), "ok")

    def test_files_that_do_not_gate_are_left_out(self):
        self.write(self.r, "app.py", "a = 2\n")
        self.write(self.r, "a.md", "x")
        done = self.ok(self.cli(self.r, "review", PACK, self.skill, "a.md", "app.py"))
        self.assertIn("a.md", done.out)

    def test_from_another_folder(self):
        self.write(self.r, "app.py", "a = 2\n")
        self.ok(self.review(self.tmp, "repo/app.py"))
        self.assertEqual(self.stop(self.r), "ok")

    def test_invalid_gate_file(self):
        self.write(self.r, ".steward/pack-gate.json", "{")
        self.fails("review", PACK, self.skill, "app.py", word="pack-gate.json")

    def test_pause_and_accept_ask_for_a_word_in_the_reply(self):
        self.assertIn("reply", self.ok(self.cli(self.r, "pause", "why")).out)
        self.assertIn("reply", self.accept(self.r, "app.py").out)


class PrintedCommandTests(GateTestCase):
    """The commands in a block message run as printed, from any folder."""

    def test_review_and_accept(self):
        r = self.started("a b's repo")
        self.write(r, "app.py", "a = 2\n")
        self.assertEqual(self.stop(r), "block")
        (review,), (accept,), (pause,) = map(self.printed, ("review", "accept", "pause"))
        self.assertEqual(self.shell(review).returncode, 1)
        ran = self.shell(review.replace("<path of its SKILL.md>", self.skill))
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.shell(pause).returncode, 1)
        ran = self.shell(pause.replace("<reason>", "why"))
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.stop(r), "told")
        ran = self.shell(accept.replace("<reason>", "why"))
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.stop(r), "ok")

    def test_the_message_tells_what_to_say(self):
        r = self.started()
        self.write(r, "app.py", "a = 2\n")
        self.stop(r)
        self.assertIn("say so in your reply", self.message)
        self.assertIn(PACK, self.message)


if __name__ == "__main__":
    unittest.main()
