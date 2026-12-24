/* Listening to the visit: the left side of the visit, above SOAP.
   A button that opens into: the conversation (right — doctor / patient told apart) and instant findings (left),
   each with ✓ (put it in its place) and ＋ (choose another place). Speech → text and the findings by the models chosen in
   Settings → AI. The sound is never kept: each ~12 s piece is sent, turned into text and dropped. */
(function () {
  const PIECE_MS = 12000, LIVE_EVERY = 20000;
  const KIND = {
    complaint: ['Complaint', 'k1', 'complaint'], history: ['History', 'k2', 'complaint'], drug_history: ['Drug hx', 'k2', 'complaint'],
    vitals: ['Vitals', 'k3', 'vitals'], exam: ['Exam', 'k3', 'exam'], assessment: ['Assessment', 'k4', 'diagnosis'],
    diagnosis: ['Diagnosis', 'k4', 'diagnosis'], medicine: ['Medicine', 'k5', 'meds'], tests: ['Tests', 'k6', 'plan'],
    imaging: ['Imaging', 'k6', 'plan'], advice: ['Advice', 'k6', 'plan'], followup: ['Follow-up', 'k4', 'followup'],
  };
  const PLACE = { complaint: 'Complaint (S)', exam: 'Exam (O)', diagnosis: 'Diagnosis (A)', plan: 'Plan (P)', imaging: 'Imaging', meds: 'Prescription', vitals: 'Vitals', followup: 'Follow-up' };
  let S = null;      // the listening session of the open visit
  const ALL = [];    // the last sessions (a visit left and opened again finds its conversation and findings)
  const mine = () => S && VIS && S.vid === VIS.id;          // what was heard in one patient's visit is never shown or written in another's

  const live = () => (L.meta.scribe_mode || 'live') !== 'button';
  const mm = s => String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(Math.floor(s % 60)).padStart(2, '0');

  function mount() {
    const col = document.querySelector('#vedit .vcolL');
    if (!col || col.querySelector('#scrCard') || typeof ME === 'undefined' || ME.role !== 'doctor' || !(navigator.mediaDevices && window.MediaRecorder)) return;   // a page opened over the clinic's Wi-Fi may not record: no button there
    const card = document.createElement('div'); card.id = 'scrCard'; card.className = 'scr closed';
    card.innerHTML = `<button type="button" class="scrbtn" id="scrOpen"><span class="scrmic">🎙️</span><span><b>Listen to the visit</b>
        <small>speech → text · doctor and patient told apart · findings to put in the record with one click</small></span><span class="scrgo">▾</span></button>
      <div class="scrbody">
        <div class="scrbar"><button type="button" class="scrrec" id="scrRec" title="Start / stop listening">🎙</button><div class="scrlvl" id="scrLvl">${'<i></i>'.repeat(14)}</div>
          <span class="scrst" id="scrSt">Press the microphone to start</span><span class="sp"></span>
          <button type="button" class="small" id="scrAn" title="Read the conversation now and give the findings">💡 Analyse now</button>
          <button type="button" class="small" id="scrAll" title="Put every finding not taken yet into its place">✓ Accept all</button>
          <button type="button" class="small" id="scrFold" title="Fold (listening goes on)">▴</button></div>
        <div id="scrAlerts"></div>
        <div class="scrcols"><div><div class="scrh"><span>💡 Findings</span><span id="scrN"></span></div><div id="scrF" class="scrf"><div class="muted small">The findings appear here while you talk${live() ? '' : ' — press «💡 Analyse now»'}.</div></div></div>
          <div><div class="scrh"><span>📝 What was said</span><span><i class="dotd"></i> Doctor <i class="dotp"></i> Patient</span></div><div id="scrT" class="scrt" dir="auto"></div></div></div>
        <div class="small muted" style="margin-top:6px">The sound is not kept: each piece becomes text and is dropped. Speech: ${esc(L.meta.ai_model_stt || 'gpt-4o-mini-transcribe')} · findings: ${esc(L.meta.ai_model_scribe || 'claude-haiku-5-5')} (Settings → AI features).</div>
      </div>`;
    col.prepend(card);
    const vid = VIS && VIS.id;
    if (S && S.vid !== vid && S.stream) finish();                     // another visit was opened: listening to the one before ends here
    S = ALL.find(x => x.vid === vid) || S;
    if (S && S.vid === vid) { S.card = card; card.classList.remove('closed'); if (S.stream) card.classList.add('on'); render(); }
    $('#scrOpen').onclick = () => { card.classList.toggle('closed'); if (!card.classList.contains('closed') && !(mine() && S.rec)) start(); };
    $('#scrFold').onclick = () => card.classList.add('closed');
    $('#scrRec').onclick = () => (mine() && S.stream) ? finish() : start();
    $('#scrAn').onclick = () => analyse(true);
    $('#scrAll').onclick = () => { if (!mine()) return; S.findings.filter(f => !S.done[f.id]).forEach(f => put(f)); render(); };
  }

  function session() {
    const vid = VIS && VIS.id;
    if (!S || S.vid !== vid) S = ALL.find(x => x.vid === vid) || null;
    if (!S) { S = { vid, pid: P && P.patient && P.patient.id, raw: '', rawAt: 0, turns: [], findings: [], alerts: [], done: {}, analysedLen: 0, t0: 0, secs: 0, queue: Promise.resolve() }; ALL.push(S); if (ALL.length > 6) ALL.shift(); }
    S.card = $('#scrCard');
    return S;
  }

  async function start() {
    if (!L.meta.ai_has_openai) { toast('Listening needs an OpenAI key (speech → text): Settings → AI features', true); return; }
    const s = session();
    if (!navigator.mediaDevices || !window.MediaRecorder) { toast('This browser cannot record sound here (open the program on the computer it runs on)', true); return; }
    if (s.stream || s.starting) return;          // pressed twice
    s.starting = true;
    try {
      s.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    } catch (e) { toast(e.name === 'NotFoundError' ? 'No microphone was found on this device' : 'Allow the microphone for this page (' + e.name + ')', true); return; }
    finally { s.starting = false; }
    if (!mine()) { s.stream.getTracks().forEach(t => t.stop()); s.stream = null; return; }        // the visit was left while the question was on the screen
    s.stream.getTracks().forEach(t => { t.onended = () => { if (s.stream) { toast('The microphone was disconnected', true); finish(s); } }; });
    const ac = new (window.AudioContext || window.webkitAudioContext)(), src = ac.createMediaStreamSource(s.stream), an = ac.createAnalyser();
    an.fftSize = 512; src.connect(an); s.ac = ac; s.an = an; s.buf = new Uint8Array(an.fftSize);
    s.t0 = Date.now() - s.secs * 1000; s.card.classList.add('on'); s.card.classList.remove('closed');
    meter(s); piece(s); tick(s);
  }

  function meter(s) {
    if (!s.an) return;
    s.an.getByteTimeDomainData(s.buf);
    let peak = 0; for (const v of s.buf) peak = Math.max(peak, Math.abs(v - 128));
    s.loud = Math.max(s.loud || 0, peak);
    const bars = $$('#scrLvl i'); if (bars.length) { bars.push(bars.shift()); bars.forEach((b, i) => b.style.height = (i === bars.length - 1 ? 3 + Math.min(20, peak / 3) : parseFloat(b.style.height || 3)) + 'px'); }
    requestAnimationFrame(() => meter(s));
  }

  function tick(s) {
    if (!s.stream) return;
    s.secs = (Date.now() - s.t0) / 1000;
    if (document.hidden) s.loud = 99;           // the window is behind another one: the loudness is not measured then — the piece is sent, not taken for silence
    const st = $('#scrSt'); if (st && s === S && mine()) st.innerHTML = `<b class="recdot">● listening ${mm(s.secs)}</b>${s.busy ? ' · writing…' : ''}`;
    setTimeout(() => tick(s), 1000);
  }

  function piece(s) {
    if (!s.stream) return;
    const type = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/webm', 'audio/mp4'].find(t => MediaRecorder.isTypeSupported(t)) || '';
    const rec = new MediaRecorder(s.stream, type ? { mimeType: type, audioBitsPerSecond: 32000 } : undefined), parts = [], t0 = Date.now();
    s.rec = rec; s.loud = 0;
    rec.ondataavailable = e => e.data && e.data.size && parts.push(e.data);
    rec.onstop = () => {
      const loud = s.loud, secs = (Date.now() - t0) / 1000, blob = new Blob(parts, { type: rec.mimeType || type || 'audio/webm' });
      if (s.stream) piece(s);                                 // the next piece starts at once
      if (loud < 6 || blob.size < 1500) return;               // silence: nothing to send
      s.queue = s.queue.then(() => send(s, blob, secs));
    };
    rec.start();
    setTimeout(() => rec.state === 'recording' && rec.stop(), PIECE_MS);
  }

  async function send(s, blob, secs) {
    const data = await new Promise(r => { const f = new FileReader(); f.onload = () => r(String(f.result).split(',')[1] || ''); f.readAsDataURL(blob); });
    s.busy = true;
    try {
      let r = null;
      for (let n = 0; !r; n++) {                 // a bad line for a moment: these words are sent again, not lost
        try { r = await api('POST', '/api/ai_stt', { data, mime: blob.type, secs }, 90); }
        catch (e) { if (n >= 2 || /key|quota|billing|not allowed/i.test(e.message)) throw e; await sleep(2500 * (n + 1)); }
      }
      if (r.text) { s.raw += (s.raw ? '\n' : '') + r.text; s.rawAt = Date.now(); render(); if (live() && Date.now() - (s.lastAn || 0) > LIVE_EVERY) analyse(false, s); }
    } catch (e) { if (Date.now() - (s.said || 0) > 20000) { s.said = Date.now(); toast('Listening: ' + e.message, true); } }
    finally { s.busy = false; }
  }

  async function analyse(force, s = S) {
    if (!s || !s.raw.trim() || s.analysing) return;
    if (!force && s.raw.length === s.analysedLen) return;
    s.analysing = true; s.lastAn = Date.now(); const len = s.raw.length;
    const b = $('#scrAn'); if (b) b.disabled = true;
    try {
      const r = await api('POST', '/api/ai_scribe', { patient_id: s.pid, text: s.raw, given: s.findings.map(f => ({ id: f.id, kind: f.kind, text: f.text })) });
      s.turns = r.turns || []; s.findings = r.findings || []; s.alerts = r.alerts || []; s.analysedLen = len; render();
    } catch (e) { toast('Findings: ' + e.message, true); }
    finally { s.analysing = false; if (b) b.disabled = false; }
  }

  async function finish(s = S) {
    if (!s || !s.stream) return;
    const rec = s.rec; const st = s.stream; s.stream = null;
    if (rec && rec.state === 'recording') { await new Promise(r => { rec.addEventListener('stop', r, { once: true }); rec.stop(); }); }
    st.getTracks().forEach(t => t.stop()); try { s.ac.close(); } catch (e) { }
    s.an = null; if (s.card) s.card.classList.remove('on');
    const say = t => { const el = s === S && mine() && $('#scrSt'); if (el) el.textContent = t; };
    say('Stopped — writing the last words…');
    await s.queue; await analyse(true, s);
    say(`Stopped · ${mm(s.secs)} heard`);
  }

  function render() {
    const s = S; if (!mine() || !$('#scrF')) return;
    const T = $('#scrT');
    const heardAfter = s.raw.slice(s.analysedLen).trim();
    T.innerHTML = (s.turns.length ? s.turns.map(t => `<div class="m ${t.who === 'doctor' ? 'd' : t.who === 'patient' ? 'p' : 'o'}"><small>${t.who === 'doctor' ? 'Doctor' : t.who === 'patient' ? 'Patient' : 'Companion'}</small>${esc(t.text)}</div>`).join('')
      : (s.analysedLen ? '' : s.raw.split('\n').filter(Boolean).map(x => `<div class="m live">${esc(x)}</div>`).join('')))
      + (s.turns.length && heardAfter ? heardAfter.split('\n').map(x => `<div class="m live"><small>…</small>${esc(x)}</div>`).join('') : '')
      || '<div class="muted small">Waiting for the first words…</div>';
    T.scrollTop = T.scrollHeight;
    $('#scrAlerts').innerHTML = s.alerts.map(a => `<div class="scrwarn">⚠️ ${esc(a)}</div>`).join('');
    const n = s.findings.filter(f => s.done[f.id]).length;
    $('#scrN').textContent = s.findings.length ? `${s.findings.length} · ${n} taken` : '';
    $('#scrF').innerHTML = s.findings.length ? s.findings.map(f => {
      const k = KIND[f.kind] || [f.kind, 'k4', 'plan'];
      return `<div class="fd${s.done[f.id] ? ' done' : ''}" data-f="${esc(f.id)}"><span class="k ${k[1]}">${k[0]}</span><div class="t" dir="auto">${esc(f.text)}<small>→ ${s.done[f.id] ? 'in ' + PLACE[s.done[f.id]] : PLACE[target(f)]}</small></div>
        ${s.done[f.id] ? '<span class="ok on">✓</span>' : `<button type="button" class="pl" data-to="${esc(f.id)}" title="Put it in another place">＋</button><button type="button" class="ok" data-ok="${esc(f.id)}" title="Put it in ${PLACE[target(f)]}">✓</button>`}</div>`;
    }).join('') : `<div class="muted small">${s.raw ? (live() ? 'Reading the conversation…' : 'Press «💡 Analyse now» for the findings.') : 'The findings appear here while you talk.'}</div>`;
    $$('[data-ok]', $('#scrF')).forEach(b => b.onclick = () => { put(s.findings.find(f => f.id === b.dataset.ok)); render(); });
    $$('[data-to]', $('#scrF')).forEach(b => b.onclick = () => chooser(b, s.findings.find(f => f.id === b.dataset.to)));
  }

  const target = f => (KIND[f.kind] || [, , 'plan'])[2];

  function chooser(btn, f) {
    document.querySelectorAll('.scrmenu').forEach(x => x.remove());
    const m = document.createElement('div'); m.className = 'scrmenu';
    m.innerHTML = ['complaint', 'exam', 'diagnosis', 'plan', 'imaging', 'meds'].map(k => `<button type="button" data-p="${k}">${PLACE[k]}</button>`).join('');
    btn.after(m);
    m.onclick = e => { const p = e.target.dataset.p; if (!p) return; put(f, p); m.remove(); render(); };
    setTimeout(() => document.addEventListener('click', function off(e) { if (!m.contains(e.target)) { m.remove(); document.removeEventListener('click', off, true); } }, true), 0);
  }

  function addText(k, text) {
    const el = document.querySelector(`#vedit [data-k="${k}"]`); if (!el) return false;
    const cur = el.value.trim();
    if (cur.toLowerCase().includes(text.trim().toLowerCase())) return true;
    el.value = cur ? cur + '\n' + text.trim() : text.trim();
    visitChanged(k, el.value); el.dispatchEvent(new Event('input', { bubbles: true }));
    flash(el); return true;
  }
  function flash(el) { el.classList.add('scrflash'); setTimeout(() => el.classList.remove('scrflash'), 2500); }

  function put(f, where) {
    if (!f || !mine()) return;
    const to = where || target(f);
    let ok = false;
    if (to === 'vitals' && f.vitals) {
      Object.entries(f.vitals).forEach(([k, v]) => { const el = document.querySelector(`#vedit [data-k="${k}"]`); if (el && v != null && v !== '') { el.value = v; visitChanged(k, String(v)); el.dispatchEvent(new Event('input', { bubbles: true })); flash(el); ok = true; } });
      if (!ok) ok = addText('exam', f.text);
    } else if (to === 'meds') {
      const line = (f.medicine || f.text).trim();
      if (typeof currentMeds === 'function') { const cur = currentMeds(); if (!cur.includes(line)) cur.push(line); renderMeds(cur); saveMeds(); flash($('#meds')); ok = true; }
    } else if (to === 'followup') {
      const el = document.querySelector('#vedit [data-k="follow_up"]');
      if (el && f.days) { el.value = addDays(todayISO(), +f.days); visitChanged('follow_up', el.value); flash(el); }
      ok = addText('plan', 'Follow-up: ' + f.text);
    } else ok = addText(to, f.kind === 'tests' && to === 'plan' && !/^(tests|investigations)/i.test(f.text) ? 'Tests: ' + f.text : f.text);
    if (ok) S.done[f.id] = to;
  }

  new MutationObserver(() => { if (document.querySelector('#vedit .vcolL') && !document.querySelector('#scrCard')) mount(); })
    .observe(document.body, { childList: true, subtree: true });
  // another page or another visit: listening ends (its words and findings stay with its own visit)
  setInterval(() => { if (S && S.stream && !mine()) finish(S); }, 1500);
})();
