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
LAB_API = os.environ.get("LAB_API", "https://34-14-149-63.sslip.io")
FONTS = ("https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700"
         "&family=JetBrains+Mono:wght@400;600&family=Bricolage+Grotesque:opsz,wght@12..96,500..800&display=swap")


def code(text: str, lang: str) -> str:
    return highlight(text, get_lexer_by_name(lang), FMT)


def gh(repo: str, path: str, kind: str = "tree") -> str:
    return f"https://github.com/{repo}/{kind}/main/{path}"


def fmt_reward(v: float) -> str:
    return f"{v:.0f}" if v in (0.0, 1.0) else f"{v:.2f}"


def seq_bg(v: float | None) -> str:
    """Sequential single-hue ramp (panel -> blue) for a reward in [0, 1]."""
    if v is None:
        return "background:var(--panel)"
    pct = round(12 + 88 * v)
    return f"background:color-mix(in srgb, var(--blue) {pct}%, var(--bg))"


def page(title: str, body: str, depth: int = 0, search: str = "") -> str:
    up = "../" * depth
    nav = [("Live lab", "#lab"), ("Pipeline", "#pipeline"), ("Tasks", "#tasks"),
           ("Red team", "#redteam"), ("Ladder", "#ladder"), ("Demo", "#demo")]
    links = "".join(f'<a href="{up}index.html{h}">{n}</a>' for n, h in nav)
    lab = (f'<script>window.LAB_API = {json.dumps(LAB_API)};</script>\n'
           f'<script src="{up}assets/lab.js" defer></script>') if depth == 0 else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="claude:search" content="{e(search or 'taskfactory: a pipeline that turns real pallets/click feature requests into Harbor 0.25 coding tasks and proves each one valid, uncheatable and discriminating. Browse the tasks, charts of red-team and agent-ladder results, and a live lab that runs Harbor and the generator on demand.')}">
