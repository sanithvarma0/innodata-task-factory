# Technical explanation

## 1. Goal and scope

Track 1 asks for a **factory**, not hand-written tasks: a pipeline that reads one of the
allowed repositories at a real commit and keeps producing realistic feature-development
tasks in the Harbor 0.25 format. `taskfactory` targets **pallets/click** at release
**8.5.1** (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

Why click: the pipeline is in Python, so the target is too. Its test suite is fast (about 4 s
for ~2,400 tests in Docker), which makes the closed repair loop and mutation testing cheap.
Its surface (parameter types, option rules, command dispatch, help output, CliRunner,
termui, completion, errors) gives many behaviourally different feature areas.

## 2. Base commit selection

- Latest release tag at build time: **8.5.1** (a tag, as the guide recommends).
- The pipeline proves it is green before generating anything (`evidence/.../baseline.json`):
  2434 passed, 24 skipped, 1 xfailed, 0 failed in the task image.
- Finding: in a bare `python:3.12-slim` image, 24 `test_echo_via_pager` tests fail
  because the `less` pager is missing. Those tests only import `click._termui_impl`
  through the pager code path. Installing `less` in the environment fixes it (it is part of
  a normal developer machine), so the base commit is fully green with **no exclusions**.
- The 40-character hash is written to `task.toml` as `[metadata].base_commit`, and the
  Dockerfile checks out exactly that hash.

## 3. Pipeline stages

| # | Stage | How | LLM? |
|---|---|---|---|
| 0 | Baseline | Build the task image and run the full suite; abort if not green | no |
| 1 | Ideate | One call proposes N ideas, given a public-API map (AST), the upstream `CHANGES.md` and a list of behaviour surfaces | gpt-5.5 |
| 1b | Select | Greedy: at most one task per behaviour surface, and embedding cosine similarity below 0.80 to every chosen task | embeddings |
| 2 | Generate | Instruction + search/replace edits + pytest module in one structured answer | gpt-5.5 |
| 2b | Evaluate | Apply edits in a clean git worktree → patch; run the full suite in Docker with and without the patch | no |
| 2c | Repair | Concrete failures (edit mismatch, regressions, failing or already-passing tests, too few tests) go back to the model; up to 3 rounds | gpt-5.5 |
| 3 | Review | An independent pass reads only the instruction and hidden tests and rewrites the instruction if a tested behaviour is not specified | gpt-5.5 |
| 4 | Mutation | Deterministic operator mutants of lines added by the patch; kill = some F2P test fails | no |
| 5 | Calibrate | A smaller model gets the instruction + the whole source tree (no tests, no file hints) and makes one attempt; graded with the real reward rule | gpt-5.4-mini |
| 6 | Novelty | New public `def`/`class` names are searched on upstream `main` | no |
| 7 | Package | Harbor layout, `task.toml` metadata, F2P/P2P JSON | no |
| 8 | Validate | `harbor run ... -a nop` (expect 0.0) and `-a oracle` (expect 1.0), plus `harbor lint` | no |

### Acceptance criteria (stage 2b)

A candidate becomes a task only if **all** of these hold in the real Docker environment:

1. The patch applies cleanly at the base commit and touches source files only.
2. Every feature test passes with the patch.
3. No feature test passes without the patch, so every feature test is a true fail-to-pass test.
4. Every pre-existing test that passes at the base commit still passes with the patch (zero regressions).
5. At least 5 fail-to-pass tests.

`pass_to_pass.json` holds every pre-existing test that passes both before and after.
`fail_to_pass.json` holds the feature tests.

### Grading and anti-tampering (tests/test.sh, tests/grade.py)

- `test.sh` first runs `git checkout <base_commit> -- tests` and `git clean tests/`. This
  restores upstream tests and removes test files the agent may have added or edited, then
  copies in the hidden feature tests.
- pytest runs once with `--continue-on-collection-errors`. Without the feature, the hidden
  test module may fail to import. That must not stop the regression tests from running, or
  the nop baseline would wrongly fail every P2P test.
- `grade.py` implements the spec exactly: any P2P failure gives 0.0; otherwise the reward
  is the share of F2P tests that pass. It writes `reward.txt` and a readable `grading.json`.
- The hidden tests import new names *inside* each test function, so a partial solution
  earns partial credit instead of losing the whole module to an `ImportError`.

## 4. Task variation strategy

Variation is enforced in the selection step, not left to the prompt:

- **Behaviour surfaces.** Ideas carry one of 10 surface labels: `param_type`,
  `option_constraints`, `command_dispatch`, `help_formatting`, `value_sources`,
  `testing_utils`, `terminal_ui`, `shell_completion`, `error_reporting`,
  `context_lifecycle`. At most one task per surface, so tasks differ in which part of the
  library changes and what kind of rule is added.
- **Semantic distance.** Each idea (title, story, API and rules) is embedded. An idea is
  rejected if its cosine similarity to any accepted task is 0.80 or more. The nearest
  similarity is reported per task.
- **Resumable waves.** Accepted ideas are passed back as an "avoid" list for the next wave,
  so later runs extend the set instead of repeating it.

## 5. Quality checks beyond nop/oracle

- **Mutation testing** shows the hidden tests pin behaviour down: flipped comparisons,
  boolean operators, constants, `return`/`raise` changes inside the new code should make a
  feature test fail. Mutants that are not valid Python are discarded, so only behavioural
  mutants count. Surviving mutants are listed in the report; they are usually equivalent
  mutants or genuinely untested branches.
- **Instruction/test alignment review** targets the main way such tasks go wrong: a hidden
  test asserts a message or default the instruction never stated.
- **Blind-solve calibration** shows each task can be solved from its instruction and gives a
  difficulty signal. It is not used to filter tasks.

## 6. Models and tools (declared)

| Use | Model / tool |
|---|---|
| Ideation, generation, repair, review | OpenAI `gpt-5.5` (configurable: `TF_MODEL_SMART`) |
| Blind-solve calibration | OpenAI `gpt-5.4-mini` (`TF_MODEL_FAST`) |
| Idea diversity | OpenAI `text-embedding-3-small` |
| Task format, validation | Harbor 0.25.0 (`harbor run`, `harbor lint`) |
| Environment | Docker, `python:3.12-slim`, pytest 8.4.2, pytest-json-report 1.5.0 |
| Building this factory | Claude Code (Anthropic Claude) was used as the coding agent to write the pipeline |

## 7. Reused components

- Harbor's task layout, oracle/nop agents and verifier, used unchanged.
- SWE-bench conventions (`fail_to_pass` / `pass_to_pass`).
- pytest-json-report for machine-readable outcomes.
- Everything else (pipeline, mutation engine, grader, prompts) was written for this project.

## 8. Assumptions and known limitations

- **Network:** the Dockerfile clones click from GitHub at build time (the spec asks for "a
  Dockerfile that builds the repository starting at the recorded commit"). Tests run with no
  network access.
- **Shared verifier sandbox:** `harbor lint` suggests `verifier.environment_mode =
  "separate"`. We keep the shared mode because the verifier must grade the agent's modified
  repository. Tampering is covered by restoring `tests/` from git before grading.
- **Profile-driven, but only click is validated.** Repo-specific details (URL, tag, test
  command, Dockerfile) live in `profiles/click.toml`. The stages are language-agnostic in
  design, but the prompts, AST repo map, mutation operators and the pytest JSON grading
  assume Python.
- **LLM cost** is estimated from token counts with configurable prices (`work/llm_ledger.jsonl`).
