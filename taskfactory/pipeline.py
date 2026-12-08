"""End-to-end orchestration: repo -> ideas -> tasks -> checks -> Harbor packages -> evidence."""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import ideate
from .calibrate import blind_solve
from .config import ROOT, Profile, Settings
from .docker_env import build_image, run_suite
from .generate import Generated, added_public_names, generate
from .harbor_validate import validate_all
from .llm import LLM, BudgetExceeded
from .mutate import run_mutation
from .package import TaskSpec, write_task
from .repo import Repo


class Logger:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def baseline_check(repo: Repo, image: str, evidence: Path, log) -> dict:
    """The base commit must build and pass its own test suite in the task environment."""
    res = run_suite(repo.profile, image, None, {})
    counts: dict[str, int] = {}
    for outcome in res.outcomes.values():
        counts[outcome] = counts.get(outcome, 0) + 1
    report = {"base_ref": repo.profile.base_ref, "base_commit": repo.base_commit, "image": image,
              "outcomes": counts, "green": counts.get("failed", 0) == 0 and counts.get("error", 0) == 0
              and counts.get("passed", 0) > 0}
    write_json(evidence / "baseline.json", report)
    log(f"baseline {repo.profile.base_ref} ({repo.base_commit[:12]}): {counts} green={report['green']}")
    return report


def finish_task(gen: Generated, repo: Repo, image: str, llm: LLM, settings: Settings,
                out_dir: Path, evidence: Path, calibrate: bool, log) -> dict:
    from .review import review_and_fix

    idea = gen.idea
    slug = idea["slug"]
    task_id = f"{repo.profile.name}-{slug}"
    # novelty: new public names must not exist on upstream main
    novelty = repo.novelty(added_public_names(gen.patch))
    clashes = novelty["clashes_on_upstream_main"]

    instruction, review_log = review_and_fix(llm, settings, gen.instruction, gen.test_file, slug)
    log(f"  [{slug}] review: {[r.get('aligned') for r in review_log]}")
    mutation = run_mutation(repo, image, gen.patch, gen.test_name, gen.test_file, gen.fail_to_pass, slug)
    log(f"  [{slug}] mutation score {mutation['score']} ({mutation['killed']}/{mutation['total']})")
    calib = None
    if calibrate:
        calib = blind_solve(repo, image, llm, settings, instruction, gen.test_name, gen.test_file,
                            gen.fail_to_pass, gen.pass_to_pass, slug)
        log(f"  [{slug}] blind solve ({calib.get('model')}): reward={calib.get('reward')}")

    spec = TaskSpec(
        task_id=task_id,
        title=idea.get("title", slug),
        category=idea.get("surface", ""),
        difficulty=idea.get("difficulty", "medium"),
        instruction=instruction,
        solution_patch=gen.patch,
        feature_tests={gen.test_name: gen.test_file},
        fail_to_pass=gen.fail_to_pass,
        pass_to_pass=gen.pass_to_pass,
        summary=idea.get("user_story", ""),
        extra_metadata={
            "surface": idea.get("surface", ""),
            "public_api": idea.get("public_api", []),
            "generation_rounds": len(gen.attempts),
            "mutation_score": mutation["score"],
            "upstream_name_clashes": sorted(clashes),
            **({"source_issue": idea["source_issue"]["number"],
                "source_issue_url": idea["source_issue"]["url"],
                "source_issue_title": idea["source_issue"]["title"]}
               if isinstance(idea.get("source_issue"), dict) else {}),
        },
    )
    task_dir = write_task(out_dir, repo.profile, repo.base_commit, spec)
    record = {
        "task_id": task_id,
        "task_dir": str(task_dir.relative_to(ROOT)) if task_dir.is_relative_to(ROOT) else str(task_dir),
        "idea": idea,
        "attempts": [a.__dict__ for a in gen.attempts],
        "fail_to_pass": len(gen.fail_to_pass),
        "pass_to_pass": len(gen.pass_to_pass),
        "review": review_log,
        "instruction_revised": instruction != gen.instruction,
        "mutation": mutation,
        "calibration": calib,
        "novelty_check": novelty,
        "generator_notes": gen.notes,
    }
    write_json(evidence / "tasks" / f"{task_id}.json", record)
    return record


