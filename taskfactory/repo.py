"""Local clone of the target repository, worktrees and a compact repo map."""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import threading
from pathlib import Path

from .config import WORK, Profile

_git_lock = threading.Lock()


def git(*args: str, cwd: Path, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


class Repo:
    """A clone of the profile's repository pinned to its base commit."""

    def __init__(self, profile: Profile):
        self.profile = profile
        self.path = WORK / "repos" / profile.name
        self.base_commit = ""

    # -- setup -------------------------------------------------------------
    def ensure(self) -> "Repo":
        if not (self.path / ".git").exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["git", "clone", "-q", "-c", "core.autocrlf=false",
                 self.profile.repo_url, str(self.path)],
                check=True,
            )
        git("config", "core.autocrlf", "false", cwd=self.path)
        git("fetch", "-q", "--tags", "origin", cwd=self.path, check=False)
        self.base_commit = git("rev-parse", f"{self.profile.base_ref}^{{commit}}", cwd=self.path).strip()
        assert re.fullmatch(r"[0-9a-f]{40}", self.base_commit), self.base_commit
        return self

    def upstream_ref(self) -> str:
        for ref in ("origin/main", "origin/master", "origin/HEAD"):
            if git("rev-parse", "--verify", "-q", ref, cwd=self.path, check=False).strip():
                return ref
        return "HEAD"

    # -- reading at the base commit ---------------------------------------
    def read(self, rel: str, ref: str | None = None) -> str:
        return git("show", f"{ref or self.base_commit}:{rel}", cwd=self.path)

    def list_files(self, prefix: str, ref: str | None = None) -> list[str]:
        out = git("ls-tree", "-r", "--name-only", ref or self.base_commit, "--", prefix, cwd=self.path)
        return [line for line in out.splitlines() if line]

    def source_files(self) -> list[str]:
        files: list[str] = []
        for d in self.profile.source_dirs:
            files += [f for f in self.list_files(d) if f.endswith(".py")]
        return files

    def test_files(self) -> list[str]:
        return [f for f in self.list_files(self.profile.tests_dir) if f.endswith(".py")]

    def repo_map(self, max_chars: int = 60_000) -> str:
        """Public API outline: classes, functions, signatures and doc summaries."""
        lines: list[str] = []
        for rel in self.source_files():
            try:
                tree = ast.parse(self.read(rel))
            except SyntaxError:
                continue
            lines.append(f"## {rel}")
            for node in tree.body:
                lines.extend(_outline(node, indent=""))
        text = "\n".join(lines)
        return text[:max_chars]

    def upstream_text(self, rel: str) -> str:
        try:
            return self.read(rel, ref=self.upstream_ref())
        except RuntimeError:
            return ""

    def grep(self, pattern: str, ref: str) -> list[str]:
        """Regex search of the source tree at `ref`."""
        out = git("grep", "-n", "-E", pattern, ref, "--",
                  *self.profile.source_dirs, cwd=self.path, check=False)
        return [line for line in out.splitlines() if line][:20]

    def novelty(self, names: list[str]) -> dict:
        """Which new public names are genuinely new, and do any already exist upstream?

        A name defined at the base commit (e.g. an overridden `convert` method) is not
        new. A name absent at the base but defined on upstream main means the feature
        may already exist upstream.
        """
        new, existing, clashes = [], [], {}
        for name in names:
            pattern = rf"^[[:space:]]*(def|class)[[:space:]]+{name}([^A-Za-z0-9_]|$)"
            if self.grep(pattern, self.base_commit):
                existing.append(name)
                continue
            new.append(name)
            hits = self.grep(pattern, self.upstream_ref())
            if hits:
                clashes[name] = hits
        return {"upstream_ref": self.upstream_ref(), "new_public_names": new,
                "already_defined_at_base": existing, "clashes_on_upstream_main": clashes}

    # -- worktrees ----------------------------------------------------------
    def worktree(self, name: str) -> Path:
        wt = WORK / "worktrees" / self.profile.name / name
        with _git_lock:
            if wt.exists():
                git("worktree", "remove", "--force", str(wt), cwd=self.path, check=False)
                shutil.rmtree(wt, ignore_errors=True)
            git("worktree", "prune", cwd=self.path, check=False)
            wt.parent.mkdir(parents=True, exist_ok=True)
            git("worktree", "add", "-q", "--detach", str(wt), self.base_commit, cwd=self.path)
        return wt

    def drop_worktree(self, wt: Path) -> None:
        with _git_lock:
            git("worktree", "remove", "--force", str(wt), cwd=self.path, check=False)
            shutil.rmtree(wt, ignore_errors=True)


def _outline(node: ast.AST, indent: str) -> list[str]:
    out: list[str] = []
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if node.name.startswith("_") and not node.name.startswith("__init__"):
            return out
        out.append(f"{indent}def {node.name}({_args(node.args)}){_ret(node)}{_doc(node)}")
    elif isinstance(node, ast.ClassDef):
        if node.name.startswith("_"):
            return out
        bases = ", ".join(ast.unparse(b) for b in node.bases)
        out.append(f"{indent}class {node.name}({bases}){_doc(node)}")
        for child in node.body:
            out.extend(_outline(child, indent + "    "))
    return out


def _args(args: ast.arguments) -> str:
    try:
        text = ast.unparse(args)
    except Exception:  # pragma: no cover - defensive
        return "..."
    return text if len(text) < 220 else text[:217] + "..."


def _ret(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    return f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""


def _doc(node: ast.AST) -> str:
    doc = ast.get_docstring(node)  # type: ignore[arg-type]
    if not doc:
        return ""
    first = doc.strip().splitlines()[0]
    return f"  # {first[:110]}"


def unified_diff(wt: Path, paths: list[str] | None = None) -> str:
    """Diff of the worktree (including new files) against the base commit."""
    git("add", "-A", "--", *(paths or ["."]), cwd=wt)
    diff = git("diff", "--cached", "--no-color", "--binary", cwd=wt)
    git("reset", "-q", cwd=wt)
    return diff
