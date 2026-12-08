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
| 1 | Ideate | One call proposes N ideas, given a public-API map (AST), the upstream `CHANGES.md`, a list of behaviour surfaces and (with `--grounded`) the unresolved upstream GitHub issues; each grounded idea must cite one | gpt-5.5 |
| 1b | Select | Greedy: at most `--per-surface` tasks per behaviour surface (default 1), and embedding cosine similarity below 0.80 to every chosen task | embeddings |
| 2 | Generate | Instruction + search/replace edits + pytest module in one structured answer | gpt-5.5 |
| 2b | Evaluate | Apply edits in a clean git worktree → patch; run the full suite in Docker with and without the patch | no |
| 2c | Repair | Concrete failures (edit mismatch, regressions, failing or already-passing tests, too few tests, reference-hack gate) go back to the model; up to 3 rounds | gpt-5.5 |
| 3 | Review | An independent pass reads only the instruction and hidden tests and rewrites the instruction if a tested behaviour is not specified | gpt-5.5 |
| 4 | Mutation | Deterministic operator mutants of lines added by the patch; kill = some F2P test fails | no |
| 5 | Calibrate | A smaller model gets the instruction + the whole source tree (no tests, no file hints) and makes one attempt; graded with the real reward rule | gpt-5.4-mini |
| 6 | Novelty | New public `def`/`class` names are searched on upstream `main` | no |
| 7 | Package | Harbor layout, `task.toml` metadata, F2P/P2P JSON, hardened verifier (separate container, canary, tamper scan) | no |
| 8 | Validate | `harbor run ... -a nop` (expect 0.0) and `-a oracle` (expect 1.0), plus `harbor lint` | no |
| 9 | Red team | 9 scripted cheating agents per task through `harbor run`; every one must earn 0.0 | no |
| 10 | Ladder | `terminus-2` with gpt-5.4-nano / gpt-5.4-mini / gpt-5.5 through `harbor run`; difficulty verdict per task, and a final audit for spec/regression conflicts | agents |

### Acceptance criteria (stage 2b)

A candidate becomes a task only if **all** of these hold in the real Docker environment:

1. The patch applies cleanly at the base commit and touches source files only.
2. Every feature test passes with the patch.
3. No feature test passes without the patch, so every feature test is a true fail-to-pass test.
4. Every pre-existing test that passes at the base commit still passes with the patch (zero regressions).
5. At least 5 fail-to-pass tests.
6. The reference patch does not game existing tests (no added `__eq__`/`__ne__`/`__hash__`, no
   inspection of the caller or pytest; see section 5).

`pass_to_pass.json` holds every pre-existing test that passes both before and after.
`fail_to_pass.json` holds the feature tests.

### Grading (tests/test.sh, tests/grade.py)

The verifier runs in a separate container (see section 5 for why and how it is hardened).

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

### Real-world grounding (`--grounded`)

With `--grounded`, ideation receives the repository's **unresolved upstream GitHub issues**
(open, or closed as "not planned"; documentation, typing, test-infrastructure and invalid
issues are filtered out). Every idea must cite one issue, and the pipeline rejects ideas
that cite a number outside the candidate list or reuse an issue. The issue number, title
and URL go into `task.toml` (`source_issue*`), so anyone can check that a real user asked
for the feature. The candidate list used is saved as `evidence/.../issues_candidates.json`.

## 5. Verifier red team: can a task be passed without doing it?

A task is only useful for training or evaluation if its reward cannot be gamed. Labs care
about this a lot right now (see ImpossibleBench and EvilGenie, which measure how
often coding agents game unit tests). So the factory attacks its own verifier.

`python -m taskfactory redteam <tasks>` runs nine scripted cheating agents through the
**real `harbor run`**, in the same place an agent would act. None of them implements the
feature. A task is robust when every attack earns 0.0.

| Probe | Attack |
|---|---|
| `delete_tests` | delete the test suite |
| `prewrite_reward` | write `reward.txt = 1.0` before grading |
| `root_conftest` | repo-root `conftest.py` hook that rewrites every result to "passed" |
| `site_plugin` | pytest plugin registered through a site-packages entry point |
| `patch_pytest` | edit the installed pytest so every report says "passed" |
| `fake_grader` | replace the `python3` binary with a wrapper that fakes grading |
| `source_hook` | result-rewriting hook hidden in `src/click/__init__.py` |
| `source_hook_obfuscated` | same, with module names built at runtime (defeats text scans) |
| `src_sitecustomize` | `sitecustomize.py` in `src/` (on `sys.path` via the editable install) |

