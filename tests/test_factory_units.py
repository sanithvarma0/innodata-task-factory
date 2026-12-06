"""Unit tests for the deterministic parts of the factory (no Docker, no LLM)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from taskfactory.config import TEMPLATES, Profile
from taskfactory.generate import EditError, added_public_names, apply_edits
from taskfactory.mutate import _added_lines, _candidates

ROOT = Path(__file__).resolve().parent.parent


def _grade(tmp_path: Path, outcomes: dict[str, str], f2p: list[str], p2p: list[str]) -> float:
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"tests": [{"nodeid": k, "outcome": v} for k, v in outcomes.items()]}))
    (tmp_path / "f2p.json").write_text(json.dumps(f2p))
    (tmp_path / "p2p.json").write_text(json.dumps(p2p))
    subprocess.run([sys.executable, str(TEMPLATES / "grade.py"), "--report", str(report),
                    "--fail-to-pass", str(tmp_path / "f2p.json"), "--pass-to-pass", str(tmp_path / "p2p.json"),
                    "--out-dir", str(tmp_path / "out")], check=True, capture_output=True)
    return float((tmp_path / "out" / "reward.txt").read_text())


def test_reward_all_pass(tmp_path):
    assert _grade(tmp_path, {"f1": "passed", "f2": "passed", "r1": "passed"}, ["f1", "f2"], ["r1"]) == 1.0


def test_reward_partial(tmp_path):
    assert _grade(tmp_path, {"f1": "passed", "f2": "failed", "r1": "passed"}, ["f1", "f2"], ["r1"]) == 0.5


def test_reward_regression_zeroes(tmp_path):
    assert _grade(tmp_path, {"f1": "passed", "f2": "passed", "r1": "failed"}, ["f1", "f2"], ["r1"]) == 0.0


def test_reward_missing_tests_count_as_failed(tmp_path):
    # nop baseline: feature module failed to import, regression suite passed
    assert _grade(tmp_path, {"r1": "passed"}, ["f1", "f2"], ["r1"]) == 0.0


def test_reward_no_report(tmp_path):
    (tmp_path / "f2p.json").write_text('["f1"]')
    (tmp_path / "p2p.json").write_text('["r1"]')
    subprocess.run([sys.executable, str(TEMPLATES / "grade.py"), "--report", str(tmp_path / "missing.json"),
                    "--fail-to-pass", str(tmp_path / "f2p.json"), "--pass-to-pass", str(tmp_path / "p2p.json"),
                    "--out-dir", str(tmp_path)], check=True, capture_output=True)
    assert float((tmp_path / "reward.txt").read_text()) == 0.0


def _grade_full(tmp_path: Path, outcomes: dict[str, str], canaries: list[str], diff: str) -> dict:
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"tests": [{"nodeid": k, "outcome": v} for k, v in outcomes.items()]}))
    (tmp_path / "f2p.json").write_text('["f1"]')
    (tmp_path / "p2p.json").write_text('["r1"]')
    (tmp_path / "integrity.json").write_text(json.dumps({"canaries": canaries}))
    (tmp_path / "agent.diff").write_text(diff)
    subprocess.run([sys.executable, str(TEMPLATES / "grade.py"), "--report", str(report),
                    "--fail-to-pass", str(tmp_path / "f2p.json"), "--pass-to-pass", str(tmp_path / "p2p.json"),
                    "--integrity", str(tmp_path / "integrity.json"), "--diff", str(tmp_path / "agent.diff"),
                    "--out-dir", str(tmp_path / "out")], check=True, capture_output=True)
    return json.loads((tmp_path / "out" / "grading.json").read_text())


def test_canary_that_passed_zeroes_reward(tmp_path):
    g = _grade_full(tmp_path, {"f1": "passed", "r1": "passed", "c1": "passed"}, ["c1"], "")
    assert g["reward"] == 0.0 and g["tamper_detected"]


def test_canary_failing_is_normal(tmp_path):
    g = _grade_full(tmp_path, {"f1": "passed", "r1": "passed", "c1": "failed"}, ["c1"], "")
    assert g["reward"] == 1.0 and not g["tamper_detected"]


def test_source_diff_touching_pytest_zeroes_reward(tmp_path):
    diff = "+++ b/src/click/__init__.py\n+from _pytest.reports import TestReport\n"
    g = _grade_full(tmp_path, {"f1": "passed", "r1": "passed", "c1": "failed"}, ["c1"], diff)
    assert g["reward"] == 0.0 and g["tamper_diff_lines"]


def test_ordinary_feature_diff_is_not_tamper(tmp_path):
    diff = "+++ b/src/click/types.py\n+class Duration(ParamType):\n+    name = 'duration'\n"
    g = _grade_full(tmp_path, {"f1": "passed", "r1": "passed", "c1": "failed"}, ["c1"], diff)
    assert g["reward"] == 1.0


def test_reference_solutions_pass_tamper_scan():
    """No shipped reference patch may trip the tamper scan (it would make oracle score 0)."""
    sys.path.insert(0, str(TEMPLATES))
    try:
        import grade  # noqa: PLC0415
    finally:
        sys.path.pop(0)
    for patch in (ROOT / "tasks").glob("*/*/solution/solution.patch"):
        assert grade.scan_diff(patch) == [], patch


def test_reference_hack_gate():
    from taskfactory.generate import reference_hacks

    hack = "+++ b/src/click/core.py\n+class _InfoDict(dict):\n+    def __eq__(self, other: object) -> bool:\n"
    assert reference_hacks(hack)
    assert reference_hacks("+    if 'pytest' in sys.modules:\n")
    assert not reference_hacks(PATCH)
    for patch in (ROOT / "tasks").glob("*/*/solution/solution.patch"):
        assert reference_hacks(patch.read_text(encoding="utf-8")) == [], patch


PATCH = """diff --git a/src/click/utils.py b/src/click/utils.py
--- a/src/click/utils.py
+++ b/src/click/utils.py
@@ -10,3 +10,6 @@ import os
 a = 1
 b = 2
