"""Stage 2 - turn an idea into instruction + reference patch + hidden tests.

Loop: the LLM proposes search/replace edits and a test file, the factory applies
them to a clean worktree at the base commit, runs the real test suite in Docker
with and without the patch, and feeds concrete failures back until:
  * every new feature test FAILS at the base commit and PASSES with the patch,
  * every pre-existing test that passed before still passes (no regressions),
  * there are at least `min_feature_tests` fail-to-pass tests.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import Profile, Settings
from .docker_env import RunResult, failure_digest, run_suite
from .llm import LLM
from .repo import Repo, unified_diff

SYSTEM = """You are a senior maintainer of the Python library `click`. You turn a feature idea
into a complete, self-consistent task package:
1. instruction_md - the feature request a developer (or AI agent) will receive. It is the ONLY
   thing they see. Write it like a precise GitHub feature issue: short motivation, then a
   numbered list of required behaviours, the exact public API (names, signatures, defaults,
   exported from where), exact error types and exact message strings wherever tests check
   them, and 1-2 short usage examples. Do NOT include implementation code, do NOT mention
   hidden tests, test file names or internal helper names that tests do not need.
2. edits - the reference implementation as search/replace edits on source files. Each
   `search` must be copied EXACTLY (including indentation and blank lines) from the provided
   file content and must occur exactly once in that file; keep it short but unique (3-15
   lines). Only edit files under the source tree; never edit tests or docs. Match the
   repo's style, typing and docstrings. Keep all existing behaviour unchanged.
   NEVER make existing tests pass by special-casing them: do not add or override __eq__,
   __ne__ or __hash__, do not inspect the caller, the call stack or pytest, and do not add
   new keys to existing serialised output (e.g. to_info_dict) that existing tests compare
   exactly. If a requirement conflicts with existing tests, drop that requirement from
   instruction_md and from the tests instead.
3. test_file - a pytest module with 6-12 focused tests. Rules:
   - test ONLY behaviour stated in instruction_md; every exact string a test asserts on
     must appear verbatim in instruction_md;
   - import new names inside each test function (e.g. `from click import X` inside the
     test) so one missing name does not hide the other results;
   - every test must FAIL on the unmodified library and PASS with the implementation;
     do not write tests that would already pass today;
   - deterministic: no network, no sleeps, no real TTY, no reliance on the terminal width
     unless set explicitly; use click.testing.CliRunner and the repo's existing fixtures;
   - cover the main path, each rule, edge cases and error cases.
