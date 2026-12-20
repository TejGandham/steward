"""Inbox files that a repo brings along, for example in a pull request. Only
files that this plugin's commands wrote on this machine count."""

import hashlib
import json
import os
import shutil
import stat
import sys
import time
import unittest

from helpers import PACK, PASS, SCRIPT, GateTestCase

sys.path.insert(0, str(SCRIPT.parent))
import pack_gate_files as files  # noqa: E402

BODY = "a = 2\n"
SHA = hashlib.sha256(BODY.encode()).hexdigest()


class ForeignInboxTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.r = self.started()
        self.write(self.r, "app.py", BODY)
        self.inbox = self.r + "/.steward/inbox/"

    def put(self, name, mac=None, **data):
        """An inbox file in the right form, whose signature can only be guessed."""
        post = {"data": json.dumps(data)}
        if mac is not None:
            post["mac"] = mac
        return self.write(self.r, ".steward/inbox/" + name, json.dumps(post))

    def own(self, kind):
        return [self.inbox + n for n in os.listdir(self.inbox) if n.startswith(kind)]

    def test_records_and_acceptances_do_not_count(self):
        for mac in (None, "", "0" * 64, 5, "é", "\ud800"):
            self.put("accept-000000000001.json", pack=PACK, accepted="x", files={"app.py": SHA}, mac=mac)
            self.put("record-000000000002.json", pack=PACK, verdicts=PASS, files={"app.py": SHA}, mac=mac)
            self.assertEqual(self.stop(self.r), "block", mac)

    def test_a_pause_does_not_count(self):
        self.put("pause-000000000001.json", reason="x")
        self.assertEqual(self.stop(self.r), "block")

    def test_a_ticket_does_not_count(self):
        ticket = self.put("ticket-000000000001.json", pack=PACK, rules=["x.1"], files={"app.py": SHA})
        done = self.cli(self.tmp, "record", ticket, stdin='{"x.1": "pass"}')
        self.assertEqual(done.returncode, 1)
        self.assertIn("is not a ticket", done.err)

    def test_a_changed_acceptance_does_not_count(self):
        self.accept(self.r, "app.py")
        path = self.own("accept")[0]
        with open(path, encoding="utf-8") as f:
            post = json.load(f)
        data = json.loads(post["data"])
        data["files"]["app.py"] = hashlib.sha256(b"a = 3\n").hexdigest()
        self.put(os.path.basename(path), mac=post["mac"], **data)
        self.write(self.r, "app.py", "a = 3\n")
        self.assertEqual(self.stop(self.r), "block")

    def test_an_acceptance_counts_only_where_it_was_made(self):
        other = self.repo("other")
        self.write(other, "app.py", "a = 5\n")
        self.write(self.r, "app.py", "a = 5\n")
        self.accept(other, "app.py")
        name = [n for n in os.listdir(other + "/.steward/inbox") if n.startswith("accept")][0]
        shutil.copy(other + "/.steward/inbox/" + name, self.inbox if os.path.isdir(self.inbox)
                    else os.makedirs(self.inbox) or self.inbox)
        self.assertEqual(self.stop(self.r), "block")

    def test_content_that_cannot_be_read_is_dropped(self):
        for depth in (500, 950, 990, 1000, 5000, 200000):
            deep = "[" * depth + "]" * depth
            for text in (deep, '{"data": %s, "mac": "x"}' % deep, json.dumps({"data": deep, "mac": "0" * 64})):
                for kind in ("accept", "record", "pause"):
                    self.write(self.r, ".steward/inbox/%s-000000000001.json" % kind, text)
                self.assertEqual(self.stop(self.r), "block")
                self.assertEqual(self.own("accept") + self.own("record") + self.own("pause"), [])

    def test_the_key_is_private_and_stays(self):
        key = self.state + "/key"
        with open(key, encoding="utf-8") as f:
            before = f.read()
        self.assertEqual(stat.S_IMODE(os.stat(key).st_mode), 0o600)
        self.hook(self.r, "session-start", session="s2", source="startup")
        with open(key, encoding="utf-8") as f:
            self.assertEqual(f.read(), before)

    def test_a_damaged_key_is_replaced_and_never_used(self):
        for text in ("", "short", "\x00" * 64):
            self.write(self.state, "key", text)
            done = self.cli(self.r, "accept", PACK, "x", "app.py")
            self.assertEqual(done.returncode, 1)
            self.assertIn("damaged", done.err)
            self.assertEqual(self.stop(self.r, session="n" + str(len(text))), "ok")
            with open(self.state + "/key", encoding="utf-8") as f:
                self.assertRegex(f.read(), r"^[0-9a-f]{64}$")

    def test_without_a_key_the_commands_say_so(self):
        os.remove(self.state + "/key")
        for args in (("pause", "x"), ("accept", PACK, "x", "app.py"), ("review", PACK, self.skill, "app.py")):
            done = self.cli(self.r, *args)
            self.assertEqual(done.returncode, 1)
            self.assertIn("its hooks have not run", done.err)
        self.assertEqual(self.stop(self.r), "block")
        self.accept(self.r, "app.py")
        self.assertEqual(self.stop(self.r, active=True), "ok")


class PatternTests(unittest.TestCase):
    def test_what_matches(self):
        for pattern, yes, no in (
                ("*.py", "a.py", "b/a.py"), ("**/*.py", "a.py", "a.pyc"), ("**/*.py", "b/c/a.py", "b/a.py/c"),
                ("src/**/t/*.py", "src/t/a.py", "src/t/b/a.py"), ("src/**/t/*.py", "src/x/y/t/a.py", "t/a.py"),
                ("src/", "src/a/b", "src"), ("/src/**", "src/a", "lib/src/a"), ("**/b", "a/b", "b/a"),
                ("./a?.py", "ab.py", "a/.py"), ("a[1].py", "a[1].py", "a1.py"), ("*a*b.py", "xaxb.py", "xbxa.py"),
                ("a\nb", "a\nb", "a")):
            self.assertTrue(files.Patterns([pattern]).match(yes), (pattern, yes))
            self.assertFalse(files.Patterns([pattern]).match(no), (pattern, no))
        self.assertFalse(files.Patterns(["**/*.py", "!vendor/**"]).match("vendor/a.py"))

    def test_wildcards_stay_fast(self):
        path = "/".join(["folder"] * 40) + "/" + "a" * 200
        begin = time.perf_counter()
        for pattern in ("**/" * 30 + "a*c", "**/*/" * 30 + "a*c", "**/f*/" * 30 + "a*", "**/" + "*a" * 60 + "c"):
            self.assertFalse(files.Patterns([pattern + "x"]).match(path))
            files.Patterns([pattern]).match(path)
        self.assertLess(time.perf_counter() - begin, 1)

    def test_two_stars_inside_a_name_are_refused(self):
        for pattern in ("src/**.py", "a**/b.py", "***/a.py", "!x**"):
            self.assertIn("whole folder name", files._problem(
                {"mode": "hard", "packs": {PACK: {"files": ["*.py", pattern]}}}))
