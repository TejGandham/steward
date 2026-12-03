"""Tests for `delegation_hook.py claude <mode>`: session-start, gate and
delegated on Claude Code.

These tests never touch the real home directory; see helpers.py.
"""

import json
import multiprocessing
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import PLUGIN_ROOT, SCRIPT, StewardTestCase, load_hook_module, run_hook  # noqa: E402

try:
    import fcntl as _fcntl_probe  # noqa: F401
    _HAS_FCNTL = True
except ImportError:
    _HAS_FCNTL = False

hook = load_hook_module()


# ---------------------------------------------------------------------------
# session-start
# ---------------------------------------------------------------------------

class SessionStartTests(StewardTestCase):
    def test_output_shape_and_frontmatter_stripped(self):
        env = self.make_env()
        result = run_hook("claude", "session-start",
                          {"session_id": "s1", "hook_event_name": "SessionStart"}, env)
        self.assertEqual(result.returncode, 0)
        out = json.loads(result.stdout)
        text = out["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertTrue(text.startswith("<STEWARD>\n"))
        self.assertTrue(text.endswith("\n</STEWARD>"))
        self.assertIn("Body text of the delegating skill.", text)
        # frontmatter must not leak into the injected context
        self.assertNotIn("name: delegating", text)
        self.assertNotIn("---", text)

    def test_header_names_the_namespaced_skill(self):
        env = self.make_env()
        result = run_hook("claude", "session-start", {"session_id": "s1"}, env)
        text = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("steward-delegation:delegating skill", text)

    def test_missing_skill_file_fails_open(self):
        env = self.make_env()
        # point at a plugin root with no skill file at all
        empty_root = os.path.join(self.tmp, "empty-plugin")
        os.makedirs(empty_root, exist_ok=True)
        env["STEWARD_DELEGATION_ROOT"] = empty_root
        result = run_hook("claude", "session-start", {"session_id": "s1"}, env)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_default_plugin_root_is_two_directories_up(self):
        # Without the test override the script reads the skill that ships
        # beside it, in this plugin folder.
        env = self.make_env()
        env.pop("STEWARD_DELEGATION_ROOT")
        result = run_hook("claude", "session-start", {"session_id": "s1"}, env)
        self.assertEqual(result.returncode, 0)
        text = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        skill = (PLUGIN_ROOT / "skills" / "delegating" / "SKILL.md").read_text(encoding="utf-8")
        body = hook.strip_frontmatter(skill).strip("\n")
        self.assertIn(body, text)

    def test_never_creates_the_orchestration_registry(self):
        env = self.make_env()
        result = run_hook("claude", "session-start", {"session_id": "s1"}, env)
        self.assertEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(self.orch))
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claude", "orchestration")))

    def test_no_plainlanguage_warning(self):
        # The plainlanguage file probe is gone: no skill in the config dir,
        # and still no warning.
        env = self.make_env()
        result = run_hook("claude", "session-start", {"session_id": "s1"}, env)
        text = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("WARNING", text)
        self.assertNotIn("plainlanguage", text)
        self.assertFalse(os.path.exists(self.config))


# ---------------------------------------------------------------------------
# gate
# ---------------------------------------------------------------------------

