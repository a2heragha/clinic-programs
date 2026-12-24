/* ============================================================ 2026-12-16: twenty additions
   display (dark mode, text size), auto-lock, icons, the patient's name kept in view, the doctor's start page,
   overdue follow-ups, search across all files, comparing two visits, dictation, the medicine card, USB backup.
   Loaded after more.js; everything here only adds to the pages, nothing is removed. */
(function () {
  Object.assign(ICONS, {
    steth: '<path d="M6 3v5a4 4 0 0 0 8 0V3"/><path d="M10 12v3a5 5 0 0 0 10 0v-2"/><circle cx="20" cy="11" r="2"/>',
    clip: '<path d="M21 11l-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 7"/>',
    scale: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M8 9a4 4 0 0 1 8 0"/><path d="M12 9l1.5-2"/>',
    family: '<circle cx="8" cy="7" r="3"/><circle cx="17" cy="9" r="2.3"/><path d="M2.5 20a5.5 5.5 0 0 1 11 0"/><path d="M14 20a4 4 0 0 1 7.5-1.8"/>',
    note: '<path d="M5 3h10l4 4v14H5z"/><path d="M15 3v4h4"/><path d="M8 12h8M8 16h5"/>',
    report: '<path d="M6 2h9l5 5v15H6z"/><path d="M15 2v5h5"/><path d="M9 17v-3M12 17v-6M15 17v-2"/>',
    send: '<path d="M22 2L11 13"/><path d="M22 2l-7 20-4-9-9-4z"/>',
    bed: '<path d="M2 18V7"/><path d="M2 14h20v4"/><path d="M22 14v-2a3 3 0 0 0-3-3h-8v5"/><circle cx="6.5" cy="10.5" r="2"/>',
    lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    moon: '<path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z"/>',
    mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v4"/>',
    home: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5"/>',
    usb: '<path d="M12 2v14"/><path d="M8 6l4-4 4 4"/><rect x="8" y="16" width="8" height="6" rx="1"/><path d="M12 10l-4 2v2M12 9l4 2v2"/>',
    compare: '<rect x="3" y="4" width="7" height="16" rx="1"/><rect x="14" y="4" width="7" height="16" rx="1"/><path d="M10 9h4M10 15h4"/>',
    pill: '<path d="M10.5 3.5a5 5 0 0 1 7 7l-7 7a5 5 0 0 1-7-7z"/><path d="M7 7l7 7"/>',
    textsize: '<path d="M4 18L9 6l5 12"/><path d="M6 14h6"/><path d="M15 18l3-7 3 7"/><path d="M16 16h4"/>',
  });
  const PH = /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent);
  const DSP = () => { try { return JSON.parse(localStorageGet('display') || '{}') || {}; } catch (e) { return {}; } };
  const setDsp = (k, v) => { const d = DSP(); d[k] = v; localStorageSet('display', JSON.stringify(d)); applyDisplay(); };

  /* ---------- 1 + 4: dark mode and text size (kept on this device) */
  function applyDisplay() {
    const d = DSP(), h = document.documentElement;
    if (typeof applyTheme === 'function' && typeof L !== 'undefined') applyTheme(); else h.classList.toggle('dark', !!d.dark);      // colours too, not only the class
    h.style.setProperty('--zoom', String(d.zoom || 1));
    document.body && (document.body.style.zoom = d.zoom && d.zoom !== 1 ? d.zoom : '');
  }
  applyDisplay();
  document.addEventListener('DOMContentLoaded', applyDisplay);

  /* ---------- 19: auto-lock after some minutes without use (the PIN opens it again) */
  let lastUse = Date.now(), locked = false;
  ['pointerdown', 'keydown', 'wheel', 'touchstart'].forEach(ev => addEventListener(ev, () => { if (!locked) lastUse = Date.now(); }, true));
  function lockNow() {
    if (locked || !(typeof ME !== 'undefined' && ME)) return;
    locked = true;
    const o = document.createElement('div'); o.id = 'lockScr';
    o.innerHTML = `<div class="lockbox">${ic('lock')}<h2>Locked</h2><p class="muted small">Type your PIN to continue</p>
      <input id="lkPin" type="password" inputmode="numeric" autocomplete="off" data-lang="en" placeholder="PIN"><div class="err" id="lkErr"></div></div>`;
    document.body.appendChild(o);
    const pin = $('#lkPin'); pin.focus();
    let seq = 0;
    pin.addEventListener('input', async () => {
      const v = pin.value, my = ++seq; $('#lkErr').textContent = '';
      if (v.length < 4) return;
      try {
        const before = ME && ME.name;
        await api('POST', '/api/login', { pin: v });
        if (my !== seq) return;
        const me = await api('GET', '/api/me');
        locked = false; lastUse = Date.now(); o.remove();
        if (me && me.user && before && me.user.name !== before) location.reload();     // another person's PIN: their own view
      } catch (er) { if (my === seq) setTimeout(() => { if (pin.value === v && $('#lkErr')) { $('#lkErr').textContent = tryLater(er) || /many/i.test(er.message) ? er.message : 'Wrong PIN'; pin.select(); } }, 900); }
    });
  }
  setInterval(() => { const m = +DSP().lock; if (m && !locked && (typeof ME !== 'undefined' && ME) && Date.now() - lastUse > m * 60000) lockNow(); }, 15000);
  window.lockNow = lockNow;

  /* ---------- the "Aa" button: text size, dark mode, auto-lock, lock now */
  function displayMenu() {
    const d = DSP();
    const close = modal(`<h2>${ic('textsize')} Display &amp; lock<span class="sp"></span><button data-close>✕</button></h2>
      <div class="dsprow"><b>Text size</b>${[[0.9, 'Small'], [1, 'Normal'], [1.12, 'Large'], [1.25, 'Very large']].map(([z, l]) => `<button class="small${(d.zoom || 1) === z ? ' primary' : ''}" data-z="${z}">${l}</button>`).join('')}</div>
      <div class="dsprow"><b>Dark mode</b><button class="small${d.dark ? '' : ' primary'}" data-dark="0">Off</button><button class="small${d.dark ? ' primary' : ''}" data-dark="1">${ic('moon')} On</button></div>
      <div class="dsprow"><b>Lock when not used for</b>${[[0, 'Never'], [5, '5 min'], [10, '10 min'], [20, '20 min']].map(([m, l]) => `<button class="small${(+d.lock || 0) === m ? ' primary' : ''}" data-lk="${m}">${l}</button>`).join('')}</div>
      <div class="small muted" style="margin:6px 0 10px">These choices are kept on this device only.</div>
      <div class="actions"><button id="lkNow">${ic('lock')} Lock now</button><button class="primary" data-close>Done</button></div>`);
    const re = () => { close(); displayMenu(); };
    $$('#mbox [data-z]').forEach(b => b.onclick = () => { setDsp('zoom', +b.dataset.z); re(); });
    $$('#mbox [data-dark]').forEach(b => b.onclick = () => { setDsp('dark', b.dataset.dark === '1'); re(); });
    $$('#mbox [data-lk]').forEach(b => b.onclick = () => { setDsp('lock', +b.dataset.lk); re(); });
    $('#lkNow').onclick = () => { close(); lockNow(); };
  }
  function topButtons() {
    const who = $('#who'); if (!who) return;
    if (!$('#dspBtn')) { const b = document.createElement('button'); b.id = 'dspBtn'; b.className = 'who'; b.title = 'Text size, dark mode, lock'; b.innerHTML = ic('textsize'); b.onclick = displayMenu; who.before(b); }
    const nav = $('#nav');
    if (nav && !nav.querySelector('[data-go="#/home"]') && (typeof ME !== 'undefined' && ME) && ME.role === 'doctor') {
      const h = document.createElement('button'); h.dataset.go = '#/home'; h.title = 'Home — today at a glance'; h.innerHTML = ic('home') + '<span>Home</span>'; nav.prepend(h);
      const f = document.createElement('button'); f.dataset.go = '#/find'; f.className = 'dr'; f.title = 'Find patients across all files'; f.innerHTML = ic('search') + '<span>Find</span>';
      const st = nav.querySelector('[data-go="#/stats"]'); (st || nav.lastChild).before(f);
      [h, f].forEach(x => x.onclick = () => location.hash = x.dataset.go);
    }
  }

  /* ---------- new pages: #/home (8, 12, 20) and #/find (17) */
  async function pageHook() {
    const h = location.hash.slice(2), parts = h.split('?')[0].split('/');
    const v = $('#view'); if (!v) return false;
    if (parts[0] === 'home') { await viewHome(v); return true; }
    if (parts[0] === 'find') { await viewFind(v, Object.fromEntries(new URLSearchParams(h.split('?')[1] || ''))); return true; }
    return false;
  }
  window.EXTRA_ROUTE = pageHook;

  async function viewHome(v) {
    const here = onPage(), [d, hl] = await Promise.all([api('GET', '/api/dash', null, 30), api('GET', '/api/health', null, 30).catch(() => ({}))]);
    if (!here() || !location.hash.startsWith('#/home')) return;
    const t = d.today, n = k => t[k] || 0, tot = Object.values(t).reduce((a, b) => a + b, 0);
    const usb = hl.usb || {}, usbOld = usb.path && (!usb.last || (Date.now() - new Date(usb.last.replace(' ', 'T')).getTime()) > 7 * 864e5);
    v.innerHTML = `<div class="card slim"><h3>${ic('home')} Today — ${dmy(todayISO())}<span class="sp"></span><a href="#/today" class="small">Appointments →</a></h3></div>
      <div class="kpis">
        <div class="kpi"><b>${tot}</b><span>On today's list</span></div>
        <div class="kpi"><b>${n('')}</b><span>Booked, not arrived</span></div>
        <div class="kpi"><b>${n('waiting')}</b><span>Waiting</span></div>
        <div class="kpi"><b>${n('in')}</b><span>With the doctor</span></div>
        <div class="kpi"><b>${n('done')}</b><span>Done</span></div>
        <div class="kpi${n('noshow') ? ' bad' : ''}"><b>${n('noshow')}</b><span>No-show</span></div>
        <div class="kpi"><b>${d.month.visits}</b><span>Visits this month</span></div>
        <div class="kpi"><b>${Math.round(d.month.income || 0).toLocaleString()}</b><span>Fees this month (thousand)</span></div>
      </div>
      ${usbOld || !usb.path ? `<div class="card hnote">${ic('usb')} ${!usb.path ? 'No USB backup is set. A weekly copy on a flash drive protects the files if this PC fails.' : usb.present ? 'The last copy on the USB flash drive is more than a week old.' : 'The USB flash drive for the backup is not plugged in.'}
        <button class="small" id="hUsb">${usb.path ? 'Copy to the USB now' : 'Set it up'}</button></div>` : ''}
      <div class="sgrid">
        <div class="card"><h3>${ic('clip')} New result sheets <span class="cnt">${d.new_files.length}</span></h3>
          ${d.new_files.length ? d.new_files.map(f => `<div class="hrow">${avatar(f.name)}<a href="#/p/${f.patient_id}" class="ar">${esc(f.name)}</a><span class="muted small">${f.n} sheet${f.n > 1 ? 's' : ''} · ${dmy(f.t)}</span></div>`).join('') : '<div class="muted small">None waiting.</div>'}</div>
        <div class="card"><h3>${ic('alert')} Follow-up overdue <span class="cnt">${d.overdue.length}</span></h3>
          <div class="small muted" style="margin-bottom:4px">The follow-up date has passed, no visit and no appointment since.</div>
          ${d.overdue.length ? d.overdue.map(r => `<div class="hrow">${avatar(r.name)}<a href="#/p/${r.patient_id}" class="ar">${esc(r.name)}</a>
            <span class="muted small">due ${dmy(r.follow_up)} · ${esc((r.diagnosis || '').split('\n')[0].slice(0, 40))}</span>
            ${r.phone ? `<a class="small" href="tel:${esc(r.phone)}">${esc(r.phone)}</a> <button class="small wa" data-wa="${esc(r.phone)}" data-n="${esc(r.name)}">${ic('wa')}</button>` : ''}
            <button class="small" data-book="${r.patient_id}" data-n="${esc(r.name)}" data-ph="${esc(r.phone || '')}">Book</button></div>`).join('') : '<div class="muted small">Nobody overdue. 🎉</div>'}</div>
      </div>`;
    const hu = $('#hUsb'); if (hu) hu.onclick = usbDialog;
    v.onclick = async e => {
      const w = e.target.closest('[data-wa]');
      if (w) { const num = waNumber(w.dataset.wa); if (!num) return toast('No valid phone', true); window.open('https://wa.me/' + num + '?text=' + encodeURIComponent(`مرحباً ${w.dataset.n}، موعد مراجعتكم في العيادة قد حان. يرجى الاتصال بنا لتحديد موعد.`), '_blank'); return; }
      const bk = e.target.closest('[data-book]');
      if (bk) {
        const ask = prompt('Book on which date? (day/month/year)', dmy(addDays(todayISO(), 1))); if (!ask) return;
        const m = ask.trim().replace(/[٠-٩]/g, c => '٠١٢٣٤٥٦٧٨٩'.indexOf(c)).match(/^(?:(\d{1,2})\D(\d{1,2})\D(\d{4})|(\d{4})\D(\d{1,2})\D(\d{1,2}))$/), z = n => String(n).padStart(2, '0');
        if (!m) return toast('Write the date as 25/12/2026', true);
        const d0 = m[1] ? `${m[3]}-${z(m[2])}-${z(m[1])}` : `${m[4]}-${z(m[5])}-${z(m[6])}`;
        if (d0 < todayISO() && !confirm('This date has passed. Book it anyway?')) return;
        try { await api('POST', '/api/appt', { date: d0, patient_id: +bk.dataset.book, name: bk.dataset.n, phone: bk.dataset.ph }); toast('Booked for ' + dmy(d0)); viewHome(v); } catch (er) { toast(er.message, true); }
      }
    };
  }

  async function usbDialog() {
    let h = {}; try { h = await api('GET', '/api/health'); } catch (e) { }
    const u = h.usb || {};
    const close = modal(`<h2>${ic('usb')} Backup on a USB flash drive<span class="sp"></span><button data-close>✕</button></h2>
      <p class="small">Plug the flash drive in, write its folder (for example <b dir="ltr">E:\\ClinicBackup</b>) and press Copy. Afterwards the program copies the database there with every backup, whenever the flash drive is plugged in, and reminds you if the last copy is older than a week.</p>
      <label>Folder on the flash drive<input id="usbP" dir="ltr" data-lang="en" value="${esc(u.path || '')}" placeholder="E:\\ClinicBackup"></label>
      <div class="small muted" style="margin:6px 0">${u.path ? (u.present ? 'Plugged in · last copy: ' + (u.last || 'none yet') : 'Not plugged in now') : 'Not set'}</div>
      <div class="actions"><button class="primary" id="usbGo">Copy now</button>${u.path ? '<button id="usbOff">Stop using a USB</button>' : ''}</div>`);
    $('#usbGo').onclick = async () => {
      const p = $('#usbP').value.trim(); if (!p) return toast('Write the folder', true);
      const b = $('#usbGo'); b.disabled = true; b.textContent = 'Copying…';
      try { const r = await api('POST', '/api/backup2', { path: p }); toast('Copied · ' + (r.usb.last || '')); close(); } catch (e) { toast(e.message, true); b.disabled = false; b.textContent = 'Copy now'; }
    };
    const off = $('#usbOff'); if (off) off.onclick = async () => { await api('POST', '/api/backup2', { path: '' }); toast('USB backup off'); close(); };
  }
  window.usbDialog = usbDialog;

  async function viewFind(v, q) {
    const labs = (typeof L !== 'undefined' && L && L.lab_tests ? L.lab_tests : []).map(t => [t.code, t.name]).filter(x => x[0]);
    v.innerHTML = `<div class="card"><h3>${ic('search')} Find patients across all files</h3>
      <div class="small muted" style="margin-bottom:8px">Fill one or more boxes — the patients must match all of them. Examples: the drug <b>warfarin</b>; the diagnosis <b>heart failure</b>; <b>HbA1c &gt; 9</b> (latest result).</div>
      <div class="row findrow">
        <label class="grow">Diagnosis / complaint / plan / chronic disease<input id="fT" data-lang="en" dir="auto" value="${esc(q.text || '')}"></label>
        <label class="grow">Medicine<input id="fD" data-lang="en" value="${esc(q.drug || '')}"></label></div>
      <div class="row findrow">
        <label>Latest lab result<select id="fL"><option value="">—</option>${labs.map(([c, nm]) => `<option value="${esc(c)}"${q.lab === c ? ' selected' : ''}>${esc(nm || c)}</option>`).join('')}</select></label>
        <label>is<select id="fO">${['>', '>=', '<', '<=', '='].map(o => `<option${(q.op || '>') === o ? ' selected' : ''}>${o}</option>`).join('')}</select></label>
        <label>value<input id="fV" inputmode="decimal" data-lang="en" style="width:90px" value="${esc(q.val || '')}"></label>
        <label>from<input type="date" id="fF" value="${esc(q.from || '')}"></label><label>to<input type="date" id="fTo" value="${esc(q.to || '')}"></label>
        <button class="primary" id="fGo">${ic('search')} Find</button></div></div>
      <div id="fRes"></div>`;
    const go = () => {
      const p = new URLSearchParams({ text: $('#fT').value.trim(), drug: $('#fD').value.trim(), lab: $('#fL').value, op: $('#fO').value, val: $('#fV').value.trim(), from: $('#fF').value, to: $('#fTo').value });
      [...p.keys()].forEach(k => { if (!p.get(k)) p.delete(k); });
      history.replaceState(null, '', '#/find?' + p.toString()); run(p);
    };
    const run = async p => {
      if (!p.get('text') && !p.get('drug') && !(p.get('lab') && p.get('val'))) return;
      $('#fRes').innerHTML = '<div class="card muted">Searching…</div>';
      const my = run.n = (run.n || 0) + 1; let rs;
      try { rs = await api('GET', '/api/find?' + p.toString(), null, 120); } catch (e) { if ($('#fRes') && my === run.n) $('#fRes').innerHTML = '<div class="card">' + esc(e.message) + '</div>'; return; }
      if (!$('#fRes') || my !== run.n) return;
      $('#fRes').innerHTML = `<div class="card"><h3>${rs.length} patient${rs.length === 1 ? '' : 's'}${rs.length >= 500 ? ' (first 500)' : ''}</h3>
        ${rs.length ? `<table class="t"><thead><tr><th>Patient</th><th>Age</th><th>Phone</th><th>Last visit</th><th>Why</th></tr></thead><tbody>
        ${rs.map(r => `<tr><td>${avatar(r.name)}<a href="#/p/${r.id}" class="ar">${esc(r.name)}</a></td><td>${r.age != null ? r.age : ''}</td><td dir="ltr">${esc(r.phone || '')}</td><td>${r.last_visit ? dmy(r.last_visit) : ''}</td><td class="small">${r.why.map(esc).join('<br>')}</td></tr>`).join('')}</tbody></table>` : '<div class="muted small">No patient matches.</div>'}</div>`;
    };
    $('#fGo').onclick = go;
    $$('#fT,#fD,#fV').forEach(i => i.addEventListener('keydown', e => { if (e.key === 'Enter') go(); }));
    run(new URLSearchParams(q));
  }

  /* ---------- patient page: icons (7), the name kept in view (5), compare (14), dictation (15), medicine card (16) */
  const NAVIC = { visit: 'steth', hist: 'history', files: 'clip', wt: 'scale', fam: 'family', toCalc: 'calc', pSum: 'note', pRep: 'report', pRef: 'send', pSick: 'bed' };
  function patientExtras() {
    const nav = $('.ptnav');
    if (nav && !nav.dataset.ic) {
      nav.dataset.ic = 1;
      $$('button', nav).forEach(b => { const k = b.dataset.pt || b.id, n = NAVIC[k], e = b.querySelector('.pte'); if (n && e) e.innerHTML = ic(n); });
      if (!$('#pCard')) {
        const sick = $('#pSick');
        if (sick) { const c = document.createElement('button'); c.id = 'pCard'; c.title = 'Medicine card for the patient (Arabic, large print)'; c.innerHTML = `<i class="pte">${ic('pill')}</i><span>Med card</span>`; c.onclick = medCard; sick.after(c); }
      }
    }
    const phd = $('.phd');
    if (phd && !phd.dataset.mini && (typeof P !== 'undefined' && P) && P.patient) {
      phd.dataset.mini = 1;
      let bar = $('#pmini'); if (!bar) { bar = document.createElement('div'); bar.id = 'pmini'; document.body.appendChild(bar); }
      const p = P.patient, al = (p.allergies || '').split('\n').map(s => s.trim()).filter(Boolean);
      bar.innerHTML = `${avatar(p.name)}<b class="ar">${esc(p.name)}</b>${p.age != null ? `<span>${p.age} y</span>` : ''}${p.gender ? `<span>${p.gender === 'F' ? '♀' : '♂'}</span>` : ''}
        ${al.length ? `<span class="mal">⚠️ ${al.map(esc).join(', ')}</span>` : '<span class="mok">No known allergies</span>'}`;
      bar.onclick = () => scrollTo({ top: 0, behavior: 'smooth' });
      const io = new IntersectionObserver(es => es.forEach(en => bar.classList.toggle('on', !en.isIntersecting && !!document.querySelector('.phd'))), { rootMargin: '-60px 0px 0px 0px' });
      io.observe(phd);
    }
    const vl = $('#vlist');
    if (vl && !$('#cmpBtn') && (typeof P !== 'undefined' && P) && P.visits && P.visits.length > 1) {
      const h3 = vl.closest('.card').querySelector('h3');
      const b = document.createElement('button'); b.id = 'cmpBtn'; b.className = 'small'; b.innerHTML = ic('compare') + ' Compare two visits'; b.onclick = compareDialog;
      h3.querySelector('.sp') ? h3.querySelector('.sp').after(b) : h3.appendChild(b);
    }
    if ((window.webkitSpeechRecognition || window.SpeechRecognition) && !PH) {
      $$('#vedit .sv textarea[data-k]').forEach(ta => {
        if (ta.dataset.mic) return; ta.dataset.mic = 1;
        const m = document.createElement('button'); m.type = 'button'; m.className = 'micb'; m.title = 'Dictate (speak — the text is added here)'; m.innerHTML = ic('mic');
        m.onclick = () => dictate(ta, m); ta.parentNode.style.position = 'relative'; ta.parentNode.appendChild(m);
      });
    }
  }
  function clearMini() { if (!$('.phd')) { const b = $('#pmini'); if (b) b.classList.remove('on'); } }

  let REC = null;
  function dictate(ta, btn) {
    if (REC) { REC.stop(); return; }
    const S = window.SpeechRecognition || window.webkitSpeechRecognition, r = new S();
    r.lang = DSP().dictLang || 'en-US'; r.continuous = true; r.interimResults = false;
    r.onresult = e => {
      if (!ta.isConnected) { r.stop(); return; }          // the visit was left: nothing is written in the next patient's
      let t = ''; for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) t += e.results[i][0].transcript;
      if (!t) return;
      const s0 = ta.value; ta.value = s0 + (s0 && !/\s$/.test(s0) ? ' ' : '') + t.trim();
      ta.dispatchEvent(new Event('input', { bubbles: true }));
    };
    r.onend = () => { REC = null; btn.classList.remove('rec'); };
    r.onerror = e => { toast(e.error === 'not-allowed' ? 'Allow the microphone for this page' : e.error === 'network' ? 'Dictation needs internet' : 'Dictation: ' + e.error, true); };
    REC = r; btn.classList.add('rec'); r.start();
    toast((r.lang.startsWith('ar') ? 'Arabic' : 'English') + ' dictation — speak, press the microphone again to stop. Right-click the microphone to change the language.');
  }
  document.addEventListener('contextmenu', e => {
    const m = e.target.closest('.micb'); if (!m) return; e.preventDefault();
    const nl = (DSP().dictLang || 'en-US') === 'en-US' ? 'ar-IQ' : 'en-US'; setDsp('dictLang', nl); toast('Dictation language: ' + (nl === 'ar-IQ' ? 'Arabic (Iraq)' : 'English'));
  }, true);

  function compareDialog() {
    const vs = P.visits.slice().sort((a, b) => (b.date || '').localeCompare(a.date || ''));
    const opt = sel => vs.map((x, i) => `<option value="${x.id}"${i === sel ? ' selected' : ''}>${dmy(x.date)}${x.diagnosis ? ' — ' + esc(x.diagnosis.split('\n')[0].slice(0, 40)) : ''}</option>`).join('');
    const close = modal(`<h2>${ic('compare')} Compare two visits<span class="sp"></span><button data-close>✕</button></h2>
      <div class="row"><label class="grow">Earlier<select id="cA">${opt(Math.min(1, vs.length - 1))}</select></label><label class="grow">Later<select id="cB">${opt(0)}</select></label></div>
      <div id="cOut" style="max-height:62vh;overflow:auto;margin-top:8px"></div>`);
    $('#mbox').classList.add('wide-labs');
    const draw = () => {
      const A = vs.find(x => x.id === +$('#cA').value), B = vs.find(x => x.id === +$('#cB').value);
      const medName = m => (typeof m === 'string' ? m : (m && (m.line || m.name)) || '').trim();
      const key = m => medName(m).toLowerCase().split(/\s+/).slice(0, 2).join(' ');
      const ma = (A.meds || []).map(medName).filter(Boolean), mb = (B.meds || []).map(medName).filter(Boolean);
      const ka = new Set(ma.map(key)), kb = new Set(mb.map(key));
      const vit = x => [x.bp_sys ? `BP ${x.bp_sys}/${x.bp_dia || ''}` : '', x.hr ? `HR ${x.hr}` : '', x.weight ? `${x.weight} kg` : '', x.rbs ? `RBS ${x.rbs}` : '', x.spo2 ? `SpO₂ ${x.spo2}` : ''].filter(Boolean).join(' · ');
      const labsOn = d => (P.labs || []).filter(l => l.date === d).map(l => `${l.name || l.code} ${l.value != null ? fnum(l.value, 2) : (l.text || '')}`).join(' · ');
      const row = (t, a, b) => `<tr><th>${t}</th><td>${a || '<span class="muted">—</span>'}</td><td>${b || '<span class="muted">—</span>'}</td></tr>`;
      $('#cOut').innerHTML = `<table class="t cmp"><thead><tr><th></th><th>${dmy(A.date)}</th><th>${dmy(B.date)}</th></tr></thead><tbody>
        ${row('Vitals', esc(vit(A)), esc(vit(B)))}
        ${['complaint', 'exam', 'diagnosis', 'plan'].map(k => row(k[0].toUpperCase() + k.slice(1), esc(A[k] || '').replace(/\n/g, '<br>'), esc(B[k] || '').replace(/\n/g, '<br>'))).join('')}
        ${row('Medicines', ma.map(m => `<div class="${kb.has(key(m)) ? '' : 'cmp-out'}">${esc(m)}</div>`).join(''), mb.map(m => `<div class="${ka.has(key(m)) ? '' : 'cmp-in'}">${esc(m)}</div>`).join(''))}
        ${row('Labs that day', esc(labsOn(A.date)), esc(labsOn(B.date)))}
        </tbody></table><div class="small muted"><span class="cmp-out">struck</span> = stopped later · <span class="cmp-in">green</span> = new in the later visit</div>`;
    };
    $('#cA').onchange = draw; $('#cB').onchange = draw; draw();
  }

  // the medicine card: each medicine with when to take it, in Arabic, large print
  function medCard() {
    const x = curVisit(), meds = currentMeds();
    if (!meds.length) return toast('No medicines in this visit', true);
    const when = m => {
      const t = m.replace(/\s+/g, ' ');
      const three = /ثلاث|3\s*مرات|1\s*\*\s*3|tds|tid/i.test(t), two = /مرتين|2\s*مرة|1\s*\*\s*2|bid|bd\b/i.test(t);
      const am = three || two || /صباح|الفطور|فطور/.test(t), noon = three || /ظهر|الغداء|غداء/.test(t), pm = three || two || /مساء|ليل|العشاء|عشاء|نوم/.test(t);
      const once = /مرة|يومي|daily|od\b/i.test(t) && !am && !pm && !noon;
      return { am: am || once, noon, pm };
    };
    const rows = meds.map(m => {
      const w = when(m), parts = m.split(/\s{2,}/), name = parts[0], how = parts.slice(1).join(' ');
      const meal = /قبل/.test(m) ? 'قبل الأكل' : /بعد/.test(m) ? 'بعد الأكل' : '';
      return `<tr><td class="mn" dir="ltr">${esc(name)}</td><td class="mh" dir="rtl">${esc(how)}${meal && !how.includes(meal) ? ' — ' + meal : ''}</td>
        <td class="mc">${w.am ? '✔' : ''}</td><td class="mc">${w.noon ? '✔' : ''}</td><td class="mc">${w.pm ? '✔' : ''}</td></tr>`;
    }).join('');
    printDoc(x.date, `<style>.mcard{width:100%;border-collapse:collapse;font-size:13pt}.mcard td,.mcard th{border:1px solid #555;padding:4px 5px;vertical-align:middle}
      .mcard th{background:#eee;font-weight:700}.mcard .mc{text-align:center;width:13mm;font-size:15pt}.mcard .mn{font-weight:700}</style>
      <div class="ar" style="text-align:center;font-weight:700;font-size:15pt;margin-bottom:3mm">جدول الأدوية</div>
      <table class="mcard"><thead><tr><th>الدواء</th><th>طريقة الاستعمال</th><th>صباحاً</th><th>ظهراً</th><th>مساءً</th></tr></thead><tbody>${rows}</tbody></table>
      ${x.follow_up ? `<p class="ar" style="text-align:right;margin-top:4mm">موعد المراجعة: ${dmy(x.follow_up)}</p>` : ''}
      <p class="ar" style="text-align:right;font-size:10pt;color:#444;margin-top:2mm">علامة ✔ تقديرية من نص الوصفة — اتبع ما كتبه الطبيب.</p>`, {});
  }

  /* ---------- watching the page: the additions are put in whenever a page is drawn */
  let busy = false;
  const mo = new MutationObserver(() => {
    if (busy) return; busy = true;
    requestAnimationFrame(() => { busy = false; try { topButtons(); patientExtras(); clearMini(); } catch (e) { console.error(e); } });
  });
  const start = () => { const v = document.body; if (v) mo.observe(v, { childList: true, subtree: true }); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();

  /* ---------- 20: once a day, remind the doctor when the USB copy is old */
  setTimeout(async () => {
    if (!(typeof ME !== 'undefined' && ME) || ME.role !== 'doctor') return;
    const day = todayISO(); if (localStorageGet('usbNag') === day) return;
    try {
      const h = await api('GET', '/api/health'), u = h.usb || {};
      if (u.path && (!u.last || Date.now() - new Date(u.last.replace(' ', 'T')).getTime() > 7 * 864e5)) {
        localStorageSet('usbNag', day);
        toast(u.present ? '💾 The USB backup is older than a week — Home → Copy to the USB now' : '💾 Plug in the USB flash drive for the weekly backup');
      }
    } catch (e) { }
  }, 60000);
})();
