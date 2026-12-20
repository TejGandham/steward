"""The plugin around the script: manifests, skill and README."""

import json
import re
import unittest

from helpers import PLUGIN_ROOT, SCRIPT

MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".github/plugin/plugin.json")
SKILL = PLUGIN_ROOT / "skills" / "kaizen" / "SKILL.md"


class PluginTests(unittest.TestCase):
    def test_manifests(self):
        loaded = {name: json.loads((PLUGIN_ROOT / name).read_text(encoding="utf-8")) for name in MANIFESTS}
        for name, data in loaded.items():
            with self.subTest(name):
                self.assertEqual((data["name"], data["version"]), ("steward-kaizen", "1.0.0"))
                self.assertEqual(data["description"], loaded[MANIFESTS[0]]["description"])
                self.assertNotIn("hooks", data)
        codex = loaded[".codex-plugin/plugin.json"]
        self.assertEqual(loaded[".github/plugin/plugin.json"]["skills"], ["skills/"])
        for path in (codex["skills"], codex["interface"]["logo"], codex["interface"]["composerIcon"]):
            self.assertTrue((PLUGIN_ROOT / path).exists(), path)

    def test_skill_names_the_script_relative_to_its_folder(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertRegex(text, r"\A---\nname: kaizen\ndescription: \S[^\n]{,1023}\n---\n")
        self.assertIn("`scripts/kaizen.py` in this skill's folder", text)
        self.assertEqual(SCRIPT, SKILL.parent / "scripts" / "kaizen.py")
        self.assertNotRegex(text, r"\$\{|\$[A-Z]|/home/|~/")

    def test_skill_shows_every_command_of_the_script(self):
        commands = re.findall(r'add_parser\("(\w+)"', SCRIPT.read_text(encoding="utf-8"))
        self.assertEqual(sorted(commands), ["add", "check", "start"])
        shown = re.findall(r"scripts/kaizen\.py (\w+)", SKILL.read_text(encoding="utf-8"))
        self.assertEqual(sorted(shown), sorted(commands))


if __name__ == "__main__":
    unittest.main()
