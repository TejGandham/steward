"""The plugin around the script: manifests, hook files, skill and README."""

import json
import re
import shlex
import shutil
import subprocess
import unittest

from helpers import PLUGIN_ROOT, GateTestCase

NAME = "steward-pack-gate"
MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".github/plugin/plugin.json")
HOOK_FILES = {"claude": ("hooks/hooks.json", "${CLAUDE_PLUGIN_ROOT}"),
              "codex": ("codex/hooks.json", "${PLUGIN_ROOT}"),
              "copilot": ("copilot/hooks.json", "${PLUGIN_ROOT}")}
MATCHERS = {"claude": "^(Bash|Edit|Write|MultiEdit|NotebookEdit)$", "codex": "^(Bash|apply_patch)$",
            "copilot": "^(Bash|Edit|Write|MultiEdit|NotebookEdit)$"}


def load(name):
    return json.loads((PLUGIN_ROOT / name).read_text(encoding="utf-8"))


def text_files():
    for path in PLUGIN_ROOT.rglob("*"):
        if path.is_file() and path.suffix in (".md", ".json", ".py") and "tests" not in path.parts:
            yield path, path.read_text(encoding="utf-8")


class ManifestTests(unittest.TestCase):
    def test_name_version_and_owner(self):
        for name in MANIFESTS:
            with self.subTest(name):
                data = load(name)
                self.assertEqual((data["name"], data["version"]), (NAME, "1.2.0"))
                self.assertEqual(data["author"], {"name": "Engen Inc.", "url": "https://engen.tech"})
                self.assertEqual(data["license"], "UNLICENSED")
                self.assertNotIn("dependencies", data)
        self.assertEqual(load(MANIFESTS[0])["homepage"], "https://engen.tech")

    def test_codex_paths_and_branding(self):
        data = load(".codex-plugin/plugin.json")
        self.assertEqual((data["skills"], data["hooks"]), ("./skills/", "./codex/hooks.json"))
        interface = data["interface"]
        self.assertEqual((interface["brandColor"], interface["category"]), ("#B7364A", "Productivity"))
        for path in (data["skills"], data["hooks"], interface["logo"], interface["composerIcon"]):
            self.assertTrue((PLUGIN_ROOT / path).exists(), path)

    def test_copilot_and_pi_paths(self) -> None:
        data = load(".github/plugin/plugin.json")
        self.assertEqual((data["skills"], data["hooks"]), (["skills/"], "copilot/hooks.json"))
        for path in ("skills", "copilot/hooks.json", "pi/extensions/steward-pack-gate/index.ts"):
            self.assertTrue((PLUGIN_ROOT / path).exists(), path)
        self.assertFalse((PLUGIN_ROOT / "package.json").exists())


class HookFileTests(GateTestCase):
    def test_events_matchers_and_timeouts(self):
        for harness, (name, root) in HOOK_FILES.items():
            hooks = load(name)["hooks"]
            self.assertEqual(sorted(hooks), ["PreToolUse", "SessionStart", "Stop"])
            for event, mode in (("SessionStart", "session-start"), ("PreToolUse", "pre-tool"), ("Stop", "stop")):
                with self.subTest(harness=harness, event=event):
                    (group,) = hooks[event]
                    self.assertEqual(group.get("matcher"), MATCHERS[harness] if mode == "pre-tool" else None)
                    self.assertEqual(group["hooks"], [{
                        "type": "command",
                        "command": 'python3 "%s/hooks/pack_gate.py" %s %s' % (root, harness, mode),
                        "timeout": 30}])

    def test_the_plugin_works_when_its_folder_is_copied_alone(self):
        copy = self.tmp + "/a copy/plugin"
        shutil.copytree(PLUGIN_ROOT, copy, ignore=shutil.ignore_patterns("tests", "__pycache__"))
        for harness, (name, root) in HOOK_FILES.items():
            r = self.repo(harness)
            hooks = load(name)["hooks"]

            def run(event, **fields):
                line = hooks[event][0]["hooks"][0]["command"].replace(root, copy)
                payload = {"cwd": r, "session_id": harness, "source": "startup", **fields}
                done = subprocess.run(shlex.split(line), input=json.dumps(payload).encode(), env=self.env,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual((done.returncode, done.stderr), (0, b""))
                return done.stdout.decode()

            self.assertEqual(run("SessionStart"), "")
            self.write(r, "app.py", "a = '%s'\n" % harness)
            push = {"tool_name": "Bash", "tool_input": {"command": "git push"}}
            self.assertIn('"deny"', run("PreToolUse", **push))
            self.message = json.loads(run("Stop", stop_hook_active=False))["reason"]
            (accept,) = self.printed("accept")
            self.assertEqual(self.shell(accept.replace("<reason>", "why")).returncode, 0)
            self.assertEqual(run("Stop", stop_hook_active=False), "")


class TextTests(unittest.TestCase):
    def test_skill(self):
        text = (PLUGIN_ROOT / "skills/pack-review/SKILL.md").read_text(encoding="utf-8")
        name, description = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text).groups()
        self.assertEqual(name, "pack-review")
        self.assertLess(len(description), 300)
        for word in ("${CLAUDE_PLUGIN_ROOT}/hooks/pack_gate.py", "../../hooks/pack_gate.py",
                     "pause", "accept", "override", "n/a", "miss"):
            self.assertIn(word, text)
        self.assertTrue((PLUGIN_ROOT / "skills/pack-review" / "../../hooks/pack_gate.py").exists())
        self.assertEqual(set(re.findall(r"[\w<>-]*-stack-pack\b", text)) - {"-stack-pack", "<topic>-stack-pack"}, set())

    def test_the_example_gate_file_is_valid(self):
        readme = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
        (example,) = re.findall(r"```json\n(.*?)```", readme, re.S)
        case = GateTestCase()
        case.setUp()
        try:
            r = case.repo()
            case.write(r, ".steward/pack-gate.json", example)
            case.hook(r, "session-start")
            case.assertEqual(case.stop(r), "ok")
            case.write(r, "app.py", "a = 2\n")
            case.assertEqual(case.stop(r), "block")
        finally:
            case.doCleanups()

    def test_wording(self):
        banned = re.compile("|".join(("load[- ]?bear" + "ing", "fenc" + "ing", "earned its" + " keep", "foot" + "gun",
                                      "blast" + " radius", r"\|-{2,}", "[\u2500-\u257f]")), re.I)
        for path, text in text_files():
            with self.subTest(path.name):
                self.assertIsNone(banned.search(text))


if __name__ == "__main__":
    unittest.main()
