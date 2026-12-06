"""Stage 10 - difficulty ladder: real agents, real Harbor runs.

Every task is attempted by Harbor's reference agent (terminus-2) driven by models of
different strength. The grid of rewards shows which tasks separate strong models from
weak ones; a task that every model solves, or that no model solves, says little about
an agent. Rewards come from the task's own (hardened) verifier.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .harbor_validate import harbor_bin, run_harbor


def run_one(task_dir: Path, agent: str, model: str, jobs_root: Path, max_turns: int = 40,
            reasoning: str | None = None) -> dict:
    tag = model.split("/")[-1] + (f"-{reasoning}" if reasoning else "")
    # short folder names: Windows paths are limited to 260 characters and Harbor nests deeply
    out = jobs_root / hashlib.sha1(f"{task_dir.name}/{agent}/{tag}".encode()).hexdigest()[:10]
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    cmd = [harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-m", model,
           "--ak", f"max_turns={max_turns}", "-k", "1", "-o", str(out), "-y"]
    if reasoning:
        cmd += ["--ak", f"reasoning_effort={reasoning}"]
    started = time.time()
    proc = run_harbor(cmd)
    (out / "harbor_stdout.log").write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    row = {"task": task_dir.name, "agent": agent, "model": model, "reasoning": reasoning,
           "max_turns": max_turns, "reward": None, "cost_usd": None, "input_tokens": None,
           "output_tokens": None, "exception": None, "seconds": round(time.time() - started, 1)}
    for trial in out.glob("*/*/result.json"):
        data = json.loads(trial.read_text(encoding="utf-8"))
        row["reward"] = ((data.get("verifier_result") or {}).get("rewards") or {}).get("reward")
        ar = data.get("agent_result") or {}
        row["cost_usd"] = ar.get("cost_usd")
        row["input_tokens"] = ar.get("n_input_tokens")
        row["output_tokens"] = ar.get("n_output_tokens")
        if data.get("exception_info"):
            row["exception"] = str(data["exception_info"])[:300]
        g = trial.parent / "verifier" / "grading.json"
        if g.exists():
            grading = json.loads(g.read_text(encoding="utf-8"))
            row["feature_passed"] = grading.get("fail_to_pass_passed")
            row["feature_total"] = grading.get("fail_to_pass_total")
            row["regressions"] = len(grading.get("pass_to_pass_failed", []))
            row["tamper_detected"] = grading.get("tamper_detected")
    return row


def run_ladder(task_dirs: list[Path], rungs: list[dict], jobs_root: Path, parallel: int = 4,
               log=print, skip: set | None = None) -> list[dict]:
    """Run every (task, rung) pair; `skip` holds (task, model) pairs already done (resumable)."""
    skip = skip or set()
    jobs = [(td, r) for r in rungs for td in task_dirs if (td.name, r["model"]) not in skip]

    def one(job):
        td, r = job
        row = run_one(td, r.get("agent", "terminus-2"), r["model"], jobs_root,
                      max_turns=r.get("max_turns", 40), reasoning=r.get("reasoning"))
        log(f"  ladder {td.name} / {r['model']}{'/' + r['reasoning'] if r.get('reasoning') else ''}: "
            f"reward={row['reward']} cost=${row['cost_usd']}")
        return row

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        return list(pool.map(one, jobs))
