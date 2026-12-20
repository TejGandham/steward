"""The plugin around the script: manifests, skill, gardner instructions and README."""

import json
import os
import re
import shutil
import subprocess
import sys
import unittest

from helpers import PLUGIN_ROOT, SKILL_DIR, GardnerTestCase

NAME = "steward-doc-gardner"
MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".github/plugin/plugin.json")


def text(path):
    return path.read_text(encoding="utf-8")


def load(name):
    return json.loads(text(PLUGIN_ROOT / name))


class ManifestTests(unittest.TestCase):
    def test_name_version_and_owner(self):
        for name in MANIFESTS:
            with self.subTest(name):
                data = load(name)
                self.assertEqual((data["name"], data["version"]), (NAME, "1.0.0"))
                self.assertEqual(data["description"], load(MANIFESTS[0])["description"])
                self.assertEqual(data["author"], {"name": "Engen Inc.", "url": "https://engen.tech"})
                self.assertEqual(data["license"], "UNLICENSED")

    def test_paths_exist(self):
        codex = load(".codex-plugin/plugin.json")
        for path in (codex["skills"], codex["interface"]["logo"], codex["interface"]["composerIcon"],
                     *load(".github/plugin/plugin.json")["skills"]):
            self.assertTrue((PLUGIN_ROOT / path).exists(), path)


class SkillTests(GardnerTestCase):
    def test_skill(self):
        skill = text(SKILL_DIR / "SKILL.md")
        name, description = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", skill).groups()
        self.assertEqual(name, SKILL_DIR.name)
        self.assertLess(len(description), 300)
        self.assertNotIn("${", skill)
        for path in re.findall(r"`((?:scripts|references)/[\w./]+)`", skill):
            self.assertTrue((SKILL_DIR / path).is_file(), path)

    def test_the_texts_quote_what_the_script_prints(self):
        self.write("README.md")
        self.start("--changed", "gone.py")
        self.assertIn("not on disk", text(SKILL_DIR / "references/gardner.md"))
        self.assertEqual(self.listed("Changed files"), ["gone.py  not on disk"])
        self.apply()
        self.assertIn("`doc-gardner run`", text(SKILL_DIR / "SKILL.md"))
        self.assertTrue(self.out.startswith("doc-gardner run "))

    def test_the_example_config_in_the_readme(self):
        (example,) = re.findall(r"```json\n(.*?)```", text(PLUGIN_ROOT / "README.md"), re.S)
        self.write(".steward/doc-gardner.json", example)
        for name in ("docs/roadmap/a.md", "docs/benchmarks/a.md", "docs/generated/a.md"):
            self.write(name)
        self.start()
        self.assertEqual([self.names(t) for t in ("Living docs", "Records", "Left out")],
                         [["docs/roadmap/a.md"], ["docs/benchmarks/a.md"], ["docs/generated/a.md"]])

    def test_the_skill_folder_works_when_copied_alone(self):
        self.write("a.md")
        copy = self.tmp + "/a copy/doc-gardner"
        shutil.copytree(SKILL_DIR, copy, ignore=shutil.ignore_patterns("__pycache__"))
        done = subprocess.run([sys.executable, copy + "/scripts/doc_gardner.py", "start", self.root],
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(os.listdir(copy + "/scripts"), ["doc_gardner.py"])

    def test_wording(self):
        banned = re.compile("|".join(("load[- ]?bear" + "ing", "fenc" + "ing", "earned its" + " keep", "foot" + "gun",
                                      "blast" + " radius", r"\|-{2,}", "[\u2500-\u257f]")), re.I)
        for path in PLUGIN_ROOT.rglob("*"):
            if path.suffix in (".md", ".json", ".py") and "tests" not in path.parts:
                with self.subTest(path.name):
                    self.assertIsNone(banned.search(text(path)))


if __name__ == "__main__":
    unittest.main()
