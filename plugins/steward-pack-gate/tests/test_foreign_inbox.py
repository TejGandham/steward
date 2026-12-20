"""Inbox files that a repo brings along, for example in a pull request. Only
files that this plugin's commands wrote on this machine count."""

import hashlib
import json
import os
import shutil
import stat
import sys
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

    def put(self, name, **data):
        return self.write(self.r, ".steward/inbox/" + name, json.dumps(data))

    def own(self, kind):
        return [self.inbox + n for n in os.listdir(self.inbox) if n.startswith(kind)]

    def test_records_and_acceptances_do_not_count(self):
        for mac in ({}, {"mac": ""}, {"mac": "0" * 64}, {"mac": 5}, {"mac": "é"}):
            self.put("accept-000000000001.json", pack=PACK, accepted="x", files={"app.py": SHA}, **mac)
            self.put("record-000000000002.json", pack=PACK, verdicts=PASS, files={"app.py": SHA}, **mac)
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
            data = json.load(f)
        data["files"]["app.py"] = hashlib.sha256(b"a = 3\n").hexdigest()
        self.put(os.path.basename(path), **data)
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
    def test_repeated_wildcards_mean_one(self):
        path = "/".join("d%d" % i for i in range(40)) + "/a.txt"
        self.assertFalse(files.Patterns(["**/" * 30 + "*.py"]).match(path))
        self.assertTrue(files.Patterns(["**/" * 30 + "*.txt"]).match(path))
        self.assertTrue(files.Patterns(["****/a.txt"]).match(path))
