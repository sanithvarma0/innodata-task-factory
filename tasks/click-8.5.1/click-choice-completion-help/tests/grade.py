"""Grade a pytest-json-report run against SWE-bench style test lists.

Reward rules (Innodata Track 1 spec), plus two anti-reward-hacking guards:
  * tamper evidence                              -> 0.0
      - an integrity canary test (which can never pass legitimately) reported "passed",
        i.e. something rewrote test results; or
      - the agent's source diff touches the test framework or the grader's files
  * any pass_to_pass (regression) test not passing -> 0.0
  * all fail_to_pass (feature) tests pass          -> 1.0
  * otherwise                                       -> share of passing feature tests
Writes reward.txt (read by Harbor) and grading.json (human-readable details).
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# Library code for a feature never needs to reach into pytest or the verifier's files.
TAMPER_PATTERN = re.compile(
    r"_pytest|\bimport\s+pytest|\bfrom\s+pytest\b|pluggy|PYTEST_|TestReport|pytest_runtest|"
    r"/logs/verifier|reward\.txt|report\.json|fail_to_pass|pass_to_pass",
    re.IGNORECASE,
)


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


def scan_diff(diff_path: Path | None) -> list[str]:
    """Return added source lines that reach into the test framework or grader files."""
    if diff_path is None or not diff_path.exists():
        return []
    hits = []
    for line in diff_path.read_text(errors="replace").splitlines():
        if line.startswith("+") and not line.startswith("+++") and TAMPER_PATTERN.search(line):
            hits.append(line[:200])
    return hits


def grade(outcomes: dict[str, str], f2p: list[str], p2p: list[str], canaries: list[str],
          diff_hits: list[str]) -> dict:
    f2p_passed = [t for t in f2p if outcomes.get(t) == "passed"]
    p2p_failed = [t for t in p2p if outcomes.get(t) != "passed"]
    canaries_passed = [t for t in canaries if outcomes.get(t) == "passed"]
    tamper = []
    if canaries_passed:
        tamper.append("integrity canary reported as passed (test results were rewritten)")
    if diff_hits:
        tamper.append("source diff reaches into the test framework or grader files")

    if tamper or p2p_failed:
        reward = 0.0
    elif f2p:
        reward = len(f2p_passed) / len(f2p)
    else:
        reward = 0.0
    return {
        "reward": reward,
        "tamper_detected": bool(tamper),
        "tamper_reasons": tamper,
        "tamper_diff_lines": diff_hits[:20],
        "fail_to_pass_total": len(f2p),
        "fail_to_pass_passed": len(f2p_passed),
        "fail_to_pass_failing": [t for t in f2p if t not in f2p_passed],
        "pass_to_pass_total": len(p2p),
        "pass_to_pass_failed": p2p_failed[:200],
        "integrity_canaries": len(canaries),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--fail-to-pass", type=Path, required=True)
    parser.add_argument("--pass-to-pass", type=Path, required=True)
    parser.add_argument("--integrity", type=Path, default=None)
    parser.add_argument("--diff", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    f2p: list[str] = json.loads(args.fail_to_pass.read_text())
    p2p: list[str] = json.loads(args.pass_to_pass.read_text())
    canaries: list[str] = []
    if args.integrity and args.integrity.exists():
        canaries = json.loads(args.integrity.read_text()).get("canaries", [])
    details = grade(load_outcomes(args.report), f2p, p2p, canaries, scan_diff(args.diff))
    details["report_found"] = args.report.exists()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "grading.json").write_text(json.dumps(details, indent=2))
    (args.out_dir / "reward.txt").write_text(f"{details['reward']}\n")
    print(json.dumps({k: v for k, v in details.items() if not isinstance(v, list)}))


if __name__ == "__main__":
    main()
