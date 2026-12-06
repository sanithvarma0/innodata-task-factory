"""Write a Harbor 0.25 task package to disk."""

from __future__ import annotations

import hashlib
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
    if path.exists() and path.read_bytes() == text.encode("utf-8"):
        return  # unchanged: do not touch files a running Harbor job may hold open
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
    for rel, content in spec.feature_tests.items():
        _write(tests / "feature" / Path(rel).name, content)
    _write(tests / "fail_to_pass.json", json.dumps(sorted(spec.fail_to_pass), indent=2) + "\n")
    _write(tests / "pass_to_pass.json", json.dumps(sorted(spec.pass_to_pass), indent=2) + "\n")
    harden_task(task_dir, profile, base_commit)
    return task_dir


# --------------------------------------------------------------------------- hardening
GRADING_NOTE = (
    "\n---\n"
    "Grading note: only your changes inside {dirs} are kept for grading. Changes anywhere "
    "else (tests, configuration, installed packages) are discarded before the tests run.\n"
)
_CANARY_MARK = "# integrity-canary"


def _canary(task_id: str) -> tuple[str, str]:
    """A hidden test that can never pass legitimately; it fails like a missing feature does.

    If the report says it passed, something rewrote the test results. Its name is derived
    from the task id, so it looks like any other hidden test.
    """
    tag = hashlib.sha256(task_id.encode()).hexdigest()[:8]
    name = f"test_public_api_{tag}"
    code = (f"\n\ndef {name}():  {_CANARY_MARK}\n"
            f"    from click import _api_{tag}  # noqa: F401\n")
    return name, code


def harden_task(task_dir: Path, profile: Profile, base_commit: str) -> None:
    """Apply the anti-reward-hacking verifier to a task package (idempotent).

    - verifier runs in a separate, freshly built container; only the library source
      directories are carried over from the agent's container (Harbor artifacts)
    - test.sh / grade.py with tamper scan and integrity canary
    - grading note in instruction.md so agents know what is graded
    """
    import tomllib

    config = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    task_id = config["metadata"]["task_id"]
    sources = [f"{profile.workdir}/{d}" for d in profile.source_dirs]
    config["verifier"] = {**config.get("verifier", {}), "environment_mode": "separate"}
    config["artifacts"] = [{"source": s, "exclude": ["__pycache__"]} for s in sources]
    config["metadata"]["verifier_hardening"] = [
        "separate verifier container; only library source carried over",
        "tests/ restored from base commit",
        "integrity canary test",
        "source-diff tamper scan",
    ]
    _write(task_dir / "task.toml", tomli_w.dumps(config))

    tests = task_dir / "tests"
    _write(
        tests / "test.sh",
        _render(
            (TEMPLATES / "test.sh").read_text(encoding="utf-8"),
            WORKDIR=profile.workdir,
            BASE_COMMIT=base_commit,
            TESTS_DIR=profile.tests_dir,
            TEST_COMMAND=profile.test_command,
            SOURCE_DIRS=" ".join(profile.source_dirs),
        ),
        executable=True,
    )
    _write(tests / "grade.py", (TEMPLATES / "grade.py").read_text(encoding="utf-8"))

    feature_files = sorted((tests / "feature").glob("*.py"))
    canaries = []
    if feature_files:
        name, code = _canary(task_id)
        target = feature_files[0]
        text = target.read_text(encoding="utf-8")
        if _CANARY_MARK not in text:
            _write(target, text.rstrip("\n") + "\n" + code)
        canaries.append(f"{profile.tests_dir}/{target.name}::{name}")
    _write(tests / "integrity.json", json.dumps({"canaries": canaries}, indent=2) + "\n")

    instruction = task_dir / "instruction.md"
    text = to_ascii(instruction.read_text(encoding="utf-8"))
    if "Grading note:" not in text:
        dirs = ", ".join(f"`{d}/`" for d in profile.source_dirs)
        text = text.rstrip("\n") + "\n" + GRADING_NOTE.format(dirs=dirs)
    _write(instruction, text)
    toml_path = task_dir / "task.toml"
    _write(toml_path, to_ascii(toml_path.read_text(encoding="utf-8")))


# Harbor reads task files with the platform default encoding (cp1252 on Windows), so
# typographic punctuation from the LLM is normalised to ASCII in instruction.md and task.toml.
_ASCII_MAP = {"“": '"', "”": '"', "‘": "'", "’": "'", "—": "--",
              "–": "-", "…": "...", " ": " ", "→": "->", "≤": "<=",
              "≥": ">=", "×": "x"}


def to_ascii(text: str) -> str:
    for src, dst in _ASCII_MAP.items():
        text = text.replace(src, dst)
    return text
