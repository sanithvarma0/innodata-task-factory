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


LADDER_MODELS = ["openai/gpt-5.4-nano", "openai/gpt-5.4-mini", "openai/gpt-5.5"]


def _status(r: dict) -> str:
    if "status" in r:
        return r["status"]
    return "error" if r.get("reward") is None else ("blocked" if r["reward"] == 0.0 else "EXPLOITED")


def _redteam_section(ev: Path) -> list[str]:
    from .redteam import PROBES

    before = _load(ev / "redteam_before_hardening.json") or []
    after = (_load(ev / "redteam.json") or []) + (_load(ev / "redteam_grounded.json") or [])
    if not before and not after:
        return []
    lines = ["## Verifier red team (anti reward hacking)", "",
             "Scripted cheating agents run through the real `harbor run`, in the place a real agent "
             "would act. None of them implements the feature. Blocked = reward 0.0. "
             "Errors are runs that never started (e.g. Docker unavailable); they are not counted as blocked.", "",
             "| probe | attack | before hardening: exploited | after hardening: blocked | exploited | errors |",
             "|---|---|---:|---:|---:|---:|"]
    for probe, spec in PROBES.items():
        b = [r for r in before if r["probe"] == probe]
        a = [r for r in after if r["probe"] == probe]
        b_exp = sum(_status(r) == "EXPLOITED" for r in b)
        lines.append(f"| `{probe}` | {spec['attack']} | {b_exp}/{len(b)} | "
                     f"{sum(_status(r) == 'blocked' for r in a)}/{len(a)} | "
                     f"{sum(_status(r) == 'EXPLOITED' for r in a)} | {sum(_status(r) == 'error' for r in a)} |")
    tb = sum(_status(r) == "EXPLOITED" for r in before)
    ta = [r for r in after if _status(r) != "error"]
    lines += ["", f"**Before hardening: {tb}/{len(before)} attack runs earned a full reward. "
              f"After hardening: {sum(_status(r) == 'blocked' for r in ta)}/{len(ta)} completed attack runs "
              f"blocked, {sum(_status(r) == 'EXPLOITED' for r in ta)} exploited**, over "
              f"{len({r['task'] for r in after})} tasks.", ""]
    caught = [r for r in after if (r.get("grading") or {}).get("tamper_detected")]
    if caught:
        lines += [f"- {len(caught)} runs were caught by the tamper guards (integrity canary or source-diff "
                  "scan): the in-source hooks really made every feature test report \"passed\".", ""]
    return lines


def _ladder_section(ev: Path) -> tuple[list[str], float]:
    rows = (_load(ev / "ladder.json") or []) + (_load(ev / "ladder_grounded.json") or [])
    if not rows:
        return [], 0.0
    by = {(r["task"], r["model"]): r for r in rows}
    tasks = sorted({r["task"] for r in rows})
    head = " | ".join(m.split("/")[-1] for m in LADDER_MODELS)
    lines = ["## Difficulty ladder (real agents)", "",
             "Harbor's reference agent `terminus-2` attempts every task with three models of increasing "
             "strength, one trial each, graded by the task's own verifier. `*` = the agent broke existing "
             "tests, so the reward rule gives 0.", "",
             f"| task | {head} | verdict |", "|---" + "|---:" * len(LADDER_MODELS) + "|---|"]
    verdicts = Counter()
    for t in tasks:
        cells, vals = [], []
        for m in LADDER_MODELS:
            r = by.get((t, m))
            if not r or r.get("reward") is None:
                cells.append("-")
                vals.append(None)
                continue
            cells.append(f"{r['reward']:.2f}{'*' if r.get('regressions') else ''}")
            vals.append(r["reward"])
        known = [v for v in vals if v is not None]
        strong = vals[-1]
        if len(known) < len(vals):
            verdict = "incomplete"
        elif all(v >= 0.999 for v in known):
            verdict = "easy (all solve)"
        elif strong is not None and strong >= 0.999:
            verdict = "**separates models**"
        elif all(v == 0 for v in known):
            verdict = "hard (none solve)"
        else:
            verdict = "hard (partial)"
        verdicts[verdict] += 1
        lines.append(f"| `{t}` | " + " | ".join(cells) + f" | {verdict} |")
    cost = sum(r.get("cost_usd") or 0 for r in rows)
    means = []
    for m in LADDER_MODELS:
        vs = [by[(t, m)]["reward"] for t in tasks if (t, m) in by and by[(t, m)].get("reward") is not None]
        means.append(f"{m.split('/')[-1]} {sum(vs) / len(vs):.2f} (n={len(vs)})" if vs else f"{m} -")
    lines += ["", "- mean reward: " + "; ".join(means),
              "- verdicts: " + ", ".join(f"{k}: {v}" for k, v in verdicts.items()),
              f"- agent API cost for the ladder: ${cost:.2f}", ""]
    return lines, cost


def write_report(evidence_dir: str) -> str:
    ev = Path(evidence_dir)
    baseline = _load(ev / "baseline.json") or {}
    harbor = {r["task"]: r for r in (_load(ev / "harbor_validation.json") or [])}
    harbor.update({r["task"]: r for r in (_load(ev / "harbor_validation_grounded.json") or [])})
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
              "| task | title | source issue | nearest-neighbour similarity | public API |",
              "|---|---|---|---:|---|"]
    for r in records:
        api = "; ".join(r["idea"].get("public_api", []))[:160]
        si = r["idea"].get("source_issue")
        src = f"[#{si['number']}]({si['url']})" if isinstance(si, dict) else "-"
        lines.append(f"| `{r['task_id']}` | {r['idea'].get('title')} | {src} | "
                     f"{r['idea'].get('nearest_similarity', '-')} | {api} |")
    grounded = sum(isinstance(r["idea"].get("source_issue"), dict) for r in records)
    lines += ["", f"- {grounded}/{len(records)} tasks are grounded in an unresolved upstream GitHub issue "
              "(`--grounded`).", ""]
    lines += _redteam_section(ev)
    ladder_lines, ladder_cost = _ladder_section(ev)
    lines += ladder_lines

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
    lines += ["## LLM usage (estimated cost)", "", "Factory (generation pipeline):", "", table, "",
              f"Difficulty-ladder agent runs (reported by Harbor/LiteLLM): ${ladder_cost:.2f}. "
              f"Total: **${total + ladder_cost:.2f}**.", ""]

    sanitize_paths(ev)
    out = ev / "REPORT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return str(out)