<meta name="description" content="taskfactory: an automated factory for realistic, ungameable Harbor feature tasks (Innodata AI Hackathon 2026, Track 1, Team Kanyarasi).">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="{up}assets/site.css">
{lab}
</head><body id="top">
<header class="nav"><div class="wrap navin">
<a class="brand" href="{up}index.html"><span class="mark" aria-hidden="true"></span>taskfactory</a><nav>{links}</nav>
<a class="ghlink" href="https://github.com/{REPO}">GitHub</a>
</div></header>
<main>{body}</main>
<footer><div class="wrap"><span>taskfactory, by Team Kanyarasi for the Innodata AI Hackathon 2026, Track 1 (Coding Task Factory).</span>
<span>Every number here is generated from <code>tasks/</code> and <code>evidence/</code> in the
<a href="https://github.com/{REPO}">public repository</a>.</span></div></footer>
<script>
{{
  document.querySelectorAll('[data-tabs]').forEach(function (box) {{
    var btns = box.querySelectorAll('.tabbtn'), panes = box.querySelectorAll('.pane');
    btns.forEach(function (b, i) {{ b.addEventListener('click', function () {{
      btns.forEach(function (x) {{ x.classList.remove('on'); x.setAttribute('aria-selected', 'false'); }});
      panes.forEach(function (p) {{ p.hidden = true; }});
      b.classList.add('on'); b.setAttribute('aria-selected', 'true'); panes[i].hidden = false; }}); }});
  }});
  var q = document.getElementById('q');
  if (q) q.addEventListener('input', function () {{
    var t = q.value.toLowerCase().trim(), shown = 0;
    document.querySelectorAll('#cards .card').forEach(function (c) {{
      var hit = !t || c.textContent.toLowerCase().indexOf(t) >= 0; c.hidden = !hit; shown += hit; }});
    document.getElementById('nocards').hidden = shown > 0;
  }});
}}
</script>
</body></html>"""


# ------------------------------------------------------------------ index pieces
def verdict(t: dict) -> str:
    vals = [r["reward"] for r in t["ladder"].values() if r and r.get("reward") is not None]
    if len(vals) < 3:
        return "pending"
    if all(v == 1.0 for v in vals):
        return "easy"
    if all(v == 0.0 for v in vals):
        return "hard"
    return "separates"


def task_card(t: dict) -> str:
    rec, meta, h = t["rec"], t["meta"], t["harbor"]
    idea = rec.get("idea", {})
    si = idea.get("source_issue")
    m = rec.get("mutation", {})
    nop = (h.get("nop") or {}).get("reward")
    orc = (h.get("oracle") or {}).get("reward")
    harbor = (f'<b class="ok">{nop:.0f} &rarr; {orc:.0f}</b>valid in Harbor' if h.get("valid")
              else f'<b>{nop} &rarr; {orc}</b>Harbor')
    issue = f'<span class="chip issue">issue #{si["number"]}</span>' if isinstance(si, dict) else ""
    bars = []
    for i, (_, short) in enumerate(MODELS):
        r = t["ladder"][short]
        if not r or r.get("reward") is None:
            bars.append(f'<span>{short}</span><span class="track"></span><em>-</em>')
            continue
        v = r["reward"]
        reg = r.get("regressions")
        tip = (f"{short}: reward {fmt_reward(v)}; {r.get('feature_passed')}/{r.get('feature_total')} feature tests"
               + (f"; broke {reg} existing test(s)" if reg else "; no regressions"))
        bars.append(f'<span>{short}</span><span class="track" title="{e(tip)}"><i class="m{i}" style="width:{v * 100:.0f}%"></i></span>'
                    f'<em class="{"reg" if reg else ""}" title="{e(tip)}">{fmt_reward(v)}</em>')
    return (f'<a class="card" href="tasks/{t["id"]}.html">'
            f'<span class="id">{e(t["id"])}</span>'
            f'<h3>{e(idea.get("title") or t["id"])}</h3>'
            f'<span class="chips"><span class="chip">{e(meta.get("surface", ""))}</span>{issue}</span>'
            f'<span class="nums"><span><b>{meta.get("fail_to_pass_count", "")}</b>hidden tests</span>'
            f'<span><b>{m.get("killed", "-")}/{m.get("total", "-")}</b>mutants killed</span>'
            f'<span>{harbor}</span></span>'
            f'<span class="minihead">Agent ladder reward (terminus-2)</span>'
            f'<span class="mini">{"".join(bars)}</span></a>')


def redteam_chart(data: dict) -> str:
    rows = ['<span class="h">Attack</span><span class="h bh">First verifier: runs the cheat scored 1.0</span><span class="h">Hardened</span>']
    for p, label in PROBES.items():
        b = [r for r in data["before"] if r["probe"] == p]
        a = [r for r in data["redteam"] if r["probe"] == p and r.get("status") in ("blocked", "EXPLOITED")]
        cheated = sum(r.get("reward") == 1.0 for r in b)
        blocked = sum(r["status"] == "blocked" for r in a)
        share = cheated / len(b) if b else 0
        before_txt = f"{cheated} of {len(b)}"
        rows.append(
            f'<span class="p"><code>{e(p)}</code><div>{e(label)}</div></span>'
            f'<span class="bar2" title="First verifier: {cheated}/{len(b)} runs scored 1.0">'
            f'<span class="track"><i class="cheat" style="width:{share * 100:.0f}%"></i></span>'
            f'<span class="sub">{before_txt} runs cheated</span></span>'
            f'<span class="after" title="Hardened verifier: {blocked}/{len(a)} runs blocked">blocked {blocked}/{len(a)}</span>')
    return f'<div class="rt">{"".join(rows)}</div>'


def ladder_chart(tasks: list[dict]) -> tuple[str, dict]:
    means = {}
    for _, short in MODELS:
        vals = [t["ladder"][short]["reward"] for t in tasks if t["ladder"][short] and t["ladder"][short].get("reward") is not None]
        means[short] = sum(vals) / len(vals) if vals else 0.0
    mean_rows = "".join(
        f'<span>{s}</span><span class="track" title="{s}: mean reward {means[s]:.2f} over {len(tasks)} tasks">'
        f'<i class="m{i}" style="width:{means[s] * 100:.0f}%"></i></span><em>{means[s]:.2f}</em>'
        for i, (_, s) in enumerate(MODELS))
    order = sorted(tasks, key=lambda t: -sum((t["ladder"][s] or {}).get("reward") or 0 for _, s in MODELS))
    strips = []
    for _, s in MODELS:
        cells = []
        for t in order:
            r = t["ladder"][s]
            v = None if not r else r.get("reward")
            reg = bool(r and r.get("regressions"))
            tip = f"{t['id']} / {s}: " + ("no run" if v is None else f"reward {fmt_reward(v)}"
                                         + (f", broke {r['regressions']} existing test(s)" if reg else ""))
            cells.append(f'<a href="tasks/{t["id"]}.html" class="{"reg" if reg else ""}" style="{seq_bg(v)}" '
                         f'title="{e(tip)}" aria-label="{e(tip)}"></a>')
        strips.append(f'<span>{s}</span><span class="cells">{"".join(cells)}</span>')
    html_ = (f'<div class="means">{mean_rows}</div>'
             f'<div class="strip">{"".join(strips)}</div>')
    return html_, means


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
    probes_ex = len({r["probe"] for r in data["before"] if r.get("reward") == 1.0})
    killed = sum(t["rec"].get("mutation", {}).get("killed", 0) for t in tasks)
    total_m = sum(t["rec"].get("mutation", {}).get("total", 0) for t in tasks)
    verdicts = [verdict(t) for t in tasks]
    sep = verdicts.count("separates")
    ladder_cost = sum(r.get("cost_usd") or 0 for r in data["ladder_rows"])
    p2p = max((t["meta"].get("pass_to_pass_count") or 0) for t in tasks)
    zero_reg = sum(1 for r in data["ladder_rows"] if r.get("reward") == 0.0 and r.get("regressions"))
    zero_all = sum(1 for r in data["ladder_rows"] if r.get("reward") == 0.0)
    ladder_html, means = ladder_chart(tasks)
    full55 = sum(1 for t in tasks if (t['ladder']['gpt-5.5'] or {}).get('reward') == 1.0)

    figs = [
        (f"{valid}/{n}", "tasks valid in Harbor 0.25: nop scores 0.0, oracle 1.0", ""),
        (f"{grounded}", f"of the {n} implement real, unresolved click GitHub issues", ""),
        (f"{rt_blocked}/{len(rt_done)}", f"cheating-agent runs blocked; the standard verifier let {before_ex} of {len(data['before'])} through", "c"),
        (f"{sep}/{n}", "tasks separate weak and strong models in real agent runs", "c"),
    ]
    meanbars = "".join(
        f'<span class="mb-l">{e(m)}</span><span class="track"><i class="{c}" style="width:{means[m] * 100:.0f}%"></i></span>'
        f'<em>{means[m]:.2f}</em>' for m, c in (("nano", "m0"), ("mini", "m1"), ("gpt-5.5", "m2")))
    stations = "".join(
        f'<li class="{k}"><span class="dot">{i}</span><b>{e(s)}</b><span>{e(d)}</span></li>'
        for i, (s, d, k) in enumerate(STAGES, 1))
    gates = [("At least 5", "hidden feature tests fail at base, pass with the patch"),
             (f"0 of {p2p:,}", "existing click tests may regress"),
             ("nop 0.0, oracle 1.0", "in the official harbor run"),
             (f"{killed}/{total_m}", f"mutants of the reference patch killed ({killed / max(total_m, 1):.0%})"),
             ("0 of 9", "cheating agents may earn reward")]
    gate_html = "".join(f'<div class="gate"><b>{e(a)}</b>{e(b)}</div>' for a, b in gates)
    task_opts = "".join(f'<option value="{e(t["id"])}">{e(t["id"])}</option>' for t in tasks)
    cards = "".join(task_card(t) for t in tasks)

    body = f"""