def run_generate(profile_path: str, count: int, out: str | None, candidates: int,
                 calibrate: bool, harbor: bool, settings: Settings, grounded: bool = False,
                 per_surface: int = 1, issue: int | None = None) -> dict:
    profile = Profile.load(profile_path)
    repo = Repo(profile).ensure()
    out_dir = Path(out) if out else ROOT / "tasks" / f"{profile.name}-{profile.base_ref}"
    # A custom --out (an experiment) keeps its evidence beside it, so the committed evidence stays intact.
    evidence = (ROOT / "evidence" / f"{profile.name}-{profile.base_ref}" if not out
                else out_dir.parent / f"{out_dir.name}_evidence")
    log = Logger(evidence / "pipeline.log")
    llm = LLM(settings.budget_usd)
    started = time.time()
    log(f"=== taskfactory: {profile.name} @ {profile.base_ref}, target {count} tasks ===")

    image = build_image(profile, repo.base_commit)
    base = baseline_check(repo, image, evidence, log)
    if not base["green"]:
        raise SystemExit("Base commit is not green in the task environment; pick another base_ref.")

    # existing tasks on disk count towards the target (resumable runs)
    existing = sorted(p.name for p in out_dir.glob(f"{profile.name}-*") if (p / "task.toml").exists())
    done_ideas = []
    for name in existing:
        rec = evidence / "tasks" / f"{name}.json"
        if rec.exists():
            done_ideas.append(json.loads(rec.read_text(encoding="utf-8"))["idea"])
    log(f"existing tasks: {len(existing)}")

    issues = None
    if grounded:
        from .issues import candidate_issues, save_snapshot

        used = {i["source_issue"]["number"] for i in done_ideas if isinstance(i.get("source_issue"), dict)}
        issues = [i for i in candidate_issues(profile) if i["number"] not in used]
        if issue is not None:
            issues = [i for i in issues if i["number"] == issue]
            if not issues:
                raise SystemExit(f"issue #{issue} is not among the unresolved candidate issues")
        save_snapshot(issues, evidence / "issues_candidates.json")
        log(f"grounding: {len(issues)} unresolved upstream issues offered to ideation")

    records: list[dict] = []
    failures: list[dict] = []
    tried: set[str] = {i["slug"] for i in done_ideas}
    wave = 0
    while len(done_ideas) < count and wave < 3:
        wave += 1
        avoid = [f"{i['title']} ({i['surface']})" for i in done_ideas] + sorted(tried)
        try:
            ideas = ideate.propose(repo, llm, settings, candidates, avoid=avoid,
                                   seed_note=f"\n(wave {wave})" if wave > 1 else "", issues=issues)
        except BudgetExceeded as err:
            log(f"budget: {err}")
            break
        ideas = [i for i in ideas if i["slug"] not in tried]
        write_json(evidence / f"ideas_{'grounded_' if grounded else ''}wave{wave}.json", ideas)
        need = count - len(done_ideas)
        selected = ideate.select_diverse(ideas, llm, settings, k=len(ideas), taken=done_ideas,
                                           per_surface=per_surface)
        log(f"wave {wave}: {len(ideas)} candidate ideas, {len(selected)} pass the diversity filter")
        queue = list(selected)
        while queue and len(done_ideas) < count:
            batch = []
            while queue and len(batch) < need:
                idea = queue.pop(0)
                # re-check diversity against tasks finished in this wave
                if sum(d.get("surface") == idea.get("surface") for d in done_ideas) >= per_surface:
                    continue
                batch.append(idea)
                tried.add(idea["slug"])
            if not batch:
                break
            log(f"generating {len(batch)}: {[b['slug'] for b in batch]}")

            def work(idea: dict):
                try:
                    gen = generate(repo, image, llm, settings, idea, log=log)
                    if gen is None:
                        return idea, None, "generation failed validation"
                    return idea, finish_task(gen, repo, image, llm, settings, out_dir, evidence,
                                             calibrate, log), None
                except BudgetExceeded as err:
                    return idea, None, f"budget: {err}"
                except Exception as err:  # noqa: BLE001 - keep the factory running
                    return idea, None, f"{type(err).__name__}: {err}"

            with ThreadPoolExecutor(max_workers=settings.parallel) as pool:
                for idea, record, error in pool.map(work, batch):
                    if record:
                        records.append(record)
                        done_ideas.append(idea)
                        log(f"TASK OK {record['task_id']}")
                    else:
                        failures.append({"slug": idea["slug"], "surface": idea.get("surface"), "error": error})
                        log(f"TASK FAILED {idea['slug']}: {error}")
            need = count - len(done_ideas)

    task_dirs = sorted(p for p in out_dir.glob(f"{profile.name}-*") if (p / "task.toml").exists())
    harbor_results = []
    if harbor and task_dirs:
        log(f"running Harbor validation matrix on {len(task_dirs)} tasks")
        harbor_results = validate_all(task_dirs, ROOT / "work" / "jobs", parallel=settings.parallel, log=log)
        write_json(evidence / "harbor_validation.json", harbor_results)
        collect_harbor_logs(str(out_dir))

    summary = {
        "profile": profile.name, "base_ref": profile.base_ref, "base_commit": repo.base_commit,
        "target": count, "tasks_on_disk": [p.name for p in task_dirs],
        "generated_this_run": [r["task_id"] for r in records], "failed_this_run": failures,
        "harbor_valid": sum(1 for r in harbor_results if r["valid"]) if harbor_results else None,
        "llm_cost_usd_total": round(llm.spent(), 3), "seconds": round(time.time() - started, 1),
    }
    write_json(evidence / f"run_summary_{time.strftime('%Y%m%d_%H%M%S')}.json", summary)
    log(f"=== done: {json.dumps(summary)}")
    return summary


