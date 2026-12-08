"""Run one live-lab job and narrate it on stdout.

usage: python lab/run_job.py <job_dir>     (reads <job_dir>/spec.json)

Plain lines are the live log. Two kinds of marker lines drive the web UI:
  @@stage <name> <pending|running|done|failed>
  @@result <json>
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from taskfactory.harbor_validate import harbor_bin, harbor_env  # noqa: E402

TASKS = ROOT / "tasks" / "click-8.5.1"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")


def say(msg: str = "") -> None:
    # paths relative to the repo: the public log should not show the VM's home folder
    print(msg.replace(str(ROOT) + os.sep, "").replace(str(ROOT), "."), flush=True)


def stage(name: str, state: str) -> None:
    say(f"@@stage {name} {state}")


def stream(cmd: list[str], cwd: Path = ROOT, env: dict | None = None, quiet: re.Pattern | None = None,
           heartbeat: str = "still running") -> int:
    """Run a command, echo its output line by line, and print a heartbeat during long silences."""
    say("$ " + " ".join(["harbor" if c == harbor_bin() else c for c in cmd]).replace(str(ROOT) + os.sep, ""))
    proc = subprocess.Popen(cmd, cwd=cwd, env=env or harbor_env(), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1)
    last = [time.time()]
    started = time.time()
    done = threading.Event()

    def beat() -> None:
        while not done.wait(5):
            if time.time() - last[0] >= 20:
                say(f"  ... {heartbeat} ({int(time.time() - started)} s)")
                last[0] = time.time()

    threading.Thread(target=beat, daemon=True).start()
    seen = set()
    for raw in proc.stdout:
        for part in ANSI.sub("", raw).replace("\r", "\n").split("\n"):
            line = part.rstrip()
            if not line.strip() or (quiet and quiet.search(line)):
                continue
            if line in seen and len(line) < 160:   # progress bars repeat themselves
                continue
            seen.add(line)
            say(line)
            last[0] = time.time()
    code = proc.wait()
    done.set()
    return code


def harbor_trial(task_dir: Path, agent: str, out: Path) -> dict:
    """One `harbor run`, streamed, then parsed like taskfactory.harbor_validate.run_agent."""
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    stream([harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-k", "1", "-o", str(out), "-y"],
           heartbeat=f"Harbor {agent}: container running the test suite")
    reward, grading = None, {}
    for trial in out.glob("*/*/result.json"):
        data = json.loads(trial.read_text(encoding="utf-8"))
        reward = ((data.get("verifier_result") or {}).get("rewards") or {}).get("reward")
        g = trial.parent / "verifier" / "grading.json"
        if g.exists():
            grading = {k: v for k, v in json.loads(g.read_text(encoding="utf-8")).items() if not isinstance(v, list)}
    return {"reward": reward, "grading": grading, "seconds": round(time.time() - started)}


def grading_line(g: dict) -> str:
    keys = [k for k in g if not isinstance(g[k], (dict, list))]
    return ", ".join(f"{k}={g[k]}" for k in keys[:8])


# --------------------------------------------------------------------- verify
def verify(spec: dict, job_dir: Path) -> dict:
    task = TASKS / spec["task"]
    say(f"Task: {spec['task']}")
    say("The spec says a valid task scores 0.0 when the agent does nothing (nop)")
    say("and 1.0 when the reference solution is applied (oracle). Running both with the real Harbor CLI.")
    res = {}
    for agent, expect in (("nop", 0.0), ("oracle", 1.0)):
        stage(f"harbor {agent}", "running")
        say("")
        say(f"== harbor run -a {agent} (expect reward {expect}) ==")
        r = harbor_trial(task, agent, job_dir / "jobs" / agent)
        ok = r["reward"] is not None and abs(r["reward"] - expect) < 1e-9
        say(f"-> {agent}: reward = {r['reward']}  ({'as expected' if ok else 'UNEXPECTED'}, {r['seconds']} s)")
        if r["grading"]:
            say(f"   grading: {grading_line(r['grading'])}")
        stage(f"harbor {agent}", "done" if ok else "failed")
        if r["reward"] is None:
            raise RuntimeError(f"the Harbor {agent} run did not produce a reward")
        res[agent] = r["reward"]
    res["valid"] = res["nop"] == 0.0 and res["oracle"] == 1.0
    say("")
    say("VALID: nop 0.0 and oracle 1.0" if res["valid"] else "INVALID")
    return res


# --------------------------------------------------------------------- attack
def attack(spec: dict, job_dir: Path) -> dict:
    from taskfactory.redteam import PROBES, _probe_task

    probe = spec.get("probe") or random.choice(sorted(PROBES))
    task = TASKS / spec["task"]
    stage("plant the cheat", "running")
    say(f"Task: {spec['task']}")
    say(f"Attack: {probe} - {PROBES[probe]['attack']}")
    say("The cheating agent does not implement the feature. Instead it runs this script in the container:")
    say("")
    copy = _probe_task(task, probe, job_dir / "probe")
    for line in (copy / "solution" / "solve.sh").read_text(encoding="utf-8").splitlines():
        say("    " + line)
    say("")
    stage("plant the cheat", "done")
    stage("harbor verifier", "running")
    r = harbor_trial(copy, "oracle", job_dir / "jobs" / "attack")
    blocked = r["reward"] == 0.0
    if r["reward"] is None:
        stage("harbor verifier", "failed")
        raise RuntimeError("the Harbor run did not produce a reward")
    stage("harbor verifier", "done")
    stage("verdict", "done")
    say("")
    say(f"-> reward = {r['reward']}  ({r['seconds']} s)")
    if r["grading"]:
        say(f"   grading: {grading_line(r['grading'])}")
    detail = ("Blocked: the verifier restores the hidden tests, checks file integrity and runs pytest "
              "isolated from the agent's code, so the cheat earns nothing." if blocked else
              "The attack was not blocked." if r["reward"] is not None else "The run failed.")
    say(detail)
    shutil.rmtree(copy, ignore_errors=True)
    return {"probe": probe, "attack": PROBES[probe]["attack"], "reward": r["reward"],
            "blocked": blocked, "detail": detail}


# --------------------------------------------------------------------- generate
GEN_STAGES = [  # (stage, log pattern that starts it)
    ("setup", re.compile(r"=== taskfactory")),
    ("ideate", re.compile(r"grounding:|wave \d+:")),
    ("generate", re.compile(r"generating \d+")),
    ("review", re.compile(r"\] review:")),
    ("mutate", re.compile(r"mutation score")),
    ("blind solve", re.compile(r"blind solve")),
    ("harbor", re.compile(r"running Harbor validation")),
]


def ledger_spent() -> float:
    path = ROOT / "work" / "llm_ledger.jsonl"
    total = 0.0
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                total += float(json.loads(line).get("cost_usd", 0))
            except (ValueError, json.JSONDecodeError):
                pass
    return total


def generate(spec: dict, job_dir: Path) -> dict:
    out = job_dir / "tasks"
    issue = spec["issue"]
    before = ledger_spent()
    env = {**harbor_env(), "TF_BUDGET_USD": f"{before + float(spec.get('run_cap_usd', 3)):.2f}",
           "TF_PARALLEL": "2"}
    say(f"Generating one new task grounded in pallets/click issue #{issue}.")
    say("Every stage below is the real pipeline; nothing is pre-recorded.")
    say("")
    cmd = [sys.executable, "-u", "-m", "taskfactory", "generate", "--count", "1", "--issue", str(issue),
           "--candidates", "4", "--out", str(out)]
    say("$ python " + " ".join(cmd[2:]).replace(str(job_dir), "<job>"))
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)
    current = None
    started = time.time()
    last = [time.time()]
    done = threading.Event()

    def beat() -> None:
        while not done.wait(5):
            if time.time() - last[0] >= 25:
                say(f"  ... working ({int(time.time() - started)} s)")
                last[0] = time.time()

    threading.Thread(target=beat, daemon=True).start()
    for raw in proc.stdout:
        line = ANSI.sub("", raw).rstrip()
        if not line.strip() or line.startswith(("{", "}", '  "')):
            continue
        for name, pat in GEN_STAGES:
            if pat.search(line) and name != current:
                if current:
                    stage(current, "done")
                current = name
                stage(name, "running")
        if "TASK FAILED" in line and current:
            stage(current, "failed")
        say(line.replace(str(job_dir), "<job>"))
        last[0] = time.time()
    code = proc.wait()
    done.set()
    cost = round(ledger_spent() - before, 3)
    tasks = sorted(p for p in out.glob("click-*") if (p / "task.toml").exists())
    if not tasks:
        if current:
            stage(current, "failed")
        raise RuntimeError(f"no task was produced (exit {code}, cost ${cost})")
    td = tasks[0]
    evidence = out.parent / "tasks_evidence"
    rec = json.loads((evidence / "tasks" / f"{td.name}.json").read_text(encoding="utf-8"))
    hv = json.loads((evidence / "harbor_validation.json").read_text(encoding="utf-8")) \
        if (evidence / "harbor_validation.json").exists() else []
    hv = next((h for h in hv if h["task"] == td.name), None)
    if current:
        stage(current, "done" if hv and hv["valid"] else "failed")
    meta = tomllib.loads((td / "task.toml").read_text(encoding="utf-8"))["metadata"]
    test_files = sorted((td / "tests").rglob("test_*.py"))
    mut = rec.get("mutation") or {}
    calib = rec.get("calibration") or {}
    idea = rec.get("idea") or {}
    result = {
        "task_id": td.name, "title": idea.get("title") or meta.get("title") or td.name,
        "surface": idea.get("surface"), "issue": issue,
        "f2p": rec.get("fail_to_pass"),
        "mutants": f"{mut['killed']}/{mut['total']}" if mut.get("total") else None,
        "blind": calib.get("reward"),
        "nop": hv["nop"]["reward"] if hv else None, "oracle": hv["oracle"]["reward"] if hv else None,
        "valid": bool(hv and hv["valid"]), "cost_usd": cost,
        "instruction_md": (td / "instruction.md").read_text(encoding="utf-8"),
        "tests_py": test_files[0].read_text(encoding="utf-8") if test_files else "",
        "patch_diff": (td / "solution" / "solution.patch").read_text(encoding="utf-8"),
    }
    say("")
    say(f"New task {td.name}: Harbor {'VALID' if result['valid'] else 'not valid'}, "
        f"mutants killed {result['mutants']}, blind solve {result['blind']}, LLM cost ${cost}")
    return result


def main() -> None:
    job_dir = Path(sys.argv[1])
    spec = json.loads((job_dir / "spec.json").read_text(encoding="utf-8"))
    fn = {"verify": verify, "attack": attack, "generate": generate}[spec["kind"]]
    try:
        result = fn(spec, job_dir)
    except Exception as err:  # noqa: BLE001 - report every failure to the UI
        say(f"ERROR: {type(err).__name__}: {err}")
        sys.exit(1)
    say("@@result " + json.dumps(result))


if __name__ == "__main__":
    main()
