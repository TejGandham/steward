"""Every skill in a domain plugin (plugins/*-dojo) keeps the pack
contract in docs/roadmap/stack-packs.md, section "The pack contract".

check_domains() returns one line per fault, so the same code judges the real
plugins and the planted faults below."""

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGINS_DIR = REPO_ROOT / "plugins"

PACK_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*-stack-pack")
MENTION = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*-stack-pack(?![a-z0-9-])")
RULE_LINE = re.compile(r"- \[ \] ([a-z][a-z0-9]*)\.([1-9][0-9]*) — \S.*")
RETIRED_LINE = re.compile(r"([a-z][a-z0-9]*)\.([1-9][0-9]*) (\S+)")
REFERENCE = re.compile(r"references/[A-Za-z0-9_./-]*[A-Za-z0-9_-]")
GATING_WORDS = re.compile(r"\b(?:advisory|enforc\w*|gat(?:e|es|ed|ing))\b", re.I)
REQUIRED_SECTIONS = ("Applies when", "Review checklist")
MAX_BYTES = 3500
MAX_DESCRIPTION = 1024
ALLOWED_ENTRIES = {".claude-plugin", ".codex-plugin", ".github", "README.md",
                   "assets", "retired-rules.txt", "skills"}


def frontmatter(text):
    """The frontmatter as a dict of plain one-line values, and the body."""
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        return None, text
    fields = {}
    for line in match.group(1).split("\n"):
        key, _, value = line.partition(": ")
        fields[key] = value
    return fields, text[match.end():]


def sections(body):
    """[(heading, text)] of every `## ` section."""
    parts = re.split(r"(?m)^## (.+)$", body)
    return list(zip(parts[1::2], parts[2::2]))


def check_pack(folder, domain_packs):
    """(faults, prefix or None, rule ids) of one pack folder."""
    faults, ids, prefixes = [], [], []
    name = folder.name
    if not PACK_NAME.fullmatch(name):
        faults.append(f"{name}: folder name is not <topic>-stack-pack")
    path = folder / "SKILL.md"
    if not path.is_file():
        return faults + [f"{name}: no SKILL.md"], None, ids
    raw = path.read_bytes()
    if len(raw) >= MAX_BYTES:
        faults.append(f"{name}: SKILL.md has {len(raw)} bytes, the limit is {MAX_BYTES}")
    text = raw.decode("utf-8")
    fields, body = frontmatter(text)
    if fields is None:
        return faults + [f"{name}: no frontmatter"], None, ids
    if set(fields) != {"name", "description"}:
        faults.append(f"{name}: frontmatter keys are {sorted(fields)}, want name and description")
    if fields.get("name") != name:
        faults.append(f"{name}: frontmatter name is {fields.get('name')!r}")
    description = fields.get("description", "")
    if not re.search(r"\bUse (?:when|for)\b", description):
        faults.append(f"{name}: description does not say when to use the pack")
    if len(description) > MAX_DESCRIPTION:
        faults.append(f"{name}: description is over {MAX_DESCRIPTION} characters")
    if ": " in description or " #" in description or description[:1] in "\"'[{>|*&!%@`":
        faults.append(f"{name}: description is not a plain YAML value")
    found = sections(body)
    headings = [h for h, _ in found]
    for heading in REQUIRED_SECTIONS:
        if headings.count(heading) != 1:
            faults.append(f"{name}: {headings.count(heading)} sections named {heading!r}, want 1")
    for heading, content in found:
        if heading == "Applies when" and not content.strip():
            faults.append(f"{name}: 'Applies when' is empty")
        if heading != "Review checklist":
            continue
        for line in filter(str.strip, content.split("\n")):
            rule = RULE_LINE.fullmatch(line)
            if not rule:
                faults.append(f"{name}: not a checklist line: {line!r}")
                continue
            prefixes.append(rule.group(1))
            ids.append(f"{rule.group(1)}.{rule.group(2)}")
    if not ids:
        faults.append(f"{name}: no rule in the checklist")
    if len(set(prefixes)) > 1:
        faults.append(f"{name}: more than one prefix: {sorted(set(prefixes))}")
    for rule_id in sorted({i for i in ids if ids.count(i) > 1}):
        faults.append(f"{name}: {rule_id} is used twice")
    for word in sorted(set(GATING_WORDS.findall(text))):
        faults.append(f"{name}: says whether it gates ({word!r})")
    for other in sorted(set(MENTION.findall(text)) - domain_packs):
        faults.append(f"{name}: names {other}, which this plugin does not have")
    named = set(REFERENCE.findall(text))
    for rel in sorted(named):
        if not (folder / rel).is_file():
            faults.append(f"{name}: {rel} does not exist")
    for extra in sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()):
        if extra != "SKILL.md" and extra not in named:
            faults.append(f"{name}: SKILL.md does not name {extra}")
    return faults, (prefixes[0] if prefixes else None), ids


