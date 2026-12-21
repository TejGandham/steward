"""Final 0.12.0 fixes for `/steward-models apply` (verification of b197298:
N1 hand-set byProvider fields, N2 thinking-only byMainProvider with a
fallback level, and the nits). Same temp-dir rules as
test_pi_model_plan_apply.py: nothing here touches the real ~/.pi/agent.
"""

import json
import os
import socket
import subprocess
import sys
import unittest
from pathlib import Path

import test_pi_model_plan_apply as base

mpa = base.mpa
OPUS, SOL, SONNET, HAIKU, OLLAMA, NOCREDS = base.OPUS, base.SOL, base.SONNET, base.HAIKU, base.OLLAMA, base.NOCREDS


def drift(result, role):
    return [f for f in result["findings"] if f["code"] == "binding-drift" and f["role"] == role]


class HandSetFieldTests(base.ApplyTestCase):
    """N1: only model and thinking are removed from an unlisted provider's entry."""

    def test_other_fields_survive(self):
        self.user_plan({"version": 1, "roles": {"coder": {"model": SONNET, "thinking": "high"}}})
        self.user_settings({"subagents": {
            "agentOverrides": {"steward.coder": {"model": SONNET, "thinking": "high"}},
            "agentOverridesByProvider": {
                "openai-codex": {"steward.coder": {"fast": True, "toolBudget": {"bash": 5}}, "worker": {"fast": True}},
                "amorphic": {"steward.coder": {"disabled": True}}}}})
        result = self.apply(dry_run=True)
        self.assertFalse(result["settingsChanged"])
        self.assertEqual([c for c in result["changes"] if "agentOverridesByProvider" in c], [])

    def test_model_and_thinking_are_popped_rest_kept(self):
        self.user_plan({"version": 1, "roles": {"coder": {"model": SONNET, "thinking": "high"}}})
        self.user_settings({"subagents": {"agentOverridesByProvider": {
            "openai-codex": {"steward.coder": {"model": SOL, "thinking": "max", "machine": "box"}},
            "amorphic": {"steward.coder": {"thinking": "low"}}}}})
        result = self.apply()
        by_provider = self.settings()["subagents"]["agentOverridesByProvider"]
        self.assertEqual(by_provider["openai-codex"], {"steward.coder": {"machine": "box"}})
        self.assertEqual(by_provider["amorphic"], {})
        self.assertEqual(len([c for c in result["changes"] if "agentOverridesByProvider" in c]), 2)
        for main in (SOL, OPUS):
            self.assertEqual(drift(mpa.mp.evaluate(self.facts(main=main), env=self.env), "coder"), [])
        self.assertFalse(self.apply(dry_run=True)["changed"])


class ThinkingOnlyFallbackTests(base.ApplyTestCase):
    """N2: a thinking-only byMainProvider entry takes the level of the
    candidate that is bound, as the check does."""

    def test_apply_check_apply_converges(self):
        self.user_plan({"version": 1, "roles": {"coder": {
            "model": NOCREDS, "thinking": "high", "fallback": [SONNET + ":medium"],
            "byMainProvider": {"amorphic": {"thinking": "low"}}}}})
        self.user_settings({})
        self.apply()
        entry = self.settings()["subagents"]["agentOverridesByProvider"]["amorphic"]["steward.coder"]
        self.assertEqual(entry, {"thinking": "medium"})
        self.assertEqual(drift(mpa.mp.evaluate(self.facts(main=OPUS), env=self.env), "coder"), [])
        self.assertFalse(self.apply(dry_run=True)["changed"])

    def test_bound_model_keeps_the_entry_level(self):
        self.user_plan({"version": 1, "roles": {"coder": {
            "model": SONNET, "thinking": "high", "fallback": [HAIKU + ":medium"],
            "byMainProvider": {"amorphic": {"thinking": "low"}}}}})
        self.user_settings({})
        self.apply()
        entry = self.settings()["subagents"]["agentOverridesByProvider"]["amorphic"]["steward.coder"]
        self.assertEqual(entry, {"thinking": "low"})
        self.assertEqual(drift(mpa.mp.evaluate(self.facts(main=OPUS), env=self.env), "coder"), [])


