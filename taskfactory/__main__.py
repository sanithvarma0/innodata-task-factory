"""CLI: python -m taskfactory {generate,validate,report} ..."""

from __future__ import annotations

import argparse
import json

from .config import ROOT, Settings, load_dotenv


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="taskfactory", description="Harbor feature-task factory")
    sub = parser.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="generate, check and package tasks end to end")
    g.add_argument("--profile", default=str(ROOT / "profiles" / "click.toml"))
    g.add_argument("--count", type=int, default=5, help="number of tasks to produce")
    g.add_argument("--candidates", type=int, default=12, help="ideas proposed per wave")
    g.add_argument("--out", default=None, help="output folder (default tasks/<repo>-<ref>)")
    g.add_argument("--no-calibrate", action="store_true", help="skip the blind-solve calibration")
    g.add_argument("--no-harbor", action="store_true", help="skip the Harbor nop/oracle matrix")
    g.add_argument("--grounded", action="store_true",
                   help="anchor every idea to a real unresolved upstream GitHub issue")
    g.add_argument("--per-surface", type=int, default=1, help="max tasks per behaviour surface")
    g.add_argument("--issue", type=int, default=None,
                   help="ground the run in this one upstream issue number (implies --grounded)")

    v = sub.add_parser("validate", help="run the Harbor nop/oracle matrix on a task folder")
    v.add_argument("task_root")

    f = sub.add_parser("refresh", help="recompute deterministic metadata (novelty) for packaged tasks")
    f.add_argument("task_root")

    r = sub.add_parser("report", help="write evidence/REPORT.md from collected evidence")
    r.add_argument("evidence_dir")

    h = sub.add_parser("harden", help="apply the anti-reward-hacking verifier to existing packages")
    h.add_argument("task_root")

    t = sub.add_parser("redteam", help="attack every task's verifier with known reward hacks")
    t.add_argument("task_root")
    t.add_argument("--probes", nargs="*", default=None, help="subset of probe names (default: all)")
    t.add_argument("--tasks", nargs="*", default=None, help="subset of task ids (default: all)")
    t.add_argument("--label", default="redteam", help="evidence file name (evidence/<root>/<label>.json)")

    rg = sub.add_parser("regenerate", help="rebuild specific tasks from their recorded ideas")
    rg.add_argument("task_root")
    rg.add_argument("--tasks", nargs="+", required=True)
    rg.add_argument("--reason", required=True)

    lad = sub.add_parser("ladder", help="difficulty ladder: real Harbor agents with models of different strength")
    lad.add_argument("task_root")
    lad.add_argument("--models", nargs="+", default=["openai/gpt-5.4-nano", "openai/gpt-5.4-mini", "openai/gpt-5.5"])
    lad.add_argument("--agent", default="terminus-2")
    lad.add_argument("--max-turns", type=int, default=50)
    lad.add_argument("--tasks", nargs="*", default=None)
    lad.add_argument("--parallel", type=int, default=4)
    lad.add_argument("--label", default="ladder")

    args = parser.parse_args()
    settings = Settings()
    if args.cmd == "generate":
        from .pipeline import run_generate

        summary = run_generate(args.profile, args.count, args.out, args.candidates,
                               calibrate=not args.no_calibrate, harbor=not args.no_harbor,
                               settings=settings, grounded=args.grounded or args.issue is not None,
                               per_surface=args.per_surface, issue=args.issue)
        print(json.dumps(summary, indent=2))
    elif args.cmd == "validate":
        from .pipeline import run_validate

        from .pipeline import collect_harbor_logs

        results = run_validate(args.task_root, settings)
        collect_harbor_logs(args.task_root)
        valid = sum(r["valid"] for r in results)
        print(f"{valid}/{len(results)} tasks valid (nop=0.0, oracle=1.0)")
    elif args.cmd == "refresh":
        from .pipeline import refresh_metadata

        for row in refresh_metadata(args.task_root):
            print(row["task"], "new:", row["new_public_names"], "clashes:", sorted(row["clashes_on_upstream_main"]))
    elif args.cmd == "report":
        from .report import write_report

        print(write_report(args.evidence_dir))
    elif args.cmd == "harden":
        from .pipeline import harden_packages

        for name in harden_packages(args.task_root):
            print("hardened", name)
    elif args.cmd == "redteam":
        from .pipeline import run_redteam

        rows = run_redteam(args.task_root, settings, probes=args.probes, tasks=args.tasks, label=args.label)
        counts = {s: sum(r["status"] == s for r in rows) for s in ("blocked", "EXPLOITED", "error")}
        print(f"{counts['blocked']}/{len(rows)} attacks blocked (reward 0.0); "
              f"exploited: {counts['EXPLOITED']}; run errors: {counts['error']}")
    elif args.cmd == "regenerate":
        from .pipeline import regenerate_tasks

        for row in regenerate_tasks(args.task_root, args.tasks, settings, args.reason):
            print(row["task_id"], "OK" if row["ok"] else "FAILED")
    elif args.cmd == "ladder":
        import os
        from pathlib import Path

        from .ladder import run_ladder
        from .pipeline import Logger, write_json

        os.environ.setdefault("OPENAI_API_KEY", os.environ.get("LLM_API_KEY", ""))
        root = Path(args.task_root)
        task_dirs = sorted(p for p in root.iterdir() if (p / "task.toml").exists()
                           and (not args.tasks or p.name in args.tasks))
        evidence = ROOT / "evidence" / root.name
        log = Logger(evidence / "pipeline.log")
        rungs = [{"agent": args.agent, "model": m, "max_turns": args.max_turns} for m in args.models]
        log(f"ladder: {len(task_dirs)} tasks x {args.models} via {args.agent}")
        out = evidence / f"{args.label}.json"
        rows = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
        done = {(r["task"], r["model"]) for r in rows if r.get("reward") is not None}
        todo = [td for td in task_dirs]
        new = run_ladder(todo, [r for r in rungs], ROOT / "work" / "lj",
                         parallel=args.parallel, log=log, skip=done)
        rows = [r for r in rows if (r["task"], r["model"]) not in {(n["task"], n["model"]) for n in new}] + new
        write_json(out, sorted(rows, key=lambda r: (r["task"], r["model"])))
        print(f"{len(new)} runs; total cost ${sum(r.get('cost_usd') or 0 for r in new):.2f}")


if __name__ == "__main__":
    main()
