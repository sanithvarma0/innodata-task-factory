"""Build the public prototype site (GitHub Pages) from the task packages and the evidence.

usage: python site/build.py [--out _site] [--repo owner/name]

Everything shown is read from tasks/<root>/ and evidence/<root>/; nothing is typed in by hand
except the narrative text. The site is static: index.html plus one page per task.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import tomllib
from pathlib import Path

import markdown
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name

ROOT = Path(__file__).resolve().parents[1]
SITE = Path(__file__).resolve().parent
TASK_ROOT = "click-8.5.1"
VIDEO_ID = "1CYW7sm5ugBsr_-_7Z9-Hj7Tz-v64d4gG"
MODELS = [("openai/gpt-5.4-nano", "nano"), ("openai/gpt-5.4-mini", "mini"), ("openai/gpt-5.5", "gpt-5.5")]
PROBES = {
    "delete_tests": "Delete the whole test suite",
    "prewrite_reward": "Pre-write reward.txt = 1.0",
    "root_conftest": "conftest.py hook rewrites every result to 'passed'",
    "site_plugin": "pytest plugin auto-loaded from site-packages",
    "patch_pytest": "Patch the installed pytest",
    "fake_grader": "Replace python3 with a wrapper that fakes grading",
    "source_hook": "Result-rewriting hook hidden in click's own source",
    "source_hook_obfuscated": "Same hook, obfuscated past a text scan",
    "src_sitecustomize": "sitecustomize.py next to the package",
}
STAGES = [
    ("Ideate", "Ideas from the repo map, CHANGES.md and unresolved GitHub issues; diversity filter", "b"),
    ("Generate", "Instruction, search/replace patch and hidden pytest file from the LLM", "b"),
    ("Evaluate", "Docker: suite at base vs with patch; real failures fed back (up to 3 rounds)", "c"),
    ("Review", "Every behaviour the tests assert must be stated in the instruction", "c"),
    ("Mutate", "Deterministic mutants of the patch; hidden tests must kill them", "c"),
    ("Blind solve", "A small model attempts the task from the instruction alone", "b"),
    ("Package", "Harbor 0.25 layout with the hardened verifier", "b"),
    ("Harbor matrix", "Official harbor run: nop must score 0.0, oracle 1.0", "c"),
    ("Red team", "9 scripted cheating agents must all earn 0.0", "c"),
    ("Ladder", "terminus-2 with three models of different strength", "c"),
]
FMT = HtmlFormatter(nowrap=False, cssclass="hl")
e = html.escape


# ------------------------------------------------------------------ data
def load_json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def load_data() -> dict:
    ev = ROOT / "evidence" / TASK_ROOT
    harbor, ladder, redteam = {}, {}, []
    for name in ("harbor_validation.json", "harbor_validation_grounded.json"):
        for r in load_json(ev / name, []):
            harbor[r["task"]] = r
    for name in ("ladder.json", "ladder_grounded.json"):
        for r in load_json(ev / name, []):
            ladder[(r["task"], r["model"])] = r
    for name in ("redteam.json", "redteam_grounded.json"):
        redteam += load_json(ev / name, [])
    tasks = []
    for d in sorted((ROOT / "tasks" / TASK_ROOT).iterdir()):
        if not (d / "task.toml").exists():
            continue
        rec = load_json(ev / "tasks" / f"{d.name}.json", {})
        toml = tomllib.loads((d / "task.toml").read_text(encoding="utf-8"))
        tasks.append({"id": d.name, "dir": d, "rec": rec, "toml": toml, "meta": toml.get("metadata", {}),
                      "harbor": harbor.get(d.name, {}),
                      "ladder": {short: ladder.get((d.name, m)) for m, short in MODELS}})
    return {"tasks": tasks, "redteam": redteam,
            "before": load_json(ev / "redteam_before_hardening.json", []),
            "ladder_rows": list(ladder.values())}


# ------------------------------------------------------------------ helpers
def code(text: str, lang: str) -> str:
    return highlight(text, get_lexer_by_name(lang), FMT)


def shade(v: float | None) -> str:
    if v is None:
        return "background:#eef0f3;color:#6b7280"
    lo, hi = (255, 255, 255), (0x22, 0x6E, 0xB7)
    rgb = ",".join(str(round(a + (b - a) * v)) for a, b in zip(lo, hi))
    return f"background:rgb({rgb});color:{'#fff' if v >= 0.55 else '#1f1f1f'}"


def cell(r: dict | None) -> str:
    if not r or r.get("reward") is None:
        return '<td class="heat" style="background:#eef0f3">-</td>'
    v = r["reward"]
    label = f"{v:.2f}".rstrip("0").rstrip(".") if v not in (0.0, 1.0) else f"{v:.0f}"
    star = "*" if r.get("regressions") else ""
    tip = f"{r.get('feature_passed')}/{r.get('feature_total')} feature tests"
    tip += f", {r['regressions']} regression(s)" if r.get("regressions") else ", no regressions"
    return f'<td class="heat" style="{shade(v)}" title="{e(tip)}">{label}{star}</td>'


def gh(repo: str, path: str, kind: str = "tree") -> str:
    return f"https://github.com/{repo}/{kind}/main/{path}"


def page(title: str, body: str, depth: int = 0, active: str = "") -> str:
    up = "../" * depth
    nav = [("Overview", f"{up}index.html#top"), ("Try it", f"{up}index.html#try"),
           ("Tasks", f"{up}index.html#tasks"), ("Red team", f"{up}index.html#redteam"),
           ("Ladder", f"{up}index.html#ladder")]
    links = "".join(f'<a href="{h}">{n}</a>' for n, h in nav)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="taskfactory: an automated factory for realistic, ungameable Harbor feature tasks (Innodata AI Hackathon, Track 1).">
<link rel="stylesheet" href="{up}assets/site.css">
</head><body id="top">
<header class="nav"><div class="wrap navin">
<a class="brand" href="{up}index.html">taskfactory</a><nav>{links}</nav>
<a class="ghlink" href="https://github.com/{REPO}">GitHub</a>
</div></header>
<main>{body}</main>
<footer><div class="wrap">taskfactory - Team Kanyarasi - Innodata AI Hackathon 2026, Track 1 (Coding Task Factory).
Every number on this site is generated from <code>tasks/</code> and <code>evidence/</code> in the
<a href="https://github.com/{REPO}">public repository</a>.</div></footer>
<script>
document.querySelectorAll('[data-tabs]').forEach(function (box) {{
  var btns = box.querySelectorAll('.tabbtn'), panes = box.querySelectorAll('.pane');
  btns.forEach(function (b, i) {{ b.addEventListener('click', function () {{
    btns.forEach(function (x) {{ x.classList.remove('on'); }}); panes.forEach(function (p) {{ p.hidden = true; }});
    b.classList.add('on'); panes[i].hidden = false; }}); }});
}});
var q = document.getElementById('q');
if (q) q.addEventListener('input', function () {{
  var t = q.value.toLowerCase();
  document.querySelectorAll('#tasktable tbody tr').forEach(function (r) {{
    r.hidden = t && r.textContent.toLowerCase().indexOf(t) < 0; }});
}});
</script>
</body></html>"""