class UnchangedRoleTests(base.ApplyTestCase):
    """A role with no available candidate keeps its provider entries too."""

    def test_unchanged_role_keeps_byprovider_entries(self):
        self.user_plan({"version": 1, "roles": {"coder": {"model": NOCREDS, "thinking": "high"}}})
        settings = {"subagents": {
            "agentOverrides": {"steward.coder": {"model": SONNET}},
            "agentOverridesByProvider": {"amorphic": {"steward.coder": {"model": HAIKU}}}}}
        self.user_settings(settings)
        result = self.apply(dry_run=True)
        self.assertFalse(result["settingsChanged"])
        self.assertTrue(self.finding(result, "no-available-candidate", "coder"))


class LeaseTokenTests(base.ApplyTestCase):
    """PS/src/shared/file-lease.js:99-100: after moving a dead owner's
    lease aside, the retired directory must still carry that owner's token."""

    def test_token_changed_during_recovery_refuses(self):
        self.user_plan(base.PLAN)
        self.user_settings({})
        before = self.settings_path.read_bytes()
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        lease = Path(os.path.realpath(self.settings_path) + ".write-lock")
        lease.mkdir()
        (lease / "owner.json").write_text(json.dumps({"token": "dead-token", "pid": proc.pid,
                                                      "hostname": socket.gethostname()}))
        real = mpa.os.rename

        def rename(src, dst):
            real(src, dst)
            if ".retired-" in str(dst):
                # A new holder's lease was renamed in place of the dead one.
                (Path(dst) / "owner.json").write_text(json.dumps({
                    "token": "other-token", "pid": os.getpid(), "hostname": socket.gethostname()}))

        mpa.os.rename = rename
        try:
            with self.assertRaises(mpa.Refused) as caught:
                self.apply(lock_wait=0.05)
        finally:
            mpa.os.rename = real
        self.assertIn("owner changed", str(caught.exception))
        self.assertEqual(self.settings_path.read_bytes(), before)
        self.assertFalse(Path(str(self.settings_path) + ".lock").exists())

    def test_lease_taken_after_the_first_read_is_left_in_place(self):
        """PS/src/shared/file-lease.js:84-87: the dead owner may have released
        and another call taken the path, so the owner is read again before the
        lease is moved aside."""
        self.user_plan(base.PLAN)
        self.user_settings({})
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        lease = Path(os.path.realpath(self.settings_path) + ".write-lock")
        lease.mkdir()
        host = socket.gethostname()
        live = {"token": "live-token", "pid": os.getpid(), "hostname": host,
                "processStart": mpa._proc_start(os.getpid())}
        (lease / "owner.json").write_text(json.dumps({"token": "dead-token", "pid": proc.pid, "hostname": host}))
        real = mpa._dead_owner

        def dead_owner(owner: dict) -> bool:
            verdict = real(owner)
            # A live holder takes the path right after the dead owner was read.
            (lease / "owner.json").write_text(json.dumps(live))
            return verdict

        mpa._dead_owner = dead_owner
        try:
            with self.assertRaises(mpa.Refused) as caught:
                self.apply(lock_wait=0.05)
        finally:
            mpa._dead_owner = real
        self.assertIn("another process holds", str(caught.exception))
        self.assertEqual(json.loads((lease / "owner.json").read_text())["token"], "live-token")
        self.assertEqual(list(lease.parent.glob("*.retired-*")), [])


class FirstRenameFailureTests(base.ApplyTestCase):
    def test_backups_are_removed(self):
        self.user_plan(base.PLAN)
        self.user_settings(base.OPERATOR_SETTINGS)
        self.profile_path.parent.mkdir(parents=True)
        self.profile_path.write_text('{"subagents": {"agentOverrides": {}}}\n')
        before = self.settings_path.read_bytes()
        real = mpa.os.replace

        def replace(src, dst):
            if str(dst).endswith("settings.json"):
                raise PermissionError(13, "Permission denied")
            return real(src, dst)

        mpa.os.replace = replace
        try:
            with self.assertRaises(mpa.Refused) as caught:
                self.apply()
        finally:
            mpa.os.replace = real
        self.assertIn("nothing was written", str(caught.exception))
        self.assertEqual(self.settings_path.read_bytes(), before)
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.backups("steward.json"), [])
        self.assertEqual([p for p in self.agent_dir.rglob("*.tmp")], [])


class PartialWordingTests(base.ApplyTestCase):
    def test_no_old_profile_is_not_called_old_mapping(self):
        self.user_plan(base.PLAN)
        self.user_settings(base.OPERATOR_SETTINGS)
        real = mpa.os.replace

        def replace(src, dst):
            if str(dst).endswith("steward.json"):
                raise PermissionError(13, "Permission denied")
            return real(src, dst)

        mpa.os.replace = replace
        try:
            result = self.apply()
        finally:
            mpa.os.replace = real
        self.assertTrue(result["partial"])
        self.assertEqual(len(result["backups"]), 1)
        self.assertNotIn("old mapping", result["report"])
        self.assertIn("backup below", result["report"])