<section class="hero" id="pipeline-top"><div class="wrap">
<div class="bento">
<div class="tile t-intro">
<p class="eyebrow">Innodata AI Hackathon 2026 &middot; Track 1: Coding Task Factory &middot; Team Kanyarasi</p>
<h1>A factory for realistic, ungameable Harbor coding tasks</h1>
<p class="lede">taskfactory reads <a href="https://github.com/pallets/click">pallets/click</a> 8.5.1, turns real
feature requests into Harbor 0.25 task packages, and proves each one is valid, cannot be cheated, and separates
strong agents from weak ones. One command, no hand&nbsp;edits.</p>
<div class="cta">
<a class="btn primary" href="#lab">Try the live lab</a>
<a class="btn" href="#tasks">Browse the {n} tasks</a>
<a class="btn" href="https://github.com/{REPO}">Source on GitHub</a>
</div>
</div>
<a class="tile t-lab" href="#lab">
<span class="status labpill"><i></i><span>Connecting...</span></span>
<b class="tl">Live lab on a cloud VM</b>
<pre class="miniterm"><span class="pr">$</span> harbor run -a nop     <span class="ok">reward 0.0</span>
<span class="pr">$</span> harbor run -a oracle  <span class="ok">reward 1.0</span>
<span class="pr">$</span> redteam --probes source_hook
  <span class="ok">blocked, reward 0.0</span>
