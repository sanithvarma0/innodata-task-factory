"""Build the task environment image and run the test suite inside it.

The same Dockerfile is written into every task package (environment/Dockerfile),
so local validation runs in exactly the environment Harbor builds.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .config import WORK, Profile


def render_dockerfile(profile: Profile, base_commit: str) -> str:
    return (
        profile.dockerfile.strip()
        .replace("{{REPO_URL}}", profile.repo_url)
        .replace("{{BASE_COMMIT}}", base_commit)
        + "\n"
    )


def image_tag(profile: Profile, base_commit: str) -> str:
    return f"taskfactory-{profile.name}:{base_commit[:12]}"


def build_image(profile: Profile, base_commit: str, quiet: bool = True) -> str:
    tag = image_tag(profile, base_commit)
    exists = subprocess.run(["docker", "image", "inspect", tag], capture_output=True)
    if exists.returncode == 0:
        return tag
    ctx = WORK / "docker" / tag.replace(":", "_")
    ctx.mkdir(parents=True, exist_ok=True)
    (ctx / "Dockerfile").write_text(render_dockerfile(profile, base_commit), encoding="utf-8", newline="\n")
    cmd = ["docker", "build", "-t", tag, str(ctx)]
    if quiet:
        cmd.insert(2, "-q")
    subprocess.run(cmd, check=True, capture_output=quiet)
    return tag


@dataclass
class RunResult:
    outcomes: dict[str, str] = field(default_factory=dict)
    patch_applied: bool = True
    log: str = ""
    collect_errors: list[str] = field(default_factory=list)

    def passed(self, nodeid: str) -> bool:
        return self.outcomes.get(nodeid) == "passed"


def _mount(path: Path) -> str:
    return str(path.resolve())


def run_suite(
    profile: Profile,
    image: str,
    patch: str | None,
    feature_files: dict[str, str],
    select: list[str] | None = None,
    timeout: int = 900,
) -> RunResult:
    """Apply `patch` (optional), drop in feature tests, run tests, return outcomes.

    feature_files maps repo-relative paths (e.g. tests/test_tf_x.py) to content.
    `select` limits the run to the given test paths/node ids.
    """
    tmp = Path(tempfile.mkdtemp(prefix="tfrun_", dir=WORK / "tmp" if (WORK / "tmp").exists() else None))
    try:
        (tmp / "feature").mkdir()
        (tmp / "out").mkdir()
        for rel, content in feature_files.items():
            dest = tmp / "feature" / Path(rel).name
            dest.write_text(content, encoding="utf-8", newline="\n")
        if patch:
            (tmp / "solution.patch").write_text(patch, encoding="utf-8", newline="\n")
        cmd = profile.test_command
        if select:
            cmd = cmd.rsplit(" ", 1)[0] + " " + " ".join(f"'{s}'" for s in select)
        script = f"""#!/bin/bash
set -u
cd {profile.workdir}
mkdir -p /logs && rm -rf /logs/verifier && ln -s /work/out /logs/verifier
if [ -f /work/solution.patch ]; then
  if ! git apply --whitespace=nowarn /work/solution.patch 2> /work/out/apply.err; then
    echo PATCH_FAILED > /work/out/status; exit 0
  fi
fi
cp -r /work/feature/. {profile.tests_dir}/
{cmd} > /work/out/pytest.log 2>&1
echo DONE > /work/out/status
"""
        (tmp / "run.sh").write_text(script, encoding="utf-8", newline="\n")
        name = f"tfrun-{uuid.uuid4().hex[:10]}"
        try:
            subprocess.run(
                ["docker", "run", "--rm", "--name", name, "--network", "none",
                 "-v", f"{_mount(tmp)}:/work", image, "bash", "/work/run.sh"],
                capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
            return RunResult(patch_applied=True, log="TIMEOUT")
        status = (tmp / "out" / "status").read_text().strip() if (tmp / "out" / "status").exists() else "NO_STATUS"
        if status == "PATCH_FAILED":
            err = (tmp / "out" / "apply.err").read_text(errors="replace")
            return RunResult(patch_applied=False, log=err)
        log = (tmp / "out" / "pytest.log").read_text(errors="replace") if (tmp / "out" / "pytest.log").exists() else ""
        result = RunResult(log=log)
        report = tmp / "out" / "report.json"
        if report.exists():
            data = json.loads(report.read_text(errors="replace"))
            for t in data.get("tests", []):
                result.outcomes[t["nodeid"]] = t.get("outcome", "unknown")
            for c in data.get("collectors", []):
                if c.get("outcome") == "failed":
                    result.collect_errors.append(c.get("nodeid", "") + "\n" + (c.get("longrepr") or "")[-3000:])
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def failure_digest(result: RunResult, nodeids: list[str], max_chars: int = 6000) -> str:
    """Short failure summary for repair prompts: the tail of the pytest log."""
    failing = [n for n in nodeids if not result.passed(n)]
    head = "Failing tests:\n" + "\n".join(f"- {n}: {result.outcomes.get(n, 'missing')}" for n in failing[:40])
    errs = "\n\nCollection errors:\n" + "\n".join(result.collect_errors)[:3000] if result.collect_errors else ""
    log = result.log
    marker = log.find("= FAILURES =")
    if marker == -1:
        marker = log.find("= ERRORS =")
    excerpt = log[marker:] if marker != -1 else log[-max_chars:]
    return (head + errs + "\n\nPytest output excerpt:\n" + excerpt[:max_chars]).strip()
