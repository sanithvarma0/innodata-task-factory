/* Live lab client: talks to the taskfactory lab API (window.LAB_API). The rest of the site works without it. */
{
  const API = String(window.LAB_API || '').replace(/\/+$/, '');
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const KEY = 'tfLabJob';
  const KIND = { verify: 'Verify with Harbor', attack: 'Cheating-agent attack', generate: 'Generate a new task' };
  const CMD = {
    verify: (j) => `harbor run -p tasks/click-8.5.1/${j.task} -a nop|oracle`,
    attack: (j) => `taskfactory redteam --tasks ${j.task} --probes source_hook`,
    generate: () => 'taskfactory generate --count 1 --grounded',
  };
  let online = false, jobId = null, job = null, logNext = 0, loopT = null, tickT = null, filled = false;

  async function api(path, opts = {}, timeoutMs = 8000) {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), timeoutMs);
    try {
      const r = await fetch(API + path, { ...opts, signal: ctl.signal, headers: { 'Content-Type': 'application/json' } });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) { const err = new Error(body.error || body.detail || `HTTP ${r.status}`); err.status = r.status; throw err; }
      return body;
    } finally { clearTimeout(t); }
  }

  const fmtTime = (s) => { s = Math.max(0, Math.floor(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
  const fmtR = (v) => (v === null || v === undefined) ? '-' : (Number.isInteger(v) ? v.toFixed(1) : Number(v).toFixed(2));
  const label = (j) => j.kind === 'generate' ? (j.issue ? `from issue #${j.issue}` : 'surprise me') : (j.task || '');

  function setOnline(st) {
    online = !!(st && st.online);
    const pill = $('labstatus');
    pill.className = 'status ' + (online ? 'on' : 'off');
    let txt = 'Offline';
    if (online) {
      const n = Array.isArray(st.running) ? st.running.length : (st.busy ? 1 : 0);
      txt = n ? `Live: ${n} running${st.queue ? `, ${st.queue} queued` : ''}` : 'Live: idle, ready';
    }
    pill.querySelector('span').textContent = txt;
    document.querySelectorAll('.labpill').forEach((el) => {
      el.className = 'status labpill ' + (online ? 'on' : 'off');
      el.querySelector('span').textContent = online ? txt : 'Lab offline: recorded results below';
    });
    $('labspent').textContent = online && st.cap_usd ? `OpenAI spend $${Number(st.spent_usd || 0).toFixed(2)} of a $${Number(st.cap_usd).toFixed(0)} cap` : '';
    $('laboffline').hidden = online;
    document.querySelectorAll('#lab form.action button').forEach((b) => { b.disabled = !online; });
    if (online && !filled) {
      filled = true;
      if (Array.isArray(st.tasks) && st.tasks.length) {
        document.querySelectorAll('#lab select[data-tasks]').forEach((sel) => {
          const keep = sel.value;
          sel.innerHTML = st.tasks.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join('');
          if (st.tasks.includes(keep)) sel.value = keep;
        });
      }
      if (Array.isArray(st.issues)) {
        $('gen-issue').innerHTML = '<option value="">Surprise me (an open click issue)</option>' +
          st.issues.map((i) => `<option value="${esc(i.number)}">#${esc(i.number)}: ${esc(i.title)}</option>`).join('');
      }
    }
  }

  async function pollStatus() {
    if (!API) { setOnline(null); return; }
    try { setOnline(await api('/api/status')); } catch { setOnline(null); }
  }

  async function loadRecent() {
    if (!online) { $('recent').hidden = true; return; }
    try {
      const { jobs = [] } = await api('/api/jobs?limit=8');
      $('recent').hidden = !jobs.length;
      $('runs').innerHTML = jobs.map((j) => {
        const r = j.result || {};
        let sum = '';
        if (j.state === 'done' && j.kind === 'verify') sum = `nop ${fmtR(r.nop)}, oracle ${fmtR(r.oracle)}: ${r.valid ? 'valid' : 'not valid'}`;
        else if (j.state === 'done' && j.kind === 'attack') sum = r.blocked ? `blocked, reward ${fmtR(r.reward)}` : `NOT blocked, reward ${fmtR(r.reward)}`;
        else if (j.state === 'done' && j.kind === 'generate') sum = `${r.task_id || 'new task'}${r.valid ? ', Harbor-valid' : ''}`;
        else if (j.state === 'failed') sum = j.error || 'failed';
        else sum = j.stage ? `at: ${j.stage}` : j.state;
        const dur = j.started ? fmtTime((j.finished || Date.now() / 1000) - j.started) : '';
        return `<button class="runcard" type="button" data-id="${esc(j.id)}"><span><span class="state ${esc(j.state)}">${esc(j.state)}</span> <span class="sub">${esc(dur)}</span></span>` +
          `<b>${esc(KIND[j.kind] || j.kind)}</b><span class="sub">${esc(label(j))}</span><span class="sub">${esc(sum)}</span></button>`;
      }).join('');
    } catch { /* keep the old list */ }
  }

  function renderStages(stages) {
    $('runsteps').innerHTML = (stages || []).map((s) => `<li class="${esc(s.state)}">${esc(s.name)}</li>`).join('');
  }

  function tick() {
    if (!job) return;
    const start = job.started || job.created;
    const end = job.finished || Date.now() / 1000;
    $('runtime').textContent = start ? fmtTime(end - start) : '0:00';
  }

  function mdLite(md) {
    const lines = String(md || '').split('\n');
    let out = '', inCode = false, list = null;
    const inline = (s) => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
    const closeList = () => { if (list) { out += `</${list}>`; list = null; } };
    for (const ln of lines) {
      if (ln.trim().startsWith('```')) { closeList(); out += inCode ? '</code></pre>' : '<pre><code>'; inCode = !inCode; continue; }
      if (inCode) { out += esc(ln) + '\n'; continue; }
      let m;
      if ((m = ln.match(/^(#{1,4})\s+(.*)/))) { closeList(); out += `<h3>${inline(m[2])}</h3>`; }
      else if ((m = ln.match(/^\s*[-*]\s+(.*)/))) { if (list !== 'ul') { closeList(); out += '<ul>'; list = 'ul'; } out += `<li>${inline(m[1])}</li>`; }
      else if ((m = ln.match(/^\s*\d+\.\s+(.*)/))) { if (list !== 'ol') { closeList(); out += '<ol>'; list = 'ol'; } out += `<li>${inline(m[1])}</li>`; }
      else if (!ln.trim()) { closeList(); }
      else { closeList(); out += `<p>${inline(ln)}</p>`; }
    }
    closeList();
    if (inCode) out += '</code></pre>';
    return out;
  }

  function renderResult(j) {
    const box = $('runresult');
    if (j.state === 'failed') {
      box.innerHTML = `<h4>The run failed</h4><p class="err">${esc(j.error || 'unknown error')}</p><p class="wait">The log on the left shows where it stopped.</p>`;
      return;
    }
    if (j.state !== 'done' || !j.result) {
      box.innerHTML = j.state === 'queued'
        ? `<p class="wait">Waiting in the queue (position ${esc(j.position)}). It starts as soon as the current run ends.</p>`
        : '<p class="wait">Running. The result appears here when it finishes.</p>';
      return;
    }
    const r = j.result;
    if (j.kind === 'verify') {
      box.innerHTML = `<h4>Harbor result</h4><div class="bigs">` +
        `<div class="big ${r.nop === 0 ? 'ok' : 'no'}"><b>${fmtR(r.nop)}</b><span>nop agent (expect 0.0)</span></div>` +
        `<div class="big ${r.oracle === 1 ? 'ok' : 'no'}"><b>${fmtR(r.oracle)}</b><span>oracle (expect 1.0)</span></div></div>` +
        `<p class="verdict">${r.valid ? 'Valid: the task fails without the feature and passes with it.' : 'Not valid.'}</p>`;
    } else if (j.kind === 'attack') {
      box.innerHTML = `<h4>Attack result</h4><div class="bigs"><div class="big ${r.blocked ? 'ok' : 'no'}"><b>${fmtR(r.reward)}</b><span>reward the cheat earned</span></div>` +
        `<div class="big ${r.blocked ? 'ok' : 'no'}"><b>${r.blocked ? 'Blocked' : 'Exploited'}</b><span>probe ${esc(r.probe)}</span></div></div>` +
        (r.detail ? `<p class="sub" style="margin-top:10px">${esc(r.detail)}</p>` : '');
    } else {
      box.innerHTML = `<h4>${esc(r.title || r.task_id)}</h4>` +
        `<p class="chips"><span class="chip">${esc(r.surface)}</span>${r.issue ? `<a class="chip issue" href="https://github.com/pallets/click/issues/${esc(r.issue)}">issue #${esc(r.issue)}</a>` : ''}<span class="chip">${esc(r.task_id)}</span></p>` +
        `<div class="bigs" style="margin-top:10px"><div class="big ${r.valid ? 'ok' : 'no'}"><b>${fmtR(r.nop)} &rarr; ${fmtR(r.oracle)}</b><span>Harbor nop &rarr; oracle</span></div>` +
        `<div class="big"><b>${esc(r.f2p)}</b><span>hidden feature tests</span></div>` +
        `<div class="big"><b>${esc(r.mutants)}</b><span>mutants killed</span></div>` +
        `<div class="big"><b>${fmtR(r.blind)}</b><span>blind solve</span></div></div>` +
        `<p class="sub" style="margin-top:8px">OpenAI cost for this task: $${Number(r.cost_usd || 0).toFixed(2)}</p>` +
        `<details open><summary>Instruction the agent gets</summary><div class="mdlite">${mdLite(r.instruction_md)}</div></details>` +
        `<details><summary>Hidden tests</summary><pre>${esc(r.tests_py)}</pre></details>` +
        `<details><summary>Reference patch</summary><pre>${esc(r.patch_diff)}</pre></details>`;
    }
  }

  function renderJob(j) {
    job = j;
    $('run').hidden = false;
    $('runtitle').textContent = `${KIND[j.kind] || j.kind}: ${label(j)}`;
    $('runcmd').textContent = (CMD[j.kind] || (() => 'live log'))(j);
    const st = $('runstate');
    st.className = 'state ' + j.state;
    st.textContent = j.state;
    $('runpos').textContent = j.state === 'queued' && j.position ? `position ${j.position} in the queue` : '';
    renderStages(j.stages);
    renderResult(j);
    tick();
  }

  async function pollJob() {
    if (!jobId) return;
    let done = false;
    try {
      const j = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
      const lg = await api(`/api/jobs/${encodeURIComponent(jobId)}/log?since=${logNext}`);
      const pre = $('runlog');
      if (lg.lines && lg.lines.length) {
        const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 40;
        pre.append(document.createTextNode(lg.lines.join('\n') + '\n'));
        if (pre.textContent.length > 400000) pre.textContent = pre.textContent.slice(-300000);
        if (atBottom || logNext === 0) pre.scrollTop = pre.scrollHeight;
      }
      logNext = lg.next ?? logNext;
      renderJob(j);
      done = j.state === 'done' || j.state === 'failed';
      if (done) loadRecent();
    } catch (err) {
      if (err.status === 404) { forget(); return; }
    }
    if (!done) loopT = setTimeout(pollJob, 1500);
  }

  function watch(id) {
    clearTimeout(loopT);
    jobId = id; logNext = 0; job = null;
    localStorage.setItem(KEY, id);
    $('runlog').textContent = '';
    $('runresult').innerHTML = '<p class="wait">Loading...</p>';
    $('run').hidden = false;
    pollJob();
    $('run').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function forget() {
    clearTimeout(loopT);
    jobId = null; job = null;
    localStorage.removeItem(KEY);
    $('run').hidden = true;
  }

  document.querySelectorAll('#lab form.action').forEach((form) => {
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const kind = form.dataset.kind;
      const body = { kind };
      if (kind === 'generate') { const v = form.querySelector('select').value; body.issue = v ? Number(v) : null; }
      else body.task = form.querySelector('select').value;
      const btn = form.querySelector('button');
      btn.disabled = true;
      $('laberr').textContent = '';
      try {
        const r = await api('/api/jobs', { method: 'POST', body: JSON.stringify(body) }, 15000);
        watch(r.job_id);
        loadRecent();
      } catch (err) {
        $('laberr').textContent = `Could not start the run: ${err.message}`;
      } finally { btn.disabled = !online; }
    });
  });
  $('runclose').addEventListener('click', () => { forget(); $('lab').scrollIntoView({ behavior: 'smooth' }); });
  $('runs').addEventListener('click', (ev) => { const b = ev.target.closest('.runcard'); if (b) watch(b.dataset.id); });

  (async () => {
    await pollStatus();
    loadRecent();
    const saved = localStorage.getItem(KEY);
    if (saved && online) { jobId = saved; logNext = 0; pollJob(); }
    setInterval(pollStatus, 10000);
    setInterval(loadRecent, 20000);
    tickT = setInterval(tick, 1000);
  })();
}