<span class="pr">$</span> generate --issue 2679
  <span class="ok">new task, Harbor-valid</span></pre>
<span class="go">Run it yourself &rarr;</span>
</a>
<div class="tile t-num pa"><b>{valid}/{n}</b><span>tasks valid in Harbor 0.25: nop 0.0, oracle&nbsp;1.0</span>
<span class="foot">{grounded} implement real, unresolved click issues</span></div>
<div class="tile t-num c pb"><b>{rt_blocked}/{len(rt_done)}</b><span>cheating-agent runs blocked by the hardened&nbsp;verifier</span>
<span class="foot">the standard verifier let {before_ex} of {len(data['before'])} through</span></div>
<div class="tile t-ladder"><div class="tl2"><b>{sep}/{n}</b><span>tasks separate weak and strong agents (Harbor terminus-2, mean&nbsp;reward)</span></div>
<div class="meanbars">{meanbars}</div></div>
<div class="tile t-num c"><b>{killed / max(total_m, 1):.0%}</b><span>of {total_m} mutants of the reference patches caught by the hidden&nbsp;tests</span></div>
<div class="tile t-num"><b>{p2p:,}</b><span>existing click tests must still pass in every&nbsp;task</span></div>
<a class="tile t-video" href="#demo"><span class="play" aria-hidden="true"></span><b>Watch the 3.5-minute demo</b>
<span>Live recording: generate, Harbor checks, a cheat blocked</span></a>
</div>
<div class="route" id="pipeline">
<div class="routehead"><h2>Every task travels ten stations; any failed gate rejects it</h2>
<div class="key"><span><i class="kb"></i>builds the task</span><span><i class="kc"></i>checks it</span></div></div>
<ol class="stations"><span class="token" aria-hidden="true"></span>{stations}</ol>
<div class="gates">{gate_html}</div>
</div>
</div></section>