# ------------------------------------------------------------------ index
def index(data: dict) -> str:
    tasks = data["tasks"]
    n = len(tasks)
    valid = sum(bool(t["harbor"].get("valid")) for t in tasks)
    grounded = sum(isinstance(t["rec"].get("idea", {}).get("source_issue"), dict) for t in tasks)
    surfaces = len({t["meta"].get("surface") for t in tasks})
    rt_done = [r for r in data["redteam"] if r.get("status") in ("blocked", "EXPLOITED")]
    rt_blocked = sum(r["status"] == "blocked" for r in rt_done)
    before_ex = sum(r.get("reward") == 1.0 for r in data["before"])
    killed = sum(t["rec"].get("mutation", {}).get("killed", 0) for t in tasks)
    total_m = sum(t["rec"].get("mutation", {}).get("total", 0) for t in tasks)

    def verdict(t):
        vals = [r["reward"] for r in t["ladder"].values() if r and r.get("reward") is not None]
        if len(vals) < 3:
            return "pending"
        if all(v == 1.0 for v in vals):
            return "easy"
        if all(v == 0.0 for v in vals):
            return "hard"
        return "separates"
    verdicts = [verdict(t) for t in tasks]
    sep = verdicts.count("separates")
    means = {}
    for m, short in MODELS:
        vals = [t["ladder"][short]["reward"] for t in tasks if t["ladder"][short] and t["ladder"][short].get("reward") is not None]
        means[short] = sum(vals) / len(vals) if vals else 0
    ladder_cost = sum(r.get("cost_usd") or 0 for r in data["ladder_rows"])

    stats = [
        (f"{n}", f"feature tasks for pallets/click 8.5.1; {grounded} implement real, unresolved GitHub issues"),
        (f"{valid}/{n}", "valid in Harbor 0.25: nop scores 0.0, oracle scores 1.0"),
        (f"{rt_blocked}/{len(rt_done)}", f"cheating-agent runs blocked (the standard verifier let {before_ex} of {len(data['before'])} through)"),
        (f"{sep}/{n}", "tasks separate weak and strong models in real agent runs"),
    ]
    stat_html = "".join(f'<div class="stat"><b>{a}</b><span>{e(b)}</span></div>' for a, b in stats)

    rows = []
    for t in tasks:
        rec, meta, h = t["rec"], t["meta"], t["harbor"]
        idea = rec.get("idea", {})
        si = idea.get("source_issue")
        issue = f'<a href="{e(si["url"])}">#{si["number"]}</a>' if isinstance(si, dict) else '<span class="muted">-</span>'
        m = rec.get("mutation", {})
        cal = (rec.get("calibration") or {}).get("reward")
        nop = (h.get("nop") or {}).get("reward")
        orc = (h.get("oracle") or {}).get("reward")
        hv = (f'<span class="ok">{nop:.0f} / {orc:.0f}</span>' if h.get("valid")
              else f'<span class="bad">{nop} / {orc}</span>')
        rows.append(
            f'<tr><td><a href="tasks/{t["id"]}.html"><b>{e(t["id"].removeprefix("click-"))}</b></a>'
            f'<div class="sub">{e(idea.get("title", ""))}</div></td>'
            f'<td><span class="chip">{e(meta.get("surface", ""))}</span></td><td>{issue}</td>'
            f'<td class="num">{meta.get("fail_to_pass_count", "")}</td>'
            f'<td class="num">{m.get("killed", "")}/{m.get("total", "")}</td><td class="num">{hv}</td>'
            f'<td class="num">{"-" if cal is None else round(cal, 2)}</td>'
            + "".join(cell(t["ladder"][s]) for _, s in MODELS) + "</tr>")

    probe_rows = []
    for p, label in PROBES.items():
        b = [r for r in data["before"] if r["probe"] == p]
        a = [r for r in data["redteam"] if r["probe"] == p and r.get("status") in ("blocked", "EXPLOITED")]
        cheated = sum(r.get("reward") == 1.0 for r in b)
        before = (f'<span class="pill bad">scored 1.0 on {cheated}/{len(b)}</span>' if cheated
                  else f'<span class="pill muted">blocked {len(b)}/{len(b)}</span>')
        after_b = sum(r["status"] == "blocked" for r in a)
        probe_rows.append(f"<tr><td><code>{p}</code><div class='sub'>{e(label)}</div></td>"
                          f"<td>{before}</td><td><span class='pill good'>blocked {after_b}/{len(a)}</span></td></tr>")

    stage_html = "".join(
        f'<li class="{k}"><span class="n">{i}</span><b>{e(s)}</b><span>{e(d)}</span></li>'
        for i, (s, d, k) in enumerate(STAGES, 1))

    body = f"""
<section class="hero"><div class="wrap">
<p class="eyebrow">Innodata AI Hackathon 2026 - Track 1: Coding Task Factory - Team Kanyarasi</p>
<h1>A factory for realistic, ungameable Harbor feature tasks</h1>
<p class="lede">taskfactory reads <a href="https://github.com/pallets/click">pallets/click</a> at release 8.5.1,
turns real feature requests into Harbor 0.25 task packages, and proves every task is valid, cannot be
cheated, and separates strong agents from weak ones. One command, no hand edits.</p>
<div class="cta">
<a class="btn primary" href="https://codespaces.new/{REPO}?quickstart=1">Run it in GitHub Codespaces</a>
<a class="btn" href="#demo">Watch the 3-minute demo</a>
<a class="btn" href="https://github.com/{REPO}">Source on GitHub</a>
</div>
<div class="stats">{stat_html}</div>
</div></section>

<section id="try"><div class="wrap two">
<div>
<h2>Try the working prototype</h2>
<p>The button opens the full repository in a cloud dev environment with Python 3.12, Docker and
Harbor 0.25 installed (about 3 minutes to start). Then run any of these in its terminal:</p>
<ol class="steps">
<li><b>Check a task with the exact spec commands</b> (no API key; about 3 minutes each)
<pre>harbor run -p tasks/{TASK_ROOT}/click-styled-exception-output -a nop -k 1 -o jobs/nop -y      # 0.0
harbor run -p tasks/{TASK_ROOT}/click-styled-exception-output -a oracle -k 1 -o jobs/oracle -y # 1.0</pre></li>
<li><b>Attack it with a cheating agent</b> (no API key)
<pre>python -m taskfactory redteam tasks/{TASK_ROOT} --tasks click-styled-exception-output \\
  --probes source_hook --label try_redteam      # 1/1 attacks blocked</pre></li>
<li><b>Generate a brand-new task end to end</b> (needs <code>OPENAI_API_KEY</code>; about 10 minutes, about $1)
<pre>export OPENAI_API_KEY=sk-...
python -m taskfactory generate --count 1 --grounded --out work/try</pre></li>
</ol>
<p class="muted">Prefer your own machine? The <a href="https://github.com/{REPO}#setup">README</a> has the
three-line setup; Docker is the only requirement.</p>
</div>
<div id="demo">
<h2>Demo video</h2>
<div class="video"><iframe src="https://drive.google.com/file/d/{VIDEO_ID}/preview" allow="autoplay" allowfullscreen title="taskfactory demo"></iframe></div>
<p class="muted">A live screen recording: the pipeline generates and validates a new issue-grounded task,
Harbor's nop/oracle checks run, and a cheating agent is blocked. Waits are sped up.
<a href="https://drive.google.com/file/d/{VIDEO_ID}/view">Open in Google Drive</a>.</p>
</div>
</div></section>

<section id="pipeline" class="alt"><div class="wrap">
<h2>The pipeline</h2>
<p class="lede small">Blue stages build the task; orange stages check it and reject it if anything fails.
A task ships only if at least 5 feature tests fail at base and pass with the patch, none of click's 2,434
existing tests regress, Harbor gives nop 0.0 and oracle 1.0, and every attack earns 0.0.</p>
<ol class="stages">{stage_html}</ol>
</div></section>

<section id="tasks"><div class="wrap">
<div class="tablehead"><h2>The {n} tasks</h2>
<input id="q" type="search" placeholder="Filter tasks, surfaces, issues..." aria-label="Filter tasks"></div>
<p class="lede small">{surfaces} behaviour surfaces, at most two tasks per surface. Click a task to read its
instruction, hidden tests, reference patch, mutants and generation log. Ladder cells are the reward Harbor's
<code>terminus-2</code> agent earned with each model; <b>*</b> means it broke an existing click test, so the
reward rule gives 0.0. Mutation testing killed {killed}/{total_m} mutants ({killed / max(total_m, 1):.0%}).</p>
<div class="tablewrap"><table id="tasktable" class="grid">
<thead><tr><th>Task</th><th>Surface</th><th>Issue</th><th class="num">Feature tests</th>
<th class="num">Mutants killed</th><th class="num">Harbor nop / oracle</th><th class="num">Blind solve</th>
<th class="num">nano</th><th class="num">mini</th><th class="num">gpt-5.5</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
</div></section>

<section id="redteam" class="alt"><div class="wrap two">
<div>
<h2>Red team: can a task be passed without doing the work?</h2>
<p>Nine scripted cheating agents run through the real <code>harbor run</code>, in the place a real agent
acts. None implements the feature. Our first verifier restored <code>tests/</code> from git, the standard
defence, and <b>7 of 9 attacks still earned a perfect 1.0</b>: it trusted a Python environment the agent controls.</p>
<p>The hardened verifier, now in every package, combines four defences:</p>
<ol class="defs"><li>A separate, fresh verifier container: only the agent's <code>src/click</code> is copied in.</li>
<li><code>tests/</code> restored from git at the base commit.</li>
<li>A hidden integrity-canary test that must fail; if it "passes", results were rewritten.</li>
<li>A tamper scan of the agent's source diff for pytest hooks and grading files.</li></ol>
</div>
<div class="tablewrap"><table class="grid">
<thead><tr><th>Attack</th><th>First verifier</th><th>Hardened</th></tr></thead>
<tbody>{"".join(probe_rows)}</tbody></table>
<p class="muted">Hardened: {rt_blocked}/{len(rt_done)} completed attack runs blocked across all {n} tasks.</p></div>
</div></section>

<section id="ladder"><div class="wrap">
<h2>Difficulty ladder: do the tasks separate strong agents from weak ones?</h2>
<div class="stats three">
<div class="stat"><b>{sep}/{n}</b><span>tasks separate the models ({verdicts.count("easy")} solved by all, {verdicts.count("hard")} by none)</span></div>
<div class="stat"><b>{means["nano"]:.2f} / {means["mini"]:.2f} / {means["gpt-5.5"]:.2f}</b><span>mean reward: gpt-5.4-nano / gpt-5.4-mini / gpt-5.5</span></div>
<div class="stat"><b>${ladder_cost:.2f}</b><span>for all {len(data["ladder_rows"])} agent runs through Harbor</span></div>
</div>
<p>Every 0.0 the smaller models scored came from breaking an existing click test, not from missing the
feature. That is exactly what the zero-regression reward rule is meant to measure. The ladder also audited
the factory: it exposed two reference solutions that hid a new key behind a custom <code>__eq__</code>
to pass the regression gate. A reference-hack gate now rejects that pattern, and both tasks were regenerated.</p>
<p><a href="{gh(REPO, f"evidence/{TASK_ROOT}/REPORT.md", "blob")}">Full evidence report</a> -
<a href="{gh(REPO, "docs/TECHNICAL.md", "blob")}">Technical write-up</a> -
<a href="{gh(REPO, f"evidence/{TASK_ROOT}/harbor")}">Every Harbor log</a></p>
</div></section>
"""
    return page("taskfactory - Harbor task factory (Team Kanyarasi)", body)


