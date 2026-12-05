"""Write a Harbor 0.25 task package to disk."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import tomli_w

from .config import TEMPLATES, Profile
from .docker_env import render_dockerfile


@dataclass
class TaskSpec:
    """Everything needed to emit one task package."""

    task_id: str
    title: str
    category: str
    difficulty: str
    instruction: str
    solution_patch: str
    feature_tests: dict[str, str]          # repo-relative path -> content
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    summary: str = ""
    extra_metadata: dict = field(default_factory=dict)


def _render(text: str, **values: str) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def _write(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    if executable:
        path.chmod(0o755)


def write_task(out_root: Path, profile: Profile, base_commit: str, spec: TaskSpec) -> Path:
    task_dir = out_root / spec.task_id
    if task_dir.exists():
        shutil.rmtree(task_dir)
    task_dir.mkdir(parents=True)

    _write(task_dir / "instruction.md", spec.instruction.strip() + "\n")

    config = {
        "schema_version": "1.4",
        "metadata": {
            "task_id": spec.task_id,
            "title": spec.title,
            "summary": spec.summary,
            "category": spec.category,
            "difficulty": spec.difficulty,
            "task_type": "feature",
            "repo": profile.repo_url.removesuffix(".git"),
            "repo_name": profile.name,
            "base_ref": profile.base_ref,
            "base_commit": base_commit,
            "language": profile.language,
            "license": profile.license,
            "license_note": f"Repository code is {profile.license} (upstream). Generated task files are released under the same license.",
            "generator": "taskfactory",
            "feature_test_files": sorted(spec.feature_tests),
            "fail_to_pass_count": len(spec.fail_to_pass),
            "pass_to_pass_count": len(spec.pass_to_pass),
            **spec.extra_metadata,
        },
        "verifier": {"timeout_sec": 900.0},
        "agent": {"timeout_sec": 1800.0},
        "environment": {"build_timeout_sec": 900.0, "cpus": 2, "memory_mb": 4096},
    }
    _write(task_dir / "task.toml", tomli_w.dumps(config))

    _write(task_dir / "environment" / "Dockerfile", render_dockerfile(profile, base_commit))

    _write(task_dir / "solution" / "solution.patch", spec.solution_patch)
    _write(
        task_dir / "solution" / "solve.sh",
        _render((TEMPLATES / "solve.sh").read_text(encoding="utf-8"), WORKDIR=profile.workdir),
        executable=True,
    )

    tests = task_dir / "tests"
    _write(
        tests / "test.sh",
        _render(
            (TEMPLATES / "test.sh").read_text(encoding="utf-8"),
            WORKDIR=profile.workdir,
            BASE_COMMIT=base_commit,
            TESTS_DIR=profile.tests_dir,
            TEST_COMMAND=profile.test_command,
        ),
        executable=True,
    )
    _write(tests / "grade.py", (TEMPLATES / "grade.py").read_text(encoding="utf-8"))
    for rel, content in spec.feature_tests.items():
        _write(tests / "feature" / Path(rel).name, content)
    _write(tests / "fail_to_pass.json", json.dumps(sorted(spec.fail_to_pass), indent=2) + "\n")
    _write(tests / "pass_to_pass.json", json.dumps(sorted(spec.pass_to_pass), indent=2) + "\n")
    return task_dir