def check_manifests(domain):
    faults = []
    for rel, want in ((".claude-plugin/plugin.json", None),
                      (".codex-plugin/plugin.json", "./skills/"),
                      (".github/plugin/plugin.json", ["skills/"])):
        path = domain / rel
        if not path.is_file():
            faults.append(f"{domain.name}: no {rel}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("name") != domain.name:
            faults.append(f"{domain.name}: {rel} name is {data.get('name')!r}")
        if data.get("skills") != want:
            faults.append(f"{domain.name}: {rel} skills is {data.get('skills')!r}, want {want!r}")
        if rel.startswith(".codex") and not data.get("interface", {}).get("category"):
            faults.append(f"{domain.name}: {rel} has no interface.category")
        for key in ("hooks", "agents", "commands", "mcpServers"):
            if key in data:
                faults.append(f"{domain.name}: {rel} has {key}; a domain plugin holds skills only")
    return faults


def check_domains(plugins_dir):
    """Every fault in every domain plugin under plugins_dir."""
    faults, names, owners, live = [], {}, {}, set()
    domains = sorted(p for p in Path(plugins_dir).glob("*-dojo") if p.is_dir())
    retired = []
    for domain in domains:
        faults += check_manifests(domain)
        for entry in sorted(p.name for p in domain.iterdir()):
            if entry not in ALLOWED_ENTRIES:
                faults.append(f"{domain.name}: {entry} does not belong in a domain plugin")
        packs = sorted(p for p in (domain / "skills").glob("*") if p.is_dir())
        if not packs:
            faults.append(f"{domain.name}: no packs")
        for pack in packs:
            found, prefix, ids = check_pack(pack, {p.name for p in packs})
            faults += found
            if pack.name in names:
                faults.append(f"{pack.name}: also in {names[pack.name]}")
            names[pack.name] = domain.name
            if prefix in owners:
                faults.append(f"{pack.name}: prefix {prefix} belongs to {owners[prefix]}")
            elif prefix:
                owners[prefix] = pack.name
            live.update(ids)
        listed = domain / "retired-rules.txt"
        if not listed.is_file():
            faults.append(f"{domain.name}: no retired-rules.txt")
            continue
        for line in listed.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            entry = RETIRED_LINE.fullmatch(line)
            if not entry:
                faults.append(f"{domain.name}: not a retired-rules line: {line!r}")
                continue
            retired.append((f"{entry.group(1)}.{entry.group(2)}", entry.group(1), entry.group(3)))
    for rule_id, prefix, pack in retired:
        if rule_id in live:
            faults.append(f"{rule_id}: retired, but a pack uses it")
        if owners.get(prefix, pack) != pack:
            faults.append(f"{owners[prefix]}: prefix {prefix} belongs to {pack}")
    return faults


class ShippedPackTests(unittest.TestCase):
    def test_every_domain_plugin_keeps_the_contract(self):
        self.assertTrue(list(PLUGINS_DIR.glob("*-dojo")), "no domain plugin")
        self.assertEqual(check_domains(PLUGINS_DIR), [])


GOOD_PACK = """---
name: {name}
description: Rules for tests. Use when writing tests.
---
## Applies when
The work changes tests.

## Review checklist
- [ ] {prefix}.1 — First rule.
- [ ] {prefix}.2 — Second rule.
"""


class ContractCheckTests(unittest.TestCase):
    """Each test plants one fault in a good domain plugin."""

    def setUp(self):
        self.plugins = Path(tempfile.mkdtemp(prefix="stack-packs-test-"))
        self.addCleanup(shutil.rmtree, self.plugins, ignore_errors=True)
        self.domain("a-dojo")
        self.one = self.pack("a-dojo", "one-stack-pack", "one")
        self.two = self.pack("a-dojo", "two-stack-pack", "two")

    def domain(self, name):
        root = self.plugins / name
        for rel, extra in ((".claude-plugin", {}),
                           (".codex-plugin", {"skills": "./skills/", "interface": {"category": "x"}}),
                           (".github/plugin", {"skills": ["skills/"]})):
            (root / rel).mkdir(parents=True)
            (root / rel / "plugin.json").write_text(json.dumps(dict(extra, name=name)), encoding="utf-8")
        (root / "retired-rules.txt").write_text("# none\n", encoding="utf-8")
        return root

    def pack(self, domain, name, prefix):
        folder = self.plugins / domain / "skills" / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(GOOD_PACK.format(name=name, prefix=prefix), encoding="utf-8")
        return folder / "SKILL.md"

    def change(self, old, new):
        text = self.one.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, old)
        self.one.write_text(text.replace(old, new), encoding="utf-8")

    def assert_fault(self, fragment):
        faults = check_domains(self.plugins)
        self.assertTrue([f for f in faults if fragment in f], (fragment, faults))

    def test_good_packs_have_no_fault(self):
        self.assertEqual(check_domains(self.plugins), [])

    def test_name_in_two_domains(self):
        self.domain("b-dojo")
        self.pack("b-dojo", "one-stack-pack", "uno")
        self.assert_fault("one-stack-pack: also in a-dojo")

    def test_prefix_of_another_pack(self):
        self.change("one.1 —", "two.1 —")
        self.change("one.2 —", "two.2 —")
        self.assert_fault("prefix two belongs to one-stack-pack")

    def test_prefix_that_a_removed_pack_owned(self):
        (self.plugins / "a-dojo/retired-rules.txt").write_text("one.9 old-stack-pack\n", encoding="utf-8")
        self.assert_fault("one-stack-pack: prefix one belongs to old-stack-pack")

    def test_retired_id_in_use(self):
        (self.plugins / "a-dojo/retired-rules.txt").write_text("one.2 one-stack-pack\n", encoding="utf-8")
        self.assert_fault("one.2: retired, but a pack uses it")

    def test_bad_retired_line(self):
        (self.plugins / "a-dojo/retired-rules.txt").write_text("one.2\n", encoding="utf-8")
        self.assert_fault("not a retired-rules line")

    def test_missing_sections(self):
        self.change("## Applies when", "## When")
        self.assert_fault("0 sections named 'Applies when'")

    def test_checklist_lines(self):
        for bad in ("- [x] one.1 — First rule.", "- [ ] one.1 - First rule.", "- [ ] One.1 — First rule.",
                    "- [ ] one.01 — First rule.", "- [ ] one.1 —", "First rule."):
            with self.subTest(line=bad):
                self.one.write_text(GOOD_PACK.format(name="one-stack-pack", prefix="one").replace(
                    "- [ ] one.1 — First rule.", bad), encoding="utf-8")
                self.assert_fault("not a checklist line")

    def test_id_used_twice(self):
        self.change("one.2 —", "one.1 —")
        self.assert_fault("one.1 is used twice")

    def test_two_prefixes_in_one_pack(self):
        self.change("one.2 —", "uno.2 —")
        self.assert_fault("more than one prefix")

    def test_frontmatter(self):
        self.change("name: one-stack-pack", "name: other")
        self.assert_fault("frontmatter name is 'other'")

    def test_extra_frontmatter_key(self):
        self.change("name: one-stack-pack", "name: one-stack-pack\nalways: true")
        self.assert_fault("frontmatter keys are")

    def test_description_without_a_trigger(self):
        self.change(" Use when writing tests.", "")
        self.assert_fault("does not say when")

    def test_description_that_yaml_reads_as_a_map(self):
        self.change("Rules for tests.", "Rules: tests.")
        self.assert_fault("not a plain YAML value")

    def test_size(self):
        self.change("The work changes tests.", "x" * MAX_BYTES)
        self.assert_fault("the limit is 3500")

    def test_word_that_says_it_gates(self):
        self.change("## Review checklist", "Enforced.\n\n## Review checklist")
        self.assert_fault("says whether it gates")

    def test_missing_and_unnamed_reference(self):
        self.change("The work changes tests.", "See `references/a.md`.")
        (self.one.parent / "references").mkdir()
        (self.one.parent / "references/b.md").write_text("b\n", encoding="utf-8")
        self.assert_fault("references/a.md does not exist")
        self.assert_fault("does not name references/b.md")

    def test_pack_of_another_domain(self):
        self.change("The work changes tests.", "See `far-stack-pack`.")
        self.assert_fault("names far-stack-pack")

    def test_domain_plugin_with_a_hook_folder_and_bad_manifest(self):
        root = self.plugins / "a-dojo"
        (root / "hooks").mkdir()
        (root / ".codex-plugin/plugin.json").write_text('{"name": "a-dojo"}', encoding="utf-8")
        self.assert_fault("hooks does not belong")
        self.assert_fault("skills is None, want './skills/'")
        self.assert_fault("no interface.category")


if __name__ == "__main__":
    unittest.main()
