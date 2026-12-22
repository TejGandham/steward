# Model assignment evidence, Claude Opus 5.6 and Sonnet 5.6, 2026-12-21

Evidence for re-checking every steward profile after Claude Opus 5.6 and Claude Sonnet 5.6 launched on 2026-12-21. This file holds facts only. The assignments and their reasons are in `plugins/steward-delegation/skills/delegating/routing.md`. Haiku 5.5 evidence is in `2026-10-09-model-assignment-evidence.md`.

All pages read 2026-12-21, on launch day, through paired exa and parallelai searches plus direct fetches. Launch-day scores can move: two outlets reading Artificial Analysis on the same day give costs that differ by up to 4%.

## Model facts
| Model | Input / output / cache read, USD per MTok | Default effort | Retires not sooner than |
|-|-|-|-|
| Opus 5.6 | 4 / 20 / 0.20 | medium | 2027-12-21 |
| Sonnet 5.6 | 2 / 10 / 0.10 | medium (Sonnet 5.5: high) | 2027-12-21 |
| Fable 5.2 (launched 2026-11-09) | 8 / 40 / 0.20 | high | 2027-11-09 |

Sources: anthropic.com/claude-opus-5-6-and-sonnet-5-6, anthropic.com/claude-fable-and-mythos-5-2, platform.claude.com/docs/en/models/opus-5-6/overview, platform.claude.com/docs/en/about-claude/model-deprecations; Sonnet 5.6 retirement from felloai.com/claude-sonnet-5-6. Prices are the same as the 5.5 models.

## Artificial Analysis Intelligence Index v5.1
Each cell is index score, then cost per index task in USD.

| Effort | Opus 5.6 | Sonnet 5.6 | Sonnet 5.5 |
|-|-|-|-|
| low | 58.7, 1.42 | 45.9, 0.55 | 23.1, 0.63 |
| medium | 58.9, 1.58 | 49.1, 0.73 | 27.9, 0.94 |
| high | 61.2, 2.12 | 54.2, 1.40 | 37.7, 1.98 |
| xhigh | 62.0, 3.35 | 57.4, 2.80 | 46.4, 4.96 |
| max | 64.8, 11.37 | 59.1, 7.82 | 52.0, 12.25 |

Opus 5.5: medium 44.7 at $2.91, max 55.1 at $12.22. Fable 5.2: max 61.6 at $32.63, medium 54 at $4.61. Index v5.1 is not comparable with the index figures in the 2026-10-09 file.

Sources: artificialanalysis.ai/articles/claude-opus-5-6-and-sonnet-5-6; per-effort rows as reported by wojciech.io/insights/claude-opus-5-6-vs-sonnet-5-6, felloai.com and digitalapplied.com from artificialanalysis.ai/models/claude-opus-5-6 and /claude-sonnet-5-6.

## Artificial Analysis Coding Agent Index v2.1, in Claude Code
SWE-Atlas-QnA asks questions about an existing codebase, which is the closest public test to the researcher's job.

| Model, effort | Index | FrontierCode 2.0 | SWE-Atlas-QnA | Terminal-Bench 4.1 | Cost per task, USD | Seconds |
|-|-|-|-|-|-|-|
| Opus 5.6 low | 57.5 | 53.9% | 59.9% | 58.6% | 1.56 | 803 |
| Opus 5.6 medium | 57.6 | 53.0% | 57.3% | 62.6% | 1.64 | 895 |
| Opus 5.6 high | 58.7 | 53.7% | 57.8% | 64.6% | 2.06 | 1093 |
| Opus 5.6 xhigh | 59.7 | 54.5% | 58.1% | 66.7% | 3.11 | 1457 |
| Opus 5.5 medium | 46.8 | 26.0% | 60.5% | 54.0% | 1.88 | 1042 |
| Opus 5.5 max | 58.2 | 44.0% | 65.9% | 64.6% | 12.61 | 3919 |
| Sonnet 5.6 low | 48.5 | 43.0% | 48.4% | 54.0% | 0.51 | 775 |
| Sonnet 5.6 medium | 50.2 | 42.8% | 51.3% | 56.6% | 0.66 | 924 |
| Sonnet 5.6 high | 53.6 | 51.1% | 51.6% | 58.1% | 1.00 | 1057 |
| Sonnet 5.6 xhigh | 57.2 | 51.2% | 55.6% | 64.6% | 1.68 | 1449 |
| Sonnet 5.5 medium | 29.5 | 12.2% | 42.5% | 33.8% | 0.63 | 667 |
| Haiku 5.5 max | 29.6 | 23.1% | 33.9% | 31.8% | 2.25 | 4646 |
| Fable 5.2 xhigh | 58.5 | 49.2% | 62.1% | 64.1% | 15.47 | 3195 |

Source: onlysota.ai/zh/leaderboards/artificial-analysis-coding-agents, a copy of artificialanalysis.ai/agents/coding-agents. The page has no row for Sonnet 5.5 at low or high.

## Anthropic's FrontierCode 2.0 score and cost per attempt
| Effort | Opus 5.6 | Sonnet 5.6 |
|-|-|-|
| low | 56.2%, $1.28 | 42.1%, $0.48 |
| medium | 56.0%, $1.35 | 46.6%, $0.59 |
| high | 55.7%, $1.82 | 49.5%, $0.96 |
| xhigh | 57.6%, $3.12 | 52.1%, $1.61 |
| max | 56.0%, $12.68 | 52.0%, $3.79 |

At medium, Opus 5.5 scores 31% and Sonnet 5.5 scores 15%. Source: Anthropic's launch chart, values as reported by vibecoding.inc/articles/sonnet-5-6-vs-opus-5-6-coding.

