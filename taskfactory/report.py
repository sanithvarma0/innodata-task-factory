"""Collect pipeline evidence into a single human-readable REPORT.md."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .config import ROOT, WORK


def sanitize_paths(evidence_dir: Path) -> int:
    """Replace machine-specific absolute paths in evidence files with placeholders."""
    root = str(ROOT)
    home = str(Path.home())
    variants = []
    for base, tag in ((root, "<repo>"), (home, "<home>")):
        for v in {base, base.replace("\\", "/"), base.replace("\\", "\\\\"),
                  "/" + base[0].lower() + base[2:].replace("\\", "/")}:
            variants.append((v, tag))
    changed = 0
    for f in evidence_dir.rglob("*"):
        if not f.is_file() or f.suffix not in {".json", ".log", ".md", ".txt", ".jsonl"}:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        new = text
        for v, tag in sorted(variants, key=lambda x: -len(x[0])):
            new = new.replace(v, tag)
        if new != text:
            f.write_text(new, encoding="utf-8")
            changed += 1
    return changed


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _cost_table() -> tuple[str, float]:
    ledger = WORK / "llm_ledger.jsonl"
    if not ledger.exists():
        return "_no LLM calls recorded_", 0.0
    by: dict[tuple[str, str], list[float]] = {}
    total = 0.0
    for line in ledger.read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        stage = e["purpose"].split(":")[0]
        key = (stage, e["model"])
        acc = by.setdefault(key, [0, 0, 0, 0.0])
        acc[0] += 1
        acc[1] += e["input_tokens"]
        acc[2] += e["output_tokens"]
        acc[3] += e["cost_usd"]
        total += e["cost_usd"]
    rows = ["| stage | model | calls | input tokens | output tokens | est. cost (USD) |",
            "|---|---|---:|---:|---:|---:|"]
    for (stage, model), (n, tin, tout, cost) in sorted(by.items()):
        rows.append(f"| {stage} | {model} | {n} | {tin:,} | {tout:,} | {cost:.2f} |")
    rows.append(f"| **total** | | | | | **{total:.2f}** |")
    return "\n".join(rows), total


def write_report(evidence_dir: str) -> str:
    ev = Path(evidence_dir)
    baseline = _load(ev / "baseline.json") or {}
    harbor = {r["task"]: r for r in (_load(ev / "harbor_validation.json") or [])}
    records = [_load(p) for p in sorted((ev / "tasks").glob("*.json"))]
    task_root = None
    if records:
        task_root = Path(records[0]["task_dir"]).parent
    present = {p.name for p in task_root.iterdir()} if task_root and task_root.exists() else set()
    records = [r for r in records if r["task_id"] in present] if present else records

    lines = [f"# Validation report - {ev.name}", ""]
    lines += ["## Base commit", "",
              f"- ref `{baseline.get('base_ref')}` = `{baseline.get('base_commit')}`",
              f"- environment image `{baseline.get('image')}`",
              f"- upstream test suite in the task environment: `{baseline.get('outcomes')}` "
              f"-> green = **{baseline.get('green')}**", ""]

    lines += ["## Validation matrix (Harbor 0.25)", "",
              "| task | surface | F2P | P2P | nop (exp 0.0) | oracle (exp 1.0) | valid | mutation kill | blind solve | review | gen rounds |",
              "|---|---|---:|---:|---:|---:|:-:|---:|---:|---|---:|"]
    for r in records:
        h = harbor.get(r["task_id"], {})
        nop = h.get("nop", {}).get("reward")
        ora = h.get("oracle", {}).get("reward")
        valid = "yes" if h.get("valid") else ("-" if not h else "**NO**")
        m = r.get("mutation") or {}
        cal = r.get("calibration") or {}
        rev = r.get("review") or []
        rev_txt = " -> ".join("ok" if x.get("aligned") else "fixed" for x in rev) or "-"
        lines.append(
            f"| `{r['task_id']}` | {r['idea'].get('surface')} | {r['fail_to_pass']} | {r['pass_to_pass']} | "
            f"{nop} | {ora} | {valid} | {m.get('killed')}/{m.get('total')} ({m.get('score')}) | "
            f"{cal.get('reward', '-')} | {rev_txt} | {len(r.get('attempts', []))} |")
    lines.append("")
    lines += ["Columns: **F2P** feature tests that fail before / pass after the reference patch; "
              "**P2P** existing tests that must keep passing; **mutation kill** = deterministic "
              "mutants of the reference patch caught by the hidden tests; **blind solve** = reward "
              "a smaller model got from the instruction alone (one attempt, no tests shown); "
              "**review** = instruction/test alignment review (fixed = instruction was revised).", ""]

    surfaces = Counter(r["idea"].get("surface") for r in records)
    lines += ["## Task variation", "",
              f"- {len(records)} tasks over {len(surfaces)} distinct behaviour surfaces: "
              + ", ".join(f"`{s}`" for s in surfaces), "",
              "| task | title | nearest-neighbour similarity | public API |", "|---|---|---:|---|"]
    for r in records:
        api = "; ".join(r["idea"].get("public_api", []))[:160]
        lines.append(f"| `{r['task_id']}` | {r['idea'].get('title')} | "
                     f"{r['idea'].get('nearest_similarity', '-')} | {api} |")
    lines.append("")

    lines += ["## Generation and repair log", ""]
    for r in records:
        lines.append(f"### {r['task_id']}")
        for a in r.get("attempts", []):
            status = "accepted" if a.get("ok") else "rejected"
            problem = (a.get("problem") or "").strip().splitlines()
            first = problem[0][:200] if problem else ""
            lines.append(f"- round {a.get('round')}: {status} {a.get('stats') or ''} {('- ' + first) if first else ''}")
        for rv in r.get("review", []):
            for issue in rv.get("issues", [])[:6]:
                lines.append(f"  - review issue: {issue[:220]}")
        survived = [m for m in (r.get("mutation") or {}).get("mutants", []) if m["status"] == "survived"]
        for m in survived[:5]:
            lines.append(f"  - surviving mutant {m['id']} ({m['operator']}) `{m['file']}:{m['line']}`: "
                         f"`{m['before'][:80]}` -> `{m['after'][:80]}`")
        clashes = (r.get("novelty_check") or {}).get("clashes_on_upstream_main") or {}
        lines.append(f"- upstream novelty check: {'CLASH ' + str(sorted(clashes)) if clashes else 'no new public name exists on upstream main'}")
        lines.append("")

    failures = []
    for p in sorted(ev.glob("run_summary_*.json")):
        failures += (_load(p) or {}).get("failed_this_run", [])
    lines += ["## Failure cases (ideas the factory rejected)", ""]
    if failures:
        lines += [f"- `{f['slug']}` ({f.get('surface')}): {f['error']}" for f in failures]
    else:
        lines.append("- none")
    lines.append("")

    lint_lines = []
    for name, h in harbor.items():
        for finding in h.get("lint", []):
            rule = finding.get("rule") or finding.get("code") or finding.get("raw", "")
            lint_lines.append(f"- `{name}`: {rule} - {finding.get('message', '')[:160]}")
    lines += ["## harbor lint findings", ""] + (lint_lines or ["- none"]) + [""]

    table, total = _cost_table()
    lines += ["## LLM usage (estimated cost)", "", table, ""]

    sanitize_paths(ev)
    out = ev / "REPORT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return str(out)
