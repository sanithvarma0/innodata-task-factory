# taskfactory: an automated Harbor task factory for `pallets/click`

Innodata AI Hackathon, **Track 1: Coding Task Factory**.

`taskfactory` reads a local clone of [pallets/click](https://github.com/pallets/click) at a
pinned release commit and produces **realistic feature-development tasks** as
[Harbor](https://pypi.org/project/harbor/) 0.25 task packages. Every task is checked by the
pipeline itself before it is written: hidden tests must fail at the base commit and pass with
the reference patch, no existing test may regress, mutants of the reference patch must be
caught, and the instruction must specify everything the tests check. The official Harbor
`nop`/`oracle` matrix runs at the end.

```
                 ┌──────────────┐   repo map + upstream CHANGES.md
 click @ 8.5.1 ─▶│ 1. ideate    │── N candidate ideas ─▶ diversity filter (1 per behaviour
                 └──────────────┘                         surface + embedding distance)
                        │
                        ▼
                 ┌──────────────┐  instruction.md + search/replace edits + pytest file
                 │ 2. generate  │◀──────────────── repair loop with real failures ───┐
                 └──────────────┘                                                     │
                        │ apply in git worktree → patch                               │
                        ▼                                                             │
                 ┌──────────────┐  Docker: suite at base vs suite with patch          │
                 │   evaluate   │── F2P ≥ 5? no regressions? patch applies? ─── no ───┘
                 └──────────────┘
                        │ yes
                        ▼
  3. review (instruction ↔ hidden tests alignment, rewrites the instruction if needed)
  4. mutation testing (deterministic operator mutants of the patch → kill rate)
  5. blind-solve calibration (small model, instruction only → reward)
  6. novelty check (new public names must not exist on upstream main)
  7. package → tasks/<repo>-<ref>/<task-id>/   (Harbor layout)
  8. Harbor validation matrix: nop → 0.0, oracle → 1.0
  9. evidence/<repo>-<ref>/REPORT.md
```

## Results (click 8.5.1, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)

8 tasks generated in one unattended run (25 min, about $8 of API usage). No idea was rejected, and
**all 8 are valid in Harbor** (nop = 0.0, oracle = 1.0). Full details: [`evidence/click-8.5.1/REPORT.md`](evidence/click-8.5.1/REPORT.md).

| Task | Behaviour surface | Feature tests | Mutants killed | Blind solve* |
|---|---|---:|---:|---:|
| `click-duration-param-type`: `click.Duration` type (`1h30m` → timedelta) | param_type | 13 | 10/12 | 0.0 |
| `click-mutually-exclusive-options`: `mutually_exclusive=[...]` on options | option_constraints | 8 | 10/12 | 1.0 |
| `click-group-command-aliases`: command aliases for groups | command_dispatch | 8 | 9/12 | 1.0 |
| `click-option-help-groups`: named sections in `--help` | help_formatting | 9 | 9/11 | 1.0 |
| `click-context-aware-default-factory`: defaults computed from the Context | value_sources | 11 | 7/12 | 0.0 |
| `click-choice-completion-help`: per-choice help in shell completion | shell_completion | 8 | 9/9 | 1.0 |
| `click-custom-error-prefix`: configurable `Error:` prefix | error_reporting | 10 | 10/11 | 0.0 |
| `click-close-callback-priority`: ordered context close callbacks | context_lifecycle | 10 | 6/6 | 1.0 |

Each task also keeps all **2,434** upstream tests as `pass_to_pass` regression checks.
\*Blind solve: reward `gpt-5.4-mini` earned from the instruction alone in one attempt. It
indicates difficulty and is not a filter. For example, on `duration` it passed 13/13 feature
tests but broke one existing test, so the spec's reward rule gives 0.0.

## Output: one Harbor task package

```
tasks/click-8.5.1/click-<feature>/
  instruction.md          # the only file the evaluated agent sees
  task.toml               # [metadata] repo, base_commit (40 chars), license, category, ...
  environment/Dockerfile  # python:3.12-slim, clones click and checks out base_commit
  solution/solve.sh       # git apply /solution/solution.patch
  solution/solution.patch # reference implementation (source files only)
  tests/test.sh           # restores upstream tests, adds hidden tests, runs pytest, grades
  tests/grade.py          # reward rule from the spec
  tests/feature/test_tf_<feature>.py   # hidden feature tests
  tests/fail_to_pass.json # SWE-bench style: feature tests
  tests/pass_to_pass.json # SWE-bench style: existing regression tests (~2,400)
```

**Reward (tests/grade.py):** any `pass_to_pass` failure → 0.0; otherwise the share of
`fail_to_pass` tests that pass (1.0 when all do). Before grading, `test.sh` restores the
upstream `tests/` directory at the base commit, so an agent cannot pass by editing or
deleting existing tests.

## Requirements

- Docker running (Harbor builds every environment and runs every test in containers)
- Python 3.12+ and Git
- An OpenAI API key (`OPENAI_API_KEY`) for generation. Validation needs no key.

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
| `tasks/click-8.5.1/` | generated sample task packages |
| `evidence/click-8.5.1/` | validation evidence: `REPORT.md`, Harbor results, per-task JSON, logs |
| `docs/TECHNICAL.md` | design decisions, assumptions, models, variation strategy |

## Tests for the factory itself

```bash
python -m pytest tests -q    # reward rule, patch parsing, mutation operators, edit application
```