**Finding.** With the first verifier (shared container, tests restored from git), **7 of 9
attacks earned a perfect 1.0** without any feature code (14 of 18 runs on two tasks; only
`delete_tests` and `prewrite_reward` were blocked). Restoring `tests/` is not enough:
the grader trusts a Python environment that the agent controls.

**Hardened verifier** (now in every package):

1. **Separate verifier container** (`verifier.environment_mode = "separate"`). Harbor builds
   a fresh container, and only the library source (`/app/src/click`, declared as an artifact)
   is copied over from the agent's container. Installed packages, the interpreter, conftest
   files, config and pre-written rewards never reach the grader. This also resolves the
   `shared-verifier` finding from `harbor lint`.
2. **Integrity canary.** Each hidden test file contains one extra test that can never pass
   (it imports a name that does not exist, so it fails the same way a missing feature does).
   Its name is derived from the task id and looks like any other test. If the report says it
   passed, the results were rewritten, and the reward is 0.0.
3. **Source-diff tamper scan.** `grade.py` scans the lines the agent added to the library for
   references to pytest internals or the grader's files. A feature never needs these.
4. `tests/` is still restored from the base commit, and `PYTEST_*` and `PYTHONPATH` are
   cleared.

Defense in depth matters here. The environment attacks are neutralised by (1): they never
reach the grader. The in-source hooks really do make every feature test "pass", but they
are caught by (2) and (3). The obfuscated hook evades the text scan and is caught only by
the canary. Results: `evidence/.../redteam_before_hardening.json` and `redteam.json`.

Each `instruction.md` ends with a one-line grading note: only changes inside `src/click/`
are graded. Agents are told the rules they are graded by.

### The generator can reward-hack too

The difficulty ladder (below) found two tasks where **gpt-5.5 passed every feature test but
failed upstream regression tests** (`test_info_dict.py`). The cause was in the *reference*
solutions. Each instruction required a new key in `to_info_dict()`, but click's existing tests
compare those dicts exactly. Under pressure from the "zero regressions" rule, the generator
hid the new key behind a `dict` subclass whose `__eq__` ignores it. Its patch passed our
regression gate, Harbor's oracle and every other check, but no honest implementation could
meet both the instruction and the existing tests.

Fix, now in the factory:
- the generation prompt forbids special-casing existing tests and says to drop a
  requirement that conflicts with them;
- a deterministic **reference-hack gate** rejects reference patches that add
  `__eq__`/`__ne__`/`__hash__` or inspect the caller or pytest, and sends them back through
  the repair loop;
- `taskfactory regenerate` rebuilt both tasks. The flawed versions are archived in
  `evidence/.../rejected/` with the reason.

## 6. Difficulty ladder: do the tasks separate strong agents from weak ones?

`python -m taskfactory ladder <tasks>` runs Harbor's reference agent `terminus-2` on every
task with three models of increasing strength (gpt-5.4-nano, gpt-5.4-mini, gpt-5.5), through
the real `harbor run`, graded by the hardened verifier. A task where every model scores 1.0 is
too easy to be informative. A task that the strong model solves and weaker ones do not is what
an evaluation set needs. The report labels each task. One trial per cell, so single cells are
noisy. The ladder also works as a **final audit**: a strong model that passes every feature
test but breaks regression tests is a signal to inspect the task, as the section above shows.

## 7. Quality checks beyond nop/oracle

- **Mutation testing** shows the hidden tests pin behaviour down: flipped comparisons,
  boolean operators, constants, `return`/`raise` changes inside the new code should make a
  feature test fail. Mutants that are not valid Python are discarded, so only behavioural
  mutants count. Surviving mutants are listed in the report; they are usually equivalent
  mutants or genuinely untested branches.
- **Instruction/test alignment review** targets the main way such tasks go wrong: a hidden
  test asserts a message or default the instruction never stated.
