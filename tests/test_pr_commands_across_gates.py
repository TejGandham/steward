"""A `gh pr` command across the two Claude Code PreToolUse hooks.

steward-delegation's gate treats `gh pr create`, `gh pr edit` and `gh pr
merge` as publishing, so it never counts them. steward-prose-gate's PR
gate must still deny a PR body with AI tells, whatever the
delegation gate does. An em dash alone does not deny a PR body, as on
main. Each test feeds the same payload to both hooks, as
Claude Code does when both plugins are installed.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DELEGATION = REPO_ROOT / "plugins" / "steward-delegation" / "hooks" / "delegation_hook.py"
PROSE_GATE = REPO_ROOT / "plugins" / "steward-prose-gate" / "hooks" / "prose_gate_hook.py"

EM_DASH = chr(0x2014)


class PrCommandAcrossGatesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="steward-pr-gates-")
        self.env = os.environ.copy()
        for key in ("STEWARD_DELEGATION_GATE", "STEWARD_DELEGATION_ROOT",
                    "STEWARD_PROSE_GATE", "XDG_STATE_HOME", "CLAUDE_CONFIG_DIR",
                    "HOME", "PI_CODING_AGENT_DIR", "COPILOT_HOME", "CODEX_HOME"):
            self.env.pop(key, None)
        for name in ("home", "state", "config"):
            os.makedirs(os.path.join(self.tmp, name))
        self.env.update({
            "HOME": os.path.join(self.tmp, "home"),
            "XDG_STATE_HOME": os.path.join(self.tmp, "state"),
            "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "config"),
            "STEWARD_DELEGATION_GATE": "hard",
        })
        # Ten direct edits already ran, the gate's limit: had a PR command
        # counted, the delegation gate would deny it.
        counter_dir = os.path.join(self.tmp, "state", "steward-delegation")
        os.makedirs(counter_dir)
        with open(os.path.join(counter_dir, "pr-both.json"), "w", encoding="utf-8") as f:
            json.dump({"count": 10, "last": time.time()}, f)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_both(self, command):
        payload = json.dumps({"session_id": "pr-both", "tool_name": "Bash",
                              "tool_input": {"command": command},
                              "cwd": "/srv/project"})
        out = []
        for script, mode in ((DELEGATION, "gate"), (PROSE_GATE, "pr-gate")):
            result = subprocess.run([sys.executable, str(script), "claude", mode],
                                    input=payload, capture_output=True,
                                    text=True, env=self.env)
            self.assertEqual(result.returncode, 0)
            out.append(result.stdout)
        return out

    def assertDenied(self, stdout, word):
        decision = json.loads(stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn(word, decision["permissionDecisionReason"])

    def test_clean_pr_commands_pass_both_gates_any_number_of_times(self):
        for command in ("gh pr create --title x --body 'plain text'",
                        "gh pr edit 1 --body 'plain text'",
                        "gh pr merge 1 --squash") * 2:
            self.assertEqual(self.run_both(command), ["", ""], command)

    def test_prose_gate_still_denies_a_dirty_body(self):
        self.run_both("gh pr create --title x --body 'plain'")
        delegation, prose = self.run_both(
            "gh pr edit 1 --body 'crucial and we leverage the tapestry'")
        self.assertEqual(delegation, "")
        self.assertDenied(prose, "crucial")
        delegation, prose = self.run_both(
            "gh pr create --title x --body 'a %s pivotal and crucial step'" % EM_DASH)
        self.assertEqual(delegation, "")
        self.assertDenied(prose, "pivotal")


if __name__ == "__main__":
    unittest.main()
