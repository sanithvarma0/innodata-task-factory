"""Stage 1 - propose feature ideas and select a substantively diverse subset."""

from __future__ import annotations

import json
import math
import re

from .config import Profile, Settings
from .llm import LLM
from .repo import Repo

# Behaviour surfaces of a CLI toolkit. Selection keeps at most one task per surface,
# so the 5 tasks differ in behaviour, rules and interactions, not just wording.
SURFACES = {
    "param_type": "a new ParamType with its own parsing/validation rules",
    "option_constraints": "rules between options/arguments (mutual exclusion, dependencies, counts)",
    "command_dispatch": "how groups resolve, alias, suggest or chain subcommands",
    "help_formatting": "what help/usage/epilog output looks like",
    "value_sources": "where values come from (env vars, defaults, config maps, prompts) and precedence",
    "testing_utils": "CliRunner / Result capabilities for testing CLIs",
    "terminal_ui": "termui helpers: progress bars, prompts, confirmation, styling",
    "shell_completion": "shell completion behaviour",
    "error_reporting": "exceptions, exit codes and error messages",
    "context_lifecycle": "Context state, callbacks, resource and teardown handling",
}

SYSTEM = """You are a senior maintainer of the Python library `click` designing realistic
feature-development tasks for evaluating AI coding agents.

A good task:
- adds a NEW feature or an opt-in change of existing behaviour, the kind of thing a real
  user would file as a feature request; it is NOT a bug fix and NOT a refactor;
- is fully specifiable in a short written spec with exact public names, signatures,
  defaults, error types and messages, so hidden tests can check it objectively;
- has 5-8 concrete, testable behaviour rules including edge cases and error cases;
- is backward compatible: every existing test must keep passing (new behaviour is opt-in);
- needs roughly 40-250 lines of library code, touching 1-3 source files;
- does not need network access, real credentials, a TTY, or timing/sleep-based behaviour;
- does NOT already exist in click (neither at the base release nor on the upstream main branch).
Respond with JSON only."""


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


GROUNDING = """
Real feature requests from the upstream issue tracker (still unresolved: open, or closed as
"not planned"). EVERY idea must be grounded in exactly one of these issues:
- set "source_issue" to its number;
- the feature must solve the problem that issue describes; you may scope it down to a
  self-contained, opt-in, backward-compatible version that meets all task rules above;
- skip issues that are bug reports, documentation, typing, packaging, large rewrites, or
  that cannot be tested objectively; use each issue at most once.
<issues>
{issues}
</issues>
"""


def propose(repo: Repo, llm: LLM, settings: Settings, n_candidates: int,
            avoid: list[str] | None = None, seed_note: str = "",
            issues: list[dict] | None = None) -> list[dict]:
    profile: Profile = repo.profile
    upstream_changes = repo.upstream_text("CHANGES.md")[:12_000]
    surfaces = "\n".join(f"- {k}: {v}" for k, v in SURFACES.items())
    avoid_text = "\n".join(f"- {a}" for a in (avoid or [])) or "- (none)"
    grounding = ""
    if issues:
        from .issues import prompt_block

        grounding = GROUNDING.format(issues=prompt_block(issues))
    issue_field = '\n  "source_issue": 1234,' if issues else ""
    user = f"""Repository: {profile.repo_url} at release {profile.base_ref} (commit {repo.base_commit}).

Public API outline of the source tree at that commit:
<repo_map>
{repo.repo_map()}
</repo_map>

Recent upstream changelog (features listed here ALREADY EXIST or are in progress upstream - do not propose them):
<changes>
{upstream_changes}
</changes>

Existing test files (for reference_tests): {", ".join(repo.test_files())}

Behaviour surfaces (use these keys for "surface"):
{surfaces}

Ideas already used - do not repeat or closely paraphrase:
{avoid_text}
{seed_note}{grounding}
Propose {n_candidates} feature ideas, spread over as many DIFFERENT surfaces as possible
(at most two ideas per surface). Return JSON:
{{"ideas": [{{{issue_field}
  "slug": "kebab-case-short-name",
  "title": "Short feature title",
  "surface": "one of the surface keys",
  "user_story": "1-2 sentences: who needs it and why",
  "public_api": ["exact new/changed public names and signatures"],
  "behaviour_rules": ["5-8 precise, testable rules incl. edge and error cases"],
  "files_to_modify": ["src/click/..."],
  "reference_tests": ["tests/... files whose style/fixtures the new tests should follow"],
  "difficulty": "easy|medium|hard",
  "why_new": "why this does not exist in click today"
}}]}}"""
    data = llm.json_call(settings.model_smart, SYSTEM, user, purpose="ideate", reasoning="medium")
    ideas = data.get("ideas", [])
    valid_files = set(repo.source_files())
    valid_tests = set(repo.test_files())
    by_number = {i["number"]: i for i in (issues or [])}
    used_issues: set[int] = set()
    cleaned = []
    for idea in ideas:
        idea["slug"] = re.sub(r"[^a-z0-9-]+", "-", idea.get("slug", "").lower()).strip("-")[:40]
        idea["files_to_modify"] = [f for f in idea.get("files_to_modify", []) if f in valid_files]
        idea["reference_tests"] = [f for f in idea.get("reference_tests", []) if f in valid_tests][:2]
        if issues:
            try:
                number = int(str(idea.get("source_issue", "")).lstrip("#"))
            except ValueError:
                continue
            if number not in by_number or number in used_issues:
                continue  # must cite a real, unused candidate issue
            used_issues.add(number)
            src = by_number[number]
            idea["source_issue"] = {"number": number, "title": src["title"], "url": src["url"],
                                    "state": src["state"]}
        if idea["slug"] and idea["files_to_modify"] and idea.get("surface") in SURFACES:
            cleaned.append(idea)
    return cleaned


def idea_text(idea: dict) -> str:
    return " ".join([idea.get("title", ""), idea.get("user_story", ""),
                     " ".join(idea.get("public_api", [])), " ".join(idea.get("behaviour_rules", []))])


def select_diverse(ideas: list[dict], llm: LLM, settings: Settings, k: int,
                   max_similarity: float = 0.80, taken: list[dict] | None = None,
                   per_surface: int = 1) -> list[dict]:
    """Greedy pick: at most `per_surface` ideas per surface, embedding similarity below a threshold.

    Records the similarity of each selected idea to its nearest neighbour so the
    variation evidence can be reported.
    """
    taken = list(taken or [])
    pool = ideas + taken
    if not pool:
        return []
    vectors = llm.embed([idea_text(i) for i in pool], settings.embed_model)
    vec = {id(i): v for i, v in zip(pool, vectors)}
    order = {"medium": 0, "hard": 1, "easy": 2}
    candidates = sorted(ideas, key=lambda i: order.get(i.get("difficulty", "medium"), 3))
    chosen: list[dict] = []
    for idea in candidates:
        if len(chosen) >= k:
            break
        others = taken + chosen
        if sum(o.get("surface") == idea.get("surface") for o in others) >= per_surface:
            continue
        sims = [_cosine(vec[id(idea)], vec[id(o)]) for o in others]
        nearest = max(sims) if sims else 0.0
        if nearest >= max_similarity:
            continue
        idea["nearest_similarity"] = round(nearest, 3)
        chosen.append(idea)
    return chosen


def dump(ideas: list[dict]) -> str:
    return json.dumps(ideas, indent=2, ensure_ascii=False)
