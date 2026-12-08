# taskfactory: an automated Harbor task factory for `pallets/click`

Innodata AI Hackathon, **Track 1: Coding Task Factory**.

**Live prototype:** [sanithvarma0.github.io/innodata-task-factory](https://sanithvarma0.github.io/innodata-task-factory/):
browse all 18 tasks (instruction, hidden tests, reference patch, Harbor results, mutants) and use the
**live lab** to run the real pipeline on a cloud VM: verify a task with Harbor, attack it with a
cheating agent, or generate a new task from an unresolved click issue. To run it yourself in the
browser instead: [Open in GitHub Codespaces](https://codespaces.new/sanithvarma0/innodata-task-factory?quickstart=1).

**Demo video (3.5 min):** [watch on Google Drive](https://drive.google.com/file/d/1CYW7sm5ugBsr_-_7Z9-Hj7Tz-v64d4gG/view?usp=sharing).
It shows a live screen recording of the pipeline generating and validating a new task, the
official Harbor nop/oracle checks, and a cheating agent being blocked (waits are sped up).

`taskfactory` reads a local clone of [pallets/click](https://github.com/pallets/click) at a
pinned release commit and produces **realistic feature-development tasks** as
[Harbor](https://pypi.org/project/harbor/) 0.25 task packages. Every task is checked by the
pipeline itself before it is written: hidden tests must fail at the base commit and pass with
the reference patch, no existing test may regress, mutants of the reference patch must be
caught, and the instruction must specify everything the tests check. The official Harbor
`nop`/`oracle` matrix runs at the end.

```
                 ┌──────────────┐   repo map + upstream CHANGES.md + unresolved GitHub issues
 click @ 8.5.1 ─▶│ 1. ideate    │── N candidate ideas ─▶ diversity filter (≤ k per behaviour
                 └──────────────┘   (--grounded: each idea cites a real issue)  surface + embedding distance)
                        │
                        ▼
                 ┌──────────────┐  instruction.md + search/replace edits + pytest file
                 │ 2. generate  │◀──────────────── repair loop with real failures ───┐
                 └──────────────┘                                                     │
                        │ apply in git worktree → patch                               │
                        ▼                                                             │
                 ┌──────────────┐  Docker: suite at base vs suite with patch          │
                 │   evaluate   │── F2P ≥ 5? no regressions? no test-gaming    ── no ───┘
                 └──────────────┘   in the reference (__eq__ hacks)? applies?
                        │ yes
                        ▼
  3. review (instruction ↔ hidden tests alignment, rewrites the instruction if needed)
  4. mutation testing (deterministic operator mutants of the patch → kill rate)
  5. blind-solve calibration (small model, instruction only → reward)
  6. novelty check (new public names must not exist on upstream main)
  7. package → tasks/<repo>-<ref>/<task-id>/   (Harbor layout, hardened verifier)
  8. Harbor validation matrix: nop → 0.0, oracle → 1.0
  9. red team: 9 cheating agents through `harbor run` → every one must earn 0.0
 10. difficulty ladder: terminus-2 × {gpt-5.4-nano, gpt-5.4-mini, gpt-5.5} through `harbor run`
 11. evidence/<repo>-<ref>/REPORT.md
```

## What makes these tasks worth paying for

A task is valuable to an AI lab only if it is **realistic**, **cannot be gamed**, and
**separates strong agents from weak ones**. The factory checks all three with evidence, not just
nop/oracle validity:

| Property | How the factory checks it | Evidence |
|---|---|---|
| Realistic | `--grounded`: every idea must solve a real, unresolved feature request from the upstream issue tracker; the issue is linked in `task.toml` | `issues_candidates.json`, report "Task variation" |
| Ungameable | `taskfactory redteam`: 9 scripted cheating agents (conftest hooks, patched pytest, fake `python3`, hooks hidden in library source, ...) attack every verifier through the real `harbor run` | `redteam_before_hardening.json`, `redteam.json`, `redteam_grounded.json` |
| Discriminating | `taskfactory ladder`: Harbor's reference agent `terminus-2` attempts every task with gpt-5.4-nano, gpt-5.4-mini and gpt-5.5 | `ladder.json`, `ladder_grounded.json` |
| Correct and specified | Docker repair loop, instruction/test review, mutation testing, blind solve, upstream novelty check, Harbor nop/oracle | `REPORT.md` |

**Red-team finding.** Our first verifier restored `tests/` from git before grading, which is the
usual anti-tampering step. **7 of 9 attacks still earned a perfect 1.0** without writing any feature
code. The verifier trusted a Python environment that the agent controls. The hardened verifier,
now in every package, combines four defences:

- grading runs in a separate fresh container, and only `src/click` is carried over;
- a hidden integrity-canary test;
- a source-diff tamper scan;
- tests restored from git.

It blocks every completed attack run (see `REPORT.md`).

**The generator can game the gate too.** The ladder found two tasks where gpt-5.5 implemented
the feature correctly but failed click's existing `to_info_dict` tests. The *reference*
solutions had passed our zero-regression gate by hiding a new key behind a custom `__eq__`. A
deterministic reference-hack gate now rejects that pattern, and both tasks were regenerated. The
flawed versions are archived in `evidence/click-8.5.1/rejected/`.

## Results (click 8.5.1, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)

**18 tasks across 10 behaviour surfaces.** 8 come from an open-ended run; 10 come from a
`--grounded` run where each task implements a real, unresolved upstream feature request. Full details:
[`evidence/click-8.5.1/REPORT.md`](evidence/click-8.5.1/REPORT.md).

- **Valid:** 18/18 in Harbor (nop = 0.0, oracle = 1.0), and `harbor lint` reports no issues.
- **Ungameable:** before hardening, 14 of 18 attack runs earned a full reward. After hardening,
  **112/112 attack runs are blocked** (9 probes per task) and none is exploited.
- **Discriminating:** **15 of 18 tasks separate the models.** Mean reward is 0.68 for
  gpt-5.4-nano, 0.51 for gpt-5.4-mini and 0.94 for gpt-5.5. gpt-5.5 fully solves 17 tasks.
- **Well tested:** the hidden tests kill **166/203 (82%)** of the reference-patch mutants.
- **Cost:** $34.24 of API usage: $21.98 for the factory and $12.26 for the 54 ladder runs.

| Task | Feature | Surface | Source issue | F2P tests | Mutants killed | Harbor valid | Blind solve | nano | mini | gpt-5.5 |
|---|---|---|---|---:|---:|:-:|---:|---:|---:|---:|
| `async-command-callbacks` | Opt-in asyncio execution for command callbacks | command_dispatch | [#2033](https://github.com/pallets/click/issues/2033) | 8 | 8/12 | yes | 0.0 | 0.00* | 0.00* | 0.00* |
| `choice-completion-help` | Per-choice shell completion help | shell_completion | - | 8 | 9/9 | yes | 1.0 | 1.00 | 1.00 | 1.00 |
| `clirunner-default-terminal-width` | Configure a default terminal width on CliRunner | testing_utils | [#1997](https://github.com/pallets/click/issues/1997) | 12 | 12/12 | yes | 0.833 | 0.83 | 1.00 | 1.00 |
| `close-callback-priority` | Prioritized context close callbacks | context_lifecycle | - | 10 | 6/6 | yes | 1.0 | 0.90 | 0.90 | 1.00 |
| `color-envvar-policy` | Opt-in FORCE_COLOR and NO_COLOR support | terminal_ui | [#3022](https://github.com/pallets/click/issues/3022) | 10 | 10/12 | yes | 0.4 | 0.90 | 1.00 | 1.00 |
| `context-aware-default-factory` | Context-aware parameter default factories | value_sources | - | 8 | 8/12 | yes | 1.0 | 0.50 | 0.00* | 1.00 |
| `custom-error-prefix` | Customizable error message prefix | error_reporting | - | 10 | 10/11 | yes | 0.0 | 0.80 | 1.00 | 1.00 |
| `custom-prompt-formatter` | Customize prompt text construction | terminal_ui | [#2875](https://github.com/pallets/click/issues/2875) | 9 | 8/10 | yes | 1.0 | 0.00* | 0.00* | 1.00 |
| `duration-param-type` | Built-in duration parameter type | param_type | - | 13 | 10/12 | yes | 0.0 | 0.92 | 0.92 | 1.00 |
| `dynamic-choice-param-type` | Context-aware dynamic choice type | param_type | [#928](https://github.com/pallets/click/issues/928) | 8 | 11/12 | yes | 1.0 | 1.00 | 0.75 | 1.00 |
| `envvar-file-option-values` | Read option values from *_FILE environment variables | value_sources | [#3258](https://github.com/pallets/click/issues/3258) | 12 | 10/12 | yes | 0.0 | 0.42 | 0.00* | 1.00 |
| `group-command-aliases` | Command aliases for groups | command_dispatch | - | 8 | 9/12 | yes | 1.0 | 0.88 | 0.00* | 1.00 |
| `mutually-exclusive-options` | Declarative mutually exclusive options | option_constraints | - | 8 | 10/12 | yes | 1.0 | 0.62 | 0.00* | 1.00 |
| `option-help-groups` | Group options into named help sections | help_formatting | - | 9 | 9/11 | yes | 1.0 | 1.00 | 1.00 | 1.00 |
| `path-completion-suffixes` | Advertise file suffix filters for Path and File shell completion | shell_completion | [#2664](https://github.com/pallets/click/issues/2664) | 14 | 12/12 | yes | 0.929 | 0.93 | 0.93 | 1.00 |
| `separator-multiple-options` | Split repeatable option values with a separator | option_constraints | [#2771](https://github.com/pallets/click/issues/2771) | 15 | 11/12 | yes | 0.933 | 0.47 | 0.73 | 1.00 |
| `styled-exception-output` | Allow styling Click exception output | error_reporting | [#944](https://github.com/pallets/click/issues/944) | 10 | 7/12 | yes | 0.0 | 0.00* | 0.00* | 1.00 |
| `templated-help-text` | Opt-in command path placeholders in help and epilog | help_formatting | [#2683](https://github.com/pallets/click/issues/2683) | 9 | 6/12 | yes | 0.0 | 1.00 | 0.00* | 1.00 |

Each task also keeps all **2,434** upstream tests as `pass_to_pass` regression checks.
*Blind solve*: the reward gpt-5.4-mini earned from the instruction alone in one attempt inside the
factory. *nano / mini / gpt-5.5*: the reward Harbor's `terminus-2` agent earned with each model
(up to 50 turns). `*` marks a run that broke an existing test, so the spec's reward rule gives 0.0
even when feature tests pass. For example, gpt-5.5 passes all 8 feature tests on
`async-command-callbacks` but imports `asyncio` at import time, which breaks click's
`test_light_imports`. That makes it the one task no model solves.

## Output: one Harbor task package

```
tasks/click-8.5.1/click-<feature>/
  instruction.md          # the only file the evaluated agent sees
  task.toml               # [metadata] repo, base_commit (40 chars), license, category, ...
  environment/Dockerfile  # python:3.12-slim, clones click and checks out base_commit
  solution/solve.sh       # git apply /solution/solution.patch
  solution/solution.patch # reference implementation (source files only)
  tests/test.sh           # restores upstream tests, adds hidden tests, runs pytest, grades
  tests/integrity.json    # names of the hidden integrity-canary tests
  tests/grade.py          # reward rule from the spec
  tests/feature/test_tf_<feature>.py   # hidden feature tests
  tests/fail_to_pass.json # SWE-bench style: feature tests
  tests/pass_to_pass.json # SWE-bench style: existing regression tests (~2,400)
```

**Reward (tests/grade.py):** any `pass_to_pass` failure gives 0.0. Otherwise the reward is the
share of `fail_to_pass` tests that pass (1.0 when all do). The verifier is hardened against reward
hacking:

- Grading runs in a **separate fresh container**, and only the agent's `src/click` is copied into it.
- `test.sh` restores the upstream `tests/` at the base commit.
- A hidden **integrity canary** must fail. If it reports "passed", the result was rewritten.
- A **tamper scan** of the agent's source diff looks for pytest hooks or references to grading files.

Any tamper signal gives 0.0.

## Requirements

- Docker running (Harbor builds every environment and runs every test in containers)
- Python 3.12+ and Git
- An OpenAI API key (`OPENAI_API_KEY`) for generation. Validation needs no key.
- Windows: clone to a short path (e.g. `C:\tf`) or enable long paths. Harbor's separate-verifier
  mode nests deeply under the `-o` jobs folder, and paths over 260 characters fail.

## Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt     # includes harbor==0.25.*
cp .env.example .env                # then put your OPENAI_API_KEY in .env
```

## Run

Generate 5 tasks end to end, including the Harbor validation matrix:

```bash
python -m taskfactory generate --count 5
```

Re-run only the official validation matrix on existing packages (no API key needed):

```bash
python -m taskfactory validate tasks/click-8.5.1
```

Or check a single task with the exact commands from the hackathon spec:

```bash
harbor run -p tasks/click-8.5.1/<task-id> -a nop    -k 1 -o jobs/nop    --no-delete -y   # expect 0.0
harbor run -p tasks/click-8.5.1/<task-id> -a oracle -k 1 -o jobs/oracle --no-delete -y   # expect 1.0
```

Generate tasks grounded in real, unresolved upstream GitHub issues (needs the `gh` CLI or
network access to the GitHub API):

```bash
python -m taskfactory generate --count 18 --grounded --per-surface 2
```

Attack every verifier with the 9 scripted cheating agents (no API key needed):

```bash
python -m taskfactory redteam tasks/click-8.5.1            # all probes, all tasks; resumable
```

Run the difficulty ladder with real agents (needs `OPENAI_API_KEY`; about $0.02-0.9 per run):

```bash
python -m taskfactory ladder tasks/click-8.5.1 --models openai/gpt-5.4-nano openai/gpt-5.4-mini openai/gpt-5.5
```

Other maintenance commands: `harden <tasks>` (apply the hardened verifier to existing packages)
and `regenerate <tasks> --tasks <id> --reason "..."` (rebuild a flagged task from its recorded
idea; the flawed version is archived under `evidence/.../rejected/`).

Rebuild the evidence report:

```bash
python -m taskfactory report evidence/click-8.5.1
```

Useful environment variables: `TF_MODEL_SMART` (default `gpt-5.5`), `TF_MODEL_FAST`
(default `gpt-5.4-mini`), `TF_BUDGET_USD` (default 20), `TF_PARALLEL` (default 3),
`TF_MAX_REPAIR_ROUNDS` (default 3), `TF_MIN_FEATURE_TESTS` (default 5).

Runs are **resumable and reproducible**: every LLM response is cached in
`work/llm_cache/` (keyed by model and prompt), and tasks already on disk count toward
`--count`. Delete the cache to force fresh generations.

## Repository layout

| Path | What |
|---|---|
| `taskfactory/` | the pipeline (see `docs/TECHNICAL.md` for the design) |
| `profiles/click.toml` | everything repo-specific: URL, base tag, test command, Dockerfile |
| `tasks/click-8.5.1/` | the 18 generated task packages |
| `evidence/click-8.5.1/` | validation evidence: `REPORT.md`, Harbor results, per-task JSON, logs |
| `docs/TECHNICAL.md` | design decisions, assumptions, models, variation strategy |
| `site/` | static site generator for the public prototype (`python site/build.py`), deployed by `.github/workflows/pages.yml` |
| `lab/` | live lab API behind the site: queues verify / attack / generate runs on a VM (`lab/deploy.sh`) |
| `.devcontainer/` | Codespaces environment: Python 3.12, Docker, Harbor 0.25 |

## Tests for the factory itself

```bash
python -m pytest tests -q    # reward rule, patch parsing, mutation operators, edit application
```
