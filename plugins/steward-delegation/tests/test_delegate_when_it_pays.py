"""The edict says to delegate when it pays, and the gate backs that up only
for a long run of direct edits on the main thread.

Covers: the scripted-heredoc regression (two direct edits in a row are
silent with no gate file and no env var), the soft default, the hard limit
of 10, the soft cadence of one reminder per 10 edits past the limit, the
gate message wording in every harness and mode, and the edict text in each
copy and in the orchestration onboarding template.
"""

import json
import os
import unittest
from pathlib import Path

from helpers import StewardTestCase, load_hook_module, run_hook

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PLUGIN_ROOT.parent.parent

EDICT_COPIES = (
    PLUGIN_ROOT / "skills" / "delegating" / "SKILL.md",
    PLUGIN_ROOT / "copilot" / "skills" / "delegating" / "SKILL.md",
    PLUGIN_ROOT / "pi" / "skills" / "steward-delegating" / "SKILL.md",
)
ONBOARDING = (REPO_ROOT / "plugins" / "steward-orchestration" / "skills"
              / "orchestrating" / "onboarding-template.md")

ANTHROPIC_SENTENCES = (
    "Subagents multiply cost and time: each one re-establishes context, "
    "re-explores, and reports back, and you then re-read its report.",
    "Delegate rarely and only when the payoff clearly exceeds that overhead.",
)

HEREDOC_WRITE = (
    "python3 - <<'EOF'\n"
    "from pathlib import Path\n"
    "Path('/home/u/proj/src/app.py').write_text('print(1)\\n')\n"
    "EOF"
)


def _heredoc_payload(session_id):
    return {
        "session_id": session_id, "tool_name": "Bash",
        "tool_input": {"command": HEREDOC_WRITE}, "cwd": "/home/u/proj",
    }


def _write_payload(session_id):
    return {
        "session_id": session_id, "tool_name": "Write",
        "tool_input": {"file_path": "/home/u/proj/src/app.py", "content": "x"},
        "cwd": "/home/u/proj",
    }


