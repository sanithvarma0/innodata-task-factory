"""Stage 6 - the official validation matrix, run with the real Harbor CLI.

  nop    : harbor run -p <task> -a nop    -k 1 -o <out> --no-delete -y   -> expect 0.0
  oracle : harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y   -> expect 1.0
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def harbor_bin() -> str:
    exe = Path(sys.executable).parent / ("harbor.exe" if sys.platform == "win32" else "harbor")
    return str(exe) if exe.exists() else (shutil.which("harbor") or "harbor")


def harbor_env() -> dict:
    """Harbor reads task files with the default encoding; force UTF-8 on Windows."""
    import os

    return {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


PREFLIGHT_FAIL = "Docker daemon is not running"


def run_harbor(cmd: list[str], attempts: int = 4) -> subprocess.CompletedProcess:
    """Run a harbor command; retry when Harbor gives up in its preflight.

    Harbor runs `docker info` with a 10 s timeout before doing anything. Under load Docker
    Desktop sometimes answers slower than that, and Harbor then exits saying Docker is not
    running, before any container starts, so retrying is safe.
    """
    proc = None
    for i in range(attempts):
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=harbor_env())
        if PREFLIGHT_FAIL not in (proc.stdout + proc.stderr):
            return proc
        time.sleep(20 * (i + 1))
    return proc


def run_agent(task_dir: Path, agent: str, jobs_root: Path) -> dict:
    out = jobs_root / task_dir.name / agent
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    cmd = [harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-k", "1", "-o", str(out), "--no-delete", "-y"]
    started = time.time()
    proc = run_harbor(cmd)
    elapsed = round(time.time() - started, 1)
    (out / "harbor_stdout.log").write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    trials = list(out.glob("*/*/result.json"))
    reward = None
    exception = None
    grading = None
    for trial in trials:
        data = json.loads(trial.read_text(encoding="utf-8"))
        vr = data.get("verifier_result") or {}
        reward = (vr.get("rewards") or {}).get("reward")
        if data.get("exception_info"):
            exception = str(data["exception_info"])[:500]
        g = trial.parent / "verifier" / "grading.json"
        if g.exists():
            grading = json.loads(g.read_text(encoding="utf-8"))
    ok = reward is not None and abs(reward - EXPECTED[agent]) < 1e-9
    return {
        "agent": agent,
        "command": " ".join(["harbor", *cmd[1:]]),
        "reward": reward,
        "expected": EXPECTED[agent],
        "pass": ok,
        "exception": exception,
        "exit_code": proc.returncode,
        "seconds": elapsed,
        "grading": {k: v for k, v in (grading or {}).items() if not isinstance(v, list)},
        "jobs_dir": str(out),
    }


def lint(task_dir: Path) -> list[dict]:
    proc = subprocess.run([harbor_bin(), "lint", "--json", str(task_dir)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return [{"raw": proc.stdout[-500:]}]


def validate_task(task_dir: Path, jobs_root: Path) -> dict:
    result = {"task": task_dir.name, "lint": lint(task_dir)}
    for agent in ("nop", "oracle"):
        result[agent] = run_agent(task_dir, agent, jobs_root)
    result["valid"] = result["nop"]["pass"] and result["oracle"]["pass"]
    return result


def validate_all(task_dirs: list[Path], jobs_root: Path, parallel: int = 3, log=print) -> list[dict]:
    def one(td: Path) -> dict:
        r = validate_task(td, jobs_root)
        log(f"  harbor {td.name}: nop={r['nop']['reward']} oracle={r['oracle']['reward']} "
            f"-> {'VALID' if r['valid'] else 'INVALID'}")
        return r

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        return list(pool.map(one, task_dirs))
