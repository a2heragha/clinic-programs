/* ============================================================ 2026-12-29: the windows of the program, for the phone and the PC
   The pages of app.js keep their tables: every field is saved exactly as before. This file only dresses them.
   · narrow screens (html.m, up to 900 px): each row of a table is a card; a touch opens the row itself as a window from below,
     with the same fields, one under the other. Bar of pages at the bottom, one round button for a new line.
   · wide screens: the bar of pages at the side, the head of the patient's file, the map of his teeth.
   app.js knows three things of it: tr.sheet (a row open as a window is not replaced or sorted), html.m, renderHome(). */
(function () {
  const H = document.documentElement, mq = matchMedia('(max-width:900px)');
  const isM = () => H.classList.contains('m');
  const setM = () => { H.classList.toggle('m', mq.matches); if (!mq.matches) closeRow(true); };
  (mq.addEventListener ? mq.addEventListener.bind(mq, 'change') : mq.addListener.bind(mq))(setM);
  const el = h => { const d = document.createElement('div'); d.innerHTML = h.trim(); return d.firstElementChild; };
  const v = (r, s) => { const i = $(s, r); return i ? String(i.value || '').trim() : ''; };
  const n0 = x => { const t = Number(cleanNum(x)); return isNaN(t) ? 0 : t; };

  /* ---------------------------------------------------------- icons (one line style, like the physicians' program) */
  const P = {
    home: '<path d="M3 11l9-8 9 8v10h-6v-6H9v6H3z"/>', cal: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    add: '<circle cx="10" cy="8" r="4"/><path d="M2 21c0-4 4-6 8-6s8 2 8 6M19 7v6M16 10h6"/>', debt: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20M6 15h5"/>',
    cash: '<circle cx="12" cy="12" r="9"/><path d="M12 7v10M15 9.500c-.5-1-1.600-1.500-3-1.500-1.700 0-3 .7-3 2s1.300 1.800 3 2 3 .8 3 2-1.300 2-3 2c-1.500 0-2.600-.6-3-1.600"/>',
    lab: '<path d="M9 3h6M10 3v6L4 19a1.500 1.500 0 0 0 1.300 2h13.400A1.500 1.500 0 0 0 20 19L14 9V3M7 15h10"/>', chart: '<path d="M4 20V4M4 20h16M8 16v-5M13 16V7M18 16v-8"/>',
    twin: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.900 4.900l2.100 2.100M17 17l2.100 2.100M2 12h3M19 12h3M4.900 19.100L7 17M17 7l2.100-2.100"/>',
    more: '<circle cx="5" cy="12" r="1.500"/><circle cx="12" cy="12" r="1.500"/><circle cx="19" cy="12" r="1.500"/>', phone: '<path d="M5 3h4l2 5-2.500 1.500a11 11 0 0 0 6 6L16 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 5a2 2 0 0 1 2-2z"/>',
    file: '<path d="M6 2h8l5 5v15H6zM14 2v5h5M9 13h7M9 17h5"/>', pen: '<path d="M4 20l1-5L16 4l4 4L9 19zM14 6l4 4"/>', note: '<path d="M4 4h16v11l-5 5H4zM15 20v-5h5M8 9h8M8 13h4"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14"/>', key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3M14 9l2 2"/>', copy: '<rect x="8" y="3" width="8" height="4" rx="1"/><path d="M8 5H5v16h14V5h-3"/>',
    rx: '<path d="M6 20V4h5a4 4 0 0 1 0 8H6M10 12l9 9M19 13l-8 8"/>', tooth: '<path d="M12 6C10 5 8.500 4 7 4 4 4 3 6.500 3.500 9.500c.4 2.500 1.300 3.500 1.700 6 .4 2.500.8 5 2.300 5 2 0 1.600-5.500 4.500-5.500s2.500 5.500 4.500 5.500c1.500 0 1.900-2.500 2.300-5 .4-2.500 1.300-3.500 1.700-6C21 6.500 20 4 17 4c-1.500 0-3 1-5 2z"/>',
    xray: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M12 6v12M8 9c2-1 6-1 8 0M8 13c2-1 6-1 8 0"/>', user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>', off: '<path d="M12 3v9M6 6.500a8 8 0 1 0 12 0"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.7.300-1 .8-1 1.700M12 17h.01"/>', sync: '<path d="M20 11a8 8 0 0 0-14-4L4 9M4 4v5h5M4 13a8 8 0 0 0 14 4l2-2M20 20v-5h-5"/>', plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
  };
  const ic = k => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${P[k] || ''}</svg>`;
  $('#closeBtn').insertAdjacentHTML('afterbegin', ic('off'));
  $$('#nav [data-i]').forEach(b => b.insertAdjacentHTML('afterbegin', ic(b.dataset.i)));

  /* ---------------------------------------------------------- a window from below (phone) / in the middle (PC) */
  let WIN = null;
  function win(html, cls) {
    if (WIN) WIN.off();
    const o = el(`<div class="win ${cls || ''}"><div class="winb" role="dialog"><button class="winx" aria-label="إغلاق">${ic('x')}</button>${html}</div></div>`);
    document.body.appendChild(o);
    const off = stay => { if (WIN !== w) return; WIN = null; o.remove(); if (stay !== true && history.state && history.state.win) history.back(); };      // stay: another page opens now
    const w = WIN = { o, off }; push();
    o.addEventListener('mousedown', e => { if (e.target === o) off(); }); $('.winx', o).onclick = () => off();
    return w;
  }
  // the phone's Back button closes what is open, and does not leave the page
  const push = () => { if (!(history.state && history.state.win)) history.pushState({ win: 1 }, ''); };
  addEventListener('popstate', () => { if (WIN) { const w = WIN; WIN = null; w.o.remove(); } closeRow(true); });

  /* ---------------------------------------------------------- the bar at the bottom of the phone */
  const bar = el(`<nav id="tabs"><button data-go="#/home">${ic('home')}<span>الرئيسية</span></button><button data-go="#/today">${ic('cal')}<span>المواعيد</span></button>
    <button data-go="#/new" class="mid" aria-label="مريض جديد">${ic('add')}<span>مريض</span></button><button data-go="#/debts">${ic('debt')}<span>الديون</span></button><button id="tMore">${ic('more')}<span>المزيد</span></button></nav>`);
  document.body.appendChild(bar);
  const goTo = h => { if (location.hash === h) route(); else location.hash = h; };
  $$('[data-go]', bar).forEach(b => b.onclick = () => goTo(b.dataset.go));
  $('#tMore').onclick = () => {
    const dup = $('#dupBadge'), n = dup && !dup.classList.contains('hidden') ? dup.textContent : '';
    const it = [['cash', 'المصاريف', '#/expenses'], ['lab', 'المختبرات', '#/labs'], ['chart', 'التقرير', '#/report'], ['twin', 'التكرار' + (n ? ` <i>${esc(n)}</i>` : ''), '#/review'], ['gear', 'الإعدادات', '#/settings'], ['help', 'شرح الصفحة', 'help'], ['sync', 'مزامنة الآن', 'sync']];
    if (!$('#userBtn').classList.contains('hidden')) it.push(['user', 'تغيير المستخدم', 'user']);
    if (!$('#closeBtn').classList.contains('hidden')) it.push(['off', 'إغلاق البرنامج', 'close']);
    const w = win(`<h3>المزيد</h3><div class="moreg">${it.map(([i, l, g]) => `<button data-g="${g}">${ic(i)}<span>${l}</span></button>`).join('')}</div><div class="mver">${esc(($('#verTag') || {}).textContent || '')}</div>`);
    $$('[data-g]', w.o).forEach(b => b.onclick = () => {
      const g = b.dataset.g; w.off(g[0] === '#');
      setTimeout(() => { if (g[0] === '#') goTo(g); else if (g === 'sync') cloudNow(true); else $({ help: '#helpBtn', user: '#userBtn', close: '#closeBtn' }[g]).click(); }, 60);
    });
  };
  const here = () => {
    const h = location.hash || '#/today', k = h.startsWith('#/p/') || h.startsWith('#/rx/') ? '' : '#/' + ((h.match(/^#\/([a-z]+)/) || [])[1] || 'today');
    $$('#nav [data-go], #tabs [data-go]').forEach(b => b.classList.toggle('on', b.dataset.go === k));
    $('#tMore').classList.toggle('on', ['#/expenses', '#/labs', '#/report', '#/review', '#/settings'].includes(k));
  };
  addEventListener('hashchange', here); here();

  /* ============================================================ the tables as cards */
  const wide = 'name item patient details note area'.split(' ');
  const KEYS = { appts: 'a', works: 'w', exps: 'e', labs: 'l' };
  const NEWT = { appts: 'موعد', works: 'عمل', exps: 'مصروف', labs: 'عمل مختبر' };
  const chip = d => { const s = d && docStyle(d); return s ? `<span class="dchip" style="background:${s.bg};color:${s.fg}">${esc(s.label)}</span>` : ''; };
  const bits = a => a.filter(Boolean).join('<i class="dot">·</i>');
  const CARD = {
    appts(tr) {
      const a = tr._a, t = a.time, st = stOf(a.status), nm = v(tr, '[data-a=name]'), ph = v(tr, '[data-a=phone]'), ds = docStyle(a.doctor), ag = ageFrom(a.age, a.date);
      return `<div class="mc mca${st ? ' st-' + st : ''}" style="--c:${ds ? ds.fg : '#94a3b8'}"><div class="mt"><b dir="ltr">${t ? t12(t) : '—'}</b>${prayerAt(t) ? '<small>🕌</small>' : ''}</div>
        <div class="mb"><b dir="auto">${esc(nm || 'بلا اسم')}</b><div class="ms">${bits([chip(a.doctor), esc(v(tr, '[data-a=work]')), ag ? esc(ag) + ' سنة' : '', esc(v(tr, '[data-a=area]'))])}</div>${v(tr, '[data-a=note]') ? `<div class="mn" dir="auto">${esc(v(tr, '[data-a=note]'))}</div>` : ''}</div>
        <div class="mx">${ph ? `<button data-do="ph" aria-label="اتصال">${ic('phone')}</button>` : ''}<button data-do="file" aria-label="${a.patient_id ? 'فتح الملف' : 'ملف جديد'}" class="${a.patient_id ? '' : 'nf'}">${ic(a.patient_id ? 'file' : 'add')}</button></div>
        <div class="mst">${APPT_ST.map(([k, l]) => `<button data-do="st" data-s="${k}" class="${st === k ? 'on' : ''}">${l}</button>`).join('')}</div></div>`;
    },
    works(tr) {
      const w = tr._w, ty = v(tr, '[data-w=work_type]'), to = v(tr, '[data-w=tooth]'), d = v(tr, '[data-w=date]'), pr = w.legacy ? '' : v(tr, '[data-w=price_final]') || v(tr, '[data-w=price_orig]'), pd = w.legacy ? '' : v(tr, '[data-w=paid]');
      const rest = n0(pr) - n0(pd), plan = w.status === 'plan';
      return `<div class="mc mcw ${wtClass(ty)}${plan ? ' plan' : ''}">${to ? `<span class="tth" dir="ltr">${esc(to)}</span>` : `<span class="tth no">${ic('tooth')}</span>`}
        <div class="mb"><b><bdi>${esc(ty || '—')}</bdi></b><div class="ms">${bits([d ? fmtDMY(d) : '', chip(v(tr, '[data-w=doctor]')), plan ? '<span class="dchip pl">مخطط</span>' : '', w.legacy ? '<span class="dchip">أرشيف</span>' : ''])}</div>${v(tr, '[data-w=details]') ? `<div class="mn" dir="auto">${esc(v(tr, '[data-w=details]'))}</div>` : ''}</div>
        <div class="mm">${w.legacy ? `<small>${esc(w.legacy_cost || '')}</small>` : pr ? `<b>${money(n0(pr))}</b>${plan ? '' : rest > 0 ? `<small class="owe">باقٍ ${money(rest)}</small>` : '<small class="okk">مسدد</small>'}` : ''}</div></div>`;
    },
    exps(tr) { return bill(tr, 'e', v(tr, '[data-e=item]'), [v(tr, '[data-e=office]'), v(tr, '[data-e=doctor]') + (v(tr, '[data-e=source]') === 'pocket' ? ' (من جيبه)' : '')]); },
    labs(tr) { return bill(tr, 'l', v(tr, '[data-l=patient]') || v(tr, '[data-l=lab]'), [v(tr, '[data-l=work_type]'), v(tr, '[data-l=teeth]'), v(tr, '[data-l=patient]') ? v(tr, '[data-l=lab]') : ''], chip(v(tr, '[data-l=doctor]'))); },
  };
  function bill(tr, k, title, sub, ch) {
    const am = n0(v(tr, `[data-${k}=amount]`)), nt = v(tr, `[data-${k}=note]`);
    return `<div class="mc mcb"><div class="mb"><b dir="auto">${esc(title || '—')}</b><div class="ms">${bits([fmtDMY(v(tr, `[data-${k}=date]`)), ch, ...sub.map(esc)])}</div>${nt ? `<div class="mn" dir="auto">${esc(nt)}</div>` : ''}</div>
      <div class="mm"><b>${am ? money(am) : ''}</b>${tr._rem > 0 ? `<small class="owe">باقٍ ${money(tr._rem)}</small><button data-do="pay">تسديد</button>` : am ? '<small class="okk">مسدد</small>' : ''}</div></div>`;
  }
  function paint(tr) { const c = $('td.mcard', tr), t = tr.closest('table'); if (c && t && CARD[t.id]) c.innerHTML = CARD[t.id](tr); }
  function dressRow(tr, tb) {
    if (tr._ui) return; tr._ui = 1;
    if (tr._p) return;                                               // a prayer: one line, as it is
    const k = KEYS[tb.id], th = tb._th || (tb._th = $$('thead th', tb).map(x => x.textContent.trim()));
    Array.from(tr.children).forEach((td, i) => {
      const f = $(`[data-${k}]`, td), key = f ? f.dataset[k] : $('[data-th]', td) ? 'time' : $('.ap-st', td) || $('.status-btn', td) ? 'status' : $('.del', td) ? 'del' : td.classList.contains('exp-rem') ? 'rem' : td.classList.contains('num-col') ? 'num' : 'x';
      td.dataset.l = th[i] || ''; td.classList.add('f-' + key); if (wide.includes(key)) td.classList.add('f-w');
      if (td.classList.contains('num-col')) td.dataset.l = '';
    });
    const c = document.createElement('td'); c.className = 'mcard'; tr.appendChild(c); paint(tr);
    let t0; const soon = () => { clearTimeout(t0); t0 = setTimeout(() => paint(tr), 30); };
    tr.addEventListener('change', soon); tr.addEventListener('focusout', soon);
    new MutationObserver(soon).observe(tr, { attributes: true, attributeFilter: ['class'] });
    c.addEventListener('click', e => {
      const b = e.target.closest('[data-do]'); if (!b) return openRow(tr);
      const d = b.dataset.do;
      if (d === 'ph') phoneMenu(v(tr, '[data-a=phone]'), b);
      else if (d === 'file') { const a = $('.ap-link a', tr); if (a) location.hash = a.getAttribute('href'); }
      else if (d === 'st') { $(`.ap-st [data-st="${b.dataset.s}"]`, tr).click(); paint(tr); }
      else if (d === 'pay') $('.pay-rest', tr).click();
    });
  }

  /* ---------------------------------------------------------- a row open as a window */
  let ROW = null;
  function openRow(tr) {
    if (!tr || ROW === tr) return; closeRow(true);
    const tb = tr.closest('table'), isNew = tr.classList.contains('newrow'), locked = tr.classList.contains('locked');
    const h = document.createElement('td'); h.className = 'mhead';
    h.innerHTML = `<b>${isNew ? NEWT[tb.id] + ' جديد' : esc({ appts: v(tr, '[data-a=name]'), works: [v(tr, '[data-w=work_type]'), v(tr, '[data-w=tooth]')].join(' '), exps: v(tr, '[data-e=item]'), labs: v(tr, '[data-l=patient]') }[tb.id] || NEWT[tb.id])}</b>${locked ? `<button class="unl">${ic('key')} فتح للتعديل</button>` : ''}<button class="primary done">تم</button>`;
    tr.prepend(h); tr.classList.add('sheet'); H.classList.add('rowopen'); ROW = tr; push();
    if (!$('#rowbg')) { const g = document.createElement('div'); g.id = 'rowbg'; g.onclick = () => closeRow(); document.body.appendChild(g); }
    $('.done', h).onclick = () => { if (document.activeElement) document.activeElement.blur(); setTimeout(() => closeRow(), 40); };
    const u = $('.unl', h); if (u) u.onclick = () => { $('#keyBtn').click(); u.remove(); };
    if (tb.id === 'works' && !locked) teethPick(tr);
    tr.scrollTop = 0;
    if (isNew) { const f = $({ appts: '[data-a=name]', works: '[data-w=work_type]', exps: '[data-e=item]', labs: '[data-l=patient]' }[tb.id], tr); if (f) f.focus(); }
  }
  function closeRow(quiet) {
    if (!ROW) return; const tr = ROW; ROW = null;
    tr.classList.remove('sheet'); H.classList.remove('rowopen'); $$('td.mhead, td.mteeth', tr).forEach(x => x.remove()); const g = $('#rowbg'); if (g) g.remove();
    const c = $('#combo'); if (c) c.classList.add('hidden');
    paint(tr); const tb = tr.parentNode; if (tb && tr.closest('#appts')) { apptResort(tb); apptCount(); }
    if (!quiet && history.state && history.state.win) history.back();
  }
  // the tooth: touched on a map of the mouth, as the dentist sees it
  const TT = /\b(UR|UL|LR|LL)[\s\-_.]*[1-8A-E]([\s,.\-]*[1-8A-E])*(?![A-Z0-9])/g;
  const Q4 = [['UR', 1], ['UL', 0], ['LR', 1], ['LL', 0]];
  // "UR6", "LR 56", "LR 56 UL 12" → [LR5, LR6, UL1, UL2], and back
  function teethOf(s) { const o = []; (String(s || '').toUpperCase().match(TT) || []).forEach(x => { const m = x.replace(/[^A-Z0-9]/g, ''); for (const c of m.slice(2)) o.push(m.slice(0, 2) + c); }); return o; }
  function teethPick(tr) {
    const f = $('[data-w=tooth]', tr), td = f.closest('td'); let milk = /[A-E]$/i.test(f.value);
    const m = document.createElement('td'); m.className = 'mteeth'; td.after(m);
    const draw = () => {
      const nm = milk ? 'ABCDE'.split('') : '12345678'.split(''), cur = teethOf(f.value);
      m.innerHTML = `<div class="tq" dir="ltr">${Q4.map(([q, rev]) => `<div><small>${q}</small>${(rev ? nm.slice().reverse() : nm).map(x => `<button data-t="${q + x}" class="${cur.includes(q + x) ? 'on' : ''}">${x}</button>`).join('')}</div>`).join('')}</div><button class="small mk">${milk ? 'أسنان دائمة' : 'أسنان لبنية'}</button>`;
      $$('[data-t]', m).forEach(b => b.onclick = () => {
        let t = teethOf(f.value); const k = b.dataset.t, rest = f.value.toUpperCase().replace(TT, '').replace(/\s+/g, ' ').trim();
        t = t.includes(k) ? t.filter(x => x !== k) : t.concat(k);
        const g = Q4.map(([q]) => [q, t.filter(x => x.startsWith(q)).map(x => x[2]).sort().join('')]).filter(x => x[1]);
        f.value = (g.length === 1 && g[0][1].length === 1 ? g[0].join('') : g.map(x => x.join(' ')).join('  ')) + (rest ? ' ' + rest : '');
        f.dispatchEvent(new Event('input', { bubbles: true })); f.dispatchEvent(new Event('change', { bubbles: true })); $$('[data-t]', m).forEach(x => x.classList.toggle('on', t.includes(x.dataset.t))); });
      $('.mk', m).onclick = () => { milk = !milk; draw(); };
    };
    draw();
  }

  /* ---------------------------------------------------------- the round button: a new line */
  const fab = el(`<button id="fab" class="hidden">${ic('plus')}<span></span></button>`); document.body.appendChild(fab);
  fab.onclick = () => openRow($('table.mt tr.newrow'));

  /* ============================================================ the pages, dressed after app.js drew them */
  function dress() {
    const t = $('table.grid', view), ok = t && KEYS[t.id];
    if (ok) {
      if (!t.classList.contains('mt')) { t.classList.add('mt'); const tb = $('tbody', t); $$('tr', tb).forEach(r => dressRow(r, t)); new MutationObserver(() => $$('tr', tb).forEach(r => dressRow(r, t))).observe(tb, { childList: true }); }
      $('span', fab).textContent = NEWT[t.id];
    }
    fab.classList.toggle('hidden', !ok);
    if ($('#appts') && !$('.days', view)) days();
    if ($('#works') && !$('.hero', view)) hero();
    if ($('.settings', view) && !$('.stabs', view)) setTabs();
    $$('table.list', view).forEach(lt => {
      if (lt._ui || lt.closest('.settings') || lt.closest('.side')) return; lt._ui = 1;
      const hr = $$('thead tr', lt).pop(); if (!hr) return; const h = $$('th', hr).map(x => x.textContent.trim());
      lt.classList.add('lc'); $$('tbody tr', lt).forEach(r => Array.from(r.children).forEach((d, i) => { d.dataset.l = h[i] || ''; }));
    });
    if (location.hash.startsWith('#/debts')) debts();
    const w = $('.wtabs'); if (!w && $('#works')) tabs();
  }
  new MutationObserver(dress).observe(view, { childList: true });

  /* ---------------------------------------------------------- appointments: a week to touch */
  const DN = ['الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'];
  const iso = d => { const x = new Date(d); x.setMinutes(x.getMinutes() - x.getTimezoneOffset()); return x.toISOString().slice(0, 10); };
  const plus = (s, n) => { const d = new Date(s + 'T00:00'); d.setDate(d.getDate() + n); return iso(d); };
  // under each day: how many patients it has, nothing when it has none
  const many = n => !n ? '' : n === 1 ? 'موعد واحد' : n === 2 ? 'موعدان' : n + (n < 11 ? ' مواعيد' : ' موعداً');
  async function dayCounts(b) {
    const l = $$('[data-d]', b).map(x => x.dataset.d); let r; try { r = await api('GET', `/api/appt_counts?from=${l[0]}&to=${l[l.length - 1]}`); } catch (e) { return; }
    $$('[data-d]', b).forEach(x => { if (!x._live) $('.cn', x).textContent = many(r[x.dataset.d]); });
  }
  const count0 = apptCount;
  apptCount = function () {              // the open day follows what is written in the table
    count0(); const on = $('.days .on', view); if (!on || !$('#appts')) return;
    on._live = 1; $('.cn', on).textContent = many($$('#appts tbody tr').filter(t => t._a && t._a.id && t._a.status !== 'cancelled').length);
  };
  function days() {
    const cur = $('#dSel').value, c = $('#dSel').closest('.card'), t = todayISO();
    const from = plus(cur, cur >= t && cur <= plus(t, 5) ? (new Date(t + 'T00:00') - new Date(cur + 'T00:00')) / 864e5 : -3), b = document.createElement('div'); b.className = 'days no-print';
    b.innerHTML = Array.from({ length: 7 }, (_, i) => plus(from, i)).map(d => { const x = new Date(d + 'T00:00'); return `<button data-d="${d}" class="${d === cur ? 'on' : ''}${d === t ? ' td' : ''}"><small>${d === t ? 'اليوم' : DN[x.getDay()]}</small><b dir="ltr">${x.getDate()}/${x.getMonth() + 1}</b><small class="cn"></small></button>`; }).join('');
    dayCounts(b); c.prepend(b); $$('[data-d]', b).forEach(x => x.onclick = () => { location.hash = '#/today?date=' + x.dataset.d; });
    const on = $('.on', b); if (on && b.scrollWidth > b.clientWidth) b.scrollLeft = on.offsetLeft - b.clientWidth / 2 + 30;
  }

  /* ============================================================ the patient's file */
  const hue = s => { let h = 0; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
  const ava = s => `<span class="ava" style="--h:${hue(s)}">${esc((String(s || '؟').trim()[0]) || '؟')}</span>`;
  function hero() {
    const pc = $('.pcard', view), h = document.createElement('section'); h.className = 'hero';
    h.innerHTML = '<div class="h1"></div><div class="hacts"></div><div class="htot"></div><div class="hfam"></div>';
    pc.before(h);
    const ac = $('.hacts', h), LB = { rxBtn: ['rx', 'وصفة'], exBtn: ['tooth', 'تعليمات القلع'], pnBtn: ['note', 'ملاحظة خاصة'], copyNA: ['copy', 'نسخ الاسم'], xrayBtn: ['xray', ''], keyBtn: ['key', 'قفل القديم'], delPat: ['trash', 'حذف'] };
    ac.appendChild(el(`<button id="hAp" class="hb">${ic('cal')}<span>موعد</span></button>`)).onclick = book;
    ac.appendChild(el(`<button id="hEd" class="hb">${ic('pen')}<span>البيانات</span></button>`)).onclick = () => { if (isM()) tab('data'); else { pc.classList.toggle('shut'); } };
    Object.keys(LB).forEach(id => { const b = $('#' + id, pc); if (!b) return; b.classList.add('hb', 'moved'); b.dataset.lb = LB[id][1]; const w = document.createElement('span'); w.className = 'hw'; w.innerHTML = ic(LB[id][0]); w.appendChild(b); ac.appendChild(w); });
    const fl = $('#famLine'), lk = $('#linker'); if (fl) $('.hfam', h).append(fl, lk);
    $('.htot', h).appendChild($('#totals'));
    const top = () => {
      const p = CUR && CUR.patient; if (!p || !h.isConnected) return; const a = ageOf(p.dob), x = [];
      if (a != null) x.push(a + ' سنة'); if (p.area) x.push(esc(p.area)); if (p.form_no) x.push('استمارة ' + esc(p.form_no));
      $('.h1', h).innerHTML = `${ava(p.name)}<div class="hn"><h2 dir="auto">${esc(p.name)}</h2><div class="ms">${bits(x)}</div></div>${p.phone ? `<button class="hph">${ic('phone')}<span dir="ltr">${esc(p.phone)}</span></button>` : ''}
        ${p.medical ? `<div class="hmed" dir="auto">⚠ ${esc(p.medical)}</div>` : ''}${p.p_factor ? `<span class="hpf ${Array.from(pc.classList).find(c => c.startsWith('pf-')) || ''}">P: ${esc(p.p_factor)}</span>` : ''}`;
      h.className = 'hero ' + (Array.from(pc.classList).find(c => c.startsWith('pf-')) || '');      // the ground takes the colour of the P factor
      const c = $('.hph', h); if (c) c.onclick = () => phoneMenu(p.phone, c);
    };
    top(); pc.addEventListener('change', () => setTimeout(top, 0));
    if (!pc.contains(document.activeElement)) pc.classList.add('shut');
    const map = document.createElement('section'); map.className = 'card tmap'; if (isM()) $('#works').closest('.card').before(map); else { map.classList.remove('card'); $('.htot', h).appendChild(map); } teethMap();
    const wt = $('#works tbody'); wt.addEventListener('change', () => setTimeout(teethMap, 60));
  }
  // the map of his teeth: the colour of the last work on each
  let ONLY = '';
  function teethMap() {
    const m = $('.tmap'); if (!m) return; const at = {};
    $$('#works tbody tr').forEach(tr => { if (tr.classList.contains('newrow')) return; const ty = v(tr, '[data-w=work_type]');
      teethOf(v(tr, '[data-w=tooth]')).forEach(k => (at[k] = at[k] || []).push([ty, tr._w && tr._w.status === 'plan'])); });
    const milk = Object.keys(at).some(k => /[A-E]$/.test(k));
    const row = (l, r, nm) => `<div>${nm.slice().reverse().map(x => one(l + x)).join('')}<i></i>${nm.map(x => one(r + x)).join('')}</div>`;
    const one = k => { const w = at[k]; return `<button data-k="${k}" class="${w ? wtClass(w[0][0]) + (w[0][1] ? ' plan' : '') : ''}${ONLY === k ? ' on' : ''}" title="${k}${w ? ' — ' + esc(w.map(x => x[0]).join(', ')) : ''}"><svg viewBox="0 0 24 24">${P.tooth}</svg><small>${k.slice(2)}</small></button>`; };
    const N = '12345678'.split(''), M = 'ABCDE'.split('');
    m.innerHTML = `<div class="tm" dir="ltr">${row('UR', 'UL', N)}${milk ? row('UR', 'UL', M) + row('LR', 'LL', M) : ''}${row('LR', 'LL', N)}</div><div class="tl">${[['wt-fill', 'حشوة'], ['wt-endo', 'جذر'], ['wt-surg', 'قلع / جراحة'], ['wt-pros', 'تعويضات'], ['wt-perio', 'لثة'], ['wt-ortho', 'تقويم']].map(([c, l]) => `<span class="${c}">${l}</span>`).join('')}${ONLY ? '<button class="small" data-k="">عرض كل الأعمال</button>' : ''}</div>`;
    $$('[data-k]', m).forEach(b => b.onclick = () => { ONLY = ONLY === b.dataset.k ? '' : b.dataset.k; filter(); teethMap(); if (ONLY && isM()) tab('works'); });
  }
  function filter() { $$('#works tbody tr').forEach(tr => tr.classList.toggle('tf-off', !!ONLY && !tr.classList.contains('newrow') && !teethOf(v(tr, '[data-w=tooth]')).includes(ONLY))); }
  function tabs() {
    ONLY = '';
    const b = el('<div class="wtabs no-print"><button data-t="works">الأعمال</button><button data-t="teeth">الأسنان</button><button data-t="data">البيانات</button></div>'); $('.hero').after(b);
    $$('[data-t]', b).forEach(x => x.onclick = () => tab(x.dataset.t));
    tab($('.pcard', view).contains(document.activeElement) ? 'data' : 'works');
  }
  function tab(k) { view.dataset.tab = k; $$('.wtabs [data-t]').forEach(x => x.classList.toggle('on', x.dataset.t === k)); fab.classList.toggle('hidden', k !== 'works'); }
  // an appointment from the patient's file
  function book() {
    const p = CUR.patient, t = todayISO(); let day = plus(t, 1);
    const w = win(`<h3>موعد — <span dir="auto">${esc(p.name)}</span></h3><div class="days">${Array.from({ length: 21 }, (_, i) => plus(t, i)).map(d => { const x = new Date(d + 'T00:00'); return `<button data-d="${d}" class="${d === day ? 'on' : ''}"><small>${d === t ? 'اليوم' : DN[x.getDay()]}</small><b dir="ltr">${x.getDate()}/${x.getMonth() + 1}</b><small class="cn"></small></button>`; }).join('')}</div>
      <div class="wf"><label>تاريخ آخر<input type="date" id="bD" value="${day}" min="${t}"></label><label>الوقت<span class="wt2" dir="ltr"><select id="bH">${hourOptions('')}</select>:<select id="bM">${quarterOptions('')}</select></span></label>
      <label>الطبيب<select id="bO">${doctorOptions(defDoc())}</select></label><label>نوع العمل<input id="bW" dir="auto"></label></div><button class="primary big" id="bOk">حجز الموعد</button>`);
    dayCounts($('.days', w.o));
    const o = w.o, mark = () => { $$('[data-d]', o).forEach(x => x.classList.toggle('on', x.dataset.d === day)); $('#bD').value = day; };
    $$('[data-d]', o).forEach(x => x.onclick = () => { day = x.dataset.d; mark(); }); $('#bD').onchange = e => { if (e.target.value) { day = e.target.value; mark(); } };
    $('#bOk').onclick = async e => {
      const b = e.currentTarget, h = $('#bH').value; b.disabled = true; const a = ageOf(p.dob);
      try { await api('POST', '/api/appt', { date: day, time: h ? String(h).padStart(2, '0') + ':' + $('#bM').value : '', doctor: $('#bO').value, name: p.name, patient_id: p.id, phone: p.phone || '', area: p.area || '', age: a == null ? '' : String(a), work: $('#bW').value, note: '', status: '' }); w.off(); toast('حُجز الموعد: ' + fmtDMY(day) + ' ✓'); }
      catch (er) { b.disabled = false; toast(er.message, true); }
    };
  }

  /* ---------------------------------------------------------- debts: call from the list */
  function debts() {
    $$('table.lc tbody tr[data-id]', view).forEach(tr => {
      if (tr._b) return; tr._b = 1; const c = tr.children, nm = c[0].textContent, ph = c[1].textContent.trim();
      c[0].innerHTML = ava(nm) + `<span dir="auto">${esc(nm)}</span>`; c[3].textContent = /^\d{4}/.test(c[3].textContent) ? fmtDMY(c[3].textContent) : c[3].textContent;
      if (ph) { c[1].innerHTML = `<button class="cl">${ic('phone')}<span dir="ltr">${esc(ph)}</span></button>`; $('button', c[1]).onclick = e => { e.stopPropagation(); phoneMenu(ph, e.currentTarget); }; }
    });
  }

  /* ---------------------------------------------------------- settings: one part at a time */
  function setTabs() {
    const sy = $('.card', view), box = $('.settings', view), cards = [sy, ...$$(':scope > .card', box)].filter(c => !c.classList.contains('hidden'));
    const look = el(`<div class="card ar" id="lookSet"><h3>حجم الخط</h3><p class="muted small">لهذا الجهاز فقط.</p><div class="row">${[['s', 'صغير'], ['', 'عادي'], ['l', 'كبير'], ['xl', 'أكبر']].map(([k, l]) => `<button data-fs="${k}">${l}</button>`).join('')}</div></div>`);
    box.appendChild(look); cards.push(look);
    $$('[data-fs]', look).forEach(b => { b.classList.toggle('primary', (H.dataset.fs || '') === b.dataset.fs); b.onclick = () => { fs(b.dataset.fs); $$('[data-fs]', look).forEach(x => x.classList.toggle('primary', x === b)); }; });
    const nm = c => (($('h3', c) || {}).firstChild || {}).textContent || ''; let cur = ''; try { cur = sessionStorage.getItem('setTab') || ''; } catch (e) { }
    const b = document.createElement('div'); b.className = 'stabs no-print'; b.innerHTML = cards.map((c, i) => `<button data-n="${i}">${esc(nm(c).trim().split('—')[0])}</button>`).join('');
    const show = i => { cards.forEach((c, j) => c.classList.toggle('soff', i !== j)); $$('button', b).forEach((x, j) => x.classList.toggle('on', i === j)); try { sessionStorage.setItem('setTab', nm(cards[i])); } catch (e) { } };
    view.prepend(b); view.classList.add('hasset'); box.prepend(sy);
    $$('button', b).forEach(x => x.onclick = () => { show(+x.dataset.n); if (isM()) x.scrollIntoView({ inline: 'center', block: 'nearest' }); });
    show(Math.max(0, cards.findIndex(c => nm(c) === cur)));
  }
  const fs = k => { if (k) H.dataset.fs = k; else delete H.dataset.fs; try { localStorage.setItem('az_fsz', k); } catch (e) { } };
  try { fs(localStorage.getItem('az_fsz') || ''); } catch (e) { }

  /* ============================================================ the first page */
  window.renderHome = async () => {
    const t = todayISO(), none = () => null;
    const [ap, db, inc, lb] = await Promise.all([api('GET', '/api/appts?date=' + t), api('GET', '/api/debts').catch(none), api('GET', `/api/income?from=${t}&to=${t}`).catch(none), api('GET', `/api/labworks?from=${t}&to=${t}`).catch(none)]);
    const act = ap.filter(a => a.status !== 'cancelled'), done = act.filter(a => stOf(a.status) === 'arrived').length, wait = ap.filter(a => !a.status).sort((a, b) => (a.time || '99').localeCompare(b.time || '99'));
    const owe = (db || []).filter(r => r.bal > 0), sum = owe.reduce((s, r) => s + r.bal, 0), got = ((inc || {}).rows || []).reduce((s, r) => s + (r.amount || 0), 0), lo = ((lb || {}).owed || []).reduce((s, o) => s + o.remaining, 0);
    const d = new Date(), tile = (g, i, l, b, s) => `<button class="tile" data-go="${g}">${ic(i)}<span>${l}</span><b>${b}</b><small>${s}</small></button>`;
    if (!location.hash.startsWith('#/home')) return;
    view.innerHTML = `<div class="hm"><div class="hmh"><div><h1>${esc((LISTS.profile || {}).app_title || 'عيادة أزهر وعلي')}</h1><p>${DN[d.getDay()]} ${fmtDMY(t)}</p></div></div>
      <div class="tiles">${tile('#/today', 'cal', 'مواعيد اليوم', act.length, `تم ${done} · بقي ${wait.length}`)}${tile('#/report', 'chart', 'وارد اليوم', moneyD(got), ((inc || {}).rows || []).length + ' دفعة')}${tile('#/debts', 'debt', 'ديون المرضى', moneyD(sum), owe.length + ' مريض')}${tile('#/labs', 'lab', 'للمختبرات', moneyD(lo), ((lb || {}).owed || []).length + ' مختبر')}</div>
      <div class="hmg"><section class="card"><h3>القادمون اليوم <span class="sp"></span><button class="small" data-go="#/today">كل المواعيد</button></h3>${wait.slice(0, 8).map(a => { const s = docStyle(a.doctor); return `<button class="hr" data-go="${a.patient_id ? '#/p/' + a.patient_id : '#/today'}"><b dir="ltr">${a.time ? t12(a.time) : '—'}</b>${ava(a.name || a.pname)}<span class="hrn"><b dir="auto">${esc(a.name || a.pname || '')}</b><small>${esc(a.work || '')}</small></span>${s ? chip(a.doctor) : ''}</button>`; }).join('') || '<p class="muted">لا أحد بانتظارك الآن.</p>'}</section>
      <section class="card"><h3>أكبر الديون <span class="sp"></span><button class="small" data-go="#/debts">الكل</button></h3>${owe.slice().sort((a, b) => b.bal - a.bal).slice(0, 8).map(r => `<button class="hr" data-go="#/p/${r.id}">${ava(r.name)}<span class="hrn"><b dir="auto">${esc(r.name)}</b><small>${r.last_visit ? 'آخر زيارة ' + fmtDMY(r.last_visit) : ''}</small></span><b class="owe">${moneyD(r.bal)}</b></button>`).join('') || '<p class="muted">لا توجد ديون.</p>'}</section></div></div>`;
    $$('[data-go]', view).forEach(b => b.onclick = () => goTo(b.dataset.go));
  };
  const clean = () => { if (!$('.settings', view)) view.classList.remove('hasset'); if (!$('#works')) delete view.dataset.tab; };
  new MutationObserver(clean).observe(view, { childList: true });
  addEventListener('hashchange', () => { closeRow(true); if (WIN) { const w = WIN; WIN = null; w.o.remove(); } scrollTo(0, 0); });
})();
