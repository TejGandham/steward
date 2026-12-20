"""Shared fixtures for the steward-doc-gardner tests.

The script is driven through its command line, the way an agent runs it: start,
edit the copies in new/, apply. Every test has its own folder and HOME.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = PLUGIN_ROOT / "skills" / "doc-gardner"
SCRIPT = SKILL_DIR / "scripts" / "doc_gardner.py"


class GardnerTestCase(unittest.TestCase):
    git = True

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="steward-doc-gardner-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = os.path.join(self.tmp, "repo")
        home = os.path.join(self.tmp, "home")
        os.makedirs(self.root)
        os.makedirs(home)
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "LANG": "C.UTF-8",
                    "PYTHONDONTWRITEBYTECODE": "1", "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CEILING_DIRECTORIES": self.tmp}
        if self.git:
            self.run_git("init", "-q")

    # -- files

    def run_git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       cwd=self.root, env=self.env, check=True, stdout=subprocess.DEVNULL)

    def write(self, name, text="text\n", root=None):
        path = os.path.join(root or self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode("utf-8"))
        return path

    def read(self, name, root=None):
        with open(os.path.join(root or self.root, name), "rb") as f:
            return f.read()

    def configure(self, **lists):
        self.write(".steward/doc-gardner.json", json.dumps(lists))

    # -- running the script

    def gardner(self, *args, code=0, cwd=None, env=None):
        done = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.root,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env or self.env, timeout=30)
        self.out = done.stdout.decode("utf-8", "surrogateescape")
        self.err = done.stderr.decode("utf-8", "surrogateescape")
        self.assertNotIn("Traceback", self.err)
        self.assertEqual(done.returncode, code, self.out + self.err)
        return self.out

    def start(self, *args, **kw):
        self.gardner("start", self.root, *args, **kw)
        self.run_dir = re.search(r"^Run: (.+)$", self.out, re.M).group(1)
        self.new = os.path.join(self.run_dir, "new")
        return self.out

    def apply(self, code=0):
        return self.gardner("apply", self.run_dir, code=code)

    def undo(self, code=0):
        return self.gardner("undo", self.run_dir, code=code)

    def edit(self, name, old, new, root=None):
        """Replace text in a copy, or in the real doc with root=self.root."""
        root = root or self.new
        text = self.read(name, root)
        old, new = (s.encode("utf-8") if isinstance(s, str) else s for s in (old, new))
        self.assertIn(old, text)
        self.write(name, text.replace(old, new), root)

    # -- reading the output

    def listed(self, title):
        """The lines under `title (n):`, or [] when the list is empty or absent."""
        match = re.search(r"^%s \((\d+)\)[^\n]*:\n((?:  .*(?:\n|\Z))*)" % re.escape(title), self.out, re.M)
        if not match:
            return []
        lines = [line.strip() for line in match.group(2).splitlines()]
        if int(match.group(1)) <= 200:
            self.assertEqual(int(match.group(1)), len(lines), self.out)
        return lines

    def names(self, title):
        return [line.split("  ")[0] for line in self.listed(title)]

    def reasons(self, title="Records"):
        return dict(line.split("  ", 1) for line in self.listed(title))

    def assertOneLine(self, title, *parts):
        (line,) = self.listed(title)
        for part in parts:
            self.assertIn(part, line)