LEASE_HELPER = Path(__file__).resolve().parent / "pi" / "lease_check.mjs"


@unittest.skipIf(base.skip_reason(), base.skip_reason() or "")
class LeaseInteropTests(base.ApplyTestCase):
    """The Python settings lease against pi-subagents' own lease code
    (PS/src/shared/file-lease.js:43-101, through tests/pi/lease_check.mjs)."""

    def setUp(self):
        super().setUp()
        self.user_settings({})
        self.lock = Path(os.path.realpath(self.settings_path) + ".write-lock")

    def pi(self, action, **kw):
        return subprocess.Popen(["node", str(LEASE_HELPER), str(base.pi_subagents_dir()), action,
                                 os.path.realpath(self.settings_path)], text=True, **kw)

    def pi_try(self):
        out, _ = self.pi("try", stdout=subprocess.PIPE).communicate(timeout=60)
        return json.loads(out)

    def leftovers(self):
        return sorted(p.name for p in self.lock.parent.iterdir() if p.name.startswith(self.lock.name))

    def test_python_holds_and_pi_is_refused(self):
        with mpa._Locks(str(self.settings_path), 0.05):
            self.assertEqual(self.pi_try(), {"took": False, "error": "FileLeaseBusyError"})
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(self.pi_try(), {"took": True})

    def test_pi_holds_and_python_is_refused(self):
        holder = self.pi("hold", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            self.assertTrue(json.loads(holder.stdout.readline())["held"])
            with self.assertRaises(mpa.Refused):
                with mpa._Locks(str(self.settings_path), 0.05):
                    pass
        finally:
            holder.stdin.close()
            holder.wait(timeout=60)
        with mpa._Locks(str(self.settings_path), 0.05):
            pass
        self.assertEqual(self.leftovers(), [])

    def test_release_leaves_no_lock_candidate_or_released_folder(self):
        renames = []
        real = mpa.os.rename

        def rename(src, dst):
            renames.append((str(src), str(dst)))
            real(src, dst)

        mpa.os.rename = rename
        try:
            with mpa._Locks(str(self.settings_path), 0.05) as locks:
                token = locks.token
                self.assertEqual(json.loads((self.lock / "owner.json").read_text())["token"], token)
        finally:
            mpa.os.rename = real
        self.assertEqual(renames, [("%s.candidate-%s" % (self.lock, token), str(self.lock)),
                                   (str(self.lock), "%s.released-%s" % (self.lock, token))])
        self.assertEqual(self.leftovers(), [])

    def test_python_killed_while_taking_the_lease_does_not_block_pi(self):
        script = ("import os, sys; sys.path.insert(0, %r); import model_plan_apply as m\n"
                  "real = m.os.open\n"
                  "def die(path, *a, **kw):\n"
                  "    if str(path).endswith('owner.json'): os._exit(9)\n"
                  "    return real(path, *a, **kw)\n"
                  "m.os.open = die\n"
                  "m._Locks(%r, 0.05).__enter__()\n" % (str(base.PLAN_HOOKS), str(self.settings_path)))
        self.assertEqual(subprocess.run([sys.executable, "-c", script], timeout=60).returncode, 9)
        self.assertFalse(self.lock.exists())
        self.assertEqual(self.pi_try(), {"took": True})

    def test_dead_python_owner_is_reclaimed_by_pi(self):
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        locks = mpa._Locks(str(self.settings_path), 0.05)
        real_pid = mpa.os.getpid
        mpa.os.getpid = lambda: proc.pid
        try:
            locks._take(locks.lease, True)
        finally:
            mpa.os.getpid = real_pid
        self.assertEqual(json.loads((self.lock / "owner.json").read_text())["pid"], proc.pid)
        self.assertEqual(self.pi_try(), {"took": True})

    def test_dead_pi_owner_is_reclaimed_by_python(self):
        holder = self.pi("hold", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.assertTrue(json.loads(holder.stdout.readline())["held"])
        holder.kill()
        holder.wait(timeout=60)
        self.assertTrue(self.lock.is_dir())
        with mpa._Locks(str(self.settings_path), 0.05):
            pass
        self.assertFalse(self.lock.exists())


if __name__ == "__main__":
    unittest.main()