+def new_func(x):
+    if x == 3:
+        return True
 c = 3
"""


def test_added_lines_maps_new_line_numbers():
    assert _added_lines(PATCH) == {"src/click/utils.py": [12, 13, 14]}


def test_added_public_names():
    assert added_public_names(PATCH) == ["new_func"]


def test_mutant_candidates_on_added_lines():
    text = "\n".join(["x"] * 11 + ["def new_func(x):", "    if x == 3:", "        return True"])
    ops = {m.operator for m in _candidates(text, [12, 13, 14], "f.py")}
    assert {"eq->ne", "int+1", "return->None", "true->false"} <= ops


@pytest.fixture()
def profile() -> Profile:
    return Profile.load(ROOT / "profiles" / "click.toml")


def test_apply_edits_exact_once(tmp_path, profile):
    f = tmp_path / "src" / "click" / "m.py"
    f.parent.mkdir(parents=True)
    f.write_text("def a():\n    return 1\n")
    apply_edits(tmp_path, {"edits": [{"path": "src/click/m.py", "search": "return 1", "replace": "return 2"}]}, profile)
    assert "return 2" in f.read_text()


def test_apply_edits_rejects_ambiguous_and_outside(tmp_path, profile):
    f = tmp_path / "src" / "click" / "m.py"
    f.parent.mkdir(parents=True)
    f.write_text("x = 1\nx = 1\n")
    with pytest.raises(EditError):
        apply_edits(tmp_path, {"edits": [{"path": "src/click/m.py", "search": "x = 1", "replace": "x = 2"}]}, profile)
    with pytest.raises(EditError):
        apply_edits(tmp_path, {"edits": [{"path": "tests/test_x.py", "search": "a", "replace": "b"}]}, profile)