class GateLimitTests(StewardTestCase):
    def _gate(self, payload, env):
        result = run_hook("claude", "gate", payload, env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def _hook(self, payload, env):
        out = self._gate(payload, env)
        return json.loads(out)["hookSpecificOutput"] if out else None

    def test_limit_constant_is_ten(self):
        self.assertEqual(load_hook_module().DIRECT_EDIT_LIMIT, 10)

    def test_two_scripted_heredoc_edits_are_silent_by_default(self):
        hooks = load_hook_module()
        is_edit, allowlisted = hooks.classify_tool_call(
            "Bash", {"command": HEREDOC_WRITE}, self.env_dict(), "/home/u/proj")
        self.assertTrue(is_edit)
        self.assertFalse(allowlisted)
        env = self.make_env()
        self.assertFalse(os.path.exists(os.path.join(self.config, "steward-delegation", "gate")))
        self.assertEqual(self._gate(_heredoc_payload("regress"), env), "")
        self.assertEqual(self._gate(_heredoc_payload("regress"), env), "")

    def test_default_mode_is_soft(self):
        env = self.make_env()
        for _ in range(10):
            self.assertEqual(self._gate(_heredoc_payload("dflt"), env), "")
        out = self._hook(_heredoc_payload("dflt"), env)
        self.assertNotIn("permissionDecision", out)
        self.assertIn("direct edit #11", out["additionalContext"])

    def test_hard_denies_past_the_limit_until_delegated(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        for _ in range(10):
            self.assertEqual(self._gate(_write_payload("hard"), env), "")
        eleventh = self._hook(_write_payload("hard"), env)
        self.assertEqual(eleventh["permissionDecision"], "deny")
        self.assertIn("direct edit #11", eleventh["permissionDecisionReason"])
        twelfth = self._hook(_write_payload("hard"), env)
        self.assertEqual(twelfth["permissionDecision"], "deny")
        self.assertIn("direct edit #12", twelfth["permissionDecisionReason"])
        run_hook("claude", "delegated", {"session_id": "hard"}, env)
        self.assertEqual(self._gate(_write_payload("hard"), env), "")

    def test_soft_reminds_once_per_ten_past_the_limit(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="soft")
        for _ in range(10):
            self.assertEqual(self._gate(_write_payload("soft"), env), "")
        eleventh = self._hook(_write_payload("soft"), env)
        self.assertNotIn("permissionDecision", eleventh)
        self.assertIn("direct edit #11", eleventh["additionalContext"])
        for n in range(12, 21):
            self.assertEqual(self._gate(_write_payload("soft"), env), "", n)
        twenty_first = self._hook(_write_payload("soft"), env)
        self.assertNotIn("permissionDecision", twenty_first)
        self.assertIn("direct edit #21", twenty_first["additionalContext"])


class GateMessageTests(unittest.TestCase):
    def setUp(self):
        self.hooks = load_hook_module()

    def _messages(self):
        for harness in ("claude", "copilot", "pi"):
            for mode in ("soft", "hard"):
                yield harness, mode, self.hooks.gate_message(
                    11, "/cfg", harness, mode)

    def test_no_mandate_wording_and_stable_prefix(self):
        for harness, mode, msg in self._messages():
            with self.subTest(harness=harness, mode=mode):
                self.assertTrue(msg.startswith("steward delegation gate"), msg)
                self.assertIn("direct edit #11", msg)
                self.assertNotIn("non-trivial", msg)
                self.assertNotIn("Delegate it", msg)
                self.assertIn("carry on", msg)

    def test_hard_names_mode_limit_and_how_to_change_it(self):
        for harness, mode, msg in self._messages():
            if mode != "hard":
                continue
            with self.subTest(harness=harness):
                self.assertIn("hard mode", msg)
                self.assertIn("limit of 10 direct edits in a row", msg)
                self.assertIn(os.path.join("/cfg", "steward-delegation", "gate"), msg)
                self.assertIn("takes effect immediately; STEWARD_DELEGATION_GATE "
                              "only applies at next start", msg)

    def test_soft_reads_as_a_reminder(self):
        for harness, mode, msg in self._messages():
            if mode != "soft":
                continue
            with self.subTest(harness=harness):
                self.assertIn("reminder", msg)
                for word in ("denied", "refused", "blocked", "hard mode"):
                    self.assertNotIn(word, msg)

    def test_claude_names_reload_and_general_purpose(self):
        for mode in ("soft", "hard"):
            msg = self.hooks.gate_message(11, "/cfg", "claude", mode)
            self.assertIn("/reload-plugins", msg)
            self.assertIn("general-purpose", msg)
            self.assertIn("steward-delegation:coder-opus-medium", msg)
            self.assertIn("steward-delegation:mechanic-haiku-medium", msg)

    def test_copilot_and_pi_keep_their_profile_names(self):
        for mode in ("soft", "hard"):
            co = self.hooks.gate_message(11, "/cfg", "copilot", mode)
            self.assertIn("steward-delegation:coder", co)
            self.assertIn("steward-delegation:mechanic", co)
            pi = self.hooks.gate_message(11, "/cfg", "pi", mode)
            self.assertIn("steward.coder", pi)
            self.assertIn("steward.mechanic", pi)


class EdictTextTests(unittest.TestCase):
    BANNED = ("Every non-trivial task", "always go to a subagent",
              "It overrides the harness's default advice")

    def test_no_mandate_wording(self):
        for path in EDICT_COPIES + (ONBOARDING,):
            text = path.read_text(encoding="utf-8")
            for phrase in self.BANNED:
                with self.subTest(path=path.name, phrase=phrase):
                    self.assertNotIn(phrase, text)

    def test_quotes_the_anthropic_guidance_verbatim(self):
        # The pi copy rides in every pi request's system prompt under a byte
        # cap (test_pi_release_review.py), so it paraphrases instead.
        for path in EDICT_COPIES[:2]:
            text = path.read_text(encoding="utf-8")
            for sentence in ANTHROPIC_SENTENCES:
                with self.subTest(path=str(path), sentence=sentence[:30]):
                    self.assertIn(sentence, text)

    def test_pi_copy_states_the_rule_in_short_form(self):
        text = EDICT_COPIES[2].read_text(encoding="utf-8")
        rule1 = next(line for line in text.splitlines() if line.startswith("1. "))
        self.assertTrue(rule1.startswith("1. Delegate when it pays; otherwise work on the main thread."))
        self.assertIn("you re-read its report", rule1)
        self.assertIn("a handful of tool calls", rule1)
        self.assertIn("Prefer one subagent", rule1)

    def test_says_default_is_soft(self):
        for path in EDICT_COPIES:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=str(path)):
                self.assertIn("Default is `soft`.", text)
                self.assertNotIn("Default is `hard`.", text)

    def test_onboarding_item_one_delegates_when_it_pays(self):
        text = ONBOARDING.read_text(encoding="utf-8")
        self.assertIn("1. Delegate when it pays, under rule 1 of the "
                      "`steward-delegation:delegating` skill", text)


if __name__ == "__main__":
    unittest.main()
