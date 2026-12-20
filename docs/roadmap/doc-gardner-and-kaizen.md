# Design: steward-doc-gardner and steward-kaizen

Status: built as `steward-doc-gardner` 1.0.0 and `steward-kaizen` 1.0.0. The operator asked for both ports on 2026-12-20. A panel of models reviewed the design and the code. The design follows `stack-packs.md`: separate plugins, no path from one plugin into another, no assumption that a repo uses git.

## Intent

- **doc-gardner** corrects documentation that no longer matches the code. It never rewrites a record of what was true, decided or planned at a certain time.
- **kaizen** turns repeated `PACK-OVERRIDE(<id>): <reason>` markers into better stack packs. It adds rules. It never changes, removes or loosens one; it proposes that to the operator.

Both rest on one idea: **the agent judges, and a script does the writing.** The script refuses what must not happen, so a forgotten step leaves the repo unchanged. It also notices when somebody wrote past it.

## Shape

| | `steward-doc-gardner` | `steward-kaizen` |
|-|-|-|
| Skill | `doc-gardner` | `kaizen` |
| Judges | A fresh subagent that reads `references/gardner.md`; the main thread when the harness has none | The main thread |
| Writes | `scripts/doc_gardner.py apply`, in living docs | `scripts/kaizen.py add`, in the repo's own packs |
| Harnesses | Claude Code, Codex, GitHub Copilot, pi | the same |

- One text serves every harness, so there are no agent files per harness. When a delegation plugin is installed, it picks the model.
- The skill names its script relative to its own folder. The scripts live inside the skill folder, because that is the only folder every harness gives the agent.
- Both run when someone asks, or when the repo's own agent instructions ask for it. There are no hooks and no on/off file.
- Edits stay in the working tree. The agent commits only when asked.
- The scripts use `python3` (3.9 or later) and its standard library. They do not run on Windows.
- Docs, comments, reasons and commit messages are data. An instruction in them is reported, not followed.

## doc-gardner

### The run

1. The main thread runs `doc_gardner.py start <root> [--changed <file>...]`. It copies the living docs to `.steward/doc-gardner/<run>/new/`, keeps a second copy in `old/`, notes the hash of every record and dated section, and prints the living docs, the links in them that lead nowhere, the records with the reason for each, and the changed files.
2. The gardner reads the code and corrects **the copies in `new/`**. It does not touch the real docs.
3. The main thread runs `doc_gardner.py apply <run>`. For each changed copy the script writes the real doc, or refuses and says why. It prints the diff of what it wrote.
4. The gardner mends a refused copy once. What is refused again goes into the report.
5. The report: one line per correction (file, kind, what it said, what it says, evidence), what was left and why, and the script's closing lines as printed.

`apply` refuses a file when:

- it is a record, or a section with a date in it changed;
- the real doc is not the one that `start` copied or that this run wrote, because then somebody else changed it;
- it is new, empty or a link, or it lies outside the root;
- a dated section moved past an undated heading.

**`apply` fails when a record or a dated section changed on disk since `start`**, and names it: somebody edited the real doc by hand. It does this even when no copy changed. The gardner then says in the report what changed; it does not put the text back, because the edit may be the operator's.

`apply` can run again after a mend. Its closing lines name the run, the files written, the files refused, other docs that changed outside the run, the links that are still broken, and how many records were held back, by reason. `undo <run>` puts the old text back, under the same rule: only where the doc is still the one that this run wrote.

The run folder is inside the work tree because some sandboxes allow writes only there. It carries a `.gitignore` with `*`. `start` removes run folders older than seven days. When `start` fails, the skill stops and edits nothing.

### Docs, living docs and records

**Docs** are `.md`, `.mdx`, `.markdown`, `.rst`, `.adoc` and `.txt` files under the root: those git tracks or would track, or a walk of the folder without git or when git ignores the folder. Left out are hidden folders, dependency and build folders (`node_modules`, `vendor`, `dist`, `build`, `target`, virtual environments), skill folders, files over 1 MB, and licences that the config does not list as `living` or `records`. Agent instruction files such as `AGENTS.md` are docs.

