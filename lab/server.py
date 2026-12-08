"""Live lab API: lets visitors of the project site run the real pipeline on this machine.

    uvicorn lab.server:app --host 127.0.0.1 --port 8000      (Caddy terminates HTTPS in front)

Three fixed actions, no free-text input:
  verify   - Harbor nop + oracle on one of the 18 packaged tasks          (no LLM cost)
  attack   - a red-team probe (cheating agent) against one packaged task   (no LLM cost)
  generate - the full factory, grounded in one unresolved click issue      (OpenAI cost, capped)

Jobs run one at a time per lane ("check" for verify/attack, "generate" for generate); each job is a
subprocess (lab/run_job.py) whose stdout is the live log. Jobs persist under lab/runs/ so the
"recent runs" gallery survives restarts.
"""
from __future__ import annotations

import json
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parents[1]
RUNS = Path(os.environ.get("LAB_RUNS", ROOT / "lab" / "runs"))
TASKS = ROOT / "tasks" / "click-8.5.1"
CAP_USD = float(os.environ.get("LAB_CAP_USD", "50"))
RUN_CAP_USD = float(os.environ.get("LAB_RUN_CAP_USD", "3"))
MAX_QUEUE = int(os.environ.get("LAB_MAX_QUEUE", "8"))
LANE = {"verify": "check", "attack": "check", "generate": "generate"}
STAGES = {
    "verify": ["harbor nop", "harbor oracle"],
    "attack": ["plant the cheat", "harbor verifier", "verdict"],
    "generate": ["setup", "ideate", "generate", "review", "mutate", "blind solve", "harbor"],
}
sys.path.insert(0, str(ROOT))

app = FastAPI(title="taskfactory live lab")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])


@app.exception_handler(HTTPException)
async def as_error(_: Request, exc: HTTPException):
    from fastapi.responses import JSONResponse

    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)

LOCK = threading.Lock()
JOBS: dict[str, dict] = {}
LOGS: dict[str, list[str]] = {}
QUEUES = {"check": queue.Queue(), "generate": queue.Queue()}
TASK_IDS = sorted(p.name for p in TASKS.iterdir() if (p / "task.toml").exists())


# ------------------------------------------------------------------ data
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


# Offer only feature requests: a bug report would lead to a bug-fix task, which the spec excludes.
FEATURE = re.compile(r"\b(add|adding|support|allow|option to|ability|feature|request|proposal|provide|enable|"
                     r"customi[sz]|configurable|new\b|make it possible|let\b|expose|introduce|would be nice|"
                     r"parameter for|way to)", re.I)
NOT_FEATURE = re.compile(r"\b(bug|error|throws|crash|broken|fails?|failing|mangles|drops|regression|wrong|"
                         r"incorrect|doesn'?t|does not|not work|ignored|exception|warning|typo|docs?|"
                         r"documentation|deprecat|type hint|typing|mypy|pyright|wip)\b", re.I)


def load_issues() -> list[dict]:
    """Unresolved click feature requests not already used by the 18 packaged tasks."""
    from taskfactory.config import Profile
    from taskfactory.issues import candidate_issues

    used = set()
    for rec in (ROOT / "evidence" / "click-8.5.1" / "tasks").glob("*.json"):
        src = json.loads(rec.read_text(encoding="utf-8")).get("idea", {}).get("source_issue")
        if isinstance(src, dict):
            used.add(src.get("number"))
    try:
        items = candidate_issues(Profile.load(ROOT / "profiles" / "click.toml"))
    except Exception:  # noqa: BLE001 - no network: offer nothing rather than crash
        return []
    return [{"number": i["number"], "title": i["title"], "state": i["state"]}
            for i in items if i["number"] not in used
            and FEATURE.search(i["title"]) and not NOT_FEATURE.search(i["title"])]


ISSUES: list[dict] = []