def run_validate(task_root: str, settings: Settings) -> list[dict]:
    root = Path(task_root)
    task_dirs = sorted(p for p in root.iterdir() if (p / "task.toml").exists())
    evidence = ROOT / "evidence" / root.name
    log = Logger(evidence / "pipeline.log")
    results = validate_all(task_dirs, ROOT / "work" / "jobs", parallel=settings.parallel, log=log)
    write_json(evidence / "harbor_validation.json", results)
    return results


def regenerate_tasks(task_root: str, task_ids: list[str], settings: Settings, reason: str) -> list[dict]:
    """Rebuild specific tasks from their recorded ideas (e.g. after a check flagged them).

    The flawed version's evidence record is archived under evidence/<root>/rejected/ with the
    reason, so the failure case stays documented.
    """
    root = Path(task_root)
    evidence = ROOT / "evidence" / root.name
    log = Logger(evidence / "pipeline.log")
    profile = None
    llm = LLM(settings.budget_usd)
    out = []
    for task_id in task_ids:
        rec_path = evidence / "tasks" / f"{task_id}.json"
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        if profile is None:
            import tomllib

            meta = tomllib.loads((root / task_id / "task.toml").read_text(encoding="utf-8"))["metadata"]
            profile = Profile.load(ROOT / "profiles" / f"{meta['repo_name']}.toml")
            repo = Repo(profile).ensure()
            image = build_image(profile, repo.base_commit)
        rec["rejected_reason"] = reason
        write_json(evidence / "rejected" / f"{task_id}.json", rec)
        log(f"regenerate {task_id}: {reason}")
        gen = generate(repo, image, llm, settings, rec["idea"], log=log)
        if gen is None:
            log(f"regenerate {task_id}: FAILED - removing the task")
            import shutil

            shutil.rmtree(root / task_id, ignore_errors=True)
            rec_path.unlink(missing_ok=True)
            out.append({"task_id": task_id, "ok": False})
            continue
        record = finish_task(gen, repo, image, llm, settings, root, evidence, True, log)
        log(f"regenerate {task_id}: OK")
        out.append({"task_id": task_id, "ok": True, "record": record["task_id"]})
    return out