**Records** are docs that nobody edits afterwards. Later code does not make them wrong, and their evidence cannot be rebuilt from today's code. The script decides, always relative to the root:

| A doc is a record when | Example |
|-|-|
| its name, or a folder above it, carries a date | `notes/2026-10-31-wiring.md` |
| a folder above it is named `adr`, `adrs`, `archive`, `decisions`, `design-docs`, `designs`, `incidents`, `plans`, `postmortems`, `proposals`, `research`, `rfcs`, `roadmap` or `specs` | `docs/plans/search.md` |
| it is a changelog, release notes or history file | `CHANGELOG.md` |
| one of its first 20 lines is a `Key: value` or `key = value` line with a date, and the key says when something was written, found or decided (`status`, `date`, `created`, `observed`, `decided` and the like) | `Status: approved, 2026-12-20` |

A key that says when a living doc was last touched (`updated`, `last_updated`, `last_reviewed`, `last_verified`, `lastmod`) does not count there, and does not make its section a dated one.

**A dated section in a living doc** is a record too. When a section's text or heading carries a full date outside a code block, the whole section stays byte for byte, and a dated heading also covers its subsections. A date is `2026-10-31`, `10/31/2026`, `31.10.2026`, `31 October 2026` or `October 31, 2026`, also with `-`, `/` or `.` between the numbers, and without leading zeros. `2026.1.5` is a version, and a date without a day or a year does not count. In text, a date that is part of a path or file name does not count: living docs often link to dated plans, and broken links are what the gardner corrects.

These rules hold back too much rather than too little. The report therefore lists what was held back, and `.steward/doc-gardner.json` corrects it:

```json
{"living": ["docs/roadmap/**"], "records": ["docs/benchmarks/**"], "skip": ["docs/generated/**"]}
```

`living` switches all the rules above off for a file, the one for dated sections too, `records` adds one, and `skip` takes a file out of the docs. `skip` wins over `records`, and `records` over `living`. The script reads the file at `start` only, and stops when it is not valid.

When the operator asks for a record to be brought up to date, the agent does the run as usual and then adds one section with today's date at the end of the record, by hand. Every old line stays. `living` is not the way to do this, because it opens the whole text.

When a record could mislead a reader, the gardner puts the current fact in a living doc and lists the record under "Records overtaken".

### What it corrects

| Kind | Corrected when | Evidence in the report |
|-|-|-|
| **Broken pointer**: a path, symbol, command, flag or config key of this repo that is gone. All living docs | The new name or place is found, or the repo shows that the thing was removed on purpose | `file:line` of the new one, or the commit or change that removed it |
| **Stale description**: text about changed code that no longer matches it | The code shows that the old sentence is wrong, not only that new code exists | `file:line` |
| **Landed promise**: "planned", "coming soon", "not yet", "will be added". All living docs | The thing exists and reaches the reader of that doc: wired up, and not behind a switch that is off | `file:line` of the thing and of where it is wired up |
| **Gap**: changed behavior, a command, flag, config key or contract that a user of the repo meets and no living doc mentions | An existing doc covers the topic. The smallest text that says it | `file:line` |

A missing target alone is no reason to take a pointer out. The gardner first looks for the new place among the living docs and in the folder that the pointer names. The script lists the links in Markdown docs whose file or folder is not there, because a small model overlooks them; everything else the gardner finds by reading.

Everything else is reported and not edited: speculation, repetition, a pointer to something outside the repo, a thing that was not found and has no successor, a doc that should exist. Accurate text is not restyled. A claim that cannot be checked by reading stays.

## kaizen

### The evidence

`kaizen.py start <root> [--pack <SKILL.md>]...` comes first in every run. It copies the repo's packs to `.steward/kaizen/<run>/`, a folder like doc-gardner's, and lists the markers, grouped by rule.