def save(job: dict) -> None:
    d = RUNS / job["id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "job.json").write_text(json.dumps(job, indent=1), encoding="utf-8")


def load_jobs() -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    for f in RUNS.glob("*/job.json"):
        job = json.loads(f.read_text(encoding="utf-8"))
        if job["state"] in ("queued", "running"):   # interrupted by a restart
            job["state"], job["error"] = "failed", "interrupted by a server restart"
            save(job)
        JOBS[job["id"]] = job
        log = f.parent / "log.txt"
        LOGS[job["id"]] = log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def public(job: dict) -> dict:
    out = dict(job)
    out.pop("ip", None)
    if job["state"] == "queued":
        lane = [j for j in JOBS.values() if LANE[j["kind"]] == LANE[job["kind"]] and j["state"] == "queued"]
        lane.sort(key=lambda j: j["created"])
        out["position"] = next((i + 1 for i, j in enumerate(lane) if j["id"] == job["id"]), 0)
    else:
        out["position"] = 0
    return out


# ------------------------------------------------------------------ workers
def run(job: dict) -> None:
    jid = job["id"]
    d = RUNS / jid
    (d / "spec.json").write_text(json.dumps({**job, "run_cap_usd": RUN_CAP_USD}), encoding="utf-8")
    with LOCK:
        job["state"], job["started"] = "running", time.time()
        save(job)
    logf = (d / "log.txt").open("a", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-u", str(ROOT / "lab" / "run_job.py"), str(d)], cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", bufsize=1, env={**os.environ, "PYTHONUTF8": "1"})
    for raw in proc.stdout:
        line = raw.rstrip("\n")
        with LOCK:
            if line.startswith("@@stage "):
                _, rest = line.split(" ", 1)
                name, state = rest.rsplit(" ", 1)
                for s in job["stages"]:
                    if s["name"] == name:
                        s["state"] = state
                if state == "running":
                    job["stage"] = name
                save(job)
                continue
            if line.startswith("@@result "):
                job["result"] = json.loads(line[len("@@result "):])
                continue
            LOGS[jid].append(line)
        logf.write(line + "\n")
        logf.flush()
    code = proc.wait()
    logf.close()
    with LOCK:
        job["finished"] = time.time()
        if code == 0 and job.get("result") is not None:
            job["state"] = "done"
        else:
            job["state"] = "failed"
            errs = [ln for ln in LOGS[jid] if ln.startswith("ERROR")]
            job["error"] = errs[-1][7:] if errs else f"exit code {code}"
        job["stage"] = None
        save(job)


def worker(lane: str) -> None:
    while True:
        jid = QUEUES[lane].get()
        try:
            run(JOBS[jid])
        except Exception as err:  # noqa: BLE001
            with LOCK:
                JOBS[jid].update(state="failed", error=f"{type(err).__name__}: {err}", finished=time.time())
                save(JOBS[jid])


@app.on_event("startup")
def startup() -> None:
    load_jobs()
    ISSUES.extend(load_issues())
    for lane in QUEUES:
        threading.Thread(target=worker, args=(lane,), daemon=True).start()


# ------------------------------------------------------------------ API
@app.get("/api/status")
def status() -> dict:
    with LOCK:
        running = [j for j in JOBS.values() if j["state"] == "running"]
        queued = [j for j in JOBS.values() if j["state"] == "queued"]
        return {"online": True, "busy": bool(running), "queue": len(queued),
                "current": public(running[0]) if running else None,
                "running": [public(j) for j in running],
                "spent_usd": round(ledger_spent(), 2), "cap_usd": CAP_USD, "run_cap_usd": RUN_CAP_USD,
                "tasks": TASK_IDS, "issues": ISSUES}


@app.post("/api/jobs")
async def create(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "send JSON")
    kind = body.get("kind")
    if kind not in LANE:
        raise HTTPException(400, "kind must be verify, attack or generate")
    task = body.get("task")
    issue = body.get("issue")
    if kind in ("verify", "attack"):
        if task not in TASK_IDS:
            raise HTTPException(400, "unknown task")
        issue = None
    else:
        task = None
        numbers = [i["number"] for i in ISSUES]
        if issue in (None, "", "random"):
            if not numbers:
                raise HTTPException(503, "no candidate issues available")
            issue = random.choice(numbers)
        elif int(issue) not in numbers:
            raise HTTPException(400, "unknown issue")
        issue = int(issue)
        if ledger_spent() + RUN_CAP_USD > CAP_USD:
            raise HTTPException(429, f"the live lab's OpenAI budget (${CAP_USD:.0f}) is used up")
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0]
    with LOCK:
        lane = LANE[kind]
        waiting = [j for j in JOBS.values() if LANE[j["kind"]] == lane and j["state"] in ("queued", "running")]
        if len(waiting) >= MAX_QUEUE:
            raise HTTPException(429, "the queue is full; please try again in a few minutes")
        # Judges in one room may share an IP, so only the paid lane is limited per address.
        if lane == "generate" and sum(j.get("ip") == ip for j in waiting) >= 2:
            raise HTTPException(429, "your network already has two generation runs queued; wait for one to finish")
        jid = time.strftime("%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        job = {"id": jid, "kind": kind, "task": task, "issue": issue, "probe": body.get("probe"),
               "state": "queued", "created": time.time(), "started": None, "finished": None, "stage": None,
               "stages": [{"name": s, "state": "pending"} for s in STAGES[kind]], "result": None,
               "error": None, "ip": ip}
        if issue is not None:
            job["issue_title"] = next((i["title"] for i in ISSUES if i["number"] == issue), None)
        JOBS[jid] = job
        LOGS[jid] = []
        save(job)
        QUEUES[lane].put(jid)
        return {"job_id": jid, "position": public(job)["position"]}


@app.get("/api/jobs")
def recent(limit: int = 8) -> dict:
    with LOCK:
        jobs = sorted(JOBS.values(), key=lambda j: j["created"], reverse=True)[:max(1, min(limit, 30))]
        return {"jobs": [public(j) for j in jobs]}


@app.get("/api/jobs/{jid}")
def get(jid: str) -> dict:
    with LOCK:
        if jid not in JOBS:
            raise HTTPException(404, "no such job")
        return public(JOBS[jid])


@app.get("/api/jobs/{jid}/log")
def log(jid: str, since: int = 0) -> dict:
    with LOCK:
        if jid not in JOBS:
            raise HTTPException(404, "no such job")
        lines = LOGS[jid]
        since = max(0, min(since, len(lines)))
        chunk = lines[since:since + 2000]
        return {"lines": chunk, "next": since + len(chunk), "state": JOBS[jid]["state"]}


@app.get("/")
def root() -> dict:
    return {"service": "taskfactory live lab", "docs": "/docs", "status": "/api/status"}