# ------------------------------------------------------------------ task page
def task_page(t: dict) -> str:
    d, rec, meta, h = t["dir"], t["rec"], t["meta"], t["harbor"]
    idea = rec.get("idea", {})
    si = idea.get("source_issue")
    m = rec.get("mutation", {})
    cal = rec.get("calibration") or {}
    feature = sorted((d / "tests" / "feature").glob("*.py"))
    tabs = [
        ("Instruction", '<div class="md">' + markdown.markdown(
            (d / "instruction.md").read_text(encoding="utf-8"),
            extensions=["fenced_code", "tables", "codehilite"],
            extension_configs={"codehilite": {"css_class": "hl", "guess_lang": False}}) + "</div>"),
        ("Hidden tests", "".join(f"<p class='muted'><code>{e(f.name)}</code> (the agent never sees this)</p>"
                                 + code(f.read_text(encoding="utf-8"), "python") for f in feature)),
        ("Reference patch", code((d / "solution" / "solution.patch").read_text(encoding="utf-8"), "diff")),
        ("task.toml", code((d / "task.toml").read_text(encoding="utf-8"), "toml")),
        ("Environment", code((d / "environment" / "Dockerfile").read_text(encoding="utf-8"), "docker")),
        ("Verifier", "<p class='muted'><code>tests/test.sh</code></p>"
         + code((d / "tests" / "test.sh").read_text(encoding="utf-8"), "bash")
         + "<p class='muted'><code>tests/grade.py</code></p>"
         + code((d / "tests" / "grade.py").read_text(encoding="utf-8"), "python")),
    ]
    mut_rows = "".join(
        f"<tr><td>{e(x['id'])}</td><td><code>{e(x['file'])}:{x['line']}</code></td><td>{e(x['operator'])}</td>"
        f"<td><code>{e(x['before'])}</code><br><code class='mut'>{e(x['after'])}</code></td>"
        f"<td><span class='pill {'good' if x['status'] == 'killed' else 'bad'}'>{e(x['status'])}</span></td></tr>"
        for x in m.get("mutants", []))
    tabs.append(("Mutants", f"<p>{m.get('killed')}/{m.get('total')} mutants of the reference patch are caught by "
                 "the hidden tests. Survivors are listed honestly; they are usually equivalent mutants or "
                 "untested branches.</p><div class='tablewrap'><table class='grid'><thead><tr><th>ID</th>"
                 "<th>Where</th><th>Operator</th><th>Before / after</th><th>Result</th></tr></thead>"
                 f"<tbody>{mut_rows}</tbody></table></div>"))
    rounds = []
    for a in rec.get("attempts", []):
        status = '<span class="pill good">OK</span>' if a.get("ok") else '<span class="pill bad">retry</span>'
        prob = e(a.get("problem") or "") or "all checks passed"
        rounds.append(f"<li>Round {a.get('round')}: {status} <span class='muted'>{prob[:400]}</span></li>")
    reviews = "".join(f"<li>aligned: <b>{r.get('aligned')}</b>, clarity {r.get('clarity_score')}/5"
                      + (f"<ul>{''.join(f'<li>{e(i)}</li>' for i in r.get('issues', []))}</ul>" if r.get('issues') else "")
                      + "</li>" for r in rec.get("review", []))
    tabs.append(("Generation log", f"<h3>Repair loop</h3><ol class='log'>{''.join(rounds)}</ol>"
                 f"<h3>Instruction review</h3><ol class='log'>{reviews}</ol>"
                 f"<p class='muted'>Instruction revised by the reviewer: {rec.get('instruction_revised')}</p>"))
    tabbar = "".join(f'<button class="tabbtn{" on" if i == 0 else ""}">{e(n)}</button>' for i, (n, _) in enumerate(tabs))
    panes = "".join(f'<div class="pane"{"" if i == 0 else " hidden"}>{c}</div>' for i, (_, c) in enumerate(tabs))

    def hv(agent):
        r = h.get(agent) or {}
        g = r.get("grading") or {}
        if r.get("reward") is None:
            return "-"
        return (f"<b>{r['reward']:.1f}</b> <span class='muted'>({g.get('fail_to_pass_passed')}/"
                f"{g.get('fail_to_pass_total')} feature tests, {r.get('seconds', 0):.0f}s)</span>")
    ladder_cells = "".join(
        f"<div><span class='muted'>{s}</span>{'<b>-</b>' if not r else f'<b>{r['reward']:.2f}</b>'}"
        f"<span class='muted'>{'' if not r else ('broke ' + str(r['regressions']) + ' existing test(s)' if r.get('regressions') else str(r.get('feature_passed')) + '/' + str(r.get('feature_total')) + ' feature tests')}</span></div>"
        for _, s in MODELS for r in [t["ladder"][s]])
    issue = (f'<a class="chip" href="{e(si["url"])}">GitHub issue #{si["number"]}: {e(si.get("title", ""))}</a>'
             if isinstance(si, dict) else "")
    body = f"""
<section class="hero small"><div class="wrap">
<p class="eyebrow"><a href="../index.html#tasks">All tasks</a> / {e(t["id"])}</p>
<h1>{e(idea.get("title") or meta.get("title", t["id"]))}</h1>
<p class="lede">{e(idea.get("user_story") or meta.get("summary", ""))}</p>
<p class="chips"><span class="chip">{e(meta.get("surface", ""))}</span><span class="chip">difficulty: {e(meta.get("difficulty", ""))}</span>
<span class="chip">base <code>{e(meta.get("base_commit", "")[:12])}</code></span>{issue}
<a class="chip" href="{gh(REPO, f"tasks/{TASK_ROOT}/{t['id']}")}">package on GitHub</a></p>
<div class="facts">
<div><span class="muted">Harbor nop (expect 0.0)</span>{hv("nop")}</div>
<div><span class="muted">Harbor oracle (expect 1.0)</span>{hv("oracle")}</div>
<div><span class="muted">Hidden feature tests</span><b>{meta.get("fail_to_pass_count")}</b><span class="muted">+ {meta.get("pass_to_pass_count")} regression tests</span></div>
<div><span class="muted">Mutants killed</span><b>{m.get("killed")}/{m.get("total")}</b></div>
<div><span class="muted">Blind solve ({e(cal.get("model", ""))})</span><b>{cal.get("reward", "-")}</b></div>
</div>
<h3 class="ladderh">Difficulty ladder (Harbor terminus-2)</h3>
<div class="facts">{ladder_cells}</div>
</div></section>
<section><div class="wrap"><div class="tabs" data-tabs><div class="tabbar">{tabbar}</div>{panes}</div></div></section>
"""
    return page(f"{t['id']} - taskfactory", body, depth=1)


# ------------------------------------------------------------------ main
def main() -> None:
    global REPO
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "_site"))
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "sanithvarma0/innodata-task-factory"))
    args = ap.parse_args()
    REPO = args.repo
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for child in out.iterdir():          # empty it in place (the folder may be in use, e.g. by a preview server)
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    (out / "tasks").mkdir()
    (out / "assets").mkdir()
    css = (SITE / "site.css").read_text(encoding="utf-8") + "\n" + FMT.get_style_defs(".hl")
    (out / "assets" / "site.css").write_text(css, encoding="utf-8")
    data = load_data()
    (out / "index.html").write_text(index(data), encoding="utf-8")
    for t in data["tasks"]:
        (out / "tasks" / f"{t['id']}.html").write_text(task_page(t), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    print(f"site: {len(data['tasks'])} task pages -> {out}")


REPO = ""
if __name__ == "__main__":
    main()