<section id="lab"><div class="wrap">
<div class="labhead">
<div><h2>Live lab: run the factory yourself</h2>
<p class="lede lead2">These buttons run the real pipeline on a cloud machine: the same Docker image, Harbor
and verifier as in the packages. Pick an action and watch it live. Checks and generations each run one at a time; others queue.</p></div>
<div><span class="status" id="labstatus"><i></i><span>Connecting...</span></span><div class="spent" id="labspent"></div></div>
</div>
<div class="offline" id="laboffline" hidden><b>The live lab is offline right now.</b> Everything it runs is
recorded below: the <a href="#tasks">{n} tasks</a> with their Harbor results, the <a href="#redteam">red team</a>,
the <a href="#ladder">agent ladder</a> and the <a href="#demo">demo video</a>.</div>
<div class="actions">
<form class="action" data-kind="verify">
<h3><span class="glyph g-b" aria-hidden="true">&check;</span>Verify a task</h3>
<p>Run the spec checks with the official <code>harbor run</code>: the nop agent must score 0.0 and the oracle
1.0 on the hidden tests plus click's {p2p:,} existing tests.</p>
<div class="meta"><span class="tag">about 5 min</span><span class="tag free">free</span></div>
<label class="lbl" for="verify-task">Task</label>
<select id="verify-task" name="task" data-tasks>{task_opts}</select>
<button class="btn primary" type="submit" disabled>Run Harbor checks</button>
</form>
<form class="action" data-kind="attack">
<h3><span class="glyph g-c" aria-hidden="true">!</span>Attack it</h3>
<p>A cheating agent hides a hook in click's own source that rewrites every test result to "passed". The
hardened verifier must still give 0.0.</p>
<div class="meta"><span class="tag">about 3 min</span><span class="tag free">free</span></div>
<label class="lbl" for="attack-task">Task</label>
<select id="attack-task" name="task" data-tasks>{task_opts}</select>
<button class="btn primary" type="submit" disabled>Launch the attack</button>
</form>
<form class="action" data-kind="generate">
<h3><span class="glyph g-k" aria-hidden="true">+</span>Generate a new task</h3>
<p>The whole pipeline, end to end: ideate from an open click issue, write the patch and hidden tests, repair,
mutate, blind-solve, package and validate in Harbor.</p>
<div class="meta"><span class="tag">about 10 min</span><span class="tag cost">about $1 of OpenAI</span></div>
<label class="lbl" for="gen-issue">Source</label>
<select id="gen-issue" name="issue"><option value="">Surprise me (an open click issue)</option></select>
<button class="btn primary" type="submit" disabled>Generate a task</button>
</form>
</div>
<p class="err" id="laberr" role="alert"></p>
<div class="run" id="run" hidden>
<div class="runhead"><h3 id="runtitle">Run</h3>
<div class="runinfo"><span class="state" id="runstate">queued</span><span id="runpos"></span><span class="elapsed" id="runtime">0:00</span>
<button class="btn" type="button" id="runclose">New run</button></div></div>
<ol class="stepper" id="runsteps"></ol>
<div class="runbody">
<div class="term"><div class="termbar"><i></i><i></i><i></i><span id="runcmd">live log</span></div><pre class="log" id="runlog"></pre></div>
<div class="result" id="runresult"><p class="wait">The result appears here when the run finishes.</p></div>
</div>
</div>
<div class="recent" id="recent" hidden><h3>Recent live runs</h3><div class="runs" id="runs"></div></div>
</div></section>

<section id="tasks" class="tint"><div class="wrap">
<div class="tablehead"><div><h2>The {n} tasks</h2>
<p class="lede lead2">{surfaces} behaviour surfaces, at most two tasks each; {grounded} come from open click issues.
Open a task for its instruction, hidden tests, reference patch, mutants and generation log.</p></div>
<input id="q" type="search" placeholder="Filter by name, surface or issue" aria-label="Filter tasks"></div>
<div class="cards" id="cards">{cards}</div>
<p class="none" id="nocards" hidden>No task matches that filter.</p>
</div></section>

<section id="redteam"><div class="wrap chartgrid">
<div>
<h2>The standard defence let {probes_ex} of 9 attacks through. The hardened verifier blocks all {len(rt_done)} runs.</h2>
<p>Nine scripted cheating agents act through the real <code>harbor run</code>, where a real agent would. None
implements the feature. Restoring <code>tests/</code> from git, the usual defence, still let {before_ex} of
{len(data['before'])} runs earn a perfect 1.0, because grading trusted a Python environment the agent controls.</p>
<p>The hardened verifier, now in every package, adds four defences:</p>
<ol class="defs"><li>A separate, fresh verifier container: only the agent's <code>src/click</code> is copied in.</li>
<li><code>tests/</code> restored from git at the base commit.</li>
<li>A hidden integrity canary test that must fail. If it "passes", results were rewritten.</li>
<li>A tamper scan of the agent's source diff for pytest hooks and grading files.</li></ol>
</div>
<div class="chart">
<h3>Cheating attempts, before and after hardening</h3>
<div class="legend"><span><i class="cheat"></i>first verifier: share of runs scored 1.0</span><span><span class="regdot" style="background:var(--good)"></span>hardened: runs blocked</span></div>
{redteam_chart(data)}
</div>
</div></section>