Respond with JSON only."""

SCHEMA = """Return JSON:
{
  "instruction_md": "markdown text",
  "edits": [{"path": "src/click/....py", "search": "exact existing text", "replace": "new text"}],
  "new_files": [{"path": "src/click/....py", "content": "full content"}],
  "test_file": "full pytest module source",
  "notes": "one paragraph: design decisions"
}"""


@dataclass
class Attempt:
    round: int
    ok: bool
    problem: str = ""
    f2p: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


@dataclass
class Generated:
    idea: dict
    instruction: str
    patch: str
    test_name: str
    test_file: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    feature_nodeids: list[str]
    attempts: list[Attempt]
    notes: str = ""


class EditError(Exception):
    pass


def apply_edits(wt: Path, response: dict, profile: Profile) -> None:
    allowed = tuple(d.rstrip("/") + "/" for d in profile.source_dirs)
    for nf in response.get("new_files") or []:
        path = nf.get("path", "")
        if not path.startswith(allowed):
            raise EditError(f"new file outside source tree: {path}")
        dest = wt / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(nf.get("content", ""), encoding="utf-8", newline="\n")
    for i, edit in enumerate(response.get("edits") or []):
        path = edit.get("path", "")
        if not path.startswith(allowed):
            raise EditError(f"edit {i} outside source tree: {path}")
        file = wt / path
        if not file.exists():
            raise EditError(f"edit {i}: file does not exist: {path}")
        text = file.read_text(encoding="utf-8")
        search, replace = edit.get("search", ""), edit.get("replace", "")
        count = text.count(search) if search else 0
        if count != 1:
            # tolerate trailing-whitespace differences on each line
            norm = lambda s: "\n".join(line.rstrip() for line in s.split("\n"))
            ntext, nsearch = norm(text), norm(search)
            if search and ntext.count(nsearch) == 1:
                text, search = ntext, nsearch
            else:
                snippet = search[:300]
                raise EditError(
                    f"edit {i} on {path}: search text found {count} times (must be exactly 1). "
                    f"Search began with:\n{snippet}"
                )
        file.write_text(text.replace(search, replace, 1), encoding="utf-8", newline="\n")


def _context(repo: Repo, idea: dict, max_chars: int = 240_000) -> str:
    parts = []
    files = list(dict.fromkeys(idea["files_to_modify"] + ["src/click/__init__.py"]))
    for rel in files:
        parts.append(f'<file path="{rel}">\n{repo.read(rel)}\n</file>')
    conftest = f"{repo.profile.tests_dir}/conftest.py"
    if conftest in repo.test_files():
        parts.append(f'<file path="{conftest}">\n{repo.read(conftest)}\n</file>')
    for rel in idea.get("reference_tests", [])[:1]:
        text = repo.read(rel)
        parts.append(f'<file path="{rel}" note="style reference, first 200 lines">\n'
                     + "\n".join(text.splitlines()[:200]) + "\n</file>")
    out = "\n\n".join(parts)
    return out[:max_chars]


_REFERENCE_HACK = re.compile(
    r"def\s+__(eq|ne|hash)__\s*\(|sys\._getframe|inspect\.(stack|currentframe)|['\"]_?pytest['\"]\s+in\s+sys\.modules"
)


def reference_hacks(patch: str) -> list[str]:
    """Added lines that suggest the reference patch games existing tests instead of
    implementing the feature (found in practice: dict subclasses whose __eq__ hides a new
    to_info_dict key from upstream exact-equality tests)."""
    return [line[1:].strip() for line in patch.splitlines()
            if line.startswith("+") and not line.startswith("+++") and _REFERENCE_HACK.search(line)]


def _evaluate(repo: Repo, image: str, patch: str, test_rel: str, test_src: str,
              min_tests: int) -> tuple[Attempt, RunResult, RunResult]:
    profile = repo.profile
    files = {test_rel: test_src}
    hacks = reference_hacks(patch)
    if hacks:
        return Attempt(0, False, (
            "The reference implementation games the existing tests instead of staying compatible "
            "with them (overriding __eq__/__ne__/__hash__ or inspecting the caller/pytest is not "
            "allowed):\n" + "\n".join(f"- {h}" for h in hacks[:10]) +
            "\nIf a requirement cannot be met without breaking existing tests, remove that "
            "requirement from instruction_md and from the tests.")), RunResult(), RunResult()
    base = run_suite(profile, image, None, files)
    after = run_suite(profile, image, patch, files)
    if not after.patch_applied:
        return Attempt(0, False, "The patch failed to apply:\n" + after.log), base, after
    feature = sorted(n for n in set(base.outcomes) | set(after.outcomes) if n.startswith(test_rel))
    existing_before = [n for n in base.outcomes if not n.startswith(test_rel) and base.passed(n)]
    regressions = [n for n in existing_before if not after.passed(n)]
    f2p = [n for n in feature if after.passed(n) and not base.passed(n)]
    already = [n for n in feature if base.passed(n)]
    failing_after = [n for n in feature if not after.passed(n)]
    stats = {"feature_tests": len(feature), "fail_to_pass": len(f2p), "pass_at_base": len(already),
             "failing_with_patch": len(failing_after), "regressions": len(regressions),
             "existing_passing": len(existing_before)}
    problems = []
    if not feature:
        problems.append("No feature tests were collected from the test file. Collection output:\n"
                        + "\n".join(after.collect_errors)[:3000] + "\n" + after.log[-2000:])
    if regressions:
        problems.append("These PRE-EXISTING tests pass at the base commit but FAIL with your patch "
                        "(the implementation must stay backward compatible):\n"
                        + failure_digest(after, regressions))
    if failing_after:
        problems.append("These feature tests FAIL with your implementation applied (fix the "
                        "implementation or the test, whichever is wrong):\n"
                        + failure_digest(after, failing_after))
    if already:
        problems.append("These feature tests already PASS on the unmodified library, so they do "
                        "not test the new feature. Rewrite them to check new behaviour or drop "
                        "them:\n" + "\n".join(f"- {n}" for n in already))
    if feature and not failing_after and not regressions and len(f2p) < min_tests:
        problems.append(f"Only {len(f2p)} fail-to-pass tests; at least {min_tests} are required. "
                        "Add tests for more of the behaviour rules and edge/error cases.")
    attempt = Attempt(0, not problems, "\n\n".join(problems), f2p, stats)
    return attempt, base, after


def generate(repo: Repo, image: str, llm: LLM, settings: Settings, idea: dict,
             log=print) -> Generated | None:
    profile = repo.profile
    slug = idea["slug"].replace("-", "_")
    test_rel = f"{profile.tests_dir}/{profile.feature_test_prefix}{slug}.py"
    context = _context(repo, idea)
    base_prompt = f"""Feature idea:
{json.dumps(idea, indent=2, ensure_ascii=False)}