## Code review
CodeRabbit, posted comments only, new test set. Each cell is known issues caught, then critical bugs caught.

| Effort | Opus 5.6 | Sonnet 5.6 | Opus 5.5 | Sonnet 5.5 |
|-|-|-|-|-|
| low | 73.0%, 82.5% | 70.3%, 78.4% | 39.2%, 57.8% | 34.7%, 50.8% |
| medium | 73.8%, 80.7% | 70.3%, 81.4% | 57.0%, 74.1% | 37.8%, 56.8% |
| high | 75.5%, 85.1% | 70.3%, 77.3% | 62.8%, 76.7% | 55.1%, 75.4% |
| xhigh | 74.3%, 78.1% | 71.6%, 78.4% | 64.5%, 83.6% | 60.8%, 79.7% |

- Comments per pull request at high: Opus 5.6 20.3, Sonnet 5.6 18.8, Opus 5.5 12.3, Sonnet 5.5 10.4.
- Precision at high: Opus 5.6 38.5%, Sonnet 5.6 38.4%, Opus 5.5 54.7%. CodeRabbit calls precision a floor, because a correct comment missing from its answer key counts against it.
- Before CodeRabbit's own verification step, Opus 5.6 at high posted 31.5 comments at 28.8% precision.
- CodeRabbit's advice: "Start at Low or Medium."

Source: coderabbit.ai/blog/claude-opus-sonnet-5-6-code-review.

MacroscopeBench, mean of three runs, precision judged by a model that can read the codebase:

| Model, effort | Score | Recall | Precision | Cost per review, USD |
|-|-|-|-|-|
| Sonnet 5.6 xhigh | 83.7 | 78.5% | 89.7% | 1.17 |
| Sonnet 5.6 high | 83.6 | 78.0% | 90.0% | 0.75 |
| Opus 5.6 xhigh | 83.5 | 77.1% | 91.1% | 2.09 |
| Opus 5.6 high | 82.3 | 74.5% | 91.8% | 1.27 |
| Sonnet 5.6 medium | 81.1 | 74.3% | 89.3% | 0.50 |
| Opus 5.6 medium | 80.6 | 72.2% | 91.3% | 0.88 |
| Sonnet 5.6 low | 79.3 | 71.1% | 89.7% | 0.44 |
| Opus 5.5 xhigh | 78.9 | 75.0% | 83.2% | 3.51 |
| Fable 5.2 xhigh | 78.5 | 70.4% | 88.8% | 7.41 |
| Sonnet 5.5 high | 67.6 | 59.0% | 79.0% | 0.25 |

Source: macroscope.com/benchmark. Both benchmarks belong to vendors that sell code review.

## Where the 5.6 models score lower than the 5.5 models
| Test | 5.6 | 5.5 |
|-|-|-|
| SWE-Atlas-QnA, Opus, max as reported by aibestat.com | 58% | 66% |
| SWE-Atlas-QnA, Sonnet, max | 54.3% | 64.2% |
| AA-Briefcase Elo, Opus / Sonnet, max | 1758 / 1732 | 1789 / 1804 |
| GDP.pdf all-pass, Sonnet, max | 39% | 44% |
| GDPval-AA v2.1 Elo, Sonnet, max | 1801 | 1838 |
| Terminal-Bench 4.1, Sonnet, max (Anthropic) | 67.9% | 68.8% |

AA-Briefcase and GDPval-AA test long knowledge work and are the nearest public tests to the writer's job. They were run at max; no result at medium was found.

## Anthropic's guidance
- Effort page, Opus 5.6: "Start with `medium`, the default ... Use `low` where quality holds. Use a higher level where the gain in quality is worth the cost."
- Effort page, Sonnet 5.6: "At `low`, the model uses fewer tokens but checks its work less. If `medium` isn't enough, try `high` and `xhigh` before `max`, which can use many more tokens for no gain."
- Prompting Sonnet 5.6: it "cost around 10 percent more at default levels in Claude Code"; it "sometimes makes many search and fetch calls to answer one question"; and "When an answer is hard to find, the model can instead stop searching too early. Raise the effort level for those tasks."

Sources: platform.claude.com/docs/en/build-with-claude/effort and /prompt-engineering/prompting-claude-sonnet-5-6.

## Availability
| Harness | Finding |
|-|-|
| Claude Code | Needs 2.1.354 or later. Run on 2.1.354: `opus` ran `claude-opus-5-6`, `sonnet` ran `claude-sonnet-5-6`, `haiku` ran `claude-haiku-5-5`, `fable` ran `claude-fable-5-2`. |
| pi | 1.11.0 added both models to the `anthropic` provider with effort low to max (pi.dev/changelog/releases/1.11.0). Its OpenRouter list on this machine still stops at 5.5. |
| GitHub Copilot | Sonnet 5.6: Pro, Pro+, Max, Business, Enterprise. Opus 5.6: the same without Pro, and off by default for Business and Enterprise until an administrator accepts the data retention notice. Rollout is gradual (GitHub changelog, 2026-12-21). |

Opus 5.6 needs 30-day data retention; a request from an organization that does not meet this returns a 400.

Safeguards can move a flagged request to an older model. In Claude Code, Opus 5.6 falls back to Opus 4.8 for cybersecurity, Opus 5 for biology, and Opus 5.5 for cryptanalysis and LLM research; Sonnet 5.6 falls back to Sonnet 5 for cybersecurity (code.claude.com/docs/en/model-config).

## Gaps
- No steward profile has been measured on real work with a 5.6 model. Only launch checks were run: `reviewer-sonnet-high` on Claude Code, and `steward.reviewer` and `steward.coder` on pi, each on a one-line task.
- No public test covers plan and spec review, or prose at medium effort.
