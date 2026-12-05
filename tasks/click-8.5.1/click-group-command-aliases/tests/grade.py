"""Grade a pytest-json-report run against SWE-bench style test lists.

Reward rules (Innodata Track 1 spec):
  * any pass_to_pass (regression) test not passing -> 0.0
  * all fail_to_pass (feature) tests pass          -> 1.0
  * otherwise                                       -> share of passing feature tests
Writes reward.txt (read by Harbor) and grading.json (human-readable details).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_outcomes(report_path: Path) -> dict[str, str]:
    if not report_path.exists():
        return {}
    report = json.loads(report_path.read_text())
    outcomes: dict[str, str] = {}
    for test in report.get("tests", []):
        outcomes[test["nodeid"]] = test.get("outcome", "unknown")
    # Collection errors make whole files disappear; mark their tests as errors.
    for collector in report.get("collectors", []):
        if collector.get("outcome") == "failed":
            outcomes.setdefault(collector.get("nodeid", ""), "error")
    return outcomes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--fail-to-pass", type=Path, required=True)
    parser.add_argument("--pass-to-pass", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    f2p: list[str] = json.loads(args.fail_to_pass.read_text())
    p2p: list[str] = json.loads(args.pass_to_pass.read_text())
    outcomes = load_outcomes(args.report)

    f2p_passed = [t for t in f2p if outcomes.get(t) == "passed"]
    p2p_failed = [t for t in p2p if outcomes.get(t) != "passed"]

    if p2p_failed:
        reward = 0.0
    elif f2p:
        reward = len(f2p_passed) / len(f2p)
    else:
        reward = 0.0

    details = {
        "reward": reward,
        "report_found": args.report.exists(),
        "fail_to_pass_total": len(f2p),
        "fail_to_pass_passed": len(f2p_passed),
        "fail_to_pass_failing": [t for t in f2p if t not in f2p_passed],
        "pass_to_pass_total": len(p2p),
        "pass_to_pass_failed": p2p_failed[:200],
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "grading.json").write_text(json.dumps(details, indent=2))
    (args.out_dir / "reward.txt").write_text(f"{reward}\n")
    print(json.dumps({k: v for k, v in details.items() if not isinstance(v, list)}))


if __name__ == "__main__":
    main()