<section id="ladder" class="tint"><div class="wrap chartgrid">
<div>
<h2>{sep} of {n} tasks separate strong agents from weak ones</h2>
<p>Harbor's <code>terminus-2</code> agent attempted every task with three OpenAI models. gpt-5.5 fully solves
{full55}; {verdicts.count("easy")} are solved by all
three and {verdicts.count("hard")} by none.</p>
<div class="kpis">
<div class="kpi"><b>{zero_reg}/{zero_all}</b><span>zero scores came from breaking an existing click test</span></div>
<div class="kpi"><b>{len(data["ladder_rows"])}</b><span>real agent runs through Harbor</span></div>
<div class="kpi"><b>${ladder_cost:.2f}</b><span>total cost of the ladder</span></div>
</div>
<p>The ladder also audited the factory: it exposed two reference solutions that hid a new key behind a custom
<code>__eq__</code> to pass the regression gate. A reference-hack gate now rejects that pattern, and both tasks
were regenerated.</p>
<div class="links"><a class="btn" href="{gh(REPO, f"evidence/{TASK_ROOT}/REPORT.md", "blob")}">Evidence report</a>
<a class="btn" href="{gh(REPO, "docs/TECHNICAL.md", "blob")}">Technical write-up</a>
<a class="btn" href="{gh(REPO, f"evidence/{TASK_ROOT}/harbor")}">Every Harbor log</a></div>
</div>
<div class="chart">
<h3>gpt-5.5 averages {means["gpt-5.5"]:.2f}; the smaller models trail at {means["nano"]:.2f} and {means["mini"]:.2f}</h3>
<div class="legend"><span>reward 0<span class="ramp"></span>1</span><span><span class="regdot"></span>broke an existing test (reward rule gives 0)</span></div>
{ladder_html}
<p class="sub" style="margin-top:12px">Each square is one task, sorted from most to least solved; hover for detail, click to open it.</p>
</div>
</div></section>

<section id="demo"><div class="wrap two">
<div>
<h2>Demo video</h2>
<div class="video"><iframe src="https://drive.google.com/file/d/{VIDEO_ID}/preview" allow="autoplay" allowfullscreen title="taskfactory demo" loading="lazy"></iframe></div>
<p class="sub" style="margin-top:10px">A 3.5-minute screen recording: the pipeline generates and validates a new
issue-grounded task, Harbor's nop and oracle checks run, and a cheating agent is blocked. Waits are sped up.
<a href="https://drive.google.com/file/d/{VIDEO_ID}/view">Open in Google Drive</a>.</p>
</div>
<div>
<h2>Run it yourself</h2>
<p>Open the repository in <a href="https://codespaces.new/{REPO}?quickstart=1">GitHub Codespaces</a> (Python 3.12,
Docker and Harbor 0.25 preinstalled) or follow the <a href="https://github.com/{REPO}#setup">README</a>; Docker
is the only requirement.</p>
<ol class="steps">
<li><b>Check a task with the spec commands</b> (no API key)
<pre>harbor run -p tasks/{TASK_ROOT}/click-styled-exception-output -a nop -k 1 -o jobs/nop -y
harbor run -p tasks/{TASK_ROOT}/click-styled-exception-output -a oracle -k 1 -o jobs/oracle -y</pre></li>
<li><b>Attack it with a cheating agent</b> (no API key)
<pre>python -m taskfactory redteam tasks/{TASK_ROOT} \\
  --tasks click-styled-exception-output --probes source_hook --label try_redteam</pre></li>
