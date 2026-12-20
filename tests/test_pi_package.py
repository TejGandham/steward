"""Tests for the root package.json that `pi install` reads.

The root package is a repo-level file: no plugin's tests may read it, so its
checks live here. Every path in its pi field must exist, it must carry the
pi-package keyword, and no orchestrating skill may ship to pi.
"""

import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Plugins whose skills/ folder pi must not load: the first has its own pi/skills,
# the others do not run on pi.
SKILLS_NOT_FOR_PI = {"steward-delegation", "steward-orchestration", "steward-pack-gate"}


class PiPackageManifestTests(unittest.TestCase):
    def setUp(self):
        with open(REPO_ROOT / "package.json", encoding="utf-8") as f:
            self.pkg = json.load(f)

    def test_manifest_paths_exist(self):
        pi = self.pkg["pi"]
        for rel in pi["extensions"] + pi["skills"] + pi["subagents"]["agents"]:
            self.assertTrue((REPO_ROOT / rel).exists(), rel)

    def test_pi_package_keyword(self):
        self.assertIn("pi-package", self.pkg["keywords"])

    def test_orchestrating_skill_not_shipped_to_pi(self):
        for rel in self.pkg["pi"]["skills"]:
            root = REPO_ROOT / rel
            self.assertFalse(list(root.rglob("orchestrating*")), rel)
            for skill in root.rglob("SKILL.md"):
                self.assertNotRegex(skill.read_text(encoding="utf-8"), r"(?m)^name: orchestrat", skill)

    def test_every_plugin_with_pi_skills_is_listed(self):
        found = [*REPO_ROOT.glob("plugins/*/pi/skills"),
                 *(p for p in REPO_ROOT.glob("plugins/*/skills") if p.parent.name not in SKILLS_NOT_FOR_PI)]
        self.assertEqual(sorted(self.pkg["pi"]["skills"]),
                         sorted("./" + str(p.relative_to(REPO_ROOT)) for p in found))


if __name__ == "__main__":
    unittest.main()