def harden_packages(task_root: str) -> list[str]:
    """Upgrade existing packages to the hardened verifier (no LLM calls)."""
    import tomllib

    from .package import harden_task

    done = []
    for task_dir in sorted(p for p in Path(task_root).iterdir() if (p / "task.toml").exists()):
        meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))["metadata"]
        profile = Profile.load(ROOT / "profiles" / f"{meta['repo_name']}.toml")
        harden_task(task_dir, profile, meta["base_commit"])
        done.append(task_dir.name)
    return done


def run_redteam(task_root: str, settings: Settings, probes: list[str] | None = None,
                tasks: list[str] | None = None, label: str = "redteam") -> list[dict]:
    from .redteam import run_probes

    root = Path(task_root)
    task_dirs = sorted(p for p in root.iterdir() if (p / "task.toml").exists()
                       and (not tasks or p.name in tasks))
    evidence = ROOT / "evidence" / root.name
    log = Logger(evidence / "pipeline.log")
    out = evidence / f"{label}.json"
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    for r in old:  # older files used blocked=True/False only
        r.setdefault("status", "error" if r.get("reward") is None
                     else ("blocked" if r["reward"] == 0.0 else "EXPLOITED"))
    done = {(r["task"], r["probe"]) for r in old if r["status"] != "error"}
    log(f"red-team: {len(task_dirs)} tasks x {len(probes) if probes else 'all'} probes "
        f"({len(done)} results kept, errors re-run)")
    new = run_probes(task_dirs, ROOT / "work" / "rt", ROOT / "work" / "rtj",
                     probes=probes, parallel=settings.parallel, log=log, skip=done)
    fresh = {(r["task"], r["probe"]) for r in new}
    rows = [r for r in old if (r["task"], r["probe"]) not in fresh] + new
    rows.sort(key=lambda r: (r["task"], r["probe"]))
    write_json(out, rows)
    return rows


def refresh_metadata(task_root: str) -> list[dict]:
    """Recompute deterministic checks (novelty) for packaged tasks without any LLM calls."""
    import tomllib

    import tomli_w

    root = Path(task_root)
    out = []
    for task_dir in sorted(p for p in root.iterdir() if (p / "task.toml").exists()):
        config = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
        meta = config["metadata"]
        profile = Profile.load(ROOT / "profiles" / f"{meta['repo_name']}.toml")
        repo = Repo(profile).ensure()
        patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
        novelty = repo.novelty(added_public_names(patch))
        meta["upstream_name_clashes"] = sorted(novelty["clashes_on_upstream_main"])
        meta["new_public_names"] = novelty["new_public_names"]
        (task_dir / "task.toml").write_text(tomli_w.dumps(config), encoding="utf-8", newline="\n")
        rec_path = ROOT / "evidence" / root.name / "tasks" / f"{task_dir.name}.json"
        if rec_path.exists():
            rec = json.loads(rec_path.read_text(encoding="utf-8"))
            rec["novelty_check"] = novelty
            write_json(rec_path, rec)
        out.append({"task": task_dir.name, **novelty})
    return out


def collect_harbor_logs(task_root: str) -> None:
    """Copy the small, human-readable Harbor artefacts into evidence/<root>/harbor/."""
    import shutil

    root = Path(task_root)
    dest_root = ROOT / "evidence" / root.name / "harbor"
    for task_dir in sorted(p for p in root.iterdir() if (p / "task.toml").exists()):
        for agent in ("nop", "oracle"):
            src = ROOT / "work" / "jobs" / task_dir.name / agent
            if not src.exists():
                continue
            dest = dest_root / task_dir.name / agent
            dest.mkdir(parents=True, exist_ok=True)
            for f in src.glob("*/result.json"):
                shutil.copy(f, dest / "job_result.json")
            for trial in src.glob("*/*/"):
                for name in ("result.json",):
                    if (trial / name).exists():
                        shutil.copy(trial / name, dest / "trial_result.json")
                for name in ("grading.json", "reward.txt", "test_output.log"):
                    if (trial / "verifier" / name).exists():
                        shutil.copy(trial / "verifier" / name, dest / name)
            if (src / "harbor_stdout.log").exists():
                shutil.copy(src / "harbor_stdout.log", dest / "harbor_stdout.log")
