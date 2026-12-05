"""Stage 4 - mutation testing: do the hidden tests catch broken implementations?

Deterministic, LLM-free. Each mutant flips one operator/constant/return/raise in a
line ADDED by the reference patch. A mutant is "killed" when at least one
fail_to_pass test fails against it. A high kill rate shows the tests pin the
behaviour down instead of only checking that a name exists.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

from .docker_env import run_suite
from .repo import Repo, git, unified_diff

OPERATORS: list[tuple[str, str, str]] = [
    ("eq->ne", r" == ", " != "),
    ("ne->eq", r" != ", " == "),
    ("le->lt", r" <= ", " < "),
    ("ge->gt", r" >= ", " > "),
    ("lt->le", r" < ", " <= "),
    ("gt->ge", r" > ", " >= "),
    ("and->or", r" and ", " or "),
    ("or->and", r" or ", " and "),
    ("drop-not", r"\bnot ", ""),
    ("true->false", r"\bTrue\b", "False"),
    ("false->true", r"\bFalse\b", "True"),
    ("is-none->is-not-none", r" is None\b", " is not None"),
    ("is-not-none->is-none", r" is not None\b", " is None"),
    ("in->not-in", r" in (?!range)", " not in "),
    ("int+1", r"(?<![\w.])([1-9]\d*)(?![\w.])", None),
]


@dataclass
class Mutant:
    mid: str
    file: str
    line: int
    operator: str
    before: str
    after: str
    patch: str = ""


def _added_lines(patch: str) -> dict[str, list[int]]:
    """Map file -> 1-based line numbers (in the patched file) of added lines."""
    result: dict[str, list[int]] = {}
    current = None
    new_line = 0
    for raw in patch.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            current = path[2:] if path.startswith("b/") else None
            continue
        if raw.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", raw)
            new_line = int(m.group(1)) if m else 0
            continue
        if current is None or raw.startswith("--- "):
            continue
        if raw.startswith("+"):
            result.setdefault(current, []).append(new_line)
            new_line += 1
        elif raw.startswith("-"):
            continue
        else:
            new_line += 1
    return result


def _is_code(line: str) -> bool:
    s = line.strip()
    return bool(s) and not s.startswith(("#", '"', "'", "@")) and not s.endswith(('"""', "'''"))


def _candidates(text: str, lines: list[int], file: str) -> list[Mutant]:
    src = text.split("\n")
    in_doc = False
    out: list[Mutant] = []
    doc_lines: set[int] = set()
    for i, line in enumerate(src, start=1):
        if line.count('"""') % 2 == 1 or line.count("'''") % 2 == 1:
            in_doc = not in_doc
            doc_lines.add(i)
        elif in_doc:
            doc_lines.add(i)
    for ln in lines:
        if ln < 1 or ln > len(src) or ln in doc_lines:
            continue
        line = src[ln - 1]
        if not _is_code(line):
            continue
        code = line.split("#")[0]
        for name, pattern, repl in OPERATORS:
            if name == "in->not-in" and code.strip().startswith(("for ", "async for ")):
                continue
            m = re.search(pattern, code)
            if not m:
                continue
            if name == "int+1":
                new = code[: m.start()] + str(int(m.group(1)) + 1) + code[m.end():]
            else:
                new = code[: m.start()] + repl + code[m.end():]
            out.append(Mutant("", file, ln, name, line, new + line[len(code):]))
        stripped = code.strip()
        indent = code[: len(code) - len(code.lstrip())]
        if stripped.startswith("return ") and stripped not in ("return None", "return"):
            out.append(Mutant("", file, ln, "return->None", line, f"{indent}return None"))
        if stripped.startswith("raise ") and not stripped.endswith(("(", "[", "{", ",")):
            out.append(Mutant("", file, ln, "raise->pass", line, f"{indent}pass"))
    return out


def _spread(items: list[Mutant], limit: int) -> list[Mutant]:
    """Deterministic, evenly spaced sample, at most 2 mutants per line."""
    per_line: dict[tuple[str, int], int] = {}
    unique = []
    for m in items:
        key = (m.file, m.line)
        if per_line.get(key, 0) >= 2:
            continue
        per_line[key] = per_line.get(key, 0) + 1
        unique.append(m)
    if len(unique) <= limit:
        return unique
    step = len(unique) / limit
    return [unique[int(i * step)] for i in range(limit)]


def build_mutants(repo: Repo, patch: str, slug: str, limit: int = 12) -> list[Mutant]:
    wt = repo.worktree(f"mut-{slug}")
    try:
        (wt / "_tf.patch").write_text(patch, encoding="utf-8", newline="\n")
        git("apply", "--whitespace=nowarn", "_tf.patch", cwd=wt)
        (wt / "_tf.patch").unlink()
        added = _added_lines(patch)
        pool: list[Mutant] = []
        for file, lines in added.items():
            if not file.endswith(".py"):
                continue
            text = (wt / file).read_text(encoding="utf-8")
            for cand in _candidates(text, lines, file):
                src = text.split("\n")
                src[cand.line - 1] = cand.after
                try:
                    ast.parse("\n".join(src))
                except SyntaxError:
                    continue  # only behavioural mutants count
                pool.append(cand)
        chosen = _spread(pool, limit)
        for idx, m in enumerate(chosen, start=1):
            m.mid = f"M{idx:02d}"
            path = wt / m.file
            original = path.read_text(encoding="utf-8")
            src = original.split("\n")
            src[m.line - 1] = m.after
            path.write_text("\n".join(src), encoding="utf-8", newline="\n")
            m.patch = unified_diff(wt)
            path.write_text(original, encoding="utf-8", newline="\n")
        return chosen
    finally:
        repo.drop_worktree(wt)


def run_mutation(repo: Repo, image: str, patch: str, test_rel: str, test_src: str,
                 fail_to_pass: list[str], slug: str, limit: int = 12) -> dict:
    mutants = build_mutants(repo, patch, slug, limit)
    rows = []
    for m in mutants:
        res = run_suite(repo.profile, image, m.patch, {test_rel: test_src}, select=[test_rel], timeout=300)
        if not res.patch_applied:
            status = "invalid"
            failing = []
        else:
            failing = [n for n in fail_to_pass if not res.passed(n)]
            status = "killed" if failing else "survived"
        rows.append({"id": m.mid, "file": m.file, "line": m.line, "operator": m.operator,
                     "before": m.before.strip(), "after": m.after.strip(), "status": status,
                     "failing_tests": len(failing)})
    valid = [r for r in rows if r["status"] != "invalid"]
    killed = sum(r["status"] == "killed" for r in valid)
    return {"mutants": rows, "total": len(valid), "killed": killed,
            "score": round(killed / len(valid), 3) if valid else None}