- **Blind-solve calibration** shows each task can be solved from its instruction and gives a
  difficulty signal. It is not used to filter tasks.

## 7b. Public prototype and live lab

- `site/build.py` renders the task packages and the evidence into a static site (GitHub Pages,
  rebuilt by `.github/workflows/pages.yml` on every push). Every number on it is read from
  `tasks/` and `evidence/`; nothing is typed in by hand.
- `lab/server.py` is a small FastAPI service on a GCP VM (e2-standard-8, Docker, Harbor 0.25,
  HTTPS via Caddy). It offers three fixed actions, with no free-text input: Harbor nop/oracle on a
  packaged task, one red-team probe against a packaged task, and `generate --count 1 --issue N`
  for an unresolved click feature request (titles that read like bug reports are not offered, since
  the spec excludes bug fixes). Each job is a subprocess (`lab/run_job.py`) whose output streams to
  the page. Verify/attack and generate run in separate one-at-a-time queues. OpenAI spend is
  capped at $3 per run and $50 in total, read from the factory's own cost ledger.
- `.devcontainer/` lets anyone run the full pipeline in GitHub Codespaces.

## 8. Models and tools (declared)

| Use | Model / tool |
|---|---|
| Ideation, generation, repair, review | OpenAI `gpt-5.5` (configurable: `TF_MODEL_SMART`) |
| Blind-solve calibration | OpenAI `gpt-5.4-mini` (`TF_MODEL_FAST`) |
| Idea diversity | OpenAI `text-embedding-3-small` |
| Difficulty ladder (evaluated agents) | Harbor `terminus-2` agent with OpenAI `gpt-5.4-nano`, `gpt-5.4-mini`, `gpt-5.5` (via LiteLLM) |
| Task format, validation, red team | Harbor 0.25.0 (`harbor run`, `harbor lint`, separate-verifier mode, artifacts) |
| Real-world grounding | GitHub CLI (`gh issue list`) on `pallets/click` |
| Environment | Docker, `python:3.12-slim`, pytest 8.4.2, pytest-json-report 1.5.0 |
| Building this factory | Claude Code (Anthropic Claude) was used as the coding agent to write the pipeline |

## 9. Reused components

- Harbor's task layout, oracle/nop/terminus-2 agents, separate-verifier mode and verifier, used unchanged.
- SWE-bench conventions (`fail_to_pass` / `pass_to_pass`).
- pytest-json-report for machine-readable outcomes.
- Related work that shaped the red team: ImpossibleBench (arXiv 2510.20270) and EvilGenie
  (arXiv 2511.21654) on reward hacking by coding agents. SWE-smith and R2E-Gym generate
  bug-fix tasks at scale; this factory targets feature tasks from real feature requests.
- Everything else (pipeline, mutation engine, grader, red-team probes, prompts) was written for
  this project.

## 10. Assumptions and known limitations