class GateSubagentAndOffTests(StewardTestCase):
    def test_allows_inside_subagent_via_agent_id(self):
        env = self.make_env()
        payload = {
            "session_id": "s1", "tool_name": "Write",
            "tool_input": {"file_path": "/some/where/file.txt", "content": "x"},
            "agent_id": "agent-123",
        }
        result = run_hook("claude", "gate", payload, env)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_agent_type_alone_does_not_exempt(self):
        # agent_type is set for whole sessions started with --agent; those
        # are main threads the gate must still cover.
        env = self.make_env()
        payload = {
            "session_id": "s-agent-type", "tool_name": "Write",
            "tool_input": {"file_path": "/some/where/file.txt", "content": "x"},
            "agent_type": "some-persona",
        }
        run_hook("claude", "gate", payload, env)
        second = run_hook("claude", "gate", payload, env)
        out = json.loads(second.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_gate_off(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="off")
        payload = {
            "session_id": "s2", "tool_name": "Write",
            "tool_input": {"file_path": "/some/where/file.txt", "content": "x"},
        }
        run_hook("claude", "gate", payload, env)
        second = run_hook("claude", "gate", payload, env)
        self.assertEqual(second.returncode, 0)
        self.assertEqual(second.stdout, "")


class GateCounterTests(StewardTestCase):
    def _edit_payload(self, session_id, path="/some/where/file.txt"):
        return {
            "session_id": session_id, "tool_name": "Write",
            "tool_input": {"file_path": path, "content": "x"},
        }

    def test_first_direct_edit_allowed(self):
        env = self.make_env()
        result = run_hook("claude", "gate", self._edit_payload("s3"), env)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_second_direct_edit_denied_hard(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        run_hook("claude", "gate", self._edit_payload("s4"), env)
        result = run_hook("claude", "gate", self._edit_payload("s4"), env)
        out = json.loads(result.stdout)
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("#2", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIn("steward-delegation:coder-opus-medium", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_soft_mode_returns_context_without_permission_decision(self):
        # An "allow" skips the permission prompt entirely; soft mode is a
        # reminder, not a permission grant, so it must omit the key.
        env = self.make_env(STEWARD_DELEGATION_GATE="soft")
        run_hook("claude", "gate", self._edit_payload("s5"), env)
        result = run_hook("claude", "gate", self._edit_payload("s5"), env)
        out = json.loads(result.stdout)
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("#2", out["hookSpecificOutput"]["additionalContext"])

    def test_counter_reset_by_delegated(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        run_hook("claude", "gate", self._edit_payload("s6"), env)
        run_hook("claude", "delegated", {"session_id": "s6"}, env)
        result = run_hook("claude", "gate", self._edit_payload("s6"), env)
        # after reset, this is edit #1 again: allowed
        self.assertEqual(result.stdout, "")

    def test_ttl_reset(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        run_hook("claude", "gate", self._edit_payload("s7"), env)
        state_file = os.path.join(self.state, "steward-delegation", "s7.json")
        with open(state_file, encoding="utf-8") as f:
            data = json.load(f)
        data["last"] = time.time() - 700
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(data, f)
        result = run_hook("claude", "gate", self._edit_payload("s7"), env)
        # TTL expired: counter reset, so this is edit #1 again
        self.assertEqual(result.stdout, "")

    def test_denied_attempt_still_increments_counter(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        run_hook("claude", "gate", self._edit_payload("s8"), env)
        run_hook("claude", "gate", self._edit_payload("s8"), env)
        third = run_hook("claude", "gate", self._edit_payload("s8"), env)
        out = json.loads(third.stdout)
        self.assertIn("#3", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_multiedit_classified_like_edit(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        payload = {
            "session_id": "s-multi", "tool_name": "MultiEdit",
            "tool_input": {"file_path": "/some/where/f.py", "edits": [{"old_string": "a", "new_string": "b"}]},
        }
        run_hook("claude", "gate", payload, env)
        result = run_hook("claude", "gate", payload, env)
        out = json.loads(result.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_multiedit_path_from_first_edit_entry(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        payload = {
            "session_id": "s-multi2", "tool_name": "MultiEdit",
            "tool_input": {"edits": [{"file_path": "/some/where/f.py", "old_string": "a", "new_string": "b"}]},
        }
        run_hook("claude", "gate", payload, env)
        result = run_hook("claude", "gate", payload, env)
        out = json.loads(result.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_session_id_sanitized_for_filename(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        payload = {
            "session_id": "../evil", "tool_name": "Write",
            "tool_input": {"file_path": "/some/f.txt", "content": "x"},
        }
        run_hook("claude", "gate", payload, env)
        state_dir = os.path.join(self.state, "steward-delegation")
        for name in os.listdir(state_dir):
            self.assertNotIn("/", name)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "evil.json")))


class GateModeFileTests(StewardTestCase):
    def _edit_payload(self, session_id):
        return {
            "session_id": session_id, "tool_name": "Write",
            "tool_input": {"file_path": "/some/where/file.txt", "content": "x"},
        }

    def _write_gate_file(self, value):
        path = os.path.join(self.config, "steward-delegation", "gate")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(value)

    def test_file_overrides_env_var(self):
        self._write_gate_file("off")
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        run_hook("claude", "gate", self._edit_payload("sf1"), env)
        result = run_hook("claude", "gate", self._edit_payload("sf1"), env)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_invalid_file_value_falls_back_to_env(self):
        self._write_gate_file("banana\n")
        env = self.make_env(STEWARD_DELEGATION_GATE="soft")
        run_hook("claude", "gate", self._edit_payload("sf2"), env)
        result = run_hook("claude", "gate", self._edit_payload("sf2"), env)
        out = json.loads(result.stdout)
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("additionalContext", out["hookSpecificOutput"])

    def test_invalid_file_and_no_env_defaults_hard(self):
        self._write_gate_file("nonsense")
        env = self.make_env()
        run_hook("claude", "gate", self._edit_payload("sf3"), env)
        result = run_hook("claude", "gate", self._edit_payload("sf3"), env)
        out = json.loads(result.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_file_whitespace_trimmed(self):
        self._write_gate_file("  soft  \n")
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        run_hook("claude", "gate", self._edit_payload("sf4"), env)
        result = run_hook("claude", "gate", self._edit_payload("sf4"), env)
        out = json.loads(result.stdout)
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("additionalContext", out["hookSpecificOutput"])


class GateAllowlistTests(StewardTestCase):
    def _payload(self, session_id, path):
        return {
            "session_id": session_id, "tool_name": "Write",
            "tool_input": {"file_path": path, "content": "x"},
        }

    def test_config_dir_path_allowlisted(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        path = os.path.join(self.config, "steward-delegation", "notes.md")
        run_hook("claude", "gate", self._payload("sa1", path), env)
        result = run_hook("claude", "gate", self._payload("sa1", path), env)
        self.assertEqual(result.stdout, "")

    def test_tmp_path_allowlisted(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        path = "/tmp/steward-test-fixture/notes.md"
        run_hook("claude", "gate", self._payload("sa2", path), env)
        result = run_hook("claude", "gate", self._payload("sa2", path), env)
        self.assertEqual(result.stdout, "")

    def test_claude_md_allowlisted(self):
        # A fabricated path, not under self.tmp: the gate never checks that
        # a path exists, and self.tmp can itself land under /tmp on some
        # platforms, which would pass this test for the wrong reason.
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        path = "/srv/project/CLAUDE.md"
        run_hook("claude", "gate", self._payload("sa3", path), env)
        result = run_hook("claude", "gate", self._payload("sa3", path), env)
        self.assertEqual(result.stdout, "")

    def test_memory_dir_allowlisted(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        path = "/srv/project/memory/notes.md"
        run_hook("claude", "gate", self._payload("sa4", path), env)
        result = run_hook("claude", "gate", self._payload("sa4", path), env)
        self.assertEqual(result.stdout, "")

    def test_non_allowlisted_path_still_gates(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        path = "/srv/project/src/main.py"
        run_hook("claude", "gate", self._payload("sa5", path), env)
        result = run_hook("claude", "gate", self._payload("sa5", path), env)
        out = json.loads(result.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_bash_command_with_only_allowlisted_paths_is_exempt(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        cmd_path = os.path.join(self.config, "steward-delegation", "notes.md")
        payload = {
            "session_id": "sa6", "tool_name": "Bash",
            "tool_input": {"command": "echo hi > %s" % cmd_path},
        }
        run_hook("claude", "gate", payload, env)
        result = run_hook("claude", "gate", payload, env)
        self.assertEqual(result.stdout, "")

    def test_bash_command_with_mixed_paths_is_not_exempt(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        cmd_path = os.path.join(self.config, "steward-delegation", "notes.md")
        other_path = "/srv/project/real.txt"
        payload = {
            "session_id": "sa7", "tool_name": "Bash",
            "tool_input": {"command": "cat %s > %s" % (cmd_path, other_path)},
        }
        run_hook("claude", "gate", payload, env)
        result = run_hook("claude", "gate", payload, env)
        out = json.loads(result.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


class BashClassificationTests(unittest.TestCase):
    """Direct unit tests of the classification table. One positive and one
    negative case per regex family named in the spec, plus the corrected
    dev/null and python-heredoc rules."""

    def assertWrite(self, command):
        self.assertTrue(hook.classify_bash_command(command), command)

    def assertRead(self, command):
        self.assertFalse(hook.classify_bash_command(command), command)

    # redirect family
    def test_redirect_write_positive(self):
        self.assertWrite("echo hi > out.txt")

    def test_redirect_append_positive(self):
        self.assertWrite("echo hi >> out.txt")

    def test_redirect_devnull_negative(self):
        self.assertRead("some-command >/dev/null")

    def test_redirect_devnull_with_space_negative(self):
        self.assertRead("some-command > /dev/null")

    def test_redirect_stderr_devnull_negative(self):
        self.assertRead("some-command 2>/dev/null")

    def test_redirect_fd_dup_negative(self):
        self.assertRead("some-command 2>&1")

    def test_redirect_fd_dup_reverse_negative(self):
        self.assertRead("some-command 1>&2")

    def test_redirect_both_to_devnull_negative(self):
        self.assertRead("some-command &>/dev/null")

    # tee family
    def test_tee_positive(self):
        self.assertWrite("echo hi | tee out.txt")

    def test_tee_negative(self):
        self.assertRead("echo hi | grep h")

    # sed -i family
    def test_sed_inplace_positive(self):
        self.assertWrite("sed -i 's/a/b/' file.txt")

    def test_sed_no_inplace_negative(self):
        self.assertRead("sed 's/a/b/' file.txt")

    # perl -i family
    def test_perl_inplace_positive(self):
        self.assertWrite("perl -i -pe 's/a/b/' file.txt")

    def test_perl_no_inplace_negative(self):
        self.assertRead("perl -e 'print 1'")

    # heredoc + redirect family
    def test_heredoc_with_redirect_positive(self):
        self.assertWrite("cat <<EOF > out.txt\nhello\nEOF")

    def test_heredoc_without_redirect_negative(self):
        self.assertRead("cat <<EOF\nhello\nEOF")

    # git mutating commands
    def test_git_commit_positive(self):
        self.assertWrite("git commit -m 'msg'")

    def test_git_push_of_existing_commits_negative(self):
        # Publishing built work is gated by the operator's word, not here.
        self.assertRead("git push origin main")

    def test_git_status_negative(self):
        self.assertRead("git status")

    def test_git_diff_negative(self):
        self.assertRead("git diff")

    def test_git_log_negative(self):
        self.assertRead("git log")

    # gh pr mutating commands
    def test_gh_pr_create_negative(self):
        # The PR gate in steward-prose-gate still checks its text.
        self.assertRead("gh pr create --title x --body y")

    def test_gh_pr_list_negative(self):
        self.assertRead("gh pr list")

    # filesystem verbs
    def test_rm_at_start_positive(self):
        self.assertWrite("rm -rf foo")

    def test_rm_after_and_positive(self):
        self.assertWrite("ls && rm -rf foo")

    def test_rm_after_semicolon_positive(self):
        self.assertWrite("ls; rm -rf foo")

    def test_rm_after_pipe_positive(self):
        self.assertWrite("true | rm -rf foo")

    def test_ls_negative(self):
        self.assertRead("ls -la")

    def test_installer_word_boundary_negative(self):
        self.assertRead("installer.sh --run")

    # python heredoc write, conditional on body indicators
    def test_python_heredoc_write_positive(self):
        cmd = "python3 - <<EOF\nopen('f.txt', 'w').write('x')\nEOF"
        self.assertWrite(cmd)

    def test_python_heredoc_read_only_negative(self):
        cmd = "python3 - <<EOF\nimport json\nprint(json.load(open('f.txt')))\nEOF"
        self.assertRead(cmd)

    # package installs
    def test_npm_install_positive(self):
        self.assertWrite("npm install left-pad")

    def test_npm_test_negative(self):
        self.assertRead("npm test")

    def test_pip_install_positive(self):
        self.assertWrite("pip3 install requests")

    def test_uv_add_positive(self):
        self.assertWrite("uv add requests")

    def test_uv_run_negative(self):
        self.assertRead("uv run --with pkg python script.py")

    def test_brew_install_positive(self):
        self.assertWrite("brew install wget")

    # general reads named in the spec
    def test_cat_file_negative(self):
        self.assertRead("cat file.txt")

    def test_find_negative(self):
        self.assertRead("find . -name '*.py'")

    def test_python_unittest_negative(self):
        self.assertRead("python3 -m unittest discover -s tests")

    # quote-aware masking: a ">" or "|" inside quotes is not a redirect
    def test_git_log_format_arrow_negative(self):
        self.assertRead("git log --format='%h -> %s'")

    def test_awk_comparison_in_quotes_negative(self):
        self.assertRead("awk '$3 > 100 {print}' f")

    def test_grep_arrow_pattern_negative(self):
        self.assertRead("grep -- '->' file.py")

    def test_jq_comparison_in_quotes_negative(self):
        self.assertRead("jq '.items[] | select(.n>2)' f.json")

    def test_python_c_comparison_in_double_quotes_negative(self):
        self.assertRead('python3 -c "print(1 > 0)"')

    def test_psql_comparison_in_quotes_negative(self):
        self.assertRead("psql -c 'select * from t where a > 1'")

    def test_echo_comparison_in_quotes_negative(self):
        self.assertRead("echo 'a > b'")

    def test_python_heredoc_body_comparison_negative(self):
        cmd = "python3 - <<EOF\nif a > b:\n    pass\nEOF"
        self.assertRead(cmd)

    def test_redirect_still_matches_with_quoted_filename(self):
        self.assertWrite('cat > "my file.txt" <<EOF\nhello\nEOF')

    def test_redirect_write_positive_plain(self):
        self.assertWrite("echo x > out.txt")

    def test_redirect_append_positive_plain(self):
        self.assertWrite("cmd >> log")

    # git-mutate: abort/continue/quit/skip/check/dry-run are not writes
    def test_git_rebase_abort_negative(self):
        self.assertRead("git rebase --abort")

    def test_git_rebase_continue_negative(self):
        self.assertRead("git rebase --continue")

    def test_git_rebase_quit_negative(self):
        self.assertRead("git rebase --quit")

    def test_git_rebase_skip_negative(self):
        self.assertRead("git rebase --skip")

    def test_git_merge_abort_negative(self):
        self.assertRead("git merge --abort")

    def test_git_cherry_pick_abort_negative(self):
        self.assertRead("git cherry-pick --abort")

    def test_git_am_abort_negative(self):
        self.assertRead("git am --abort")

    def test_git_apply_check_negative(self):
        self.assertRead("git apply --check")

    def test_git_push_dry_run_negative(self):
        self.assertRead("git push --dry-run")

    # tee: anchored to command position, device targets excluded
    def test_tee_stderr_device_negative(self):
        self.assertRead("echo x | tee /dev/stderr")

    def test_tee_input_from_devnull_negative(self):
        self.assertRead("tee </dev/null")

    def test_tee_as_argument_to_man_negative(self):
        self.assertRead("man tee")

    def test_tee_mentioned_in_quotes_negative(self):
        self.assertRead("echo 'use tee here'")

    def test_tee_file_positive(self):
        self.assertWrite("echo x | tee out.txt")

    # xargs rm counts as a write
    def test_xargs_rm_positive(self):
        self.assertWrite("find . -name '*.tmp' | xargs rm")

    # a verb after a bare newline (no && ; |) still counts
    def test_verb_after_newline_positive(self):
        self.assertWrite("echo hi\nrm -rf foo")


# ---------------------------------------------------------------------------
# delegated
# ---------------------------------------------------------------------------

class DelegatedTests(StewardTestCase):
    def test_resets_counter_file(self):
        env = self.make_env()
        result = run_hook("claude", "delegated", {"session_id": "d1"}, env)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        state_file = os.path.join(self.state, "steward-delegation", "d1.json")
        with open(state_file, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["count"], 0)

    def test_ignored_when_agent_id_present(self):
        env = self.make_env()
        # bump the counter first (as a fake main-thread edit history)
        payload = {
            "session_id": "d2", "tool_name": "Write",
            "tool_input": {"file_path": "/some/f.txt", "content": "x"},
        }
        run_hook("claude", "gate", payload, env)
        result = run_hook("claude", "delegated", {"session_id": "d2", "agent_id": "sub-1"}, env)
        self.assertEqual(result.stdout, "")
        # delegated must ignore this call (agent_id set): the counter the
        # gate call above bumped to 1 must be left untouched, not reset.
        state_file = os.path.join(self.state, "steward-delegation", "d2.json")
        with open(state_file, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["count"], 1)


# ---------------------------------------------------------------------------
# allowlist: relative path resolution against cwd
# ---------------------------------------------------------------------------

class AllowlistCwdResolutionTests(StewardTestCase):
    def test_relative_claude_md_with_cwd_is_allowlisted(self):
        env = self.env_dict()
        self.assertTrue(hook.is_allowlisted("CLAUDE.md", env, cwd="/some/project"))

    def test_relative_memory_path_with_cwd_is_allowlisted(self):
        env = self.env_dict()
        self.assertTrue(hook.is_allowlisted("memory/note.md", env, cwd="/some/project"))

    def test_unrelated_relative_path_with_cwd_is_not_allowlisted(self):
        env = self.env_dict()
        self.assertFalse(hook.is_allowlisted("src/main.py", env, cwd="/some/project"))

    def test_gate_uses_payload_cwd_for_relative_path(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        payload = {
            "session_id": "cw1", "tool_name": "Write",
            "tool_input": {"file_path": "CLAUDE.md", "content": "x"},
            "cwd": "/some/project",
        }
        run_hook("claude", "gate", payload, env)
        result = run_hook("claude", "gate", payload, env)
        # exempt every time: this always resolves to an allowlisted path
        self.assertEqual(result.stdout, "")


# ---------------------------------------------------------------------------
# session id sanitization
# ---------------------------------------------------------------------------

class SanitizeSessionIdTests(unittest.TestCase):
    def test_strips_slash(self):
        self.assertNotIn("/", hook._sanitize_session_id("a/b"))

    def test_strips_traversal_slash(self):
        cleaned = hook._sanitize_session_id("../evil")
        self.assertNotIn("/", cleaned)

    def test_keeps_ordinary_id_unchanged(self):
        self.assertEqual(hook._sanitize_session_id("abc-123_ok.1"), "abc-123_ok.1")


# ---------------------------------------------------------------------------
# counter atomicity across processes
# ---------------------------------------------------------------------------

def _mp_bump_counter_worker(state_dir, session_id, script_path):
    """Runs in a separate process: loads the hook module fresh and bumps
    the counter once. Module-level so it can be pickled by multiprocessing."""
    import importlib.util as _ilu
    spec = _ilu.spec_from_file_location("delegation_hook_mp_worker", script_path)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._bump_counter(state_dir, session_id)


class CounterAtomicityTests(StewardTestCase):
    @unittest.skipUnless(_HAS_FCNTL, "flock-based locking is POSIX-only")
    def test_concurrent_bump_counter_from_two_processes(self):
        state_dir = os.path.join(self.state, "steward-delegation")
        os.makedirs(state_dir, exist_ok=True)
        session_id = "concurrent-session"
        p1 = multiprocessing.Process(
            target=_mp_bump_counter_worker, args=(state_dir, session_id, str(SCRIPT))
        )
        p2 = multiprocessing.Process(
            target=_mp_bump_counter_worker, args=(state_dir, session_id, str(SCRIPT))
        )
        p1.start()
        p2.start()
        p1.join(timeout=15)
        p2.join(timeout=15)
        self.assertFalse(p1.is_alive())
        self.assertFalse(p2.is_alive())
        state_file = os.path.join(state_dir, session_id + ".json")
        with open(state_file, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["count"], 2)


# ---------------------------------------------------------------------------
# what the split changes
# ---------------------------------------------------------------------------

class PrBodyIsNotThisPluginsJobTests(StewardTestCase):
    """The PR gate lives in steward-prose-gate. Here a `gh pr create` is
    publishing, not a direct edit, whatever its body says."""

    def test_pr_commands_never_count_whatever_the_body(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        body = "This is crucial and we leverage the tapestry of ideas"
        for command in ("gh pr create --title x --body '%s'" % body,
                        "gh pr edit 1 --body '%s'" % body,
                        "gh pr merge 1 --squash"):
            payload = {"session_id": "p3", "tool_name": "Bash",
                       "tool_input": {"command": command}}
            for _ in range(3):
                result = run_hook("claude", "gate", payload, env)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "", command)


class TrivialReadsAndPublishingTests(StewardTestCase):
    """Reading and publishing built work never count as a direct edit."""

    def assertWrite(self, command):
        self.assertTrue(hook.classify_bash_command(command), command)

    def assertRead(self, command):
        self.assertFalse(hook.classify_bash_command(command), command)

    def assertCountsAtGate(self, command, counts, cwd="/srv/project"):
        is_edit, allowlisted = hook.classify_tool_call(
            "Bash", {"command": command}, self.env_dict(), cwd)
        self.assertEqual(is_edit and not allowlisted, counts, command)

    def test_git_merge_base_and_merge_tree_are_reads(self):
        self.assertRead("git merge-base HEAD origin/main")
        self.assertRead("git merge-tree --write-tree a b")

    def test_history_changing_git_commands_still_count(self):
        for command in ("git commit -m x", "git merge feature",
                        "git merge-file a base b", "git rebase main",
                        "git cherry-pick abc123", "git am < 0001.patch",
                        "git apply fix.patch"):
            self.assertWrite(command)

    def test_git_global_options_do_not_hide_a_write(self):
        for command in ("git -C /srv/repo commit -m x",
                        "git -c user.name=x commit -m y",
                        "git -C /srv/repo rebase main",
                        "git --no-pager merge feature",
                        "git -C /srv/repo push --force origin feat"):
            self.assertWrite(command)

    def test_git_push_plain_variants_are_read(self):
        for command in ("git push", "git push -u origin feat",
                        "git push origin HEAD:feat",
                        "git -C /srv/repo push origin feat",
                        "git push origin feat && gh pr view",
                        "git push --force --dry-run", "git push -n -f"):
            self.assertRead(command)

    def test_git_push_forced_or_deleting_counts(self):
        for command in ("git push --force", "git push -f origin feat",
                        "git push --force-with-lease origin feat",
                        "git push --force-with-lease=feat:abc origin feat",
                        "git push --force-if-includes origin feat",
                        "git push --delete origin feat", "git push -d origin feat",
                        "git push --mirror", "git push --prune origin",
                        "git push origin +feat", "git push origin +HEAD:feat",
                        "git push -uf origin feat", "git push origin :feat"):
            self.assertWrite(command)

    def test_quoted_refspec_push_still_counts(self):
        for command in ("git push origin '+feat'", 'git push origin "+feat:feat"',
                        'git push origin ":feat"', "git push origin ':feat'",
                        "git push origin '--force'",
                        "git --git-dir /srv/r/.git push -f origin feat"):
            self.assertWrite(command)
        for command in ("git push origin feat:feat", "git push origin 'feat:feat'",
                        "echo 'git push -f'", 'git push origin feat && echo "-f"'):
            self.assertRead(command)

    def test_force_flag_in_a_later_command_does_not_taint_push(self):
        self.assertRead("git push origin feat && ls -f")

    def test_gh_pr_edit_and_merge_are_read(self):
        self.assertRead("gh pr edit 12 --body 'x'")
        self.assertRead("gh pr merge 12 --squash")

    def test_devnull_redirects_do_not_count_at_gate(self):
        for command in ("ls /srv >/dev/null", "ls /srv > /dev/null",
                        "ls /srv 2>/dev/null", "ls /srv &>/dev/null",
                        "rm -f /tmp/steward-x 2>/dev/null",
                        "rm -f /tmp/steward-x > /dev/null 2>&1"):
            self.assertCountsAtGate(command, False)

    def test_devnull_does_not_hide_a_real_write(self):
        self.assertCountsAtGate("rm -f /srv/project/a.py 2>/dev/null", True)
        self.assertCountsAtGate("echo x > /srv/project/a.py 2>/dev/null", True)


class WriteTargetAllowlistTests(StewardTestCase):
    """For redirect, tee and heredoc writes, only the write targets decide
    the exemption, not every path-looking word in the command."""

    # The shape of a command the gate once counted only because of its cd
    # target: a cd, escaped quotes inside double quotes, parentheses and
    # semicolons in the text, an append, and a tail after it.
    REGRESSION = (
        "cd /srv/tracker && printf '%s\\n' "
        "\"- 2026-12-03 09:33 EST x. The operator wrote \\\"key unlocked for tracker\\\" "
        "(after \\\"gpg: signing failed: no agent\\\"). Signed G (key "
        "ABCDEF0123456789, read outside the sandbox; inside it the keyring is "
        "hidden and shows E). Local only: nothing fetched, pulled or pushed.\" "
        ">> team-decisions.md && tail -c 200 team-decisions.md"
    )

    def counts(self, command, cwd="/srv/project", **env_extra):
        is_edit, allowlisted = hook.classify_tool_call(
            "Bash", {"command": command}, self.env_dict(**env_extra), cwd)
        return is_edit and not allowlisted

    def test_regression_append_to_decisions_file_does_not_count(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        payload = {"session_id": "wt1", "tool_name": "Bash",
                   "tool_input": {"command": self.REGRESSION},
                   "cwd": "/srv/project"}
        for _ in range(3):
            self.assertEqual(run_hook("claude", "gate", payload, env).stdout, "")

    def test_append_ignores_cd_target_slug_and_url(self):
        command = ("cd /srv/repo && echo example-org/example-repo "
                   "https://github.com/example-org/example-repo/pull/1 >> /srv/repo/memory/board.md")
        self.assertFalse(self.counts(command))

    def test_several_appends_to_allowlisted_files(self):
        command = "printf a >> /tmp/steward-a.md && printf b >> board-decisions.md"
        self.assertFalse(self.counts(command))

    def test_quoted_allowlisted_target(self):
        self.assertFalse(self.counts('echo x >> "/tmp/my notes.md"'))

    def test_tee_reads_repo_file_writes_tmp(self):
        self.assertFalse(self.counts("cat /srv/project/src/a.py | tee -a /tmp/steward-log"))

    def test_heredoc_into_claude_md(self):
        self.assertFalse(self.counts("cd /srv/repo && cat <<EOF > CLAUDE.md\nsee src/a.py\nEOF"))

    def test_relative_target_resolves_against_cd(self):
        # The session cwd is allowlisted, the cd target is not.
        self.assertTrue(self.counts("cd /srv/repo && echo x > notes.txt",
                                    cwd="/tmp/steward-session"))
        self.assertFalse(self.counts("cd /tmp/steward-x && echo x > notes.txt"))

    def test_relative_cd_resolves_against_cwd(self):
        self.assertFalse(self.counts("cd ../tracker && echo x >> board-decisions.md"))
        # The session cwd is allowlisted; the relative cd leaves it.
        self.assertTrue(self.counts("cd ../../srv/repo && echo x >> notes.txt",
                                    cwd="/tmp/steward-session"))

    def test_redirect_into_repo_file_counts(self):
        self.assertTrue(self.counts("echo x > /srv/project/src/a.py"))
        self.assertTrue(self.counts("echo x >> src/a.py"))

    def test_one_bad_target_counts(self):
        self.assertTrue(self.counts("echo x | tee /tmp/steward-a /srv/project/b"))
        self.assertTrue(self.counts("echo a >> /tmp/steward-a && echo b > /srv/project/b"))

    def test_unreadable_target_counts(self):
        self.assertTrue(self.counts('echo x > "$OUT"'))
        self.assertTrue(self.counts("echo x > $(mktemp)"))
        self.assertTrue(self.counts("cd $REPO && echo x > notes.txt", cwd="/tmp/steward-s"))
        # A cd we cannot follow is not undone by a later relative cd.
        self.assertTrue(self.counts("cd $REPO && cd sub && echo x > notes.txt",
                                    cwd="/tmp/steward-s"))

    def test_hash_does_not_hide_a_later_write(self):
        self.assertTrue(self.counts(
            "echo a >> /tmp/steward-x.md # note\necho b > /srv/project/src/a.py"))
        self.assertTrue(self.counts(
            "echo a >> /tmp/steward-x.md && echo see http://h/p#frag "
            "&& echo b > /srv/project/src/a.py"))

    def test_fs_verb_on_repo_path_still_counts(self):
        self.assertTrue(self.counts("echo a >> /tmp/steward.log && rm /srv/project/a.py"))
        self.assertTrue(self.counts("cp /srv/project/a.py /srv/project/b.py >> /tmp/steward.log"))
        self.assertTrue(self.counts("mkdir /srv/project/new"))

    def test_other_write_rule_still_counts(self):
        self.assertTrue(self.counts("echo a >> /tmp/steward.log && sed -i s/a/b/ /srv/project/a.py"))
        self.assertTrue(self.counts("echo a >> /tmp/steward.log && npm install left-pad"))

    def test_commit_after_allowlisted_append_counts(self):
        self.assertTrue(self.counts("echo a >> board-decisions.md && git commit -m x"))
        self.assertTrue(self.counts("echo a >> /tmp/steward.log; git -C /srv/repo commit -m x"))

    def test_forced_push_after_allowlisted_append_counts(self):
        self.assertTrue(self.counts("echo a >> /tmp/steward.log && git push --force"))

    def test_devnull_and_tmpdir_in_default_allowlist(self):
        env = self.env_dict(TMPDIR="/var/folders/zz/abc/T/")
        self.assertTrue(hook.is_allowlisted("/dev/null", env))
        self.assertTrue(hook.is_allowlisted("/var/folders/zz/abc/T/x/y.txt", env))
        self.assertFalse(hook.is_allowlisted("/var/folders/zz/abc/T/x/y.txt", self.env_dict()))
        # A root or relative TMPDIR must never allowlist everything.
        for value in ("/", "relative/tmp"):
            self.assertFalse(hook.is_allowlisted("/srv/project/a.py",
                                                 self.env_dict(TMPDIR=value)))

    def test_write_into_tmpdir_does_not_count(self):
        self.assertFalse(self.counts("echo x > /var/folders/zz/abc/T/out.txt",
                                     TMPDIR="/var/folders/zz/abc/T"))


class UntrustedCdTests(StewardTestCase):
    """A cd moves later relative write targets only when it sits at the top
    level and is joined to the write by &&. Any other cd leaves the shell's
    directory unknown, so a later relative target counts."""

    def counts(self, command, cwd="/srv/project"):
        is_edit, allowlisted = hook.classify_tool_call(
            "Bash", {"command": command}, self.env_dict(), cwd)
        return is_edit and not allowlisted

    def test_cd_in_a_subshell_or_group_does_not_move_targets(self):
        self.assertTrue(self.counts("(cd /tmp/x && true); echo x > a.py"))
        self.assertTrue(self.counts("{ cd /srv/repo; }; echo x > a.py",
                                    cwd="/tmp/steward-session"))
        self.assertTrue(self.counts("(cd /tmp/x && echo x > a.txt)"))

    def test_cd_joined_by_anything_but_and_does_not_move_targets(self):
        self.assertTrue(self.counts("cd /tmp/nope; echo x > a.py"))
        self.assertTrue(self.counts("cd /tmp/x || true && echo x > a.txt"))
        self.assertTrue(self.counts("cd /tmp/x | echo x > a.txt"))
        self.assertTrue(self.counts("cd /tmp/x && true; echo x > a.txt"))
        self.assertTrue(self.counts("cd /srv/repo; echo x > notes.txt",
                                    cwd="/tmp/steward-session"))

    def test_other_directory_changes_do_not_move_targets(self):
        self.assertTrue(self.counts("pushd /srv/repo; echo x > a.py",
                                    cwd="/tmp/steward-session"))
        self.assertTrue(self.counts("builtin cd /srv/repo && echo x > a.py",
                                    cwd="/tmp/steward-session"))

    def test_cd_and_write_in_one_and_chain_stays_free(self):
        self.assertFalse(self.counts("cd /tmp/x && echo x > a.txt"))
        self.assertFalse(self.counts("cd /tmp/x && cat a | tee b.txt"))
        self.assertFalse(self.counts("echo hi; cd /tmp/x && echo x > a.txt"))

    def test_absolute_target_after_untrusted_cd_is_judged_as_written(self):
        self.assertFalse(self.counts("(cd /srv && ls); echo x >> /tmp/steward.log"))
        self.assertTrue(self.counts("cd /tmp/x; echo x > /srv/project/a.py"))


class PathNormalisationTests(StewardTestCase):
    """".." is resolved before a path is matched, in targets and in TMPDIR."""

    def counts(self, command, cwd="/srv/project", **env_extra):
        is_edit, allowlisted = hook.classify_tool_call(
            "Bash", {"command": command}, self.env_dict(**env_extra), cwd)
        return is_edit and not allowlisted

    def test_dotdot_target_leaving_tmp_counts(self):
        self.assertFalse(hook.is_allowlisted("/tmp/../srv/repo/x", self.env_dict()))
        self.assertTrue(self.counts("echo x > /tmp/../srv/repo/x"))
        self.assertTrue(self.counts("echo x | tee /tmp/a/../../srv/repo/x"))

    def test_dotdot_target_leaving_config_dir_counts(self):
        # Enough ".." to reach "/" wherever the temp config dir sits.
        escaped = os.path.join(self.config, *([".."] * 30), "srv", "repo", "x")
        self.assertFalse(hook.is_allowlisted(escaped, self.env_dict()))
        self.assertTrue(self.counts("echo x > %s" % escaped))
        is_edit, allowlisted = hook.classify_tool_call(
            "Write", {"file_path": escaped, "content": "x"}, self.env_dict(), "/srv/project")
        self.assertTrue(is_edit and not allowlisted)

    def test_dotdot_target_staying_in_tmp_is_free(self):
        self.assertFalse(self.counts("echo x > /tmp/a/../b.txt"))

    def test_tmpdir_resolving_to_root_or_one_component_is_ignored(self):
        for value in ("/srv/..", "/tmp/..", "/tmp/../", "/srv/../..", "/srv", "//"):
            env = self.env_dict(TMPDIR=value)
            for path in ("/srv/project/a.py", "/private/etc/x", "/usr/x", "/srv/x"):
                self.assertFalse(hook.is_allowlisted(path, env), (value, path))
        self.assertTrue(self.counts("echo x > /srv/project/a.py", TMPDIR="/srv/.."))

    def test_tmpdir_with_dotdot_inside_a_real_dir_still_works(self):
        env = self.env_dict(TMPDIR="/var/folders/zz/abc/T/sub/..")
        self.assertTrue(hook.is_allowlisted("/var/folders/zz/abc/T/x.txt", env))
        self.assertFalse(hook.is_allowlisted("/var/folders/zz/other/x.txt", env))


class SmallProseEditTests(StewardTestCase):
    """An Edit or MultiEdit of at most 10 lines in a prose file is trivial."""

    def counts(self, tool_name, tool_input, harness="claude"):
        is_edit, allowlisted = hook.classify_tool_call(
            tool_name, tool_input, self.env_dict(), "/srv/project", harness)
        return is_edit and not allowlisted

    @staticmethod
    def lines(n):
        return "\n".join("line %d" % i for i in range(n))

    def edit(self, path, old_lines, new_lines, **extra):
        data = {"file_path": path, "old_string": self.lines(old_lines),
                "new_string": self.lines(new_lines)}
        data.update(extra)
        return data

    def test_small_edit_in_each_prose_extension_is_trivial(self):
        for ext in (".md", ".markdown", ".txt", ".html", ".htm", ".MD"):
            self.assertFalse(self.counts("Edit", self.edit("/srv/project/doc" + ext, 3, 4)), ext)

    def test_ten_lines_is_the_limit(self):
        self.assertFalse(self.counts("Edit", self.edit("/srv/project/README.md", 10, 10)))
        self.assertTrue(self.counts("Edit", self.edit("/srv/project/README.md", 11, 2)))
        self.assertTrue(self.counts("Edit", self.edit("/srv/project/README.md", 2, 11)))

    def test_code_test_and_config_files_still_count(self):
        for path in ("/srv/project/src/a.py", "/srv/project/tests/test_a.py",
                     "/srv/project/config.yaml", "/srv/project/package.json",
                     "/srv/project/Makefile", "/srv/project/notes.md.py"):
            self.assertTrue(self.counts("Edit", self.edit(path, 1, 1)), path)

    def test_replace_all_still_counts(self):
        # One line replaced everywhere can change far more than 10 lines.
        self.assertTrue(self.counts("Edit", self.edit("/srv/project/a.md", 1, 1, replace_all=True)))

    def test_multiedit_sums_lines(self):
        small = {"file_path": "/srv/project/a.md", "edits": [
            {"old_string": self.lines(5), "new_string": self.lines(5)},
            {"old_string": self.lines(5), "new_string": self.lines(5)}]}
        self.assertFalse(self.counts("MultiEdit", small))
        big = {"file_path": "/srv/project/a.md", "edits": [
            {"old_string": self.lines(6), "new_string": self.lines(1)},
            {"old_string": self.lines(6), "new_string": self.lines(1)}]}
        self.assertTrue(self.counts("MultiEdit", big))

    def test_multiedit_replace_all_or_code_file_counts(self):
        mixed = {"file_path": "/srv/project/a.md", "edits": [
            {"old_string": "a", "new_string": "b"},
            {"file_path": "/srv/project/a.py", "old_string": "a", "new_string": "b"}]}
        self.assertTrue(self.counts("MultiEdit", mixed))
        replace_all = {"file_path": "/srv/project/a.md", "edits": [
            {"old_string": "a", "new_string": "b", "replace_all": True}]}
        self.assertTrue(self.counts("MultiEdit", replace_all))

    def test_write_and_notebook_edit_still_count(self):
        self.assertTrue(self.counts("Write", {"file_path": "/srv/project/a.md", "content": "x"}))
        self.assertTrue(self.counts("NotebookEdit", {"notebook_path": "/srv/project/a.ipynb",
                                                     "new_source": "x"}))

    def test_copilot_and_pi_edits_are_unchanged(self):
        # The rule reads Claude Code's Edit and MultiEdit fields only.
        self.assertTrue(self.counts("Edit", {"path": "/srv/project/a.md",
                                             "old_str": "a", "new_str": "b"}, "copilot"))
        self.assertTrue(self.counts("edit", {"path": "/srv/project/a.md",
                                             "oldText": "a", "newText": "b"}, "pi"))

    def test_many_small_prose_edits_in_a_row_pass_the_gate(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        payload = {"session_id": "sp1", "tool_name": "Edit",
                   "tool_input": self.edit("/srv/project/README.md", 2, 3)}
        for _ in range(3):
            self.assertEqual(run_hook("claude", "gate", payload, env).stdout, "")

    def test_large_prose_edit_still_gates(self):
        env = self.make_env(STEWARD_DELEGATION_GATE="hard")
        payload = {"session_id": "sp2", "tool_name": "Edit",
                   "tool_input": self.edit("/srv/project/README.md", 12, 12)}
        run_hook("claude", "gate", payload, env)
        out = json.loads(run_hook("claude", "gate", payload, env).stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


class GateMessageTests(StewardTestCase):
    def test_message_names_new_profiles_path_and_env(self):
        msg = hook.gate_message(2, self.config)
        self.assertTrue(msg.startswith("steward delegation gate"))
        self.assertIn("#2", msg)
        self.assertIn("steward-delegation:coder-opus-medium", msg)
        self.assertIn("steward-delegation:mechanic-haiku-medium", msg)
        self.assertIn(os.path.join(self.config, "steward-delegation", "gate"), msg)
        self.assertIn("STEWARD_DELEGATION_GATE", msg)
        self.assertNotIn("steward:", msg)

    def test_denied_reason_carries_the_message(self):
        env = self.make_env()
        payload = {
            "session_id": "gm1", "tool_name": "Write",
            "tool_input": {"file_path": "/some/where/file.txt", "content": "x"},
        }
        run_hook("claude", "gate", payload, env)
        result = run_hook("claude", "gate", payload, env)
        reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertEqual(reason, hook.gate_message(2, self.config))

    def test_old_gate_file_and_env_are_ignored(self):
        old_file = os.path.join(self.config, "steward", "gate")
        os.makedirs(os.path.dirname(old_file), exist_ok=True)
        with open(old_file, "w", encoding="utf-8") as f:
            f.write("off")
        env = self.make_env(STEWARD_GATE="off")
        payload = {
            "session_id": "gm2", "tool_name": "Write",
            "tool_input": {"file_path": "/some/where/file.txt", "content": "x"},
        }
        run_hook("claude", "gate", payload, env)
        result = run_hook("claude", "gate", payload, env)
        out = json.loads(result.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


class ExtraAllowlistFileTests(StewardTestCase):
    def _write(self, relative, lines):
        path = os.path.join(self.config, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def test_globs_from_the_plugin_allowlist_file_exempt(self):
        self._write("steward-delegation/allowlist", ["/srv/notes/**", ""])
        env = self.env_dict()
        self.assertTrue(hook.is_allowlisted("/srv/notes/a.md", env))
        self.assertFalse(hook.is_allowlisted("/srv/code/a.py", env))

    def test_old_allowlist_file_is_ignored(self):
        self._write("steward/allowlist", ["/srv/notes/**"])
        self.assertFalse(hook.is_allowlisted("/srv/notes/a.md", self.env_dict()))


class UnknownHarnessAndModeTests(StewardTestCase):
    EDIT = {
        "session_id": "u1", "tool_name": "Write",
        "tool_input": {"file_path": "/some/where/file.txt", "content": "x"},
    }

    def _assert_silent(self, result):
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_unknown_harness_exits_0_with_no_output(self):
        env = self.make_env()
        for mode in ("session-start", "gate", "delegated"):
            self._assert_silent(run_hook("emacs", mode, self.EDIT, env))
            self._assert_silent(run_hook("emacs", mode, self.EDIT, env))
        self.assertFalse(os.path.exists(self.state))

    def test_unknown_mode_exits_0_with_no_output(self):
        env = self.make_env()
        self._assert_silent(run_hook("claude", "prose-gate", self.EDIT, env))
        self._assert_silent(run_hook("claude", "pr-gate", self.EDIT, env))
        self._assert_silent(run_hook("claude", "bogus", self.EDIT, env))

    def test_missing_arguments_exit_0_with_no_output(self):
        env = self.make_env()
        for argv in ([], ["claude"]):
            result = subprocess.run(
                [sys.executable, str(SCRIPT)] + argv, input=json.dumps(self.EDIT),
                capture_output=True, text=True, env=env)
            self._assert_silent(result)

    def test_bad_stdin_exits_0(self):
        env = self.make_env()
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "claude", "gate"], input="not json",
            capture_output=True, text=True, env=env)
        self._assert_silent(result)


# ---------------------------------------------------------------------------
# shipped edict and writer profile
# ---------------------------------------------------------------------------

class ShippedEdictAndProfileTests(unittest.TestCase):
    def test_writer_preloads_plainlanguage_in_the_step_15_form(self):
        # docs/roadmap/plugin-split.md "Step 15 result:" records
        # `skills: [plainlanguage]` as the form that preloads a
        # plugin-installed skill.
        text = (PLUGIN_ROOT / "agents" / "writer-sonnet-medium.md").read_text(encoding="utf-8")
        frontmatter = text.split("---", 2)[1].splitlines()
        self.assertEqual([line for line in frontmatter if line.startswith("skills")],
                         ["skills: [plainlanguage]"])

    def test_edict_has_no_role_check_and_no_old_namespace(self):
        for rel in ("skills/delegating/SKILL.md", "skills/delegating/routing.md"):
            text = (PLUGIN_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"steward:[a-z]", rel)
        edict = (PLUGIN_ROOT / "skills" / "delegating" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("Role check", edict)
        self.assertNotIn("initiatives.md", edict)
        self.assertIn("steward-delegation:mechanic-haiku-medium", edict)


if __name__ == "__main__":
    unittest.main()
