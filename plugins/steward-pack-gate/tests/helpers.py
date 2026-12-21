"""Shared fixtures for the steward-pack-gate tests.

The script is driven through its command line, the way a harness and an agent
run it. Every test has its own HOME, state folder and config folders, so the
real home is never touched.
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
SCRIPT = PLUGIN_ROOT / "hooks" / "pack_gate.py"
PACK = "python-stack-pack"
SKILL = """---
name: python-stack-pack
description: Rules for Python code.
---
## Applies when
Any Python file.
## Patterns
- [ ] not a rule, only an example
## Review checklist
- [ ] py.1 — No bare except.
- [ ] py.2 — No mutable default argument.
"""
PASS = {"py.1": "pass", "py.2": "pass"}
# Each harness's config folder: the variable that names it, and the default under HOME.
CONFIG = {"claude": ("CLAUDE_CONFIG_DIR", ".claude"), "codex": ("CODEX_HOME", ".codex"),
          "copilot": ("COPILOT_HOME", ".copilot"), "pi": ("PI_CODING_AGENT_DIR", ".pi/agent")}


class GateTestCase(unittest.TestCase):
    harness = "claude"

    def setUp(self) -> None:
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="steward-pack-gate-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1"}
        for key, name in (("HOME", "home"), ("XDG_STATE_HOME", "state"),
                          *((variable, harness) for harness, (variable, _) in CONFIG.items())):
            self.env[key] = os.path.join(self.tmp, name)
            os.makedirs(self.env[key])
        self.state = os.path.join(self.env["XDG_STATE_HOME"], "steward-pack-gate")
        self.skill = self.write(self.tmp, "packs/SKILL.md", SKILL)

    # -- folders and files

    def write(self, folder, name, text):
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def configure(self, root, mode="hard", files=("**/*.py",), packs=None,
                  before=("git push", "./deploy.sh")):
        gate = {"mode": mode, "packs": packs or {PACK: {"files": list(files)}}}
        if before is not None:
            gate["before"] = list(before)
        self.write(root, ".steward/pack-gate.json", json.dumps(gate))

    def repo(self, name="repo", **gate):
        root = os.path.join(self.tmp, name)
        self.write(root, "app.py", "a = 1\n")
        self.configure(root, **gate)
        return root

    def started(self, name="repo", **gate):
        root = self.repo(name, **gate)
        self.hook(root, "session-start", source="startup")
        return root

    # -- running the script

    def run_script(self, *args, stdin="", cwd=None, env=None):
        data = stdin if isinstance(stdin, bytes) else stdin.encode("utf-8")
        done = subprocess.run([sys.executable, str(SCRIPT), *args], input=data, cwd=cwd or self.tmp,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env or self.env)
        done.out = done.stdout.decode("utf-8", "surrogateescape")
        done.err = done.stderr.decode("utf-8", "surrogateescape")
        self.assertNotIn("Traceback", done.err)
        return done

    def raw_hook(self, cwd, mode, session="s1", harness=None, env=None, **fields):
        payload = {"cwd": cwd, "session_id": session, **fields}
        done = self.run_script(harness or self.harness, mode, stdin=json.dumps(payload), env=env)
        self.assertEqual((done.returncode, done.err), (0, ""))
        return json.loads(done.out) if done.out.strip() else {}

    def hook(self, cwd, mode, **kw):
        """The outcome in one word; the text is kept in self.message."""
        out = self.raw_hook(cwd, mode, **kw)
        if out.get("decision") == "block":
            self.message = out["reason"]
            return "block"
        if "hookSpecificOutput" in out:
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
            self.message = out["hookSpecificOutput"]["permissionDecisionReason"]
            return "deny"
        self.message = out.get("systemMessage", "")
        return "told" if self.message else "ok"

    def stop(self, cwd, active=False, **kw):
        return self.hook(cwd, "stop", stop_hook_active=active, **kw)

    def bash(self, cwd, command, **kw):
        return self.hook(cwd, "pre-tool", tool_name="Bash", tool_input={"command": command}, **kw)

    def edit(self, cwd, path, **kw):
        return self.hook(cwd, "pre-tool", tool_name="Edit", tool_input={"file_path": path}, **kw)

    def cli(self, cwd, *args, stdin=""):
        return self.run_script(*args, stdin=stdin, cwd=cwd)

    def ok(self, done):
        self.assertEqual(done.returncode, 0, done.err)
        return done

    def ticket(self, cwd, *files, pack=PACK):
        done = self.ok(self.cli(cwd, "review", pack, self.skill, *files))
        return re.search(r"\S*/ticket-\w+\.json", done.out).group(0).strip("'")

    def review(self, cwd, *files, verdicts=None, pack=PACK):
        ticket = self.ticket(cwd, *files, pack=pack)
        return self.cli(self.tmp, "record", ticket, stdin=json.dumps(verdicts or PASS))

    def accept(self, cwd, *files, pack=PACK, reason="pulled"):
        return self.ok(self.cli(cwd, "accept", pack, reason, *files))

    def shell(self, command, cwd="/"):
        """Run a printed command in a real shell."""
        return subprocess.run(["bash", "-c", command], cwd=cwd, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def printed(self, word):
        """The command lines of the last message that run `pack_gate.py <word>`."""
        return [line.strip() for line in self.message.splitlines()
                if re.search(r"pack_gate\.py'? " + word + r"\b", line)]