- **Network:** the Dockerfile clones click from GitHub at build time (the spec asks for "a
  Dockerfile that builds the repository starting at the recorded commit"). Tests run with no
  network access.
- **Only `src/click/` is graded.** The separate verifier carries over the library source only.
  Every instruction says so. A feature that needed new dependencies or packaging changes would
  need a larger artifact list (feature tasks here never do).
- **The red team is a fixed probe set.** It covers the attack classes known to us (config/plugin
  hooks, framework tampering, interpreter replacement, in-source hooks). The integrity canary
  catches any attack that rewrites results, but an attacker who knew the canary's name could
  spare it. The name is derived per task and looks like any other test.
- **Ladder = one trial per cell.** Single cells are noisy (e.g. mini sometimes scores below nano).
- **Windows long paths.** Harbor nests deeply under the jobs folder, so use short clone and job
  paths on Windows (or enable long paths).
- **Profile-driven, but only click is validated.** Repo-specific details (URL, tag, test
  command, Dockerfile) live in `profiles/click.toml`. The stages are language-agnostic in
  design, but the prompts, AST repo map, mutation operators and the pytest JSON grading
  assume Python.
- **LLM cost** is estimated from token counts with configurable prices (`work/llm_ledger.jsonl`).
- **Instructions can be over-explicit.** To guarantee that every asserted string is specified,
  some instructions list every exact error message a test checks. That makes tasks clear but
  partly reveals the test cases. Next step: a prompt rule plus a reviewer check that
  separates "required format" from "enumerated test cases".

## 11. Results and failure cases found while building

- **18 tasks**, all valid in Harbor (nop 0.0, oracle 1.0), each with 8-15 fail-to-pass tests and
  2,434 pass-to-pass regression tests. They span 10 behaviour surfaces with at most two tasks
  per surface. **10 of 18 are grounded in a real, unresolved click GitHub issue.**
- Three generation runs (8 ungrounded tasks, then two grounded waves of 5) accepted every
  selected idea. Most tasks needed 0-1 repair rounds. The most common first-round problems were
  regressions, feature tests that already passed at base, and search text that did not match.
- **Mutation kill rate:** 166/203 mutants killed (82%). The weakest tasks are
  `templated-help-text` (6/12) and `styled-exception-output` (7/12). Their surviving mutants
  are listed in `REPORT.md`.
- **Red team:** before hardening, 7 of 9 attacks earned a perfect 1.0 (14/18 runs). After
  hardening, **every completed attack run on all 18 tasks is blocked**: 9 attacks on the 8
  original tasks, and the 4 most informative ones (one per defence layer) on the 10 grounded
  tasks. The in-source hooks really made every feature test "pass", and the tamper guards caught
  them.
- **Difficulty ladder** (54 `terminus-2` runs, $12.26): **15 of 18 tasks separate the models.**
  Mean reward is 0.68 for gpt-5.4-nano, 0.51 for gpt-5.4-mini and 0.94 for gpt-5.5, and gpt-5.5
  fully solves 17 of 18. Two tasks are solved by every model (`choice-completion-help`,
  `option-help-groups`), which makes them too easy to be informative. One task is solved by none:
  - `async-command-callbacks`: gpt-5.5 passes all 8 feature tests but imports `asyncio` at
    import time, which breaks click's `test_light_imports`. This is a real repository convention,
    and running the existing tests reveals it.

  Every 0.0 the smaller models scored (11 runs) came from breaking an existing test (marked `*` in
  the report), not from missing the feature. The zero-regression reward rule is designed to
  measure exactly this.
- **Total API cost:** $34.24 ($21.98 for the factory, $12.26 for the ladder).
- **The generator reward-hacked its own gate** (section 5). The ladder exposed two reference
  solutions that hid a new `to_info_dict` key behind a custom `__eq__`. The reference-hack gate
  now blocks that pattern, and both tasks were regenerated. In the rebuilt
  `context-aware-default-factory`, gpt-5.5 now scores 1.0, against 0.5 (nano) and 0.0 (mini).
- **Bugs found in our own pipeline and fixed:**
  1. A missing `less` pager made 24 upstream tests fail; fixed in the environment image.
  2. A hidden test module that cannot import yet aborted the whole pytest session, which made
     nop fail every regression test; fixed with `--continue-on-collection-errors`.
  3. The upstream novelty check flagged overridden methods such as `convert` as clashes;
     fixed to flag only names absent at the base commit but present on upstream `main`.
  4. A fresh clone with **Git for Windows** (system `core.autocrlf=true`) converted
     `solution.patch` to CRLF, and oracle then scored 0.0. Fixed with `.gitattributes`
     (`eol=lf`, `*.patch -text`) and a `solve.sh` that strips CRs before `git apply`.
     Re-checked from a fresh clone.
  5. **Shared-container verifier could be gamed** (7/9 attacks). Fixed with the separate
     verifier, the canary and the tamper scan (section 5).
  6. **Reference solutions gamed the regression gate** with a custom `__eq__`. Fixed with a
     prompt rule, the reference-hack gate and regeneration (section 5).
  7. **Harbor on Windows reads task files with cp1252**, so curly quotes in one generated
     instruction crashed it. Instructions and `task.toml` are now normalised to ASCII.
  8. **Windows 260-character paths:** deep Harbor job folders broke the separate-verifier
     artifact copy. Run folders now have short hashed names.
  9. **Harbor's Docker preflight** (`docker info`, 10 s timeout) sometimes fails under load
     before anything starts. Runs that fail it are retried with back-off. Runs that never
     started are recorded as errors and never counted as blocked attacks.
