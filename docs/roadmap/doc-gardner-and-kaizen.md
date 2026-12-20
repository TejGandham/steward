# Design: steward-doc-gardner and steward-kaizen

Status: the operator asked for both ports on 2026-12-20. The design follows `stack-packs.md`: separate plugins, no path from one plugin into another, no assumption that a repo uses git.

## Intent

- **doc-gardner** corrects documentation that no longer matches the code. It never rewrites a dated record of what was true on a given day.
- **kaizen** turns repeated `PACK-OVERRIDE(<id>): <reason>` markers into better stack packs. It never loosens a rule; it proposes that to the operator.

## Shape

| | `steward-doc-gardner` | `steward-kaizen` |
|-|-|-|
| Skill | `doc-gardner` | `kaizen` |
| Who does the work | A fresh subagent that gets `references/gardner.md` as its instructions; the main thread when the harness has none | The main thread. The input is a short list |
| Script | `scripts/doc_gardner.py` | `scripts/kaizen.py` |
| Writes | Living docs | New rules in the repo's own packs |
| Harnesses | Claude Code, Codex, GitHub Copilot, pi | the same |

- One text serves every harness, so there are no agent files per harness. `steward-delegation`, when installed, picks the model.
- Both run when someone asks, or when a repo's `AGENTS.md` asks for it. There is no hook and no on/off file.
- Both leave their edits in the working tree. They commit only when asked, and never push.
- The scripts use `python3` (3.9 or later) and its standard library. They write only to a temp folder and, for `restore`, to the file named.

## doc-gardner

### What it corrects

1. **Broken pointer:** a path, symbol, command, flag or config key that no longer exists. Checked in all living docs.
2. **Stale description:** text about changed code that no longer matches it.
3. **Landed promise:** "will", "planned" or "coming soon" for something that exists now. Checked in all living docs.
4. **Speculation or repetition:** a forecast written as a description, or text that repeats another doc. Only in text about changed code.
5. **Gap:** changed behavior, a command, flag, config key or contract that no doc mentions. The smallest text in the best existing doc; a new file only when none fits.

Every correction names its evidence in the code as `file:line`. A claim that cannot be checked by reading is left alone and reported. Accurate text is not restyled.

### What it never edits: records

A record says what was found, decided or planned at a certain time. Later code does not make it wrong, and its evidence cannot be rebuilt from today's code.

| Record | How it is recognised |
|-|-|
| A file with a date in its name or in a folder above it | script |
| Changelogs, release notes, and files in folders named `adr`, `decisions`, `research`, `postmortems`, `incidents` or `archive` | script |
| A file whose first 20 lines carry a dated line such as `Date:`, `Filed`, `Verified` or `Measured` | script |
| A file that the repo lists in `.steward/doc-gardner.json` under `records`; `!` takes a file out again | script |
| A dated passage in a living doc, such as "Verified on 2026-10-31: ..." | the gardner; the script reports every dated line that disappeared |
| A plan, spec or design without a date | the gardner |

When a record could mislead a reader, the gardner leaves it and puts the current fact in a living doc. The report lists it under "Records overtaken".

### The run

1. `doc_gardner.py start <root>` copies the docs to a temp folder and prints the living docs, the records with the reason for each, and the run's id.
2. The gardner gets the repo, the changed files or "the whole repo", and that list. It corrects, then reads its own edits again. At most three passes.
3. `doc_gardner.py check <run>` compares. It fails when a record changed or a dated line disappeared, and lists every other file that changed since the start.
4. The gardner puts back its own edit with `doc_gardner.py restore <run> <file>`. The script never restores by itself, because the edit may be the operator's.
5. The report has one line per correction: file, kind, what it said, what it says, evidence. Then what was left, and why.

## kaizen

### The evidence

`kaizen.py overrides <root>` counts the markers, so the agent does not have to.

- It reads tracked and new files when the folder is a git repo, and walks the folder otherwise. It also reads commit messages, because formats without comments carry the marker there.
- It skips prose files, the packs themselves, and markers whose id is not `<prefix>.<n>`: those explain the marker.
- The same marker with the same neighbouring lines in several files is one occurrence, because generated copies would otherwise count more than once.
- Each occurrence gets the commit that added it. Without git the output says that the change is unknown.
- A marker for a rule that no pack has is listed apart.

A reason counts as repeated when at least two occurrences from at least two commits share it. Without git, two files count. One occurrence is listed as a candidate and nothing more. With no markers the skill says so and stops.

### What a repeated reason means

| It shows that | kaizen |
|-|-|
| The code should follow the rule | Lists the places to fix |
| The rule is unclear, or a case is missing | Adds a rule beside it when the repo owns the pack. Otherwise proposes the text to the pack's owner |
| The rule asks too much here | Proposes: the rule to retire, the narrower rule with a new id, and what that would let through. For a pack from a plugin, a sentence for `AGENTS.md`, because repo conventions outrank packs |

The operator can also hand it a lesson directly. It then drafts the rule, and lists the places in the repo that the rule would flag today.

### What it may write

- Only added rules, only in packs that the repo holds (`*-stack-pack/SKILL.md`), and the same text in every copy of that pack.
- `kaizen.py start <root>` copies the repo's packs to a temp folder. `kaizen.py check <run>` fails when an existing rule line changed or went away, when an id was used before, when a pack breaks the contract in `stack-packs.md`, or when copies of a pack differ. It compares text and does not judge whether a change tightens or loosens, because no text comparison can.
- A new pack only when the operator asks for one.

## Left behind from hatch

- doc-gardner: the on/off switch, the `focus` note, the delivery commit, and moving files out of a `superpowers/` folder.
- kaizen: the switch, seeding, stamps, the hash ledger, `extends` and `exclude_rules`, and delivery attribution.

## Not covered

- Neither proves that its judgement is right. The operator reviews the diff.
- doc-gardner does not run the code, and does not read docs outside the repo.
- kaizen does not read the reviews that `steward-pack-gate` recorded, because plugins do not read each other's files.

## Tests

- Unit tests for both scripts, with and without git.
- doc-gardner: the passage from hatch's bug report, a dated research note whose "not yet" has landed, stays byte for byte, and the living doc beside it is corrected.
- kaizen: the five cases from hatch's findings: placeholder ids, prose files, generated copies, wrong attribution, and a weakened rule text.
- Both skills in real sessions on all four harnesses.
