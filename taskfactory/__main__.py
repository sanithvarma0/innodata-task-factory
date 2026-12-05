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

    v = sub.add_parser("validate", help="run the Harbor nop/oracle matrix on a task folder")
    v.add_argument("task_root")

    f = sub.add_parser("refresh", help="recompute deterministic metadata (novelty) for packaged tasks")
    f.add_argument("task_root")

    r = sub.add_parser("report", help="write evidence/REPORT.md from collected evidence")
    r.add_argument("evidence_dir")

    args = parser.parse_args()
    settings = Settings()
    if args.cmd == "generate":
        from .pipeline import run_generate

        summary = run_generate(args.profile, args.count, args.out, args.candidates,
                               calibrate=not args.no_calibrate, harbor=not args.no_harbor,
                               settings=settings)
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


if __name__ == "__main__":
    main()