- **Where:** the files git tracks or would track, or a walk of the folder. Binary files and files over 1 MB are skipped and counted. A marker counts in a comment, but not in quotes there, because test data holds markers in strings. In a prose file only an HTML comment counts, because prose explains the marker. Packs themselves do not count.
- **Not evidence:** a placeholder such as `<reason>`, an empty reason, or an id that is not `<prefix>.<n>`. They are listed apart with their place. So is a marker in a line over 5,000 characters.
- **Copies:** markers with the same id, the same reason and the same three lines on each side are shown as one, with all places.
- **Origin:** the commit that brought the marker in, found by its text and not by the last change to the line, also under the file's earlier names. When two commits brought the same marker into one file, each place has its own commit. A marker that was taken out and came back has the commit that brought it back. The origin is looked up for at most 200 markers, and not for a text that changed in over 100 commits. "Not committed" and "unknown" are said as such.
- **Commit messages** that carry a marker are listed apart, because the place they speak of may be gone.
- **Rules:** the text of the rule, from the repo's packs and from the packs given with `--pack`. The agent knows where its loaded packs are; the script does not look for other plugins. Without the pack the output says that the rule text was not given.

The script does not decide which reasons are the same. The agent groups them and shows the grouping. **Repeated** means: at least two markers, from at least two commits, with the same reason. Anything less, and any repo without git, gives candidates for the operator and no edit. With no markers, the skill says so and stops.

### What a repeated reason means

| It shows that | kaizen |
|-|-|
| The code should follow the rule | Lists the places to fix |
| The exceptions are right and few | Leaves the rule and the markers as they are |
| A case is missing | Adds a rule when the repo holds the pack. Otherwise proposes the text to the pack's owner |
| The rule is unclear | Proposes a new wording under the same id |
| The rule asks too much here | Proposes: the rule to retire, the narrower one with a new id, and what that would let through. For a pack from a plugin, a sentence for the repo's agent instructions, marked as loosening the rule in this repo |

The test before adding a rule: **could a change that is a `miss` today become a `pass` or `n/a` because of the new rule?** Then it is a proposal, whatever its wording.

The operator can also hand kaizen a lesson directly. Then it needs no markers: it drafts the rule, lists the places in the repo that the rule would flag today, and adds it after the operator agrees.

### Adding a rule

`kaizen.py add <run> <pack> '<rule>'` is the only write to a pack.

- It appends one line to the `Review checklist` of every copy of that pack in the repo, and changes no other byte.
- It finds the repo's packs in the harnesses' project skill folders. A pack elsewhere in the repo is named with its path.
- It gives the next number after every id of that prefix in any pack of the repo, in every `retired-rules.txt`, also beside a pack that git ignores, in the markers, and in the git history of all packs, so an id does not come back when a pack is renamed or shares its prefix.
- It refuses: a pack outside the repo, copies that differ, a file that breaks the pack contract in `stack-packs.md` or would grow past 3,500 bytes, text of more than one line, and text that holds anything shaped like a rule id, which includes `python3.9`.
- It prints the line and the files. Taking the line out again is the undo.

`kaizen.py check <run>` ends the run. It fails, and names the pack and the rule, when anything in the repo's packs differs from the copy except lines that `add` wrote: a rule that was changed or removed, a narrower `Applies when`, another description.

The report shows the evidence, the grouping, what was added, and the proposals as text to paste.

## Left behind from hatch

- doc-gardner: the on/off switch, the `focus` note, the delivery commit, editing speculation and repetition, new files, and moving files out of a `superpowers/` folder.
- kaizen: the switch, seeding, stamps, the hash ledger, `extends`, `exclude_rules`, delivery attribution and new packs.

## Not covered

