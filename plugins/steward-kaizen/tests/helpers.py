"""Shared fixtures for the steward-kaizen tests.

The script is driven through its command line, the way an agent runs it. Every
test has its own HOME, so no git configuration or hook of this machine counts.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = PLUGIN_ROOT / "skills" / "kaizen" / "scripts" / "kaizen.py"
# Built in two parts, so that kaizen finds no marker in these tests.
MARK = "PACK-" + "OVERRIDE"
PACK = "billing-stack-pack"
SKILL = """---
name: billing-stack-pack
description: Rules for billing code. Use when writing files under services/billing.
---
## Applies when
The work changes files under `services/billing`.

## Review checklist
- [ ] bill.1 — Amounts are integers in the smallest currency unit.
- [ ] bill.2 — Every charge call passes an idempotency key.

## Patterns
Keep the currency next to the amount.
"""
LAST = "- [ ] bill.2 — Every charge call passes an idempotency key.\n"
CLAUDE = ".claude/skills/billing-stack-pack/SKILL.md"
AGENTS = ".agents/skills/billing-stack-pack/SKILL.md"
RULE = "Every refund names the charge it belongs to."


def marker(rule="bill.2", reason="the gateway sets the key"):
    return f"{MARK}({rule}): {reason}"


class KaizenTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="steward-kaizen-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1",
                    "HOME": os.path.join(self.tmp, "home")}
        for role in ("AUTHOR", "COMMITTER"):
            self.env[f"GIT_{role}_NAME"] = "Test"
            self.env[f"GIT_{role}_EMAIL"] = "test@example.com"
        os.mkdir(self.env["HOME"])
        self.root = os.path.join(self.tmp, "repo")
        os.mkdir(self.root)
        self.commits = 0

    # -- the repo

    def path(self, name):
        return os.path.join(self.root, name)

    def write(self, name, text):
        """Write text, with its line endings as given, or bytes."""
        path = self.path(name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode("utf-8"))
        return path

    def read(self, name):
        with open(self.path(name), "rb") as f:
            return f.read()

    def edit(self, name, old, new):
        data = self.read(name)
        self.assertEqual(data.count(old.encode()), 1, old)
        self.write(name, data.replace(old.encode(), new.encode()))

    def git(self, *args, cwd=None):
        done = subprocess.run(["git", "-c", "protocol.file.allow=always", *args], cwd=cwd or self.root, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.decode("utf-8").strip()

    def commit(self, message="Change", **files):
        """Commit everything, one day after the commit before. Returns the short id."""
        if not os.path.isdir(self.path(".git")):
            self.git("init", "-q", "-b", "main")
        self.commits += 1
        day = f"2026-01-{self.commits:02}T12:00:00Z"
        self.env.update(GIT_AUTHOR_DATE=day, GIT_COMMITTER_DATE=day)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "--short", "HEAD")

    # -- running the script

    def run_script(self, *args, code=0, cwd=None):
        done = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.tmp, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.out = done.stdout.decode("utf-8")
        self.err = done.stderr.decode("utf-8")
        self.assertNotIn("Traceback", self.err)
        self.assertEqual(done.returncode, code, self.out + self.err)
        return self.out

    def start(self, *packs, code=0):
        given = [arg for pack in packs for arg in ("--pack", pack)]
        out = self.run_script("start", self.root, *given, code=code)
        if code == 0:
            self.run_folder = re.match(r"Run: (.+)\n", out).group(1)
        return out

    def add(self, rule=RULE, pack=PACK, code=0):
        return self.run_script("add", self.run_folder, pack, rule, code=code)

    def check(self, code=0):
        return self.run_script("check", self.run_folder, code=code)

    def evidence(self, out=None):
        """{rule id: text of its block} of the last start."""
        out = (out or self.out).split("\nNot evidence")[0].split("\nMarkers in commit")[0]
        blocks = re.split(r"(?m)^([a-z0-9]+\.\d+): (?=\d+ marker)", out)
        return dict(zip(blocks[1::2], blocks[2::2]))

    def left_out(self):
        """{reason why it is no evidence: places} of the last start."""
        tail = self.out.partition("\nNot evidence")[2]
        return dict(re.findall(r"(?m)^- (.+?) \(\d+\): (.+)$", tail))
