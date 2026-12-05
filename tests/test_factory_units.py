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