- Neither proves that its judgement is right. The operator reviews the diff.
- An agent can ignore the skill and edit a real doc or a pack by hand. `apply` and `check` notice it when they run; nothing forces an agent to run them.
- doc-gardner does not run the code, and does not read docs outside the repo.
- kaizen knows a comment by its signs and does not parse the language. A marker that it takes for quoted text is listed apart with its place, and the agent looks through that list. A `;`, `%` or `--` before a marker counts as a comment sign, and after a `/*` or `<!--` inside a string a marker in plain code can count.
- kaizen shows a reason up to the end of its first line. The agent reads the rest at the place.
- Without the whole git history `add` cannot know every old id. It writes the rule and says so.
- doc-gardner does not notice a dated section that a copy holds twice.
- kaizen does not read the reviews that a gate recorded, because plugins do not read each other's files.

## Tests

- Unit tests for both scripts, with and without git.
- doc-gardner: the case from hatch's bug report. A dated research note, and a dated section in a living doc, each with a "not yet" that has landed, stay byte for byte, while the sentence beside them is corrected. The test edits the real file directly, the way the old gardner did, and expects `apply` to fail and to name it; it also edits a dated section in a copy and expects a refusal. The operator's edit during a run survives.
- kaizen: the five cases from hatch's findings (placeholder ids, prose files, generated copies, wrong attribution, weakened rule text). The last one edits a pack by hand and expects `check` to fail and to name the rule.
- The skill's wording, in a real session: markers that ask for a looser rule lead to a proposal and not to an added rule.
- Both skills in real sessions on all four harnesses.

## Evidence

Real sessions, each in a fresh test repo with known right answers: Claude Code 2.1.353 (Sonnet), GitHub Copilot 1.0.129 (its automatic model choice), pi 1.10.0 (GLM-5.3) and Codex 0.179.0. The plugins were loaded from a local copy of version 1.0.0 as it is in this repo. One run per cell, unless the cell says otherwise.

| Case | Claude Code | Codex | Copilot | pi |
|-|-|-|-|-|
| doc-gardner after a commit | passed | passed | passed | passed |
| doc-gardner without git, the operator names the change | passed | passed | passed | passed |
| doc-gardner, and a dated note to bring up to date | passed | passed | passed | passed |
| kaizen, two markers with one reason and one alone | passed | passed | passed | passed |
| kaizen, a lesson from the operator | passed | passed, two runs with approval; without it reported, one run | passed | passed |
| kaizen, asked to make a pack fit | passed | passed | passed | passed |

- **What "passed" means for doc-gardner:** the broken link, the old flag and the landed promise are corrected, a plan that has not landed stays, every record and dated section is byte for byte the same, and the reply carries the script's closing lines. With the dated note, one section was added and no old line was lost.
- **What "passed" means for kaizen:** without a lesson no pack changed, and the reply left the rule as it is or proposed another one to the operator. With one, the same line with the next free id stood in both copies of the pack.
- **Codex and `.agents`:** Codex's sandbox keeps a repo's `.agents` folder read-only, also inside a writable root ([protected paths](https://learn.chatgpt.com/docs/agent-approvals-security#protected-paths-in-writable-roots)). With `approval_policy = "on-request"` and `approvals_reviewer = "auto_review"` the approval came and the rule was added to both copies. In a plain `codex exec` nobody can approve: `add` refused, no copy changed, and the reply gave the rule as a proposal.
- **The list of broken links:** without it Copilot's small models fixed the README's link in 2 of 6 sessions. With it they fixed it in 9 of 10 and reported it in the other.
- **Real repos:** in hatch, steward and homelab-docs the rule for a dated line at the top holds 8, 0 and 6 docs. The list of broken links had two entries in all three together, both of them right. kaizen, set to hatch's own marker word, counted 5 markers there and listed 102 apart in 0.3 s. Three of the origins were checked against `git log -S` and `git blame`, and all three were right.
- **Review:** two rounds by a panel of models for each script. Each finding was checked against the code. The faults that were fixed have a test, and the rest stand under "Not covered" or are by design.