Source files at the base commit (edit these; `search` strings must match them exactly):
{context}

The hidden test file will be saved as `{test_rel}` and run with the whole suite using:
{profile.test_command}
{SCHEMA}"""
    attempts: list[Attempt] = []
    previous: dict | None = None
    feedback = ""
    for rnd in range(settings.max_repair_rounds + 1):
        user = base_prompt
        if previous is not None:
            user += ("\n\nYour previous answer (edits are always applied to the ORIGINAL base files "
                     "shown above, so return the COMPLETE corrected answer, not a delta):\n"
                     + json.dumps(previous, ensure_ascii=False)[:120_000]
                     + "\n\nProblems found when it was applied and run in the real environment:\n"
                     + feedback
                     + "\n\nReturn the full corrected JSON answer.")
        response = llm.json_call(settings.model_smart, SYSTEM, user,
                                 purpose=f"generate:{idea['slug']}:r{rnd}", reasoning="medium")
        wt = repo.worktree(f"gen-{idea['slug']}")
        try:
            try:
                apply_edits(wt, response, profile)
            except EditError as err:
                feedback = f"Applying your edits failed: {err}"
                attempts.append(Attempt(rnd, False, feedback))
                log(f"  [{idea['slug']}] round {rnd}: edit failed")
                previous = response
                continue
            patch = unified_diff(wt)
        finally:
            repo.drop_worktree(wt)
        test_src = response.get("test_file", "")
        if not patch.strip() or not test_src.strip():
            feedback = "The answer had an empty implementation or an empty test file."
            attempts.append(Attempt(rnd, False, feedback))
            previous = response
            continue
        attempt, base, after = _evaluate(repo, image, patch, test_rel, test_src, settings.min_feature_tests)
        attempt.round = rnd
        attempts.append(attempt)
        log(f"  [{idea['slug']}] round {rnd}: {'OK' if attempt.ok else 'retry'} {attempt.stats}")
        if attempt.ok:
            feature = [n for n in after.outcomes if n.startswith(test_rel)]
            p2p = sorted(n for n in after.outcomes
                         if n not in attempt.f2p and base.passed(n) and after.passed(n))
            return Generated(
                idea=idea,
                instruction=response.get("instruction_md", ""),
                patch=patch,
                test_name=test_rel,
                test_file=test_src,
                fail_to_pass=sorted(attempt.f2p),
                pass_to_pass=p2p,
                feature_nodeids=sorted(feature),
                attempts=attempts,
                notes=response.get("notes", ""),
            )
        previous = response
        feedback = attempt.problem[:20_000]
    log(f"  [{idea['slug']}] gave up after {len(attempts)} rounds")
    return None


def added_public_names(patch: str) -> list[str]:
    """Names of new top-level defs/classes in the patch (for the upstream novelty check)."""
    names = re.findall(r"^\+\s*(?:def|class)\s+([A-Za-z][A-Za-z0-9_]*)", patch, flags=re.M)
    return sorted({n for n in names if not n.startswith("_")})
