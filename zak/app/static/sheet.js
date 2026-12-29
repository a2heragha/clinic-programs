/* ============================================================ 2026-12-29: results at once, read by the AI, filed after the doctor's look
   1. /api/pulse: a number that grows with everything new on this device (bell.py). The page looks at it every second and draws what
      came at once: a picture of the secretary stands on the doctor's screen a moment after she took it.
   2. feature «aisheet» (Settings → What's new): every sheet was read by the AI when it was attached (sheets.py). It waits here;
      the doctor sees picture and reading side by side, corrects, and one button files everything in its place. */
(function () {
  const S = window.SHEETS = { list: [], n: null };
  const dr = () => typeof ME !== 'undefined' && ME && ME.role === 'doctor';
  const on = () => window.NEW && NEW.on('aisheet');
  const todo = () => S.list.filter(x => x.st === 'ready');
  let told = null, busy = false;

  /* ---------------------------------------------------------- what is new */
  async function look(first) {
    if (!dr() || busy) return; busy = true;
    try {
      const l = await api('GET', '/api/sheets', null, 15); S.list = l || [];
      const ids = new Set(S.list.map(x => x.id));
      const fresh = told ? S.list.filter(x => !told.has(x.id) && !x.seen) : [];
      told = new Set([...(told || []), ...ids]);
      if (fresh.length && !first) say(fresh);
    } catch (e) { } finally { busy = false; }
    pill(); mark();
  }
  function say(l) {
    const by = {}; l.forEach(x => { (by[x.patient_id] = by[x.patient_id] || []).push(x); });
    Object.values(by).slice(-3).forEach(a => {
      const x = a[0], old = $(`.shnew[data-p="${x.patient_id}"]`), n = a.length + (old ? +old.dataset.n : 0); if (old) old.remove();      // one card for each patient
      const d = document.createElement('div'); d.className = 'shnew'; d.setAttribute('role', 'status'); d.dataset.p = x.patient_id; d.dataset.n = n;
      d.innerHTML = `<span class="shp">${/^image/.test(x.mime || '') ? `<img src="/api/file/${x.id}" alt="">` : '📄'}</span><div><b class="ar" dir="auto">${esc(x.name)}</b><small>${n} new picture${n > 1 ? 's' : ''} · ${esc(x.created_by || '')}</small></div><button class="small primary">Open</button><button class="small" aria-label="Close">✕</button>`;
      const [go, no] = $$('button', d), off = () => d.remove();
      go.onclick = () => { off(); if (on()) openSheet(x.id); else location.hash = '#/p/' + x.patient_id; }; no.onclick = off;
      box().appendChild(d); setTimeout(off, 14000);
    });
  }
  const box = () => $('#shBox') || (() => { const b = document.createElement('div'); b.id = 'shBox'; document.body.appendChild(b); return b; })();
  function pill() {
    let b = $('#shPill'); const n = on() && dr() ? todo().length : 0;
    if (!n) { if (b) b.remove(); return; }
    if (!b) { b = document.createElement('button'); b.id = 'shPill'; document.body.appendChild(b); b.onclick = () => { const t = todo(), m = typeof P !== 'undefined' && P && $('.pview') ? t.find(x => x.patient_id === P.patient.id) : null; const x = m || t[0]; if (x) openSheet(x.id); }; }
    b.innerHTML = `${ic('spark')} <b>${n}</b> <span>to review · للمراجعة</span>`;
    b.title = todo().slice(0, 12).map(x => x.name + ' — ' + label(x)).join('\n');
  }
  const label = x => [x.n ? x.n + ' values' : '', x.kind].filter(Boolean).join(' + ') || x.title || 'sheet';
  // the pictures in the patient's file that were read and wait
  function mark() {
    if (!on() || !$('#fDrop')) return;
    const m = new Map(S.list.map(x => [x.id, x]));
    $$('#fDrop [data-f]').forEach(t => {
      const x = m.get(+t.dataset.f), o = $('.shb', t);
      if (!x || (x.st !== 'ready' && x.st !== 'reading')) { if (o) o.remove(); return; }
      if (o) { o.dataset.s = x.st; o.textContent = x.st === 'ready' ? 'Review' : '…'; return; }
      const b = document.createElement('b'); b.className = 'shb'; b.dataset.s = x.st; b.textContent = x.st === 'ready' ? 'Review' : '…'; t.appendChild(b);
      b.onclick = e => { e.stopPropagation(); openSheet(x.id); };
    });
  }
  S.mark = mark;

  async function changed() {
    await look();
    const h = location.hash;
    if ($('.pview') && P && P.patient && !$('#modal:not(.hidden) .shw')) reloadPatient().then(mark).catch(() => { });
    else if (h.startsWith('#/home') && !$('#modal:not(.hidden)')) { if (typeof S.home === 'function') S.home(); }
  }
  let t = null;
  async function pulse() {
    clearTimeout(t); let wait = document.hidden ? 5000 : 1000;
    if (dr()) {
      try {
        const r = await fetch('/api/pulse', { cache: 'no-store' }).then(x => x.json());
        if (!r.on && !on()) { told = null; S.list = []; pill(); t = setTimeout(pulse, 60000); return; }      // (a clinic without the quick line: everything as before)
        if (S.n === null || !told) { S.n = r.n; await look(true); }
        else if (r.n !== S.n) { S.n = r.n; await changed(); }
        if (!r.line) wait = Math.max(wait, 4000);
      } catch (e) { wait = 8000; }
    } else { told = null; S.list = []; pill(); }
    t = setTimeout(pulse, wait);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) pulse(); });
  setTimeout(pulse, 1500);

  /* ---------------------------------------------------------- the doctor's look */
  async function openSheet(id, again) {
    const wait = modal(`<h2>${ic('spark')} Result<span class="sp"></span><button data-close>✕</button></h2><div class="muted" style="padding:26px 0;text-align:center">${again ? 'Reading the sheet… (10–30 seconds)' : 'Opening…'}</div>`);
    let r;
    try {
      r = again ? await api('POST', '/api/ai_sheet', { file_id: id }, 150) : await api('GET', '/api/sheet/' + id, null, 20);
      if (!again && r && !r.ai.s && !r.ai.done && !r.reading) { if (L.meta.ai_has_key) return openSheet(id, true); }
    } catch (e) { wait(); return toast(e.message, true); }
    if (!$('#mbox')) return;
    if (!r) { wait(); return toast('This file is not here any more', true); }
    draw(r);
  }
  S.open = openSheet;
  const KIND = ['PET-CT', 'CT', 'MRI', 'US', 'Bone scan', 'X-ray', 'Mammogram', 'Echo', 'Endoscopy', 'Pathology', 'Other'];
  function draw(r) {
    const f = r.file, a = r.ai || {}, tests = Object.fromEntries((L.lab_tests || []).map(x => [x.code, x])), url = '/api/file/' + f.id;
    const flag = (c, v) => { const x = tests[c] || {}, n = parseFloat(v); return isNaN(n) ? '' : x.high != null && n > x.high ? 'hi' : x.low != null && n < x.low ? 'lo' : ''; };
    const labs = a.labs || [], other = a.other || [], rep = a.report;
    const lab = (x, i) => { const h = r.have[x.code], p = r.prev[x.code], t = tests[x.code] || {}; const same = h != null && String(h) === String(x.value);
      return `<tr data-r="${i}"><td><input type="checkbox" data-ok ${h != null ? '' : 'checked'}></td><td><b>${esc(t.name || x.code)}</b>${x.as ? `<small title="As written on the sheet">${esc(x.as)}</small>` : ''}</td>
        <td><input data-v class="${flag(x.code, x.value)}" value="${esc(x.value)}" data-code="${esc(x.code)}" dir="auto"></td><td class="muted small">${esc(t.unit || '')}</td>
        <td class="muted small">${h != null ? (same ? '✓ in the file' : `<span class="shc">in the file: ${esc(h)}</span>`) : p ? `${esc(p[0])}<br>${dmy(p[1])}` : ''}</td></tr>`; };
    const oth = (x, i) => `<tr data-o="${i}"><td><input type="checkbox" data-ok></td><td><input data-n value="${esc(x.name)}" dir="auto"></td><td><input data-v value="${esc(x.value)}" dir="auto"></td><td class="muted small">${esc(x.unit || '')}</td><td class="muted small">${esc(x.range || '')}</td></tr>`;
    const empty = !labs.length && !other.length && !rep;
    const left = todo().filter(x => x.id !== f.id).length;
    const close = modal(`<h2 class="shh"><span class="ar" dir="auto">${esc(r.patient)}</span><span class="sp"></span><label class="small">Date <input type="date" id="shD" value="${esc(a.date || f.date)}"></label><button data-close aria-label="Close">✕</button></h2>
      ${r.same === false ? `<div class="shwarn">⚠️ The name on the sheet is <b class="ar" dir="auto">${esc(a.patient)}</b> — is it this patient's? · الاسم على الورقة مختلف</div>` : a.patient ? `<div class="muted small">On the sheet: <span dir="auto">${esc(a.patient)}</span></div>` : ''}
      ${a.done === 'filed' ? `<div class="shok">✓ Filed ${esc(a.done_at || '')} · ${esc(a.by || '')}</div>` : ''}${a.s && !a.dated && !empty ? '<div class="shwarn">No date was found on the sheet: check the date above.</div>' : ''}
      <div class="shw"><div class="shimg">${f.mime === 'application/pdf' ? `<a href="${url}" target="_blank"><button class="primary">📄 Open the PDF</button></a>` : `<img src="${url}" alt="" title="Click: larger / smaller">`}</div>
      <div class="shr">
        ${r.reading ? '<p class="muted">The AI is reading this sheet now…</p>' : !a.s && !a.done ? '<p class="muted">Not read yet.</p>' : ''}
        ${labs.length ? `<h4>🧪 Laboratory → Labs <button class="link" id="shAll">none</button></h4><table class="t sht"><thead><tr><th></th><th>Test</th><th>Value</th><th>Unit</th><th>Before</th></tr></thead><tbody>${labs.map(lab).join('')}</tbody></table>` : ''}
        ${other.length ? `<details${labs.length ? '' : ' open'}><summary>${other.length} result${other.length > 1 ? 's' : ''} not in your list of tests — tick to add</summary><table class="t sht"><thead><tr><th></th><th>Test</th><th>Value</th><th>Unit</th><th>Normal</th></tr></thead><tbody>${other.map(oth).join('')}</tbody></table></details>` : ''}
        ${rep ? `<h4><label class="chk"><input type="checkbox" id="shRep" checked> 📋 Report → Reports + Imaging of today's visit</label></h4><div class="row"><label>Study<select id="shK">${KIND.map(k => `<option${k === rep.kind ? ' selected' : ''}>${k}</option>`).join('')}</select></label><label class="grow">Title<input id="shT" value="${esc(rep.title)}" dir="auto"></label></div>
          <label>Conclusion<textarea id="shC" rows="4" dir="auto" style="font-weight:600">${esc(rep.conclusion)}</textarea></label><label>Findings<textarea id="shF" rows="9" dir="auto">${esc(rep.findings)}</textarea></label>` : ''}
        ${(a.unclear || []).length ? `<div class="shwarn">Could not be read clearly: ${a.unclear.map(esc).join(' · ')}</div>` : ''}
        ${a.s && empty ? '<p>No result was found on this picture. It stays in the patient\'s files.</p>' : ''}
      </div></div>
      <div class="foot shf"><button id="shNo" title="It stays in the files; nothing is written from it">${empty ? 'Keep as a picture' : 'Not needed'}</button><button id="shAg" title="Ask the AI to read it again">↻ Read again</button><span class="sp"></span>${left ? `<span class="muted small">${left} more waiting</span>` : ''}
        ${empty ? '' : '<button class="primary" id="shGo">✓ File in its place · توزيع</button>'}</div>`);
    const m = $('#mbox'); m.classList.add('wide-labs');
    const img = $('.shimg img', m); if (img) img.onclick = () => img.classList.toggle('big');
    m.oninput = e => { const i = e.target; if (i.matches && i.matches('[data-v][data-code]')) i.className = flag(i.dataset.code, i.value); if (i.matches && i.matches('[data-v],[data-n]')) $('[data-ok]', i.closest('tr')).checked = !!i.value.trim(); };
    const all = $('#shAll', m); if (all) all.onclick = () => { const c = $$('.sht:first-of-type [data-ok]', m).filter(x => x.closest('[data-r]')), v = !c.some(x => x.checked); c.forEach(x => { x.checked = v; }); all.textContent = v ? 'none' : 'all'; };
    $('#shAg', m).onclick = () => { if (!needKey()) openSheet(f.id, true); };
    $('#shNo', m).onclick = () => once('sheet', async () => { try { await api('DELETE', '/api/sheet/' + f.id, null, 20); } catch (e) { return toast(e.message, true); } close(); next(f); });
    const go = $('#shGo', m);
    if (go) go.onclick = () => once('sheet', async () => {
      const b = { date: $('#shD', m).value || f.date, labs: [], add: [] };
      $$('[data-r]', m).forEach(tr => { if ($('[data-ok]', tr).checked) b.labs.push({ code: labs[+tr.dataset.r].code, value: $('[data-v]', tr).value.trim() }); });
      $$('[data-o]', m).forEach(tr => { if ($('[data-ok]', tr).checked) b.add.push(Object.assign({}, other[+tr.dataset.o], { name: $('[data-n]', tr).value.trim(), value: $('[data-v]', tr).value.trim() })); });
      if (rep && $('#shRep', m).checked) b.report = { kind: $('#shK', m).value, title: $('#shT', m).value, findings: $('#shF', m).value, conclusion: $('#shC', m).value };
      if (!b.labs.length && !b.add.length && !b.report) return toast('Nothing is ticked', true);
      if (r.same === false && !confirm('The name on the sheet is «' + a.patient + '», the patient is «' + r.patient + '».\nFile it in this patient\'s file?')) return;
      go.disabled = true; let x;
      try { x = await api('POST', '/api/sheet/' + f.id, b, 30); } catch (e) { go.disabled = false; return toast(e.message, true); }
      close();
      if (x.line) await imaging(x.line, x.patient_id).catch(e => toast('Imaging box: ' + e.message, true));
      if (x.new) await loadLists().catch(() => { });
      toast('✓ ' + [x.labs ? x.labs + ' result' + (x.labs > 1 ? 's' : '') + ' in Labs' : '', b.report ? 'report filed' : ''].filter(Boolean).join(' · '));
      next(f);
    });
  }
  // the conclusion goes to today's visit when there is one (a visit is never made for it)
  async function imaging(line, pid) {
    if (P && P.patient && P.patient.id === pid && $('.pview') && P.visits.some(v => v.date === todayISO())) return reportToToday(line, pid);
    const d = await api('GET', '/api/patient/' + pid), v = d.visits.find(x => x.date === todayISO());
    if (v && !(v.imaging || '').includes(line)) await api('PUT', '/api/visit/' + v.id, { imaging: (v.imaging ? v.imaging.trim() + '\n' : '') + line });
  }
  async function next(f) {
    if ($('.pview')) reloadPatient(f.patient_id).then(mark).catch(() => { });
    await look(true);
    const n = todo().find(x => x.patient_id === f.patient_id);            // the other sheets of the same patient follow by themselves
    if (n) openSheet(n.id);
  }
  // a picture of the patient's file that waits opens in the doctor's look, not in the plain box
  const plain = window.fileDialog;
  window.fileDialog = fileDialog = f => { const x = f && on() && dr() && S.list.find(y => y.id === f.id && y.st === 'ready'); return x ? openSheet(f.id) : plain(f); };
  const rf = renderFiles;
  window.renderFiles = renderFiles = (...a) => { const r = rf(...a); mark(); return r; };
})();
