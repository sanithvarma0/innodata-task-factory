"""Stage 5 (optional) - blind-solve calibration.

A separate, smaller model gets ONLY instruction.md plus the full source tree (no
tests, no solution, no hint about which files to touch) and makes one attempt.
The hidden tests then grade it with the official reward rule. This shows each
task is solvable from its instruction and gives a difficulty signal.
"""

from __future__ import annotations

from .config import Settings
from .docker_env import run_suite
from .generate import EditError, apply_edits
from .llm import LLM
from .repo import Repo, unified_diff

SYSTEM = """You are a software engineer working in the `click` repository. Implement the
feature request below. Return search/replace edits; each `search` must be copied exactly
from the given files and occur exactly once. Only edit source files under src/.
Respond with JSON only: {"edits": [{"path": "...", "search": "...", "replace": "..."}],
"new_files": [{"path": "...", "content": "..."}]}"""


def blind_solve(repo: Repo, image: str, llm: LLM, settings: Settings, instruction: str,
                test_rel: str, test_src: str, f2p: list[str], p2p: list[str], slug: str) -> dict:
    files = "\n\n".join(f'<file path="{rel}">\n{repo.read(rel)}\n</file>' for rel in repo.source_files())
    user = f"<feature_request>\n{instruction}\n</feature_request>\n\n<repository>\n{files}\n</repository>"
    model = settings.model_fast
    patch = ""
    edit_retries = 0
    prompt = user
    # Up to 2 retries when the edits do not apply (feedback is about edit format only -
    # the solver never sees the hidden tests or their results).
    for attempt in range(3):
        try:
            response = llm.json_call(model, SYSTEM, prompt, purpose=f"calibrate:{slug}:a{attempt}",
                                     reasoning="medium")
        except Exception as err:  # noqa: BLE001
            return {"model": model, "reward": None, "error": str(err)[:300]}
        wt = repo.worktree(f"cal-{slug}")
        try:
            try:
                apply_edits(wt, response, repo.profile)
                patch = unified_diff(wt)
                break
            except EditError as err:
                edit_retries += 1
                prompt = (user + "\n\nYour previous edits could not be applied: " + str(err)[:600]
                          + "\nCopy `search` text exactly from the files above and return the full answer again.")
        finally:
            repo.drop_worktree(wt)
    if not patch:
        return {"model": model, "reward": 0.0, "error": "edits never applied", "edit_retries": edit_retries}
    res = run_suite(repo.profile, image, patch, {test_rel: test_src})
    if not res.patch_applied:
        return {"model": model, "reward": 0.0, "error": "patch did not apply"}
    passed_f2p = sum(res.passed(n) for n in f2p)
    regress = [n for n in p2p if not res.passed(n)]
    reward = 0.0 if regress else (passed_f2p / len(f2p) if f2p else 0.0)
    return {"model": model, "reward": round(reward, 3), "feature_passed": passed_f2p,
            "feature_total": len(f2p), "regressions": len(regress), "edit_retries": edit_retries}