<li><b>Generate a new task end to end</b> (needs <code>OPENAI_API_KEY</code>)
<pre>python -m taskfactory generate --count 1 --grounded --out work/try</pre></li>
</ol>
</div>
</div></section>
"""
    return page("taskfactory", body)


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
        ("Hidden tests", "".join(f"<p class='muted'><code>{e(f.name)}</code>: the agent never sees this file.</p>"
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
                 "the hidden tests. Survivors are listed as they are; they are usually equivalent mutants or "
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
    tabs.append(("Generation log", f"<h3>Repair loop</h3><ol class='loglist'>{''.join(rounds)}</ol>"
                 f"<h3>Instruction review</h3><ol class='loglist'>{reviews}</ol>"
                 f"<p class='muted'>Instruction revised by the reviewer: {rec.get('instruction_revised')}</p>"))
    tabbar = "".join(f'<button class="tabbtn{" on" if i == 0 else ""}" role="tab" aria-selected="{"true" if i == 0 else "false"}">{e(n)}</button>'
                     for i, (n, _) in enumerate(tabs))
    panes = "".join(f'<div class="pane" role="tabpanel"{"" if i == 0 else " hidden"}>{c}</div>' for i, (_, c) in enumerate(tabs))

    def hv(agent: str, expect: float) -> str:
        r = h.get(agent) or {}
        g = r.get("grading") or {}
        if r.get("reward") is None:
            return "<b>-</b>"
        ok = r["reward"] == expect
        return (f"<b class='{'ok' if ok else ''}'>{r['reward']:.1f}</b><span class='muted'>{g.get('fail_to_pass_passed')}/"
                f"{g.get('fail_to_pass_total')} feature tests, {r.get('seconds', 0):.0f} s</span>")

    lads = []
    for i, (_, s) in enumerate(MODELS):
        r = t["ladder"][s]
        if not r or r.get("reward") is None:
            lads.append(f"<div class='lad'><div class='top'><span>{s}</span><b>-</b></div></div>")
            continue
        reg = r.get("regressions")
        note = (f"broke {reg} existing test(s), so the reward rule gives 0" if reg
                else f"{r.get('feature_passed')}/{r.get('feature_total')} feature tests, no regressions")
        lads.append(f"<div class='lad'><div class='top'><span>{s}</span><b>{fmt_reward(r['reward'])}</b></div>"
                    f"<span class='track'><i class='m{i}' style='width:{r['reward'] * 100:.0f}%'></i></span>"
                    f"<span class='sub'>{e(note)}</span></div>")
    issue = (f'<a class="chip issue" href="{e(si["url"])}">GitHub issue #{si["number"]}: {e(si.get("title", ""))}</a>'
             if isinstance(si, dict) else "")
    blind = cal.get("reward")
    body = f"""
<section class="hero taskhero"><div class="wrap">
<p class="crumb"><a href="../index.html#tasks">All tasks</a> / {e(t["id"])}</p>
<h1>{e(idea.get("title") or meta.get("title", t["id"]))}</h1>
<p class="lede" style="margin-top:14px">{e(idea.get("user_story") or meta.get("summary", ""))}</p>
<p class="chips"><span class="chip">{e(meta.get("surface", ""))}</span><span class="chip">difficulty: {e(meta.get("difficulty", ""))}</span>
<span class="chip">base <code>{e(meta.get("base_commit", "")[:12])}</code></span>{issue}
<a class="chip" href="{gh(REPO, f"tasks/{TASK_ROOT}/{t['id']}")}">package on GitHub</a></p>
<div class="facts">
<div><span class="muted">Harbor nop (expect 0.0)</span>{hv("nop", 0.0)}</div>
<div><span class="muted">Harbor oracle (expect 1.0)</span>{hv("oracle", 1.0)}</div>
<div><span class="muted">Hidden feature tests</span><b>{meta.get("fail_to_pass_count")}</b><span class="muted">plus {meta.get("pass_to_pass_count"):,} regression tests</span></div>
<div><span class="muted">Mutants killed</span><b>{m.get("killed")}/{m.get("total")}</b><span class="muted">operator mutants of the patch</span></div>
<div><span class="muted">Blind solve</span><b>{"-" if blind is None else fmt_reward(blind)}</b><span class="muted">{e(cal.get("model", ""))}, instruction only</span></div>
</div>
<h2 class="h3like">Agent ladder (Harbor terminus-2)</h2>
<div class="ladderbox">{"".join(lads)}</div>
</div></section>
<section><div class="wrap"><div class="tabs" data-tabs><div class="tabbar" role="tablist">{tabbar}</div>{panes}</div></div></section>
"""
    return page(f"{t['id']} - taskfactory", body, depth=1,
                search=f"One Harbor coding task generated by taskfactory for pallets/click: {idea.get('title', t['id'])}. "
                       "Shows its instruction, hidden tests, reference patch, verifier, mutants and Harbor results.")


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
    shutil.copy(SITE / "lab.js", out / "assets" / "lab.js")
    data = load_data()
    (out / "index.html").write_text(index(data), encoding="utf-8")
    for t in data["tasks"]:
        (out / "tasks" / f"{t['id']}.html").write_text(task_page(t), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    print(f"site: {len(data['tasks'])} task pages -> {out}")


REPO = ""
if __name__ == "__main__":
    main()
