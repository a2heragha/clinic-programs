/* ============================================================ 2026-12-25: the features of Settings → «What's new · ما الجديد»
   Every one of them is OFF until the doctor switches it on there (settings f_<id>, the same for all devices of the clinic).
   The list itself is news.json. Nothing here changes a page unless NEW.on('<id>'); the server's side is newfeats.py.
   Loaded after ar.js, before phone.js. */
(function () {
  Object.assign(ICONS, {
    star: '<path d="M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6-5.3-3-5.3 3 1.2-6L3.4 9.3l6-.7z"/>',
    trash: '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 14h10l1-14"/><path d="M10 11v6M14 11v6"/>',
    shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
    keys: '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
    time: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    line: '<path d="M4 6h.01M4 12h.01M4 18h.01"/><path d="M9 6h12M9 12h12M9 18h12"/>',
    bell: '<path d="M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7"/><path d="M10 20a2 2 0 0 0 4 0"/>',
    syringe: '<path d="M18 2l4 4M20 4l-3 3M14 5l5 5-9 9H5v-5z"/><path d="M5 19l-3 3M10 9l2 2M13 6l2 2"/>',
  });
  const on = id => !!(typeof L !== 'undefined' && L && L.meta && L.meta[id === 'lab_suggest' ? id : 'f_' + id] === '1');
  const doc = () => typeof ME !== 'undefined' && ME && ME.role === 'doctor';
  const jmeta = (k, d) => { try { const v = JSON.parse(L.meta[k] || 'null'); return v == null ? d : v; } catch (e) { return d; } };
  const narrow = () => innerWidth < 720;
  const at = t => t ? dmy(t.slice(0, 10)) + ' ' + t.slice(11, 16) : '';
  const N = window.NEW = { on };

  /* ---------------------------------------------------------- settings tabs: shown only while their feature is on */
  const TABS = [['trash', 'Recycle bin', 'trash'], ['secperm', "Secretary's permissions", 'shield'], ['shortcuts', 'Text shortcuts', 'keys'], ['monthly', 'Monthly reports', 'report']];
  SET_TABS.unshift(['news', "What's new · ما الجديد"]); TAB_ICON.news = 'star';
  SET_TABS.splice(SET_TABS.findIndex(t => t[0] === 'users') + 1, 0, ...TABS.map(([k, l]) => [k, l]));
  TABS.forEach(([k, , i]) => { TAB_ICON[k] = i; });
  N.tab = k => !TABS.some(t => t[0] === k) || on(k);

  /* ---------------------------------------------------------- after the lists are loaded */
  const PERMS = [
    ['See · ترى', [['phone', 1, 'Phone numbers', 'أرقام الهواتف'], ['address', 1, 'Address and occupation', 'السكن والعمل'], ['family', 1, 'Family links', 'الأقارب وربطهم'],
      ['visits', 0, 'List of visits with the diagnosis', 'قائمة الزيارات مع التشخيص'], ['files', 0, 'Open the attached results', 'فتح صور الفحوصات'], ['money', 0, "Today's fees", 'أجور اليوم']]],
    ['Do · تفعل', [['add', 1, 'Register a new patient', 'إضافة مريض جديد'], ['edit', 1, "Change the patient's details", 'تعديل بيانات المريض'], ['upload', 1, 'Attach results', 'إرفاق الفحوصات']]],
    ['Delete · تحذف', [['appt_del', 1, 'Delete appointments', 'حذف المواعيد'], ['fam_del', 1, 'Undo a family link', 'فك ربط الأقارب']]]];
  const permOf = () => { const p = jmeta('sec_perm', {}), o = {}; PERMS.forEach(g => g[1].forEach(([k, d]) => { o[k] = k in p ? !!p[k] : !!d; })); return o; };
  N.lists = () => {
    if (typeof L === 'undefined' || !L || !L.meta) return;
    const p = permOf(), use = on('secperm') && L.user && L.user.role !== 'doctor';
    Object.keys(p).forEach(k => document.body.classList.toggle('no-' + k, use && !p[k]));
    N.perm = use ? p : null;
    badge();
  };
  const unseen = () => doc() && L && L.news && (localStorageGet('newsSeen') || '') < L.news;
  function badge() { const b = $('#nav [data-go="#/settings"]'); if (b) b.classList.toggle('hasnews', !!unseen()); }

  /* ============================================================ the page «What's new» */
  EXTRA_TABS.news = async (pane, card) => {
    const d = await api('GET', '/api/news'); if (!pane.isConnected || localStorageGet('setTab') !== 'news') return;
    const seen = localStorageGet('newsSeen') || '';
    const st = d.bktest || {};
    const bk = f => f.id !== 'bktest' || !f.on ? '' : `<div class="nwst">${st.t ? (st.ok ? `✅ فُحصت ${at(new Date(st.t * 1000 - new Date().getTimezoneOffset() * 6e4).toISOString())}: النسخة سليمة وتصلح للاسترجاع — ${st.patients} مريض، ${st.visits} زيارة` : '⚠️ ' + esc(st.error || '')) : 'لم تُفحص بعد'} <button class="small" data-bk>افحصها الآن</button></div>`;
    const swt = f => `<button class="swt" role="switch" aria-checked="${f.on ? 'true' : 'false'}" data-f="${f.id}" data-key="${esc(f.key || 'f_' + f.id)}" title="${f.on ? 'إيقاف' : 'تفعيل'}"><i></i><span>${f.on ? 'مفعّلة' : 'تفعيل'}</span></button>`;
    const row = f => `<div class="nw${f.on ? ' on' : ''}"><span class="nwi">${f.icon}</span><div class="nwt"><b>${esc(f.ar)}</b>${f.rel > seen ? ' <span class="nwn">جديد</span>' : ''}<small dir="ltr">${esc(f.en)}</small>
        <p>${esc(f.text)}</p><div class="nww">${esc(f.where || '')}${f.on && f.tab ? ` <button class="link" data-open="${f.tab}">فتح</button>` : ''}</div>${bk(f)}</div>
        ${swt(f)}</div>`;
    // what is on: listed on top with its switch — and it stays in its release below as well
    const act = d.features.filter(f => f.on), mini = f => `<div class="nwm"><span class="nwi">${f.icon}</span><div><b>${esc(f.ar)}</b> <span class="nww">${esc(f.where || '')}</span></div>${f.tab ? `<button class="small" data-open="${f.tab}">فتح</button>` : '<span></span>'}${swt(f)}</div>`;
    const rel = (r, i) => { const fs = d.features.filter(f => f.rel === r.id);
      return `<section class="nwr"><div class="nwrh"><b>إصدار ${dmy(r.date)}</b>${r.name ? `<span>${esc(r.name)}</span>` : ''}${i ? '' : '<span class="nwn">الأحدث</span>'}<span class="sp"></span><small>${[fs.length ? (fs.length === 1 ? 'ميزة واحدة' : fs.length + (fs.length < 11 ? ' ميزات' : ' ميزة')) : '', (r.fixes || []).length ? 'تصحيحات' : ''].filter(Boolean).join(' · ')}</small></div>
        ${fs.length ? `<div class="nwl">${fs.map(row).join('')}</div>` : ''}${(r.fixes || []).length ? `<div class="nwfx"><b>تصحيحات — تعمل للجميع</b><ul>${r.fixes.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}</section>`; };
    pane.innerHTML = card("What's new · ما الجديد", `<div class="nwpage" dir="rtl">
      <p class="muted">كل ميزة جديدة تصل <b>مطفأة</b>. فعّل ما تريد، وأوقفه متى شئت — ما سُجّل لا يُحذف عند الإيقاف. الاختيار واحد لكل أجهزة العيادة.</p>
      ${act.length ? `<div class="nwact"><b>المفعّلة عندك (${act.length})</b>${act.map(mini).join('')}</div>` : ''}
      ${d.releases.map(rel).join('')}</div>`, ' style="max-width:900px"');
    localStorageSet('newsSeen', L.news || ''); badge();
    $$('.swt', pane).forEach(b => b.onclick = () => once('swt' + b.dataset.f, async () => {
      const v = b.getAttribute('aria-checked') !== 'true';
      try { await api('PUT', '/api/meta', { [b.dataset.key]: v ? '1' : '0' }); await loadLists(); } catch (e) { return toast(e.message, true); }
      const y = scrollY; history.replaceState(null, '', '#/settings?tab=news'); await viewSettings($('#view'), { tab: 'news' }); setTimeout(() => scrollTo(0, y), 60);
      toast(v ? 'مفعّلة' : 'متوقفة');
    }));
    $$('[data-open]', pane).forEach(b => b.onclick = () => { location.hash = '#/settings?tab=' + b.dataset.open; });
    const t = $('[data-bk]', pane);
    if (t) t.onclick = async () => { t.disabled = true; t.textContent = 'جارٍ الفحص…'; try { const r = await api('POST', '/api/backup_test', {}, 120); toast(r.ok ? 'النسخة سليمة' : r.error, !r.ok); } catch (e) { toast(e.message, true); } showSetTab('news'); };
  };

  /* ============================================================ 1. recycle bin */
  EXTRA_TABS.trash = async (pane, card) => {
    const rs = await api('GET', '/api/trash'); if (!pane.isConnected || localStorageGet('setTab') !== 'trash') return;
    const what = n => [['visits', 'visit'], ['visit_meds', 'medicine line'], ['labs', 'result'], ['files', 'picture']].filter(([k]) => n[k]).map(([k, l]) => `${n[k]} ${l}${n[k] > 1 ? 's' : ''}`).join(' · ');
    pane.innerHTML = card(`Recycle bin <span class="sp"></span>${rs.length ? '<button class="small danger" id="trAll" style="text-transform:none">Empty it</button>' : ''}`,
      `<div class="small muted" style="margin-bottom:8px">Deleted patients and visits stay here for 30 days, then they go for good. A restored patient comes back with his visits, medicines, results, pictures and coming appointments.</div>
      ${rs.length ? rs.map(r => `<div class="trr" data-id="${r.id}"><div><b class="ar">${esc(r.kind === 'visit' ? r.title.replace(/\d{4}-\d\d-\d\d$/, d => dmy(d)) : r.title)}</b> <span class="cnt">${r.kind}</span>
        <div class="small muted">${esc(what(r.n))}${r.text ? ' · ' + esc(r.text.split('\n')[0]) : ''}</div><div class="small muted">Deleted ${at(r.at)}${r.by ? ' by ' + esc(r.by) : ''} · ${r.left} day${r.left === 1 ? '' : 's'} left</div></div>
        <span class="sp"></span><button class="primary small" data-back>↩ Restore</button><button class="small danger" data-gone title="Delete for good">✕</button></div>`).join('') : '<div class="muted">Empty.</div>'}`, ' style="max-width:820px"');
    pane.onclick = e => {
      const tr = e.target.closest('.trr'), b = e.target.closest('button'); if (!b) return;
      return once('trash', async () => {
        try {
          if (b.id === 'trAll') { if (!confirm('Delete everything in the recycle bin for good?')) return; await api('DELETE', '/api/trash'); }
          else if (b.hasAttribute('data-gone')) { if (!confirm('Delete this for good? It cannot be restored afterwards.')) return; await api('DELETE', '/api/trash/' + tr.dataset.id); }
          else if (b.hasAttribute('data-back')) { const r = await api('POST', '/api/trash/' + tr.dataset.id, {}, 60); toast('Restored'); location.hash = '#/p/' + r.patient_id + (r.visit_id ? '?v=' + r.visit_id : ''); return; }
          else return;
          showSetTab('trash');
        } catch (er) { toast(er.message, true); }
      });
    };
  };
  N.deleted = () => { if (on('trash')) setTimeout(() => toast('Deleted — it can be restored for 30 days: Settings → Recycle bin'), 300); };

  /* ============================================================ 2. record of changes */
  const FNAME = { meds: 'Medicines', complaint: 'Complaint', exam: 'Exam', diagnosis: 'Diagnosis', plan: 'Plan', imaging: 'Imaging', notes: 'Notes', referral: 'Referral', bp_sys: 'BP systolic', bp_dia: 'BP diastolic', hr: 'Pulse', rr: 'RR', spo2: 'SpO₂',
    temp: 'Temp', weight: 'Weight', height: 'Height', waist: 'Waist', rbs: 'RBS', follow_up: 'Follow-up', price: 'Fee', fee_type: 'Fee type', date: 'Date', name: 'Name', phone: 'Phone', gender: 'Gender', dob: 'Date of birth', birth_year: 'Birth year',
    address: 'Address', occupation: 'Occupation', marital: 'Marital', smoking: 'Smoking', alcohol: 'Alcohol', chronic: 'Chronic conditions', allergies: 'Allergies', long_meds: 'Regular medicines', past_history: 'Past history', personal_note: 'Personal note', referred_by: 'Referred by', doctor: 'Doctor' };
  async function historyDialog() {
    await saveVisitNow(); const pid = P.patient.id;
    const rs = await api('GET', '/api/history/' + pid); if (!P || P.patient.id !== pid) return;
    const now = r => { if (r.tbl === 'patients') return P.patient[r.field]; if (r.tbl === 'labs') { const [c, d] = (r.item || '|').split('|'), l = P.labs.find(x => x.code === c && x.date === d); return l ? (l.value != null ? l.value : l.text) : null; }
      const v = P.visits.find(x => x.id === r.visit_id); return v ? (r.field === 'meds' ? (v.meds || []).join('\n') : v[r.field]) : null; };
    const label = r => r.tbl === 'labs' ? (((L.lab_tests || []).find(t => t.code === (r.item || '').split('|')[0]) || {}).name || (r.item || '').split('|')[0]) + ' ' + dmy((r.item || '|').split('|')[1]) : FNAME[r.field] || r.field;
    const val = v => v == null || v === '' ? '<span class="muted">(empty)</span>' : esc(/^\d{4}-\d\d-\d\d$/.test(v) ? dmy(v) : v).replace(/\n/g, '<br>');
    const close = modal(`<h2>${ic('history')} Changes — <span class="ar">${esc(P.patient.name)}</span><span class="sp"></span><button data-close>✕</button></h2>
      <div class="small muted" style="margin-bottom:8px">What was written before it was changed. <b>Put back</b> writes the old text again; what is there now is kept in this list.</div>
      <div class="hsl">${rs.length ? rs.map(r => `<div class="hsr"><div class="hsh"><b>${esc(label(r))}</b>${r.visit ? ` <span class="muted small">visit ${dmy(r.visit)}</span>` : r.tbl === 'visits' ? ' <span class="muted small">deleted visit</span>' : ''}<span class="sp"></span>
          <span class="muted small">${esc(r.by || '')} · ${at(r.created_at)}</span>${r.tbl === 'visits' && !r.visit_id ? '' : `<button class="small" data-back="${r.id}">↩ Put back</button>`}</div>
          <div class="hsb"><div><small>Before</small><div dir="auto">${val(r.old)}</div></div><div><small>Now</small><div dir="auto">${val(now(r))}</div></div></div></div>`).join('') : '<div class="muted">No changes recorded yet. Recording began when the feature was switched on.</div>'}</div>`);
    $$('[data-back]').forEach(b => b.onclick = () => once('hback', async () => { try { await api('POST', '/api/history/' + b.dataset.back, {}, 30); toast('Put back'); close(); await route(); } catch (e) { toast(e.message, true); } }));
  }

  /* ============================================================ 3. the secretary's permissions */
  EXTRA_TABS.secperm = async (pane, card) => {
    const p = permOf();
    pane.innerHTML = card("Secretary's permissions · صلاحيات السكرتيرة", `<div class="small muted" style="margin-bottom:8px">The program itself refuses what is not ticked — it is not only hidden. It works on her page at her next click.</div>
      ${PERMS.map(([t, ps]) => `<h4 style="margin:12px 0 4px">${t}</h4>${ps.map(([k, d, en, ar]) => `<label class="pmr"><input type="checkbox" data-p="${k}"${p[k] ? ' checked' : ''}><span>${en}</span><span class="ar">${ar}</span>${d ? '' : '<span class="cnt">extra</span>'}</label>`).join('')}`).join('')}`, ' style="max-width:640px"');
    $$('[data-p]', pane).forEach(i => i.onchange = async () => {
      const o = {}; $$('[data-p]', pane).forEach(x => { o[x.dataset.p] = x.checked ? 1 : 0; });
      try { await api('PUT', '/api/meta', { sec_perm: JSON.stringify(o) }); await loadLists(); toast('Saved'); } catch (e) { i.checked = !i.checked; toast(e.message, true); }
    });
  };
  N.basic = d => {                                 // the patient's page of the secretary: what the doctor added to it
    const h = [];
    if (d.visit_list) h.push(`<h3>الزيارات</h3>${d.visit_list.length ? `<table class="t"><tbody>${d.visit_list.map(v => `<tr><td style="white-space:nowrap">${dmy(v.date)}</td><td class="keep" dir="auto">${esc((v.diagnosis || '').replace(/\n/g, '، ')) || '—'}</td><td class="keep">${esc(v.doctor || '')}</td></tr>`).join('')}</tbody></table>` : '<div class="muted">لا توجد زيارات</div>'}`);
    if (d.files && d.files.length) h.push(`<h3>الفحوصات المرفقة</h3><div class="thumbs">${d.files.map(f => `<a class="th" href="/api/file/${f.id}" target="_blank" rel="noopener">${f.mime === 'application/pdf' ? '<div class="pdf">PDF</div>' : `<img src="/api/file/${f.id}" loading="lazy" alt="">`}<div class="cap keep">${dmy(f.date).slice(0, 5)} ${esc(f.title || '')}</div></a>`).join('')}</div>`);
    const c = $('#view .card'); if (h.length && c) { const x = document.createElement('div'); x.innerHTML = h.join(''); c.appendChild(x); }
  };
  async function secMoney(date) {
    if (!N.perm || !N.perm.money || !$('#recallBox')) return;
    const d = await api('GET', '/api/sec_money?date=' + date).catch(() => null), b = $('#recallBox'); if (!d || !b) return;
    let x = $('#secMoney'); if (!x) { x = document.createElement('div'); x.id = 'secMoney'; x.className = 'card'; b.before(x); }
    x.innerHTML = `<h3>أجور اليوم<span class="sp"></span><b>${(d.total * 1000).toLocaleString()} دينار</b></h3>${d.rows.length ? `<table class="t"><tbody>${d.rows.map(r => `<tr><td class="keep ar">${esc(r.name)}</td><td>${r.fee_type === 'free' ? 'مجاني' : r.fee_type === 'review' ? 'مراجعة' : ''}</td><td>${((r.price || 0) * 1000).toLocaleString()}</td></tr>`).join('')}</tbody></table>` : '<div class="muted">لا توجد زيارات بعد</div>'}`;
  }

  /* ============================================================ 8. text shortcuts */
  const SC_EX = [['dm1', 'Diet: no sugar, small meals. Walking 30 min/day.\nHbA1c, FBS, lipid profile, creatinine/eGFR, urine ACR.\nFundus and foot exam every year.\nHome glucose log. Review after 3 months.'],
    ['htn1', 'Low salt diet. Home BP log morning and evening for 2 weeks.\nCreatinine, K+, urine ACR, lipid profile, ECG.\nTarget BP <130/80. Review after 1 month.']];
  EXTRA_TABS.shortcuts = async (pane, card) => {
    let ls = jmeta('shortcuts', []); if (!Array.isArray(ls)) ls = [];
    const row = (k = '', t = '') => `<div class="scut"><input class="sck nosc" data-lang="en" maxlength="20" placeholder="dm1" value="${esc(k)}"><textarea class="sct nosc" rows="${Math.min(8, Math.max(2, t.split('\n').length))}" dir="auto" placeholder="The whole text…">${esc(t)}</textarea><button class="small danger" data-x title="Remove">✕</button></div>`;
    pane.innerHTML = card('Text shortcuts', `<div class="small muted" style="margin-bottom:8px">Type the shortcut in any text box (complaint, exam, plan, letters…) and press <b>space</b>: the whole text takes its place. Ctrl+Z brings the shortcut back.</div>
      <div id="scL">${ls.map(x => row(x.k, x.t)).join('')}</div>
      <div class="actions"><button id="scA">+ Add</button>${SC_EX.some(([k]) => !ls.some(x => x.k === k)) ? '<button id="scE">+ Examples (dm1, htn1)</button>' : ''}<span class="sp"></span><button class="primary" id="scS">Save</button></div>`, ' style="max-width:820px"');
    $('#scA').onclick = () => { $('#scL').insertAdjacentHTML('beforeend', row()); $$('.sck').pop().focus(); };
    if ($('#scE')) $('#scE').onclick = () => { SC_EX.forEach(([k, t]) => { if (!$$('.sck').some(i => i.value.trim().toLowerCase() === k)) $('#scL').insertAdjacentHTML('beforeend', row(k, t)); }); };
    $('#scL').onclick = e => { if (e.target.closest('[data-x]')) e.target.closest('.scut').remove(); };
    $('#scS').onclick = async () => {
      const out = $$('.scut').map(r => ({ k: $('.sck', r).value.trim().replace(/\s+/g, ''), t: $('.sct', r).value.trim() })).filter(x => x.k && x.t);
      const dup = out.find((x, i) => out.findIndex(y => y.k.toLowerCase() === x.k.toLowerCase()) !== i);
      if (dup) return toast('«' + dup.k + '» is there twice', true);
      const one = out.find(x => x.k.length < 2); if (one) return toast('«' + one.k + '»: two letters or more', true);
      try { await api('PUT', '/api/meta', { shortcuts: JSON.stringify(out) }); await loadLists(); toast('Saved'); } catch (e) { toast(e.message, true); }
    };
  };
  document.addEventListener('input', e => {
    const ta = e.target; if (ta.tagName !== 'TEXTAREA' || ta.classList.contains('nosc') || !on('shortcuts') || /^(delete|history)/.test(e.inputType || '')) return;
    const c = ta.selectionStart; if (c !== ta.selectionEnd || !/\s/.test(ta.value[c - 1] || '')) return;
    const m = /(?:^|\s)(\S{2,20})\s$/.exec(ta.value.slice(0, c)); if (!m) return;
    const s = jmeta('shortcuts', []).find(x => x.k.toLowerCase() === m[1].toLowerCase()); if (!s) return;
    ta.setSelectionRange(c - 1 - m[1].length, c);
    if (!document.execCommand('insertText', false, s.t + (ta.value[c - 1] === '\n' ? '\n' : ' '))) {      // (so that Ctrl+Z works; it tells the page by itself)
      ta.setRangeText(s.t + ' ', c - 1 - m[1].length, c, 'end'); ta.dispatchEvent(new Event('input', { bubbles: true }));
    }
  });

  /* ============================================================ 10. waiting time */
  const mins = ms => Math.max(0, Math.round(ms / 6e4));
  const mtxt = n => n < 60 ? n + (doc() ? ' min' : ' دقيقة') : Math.floor(n / 60) + ':' + String(n % 60).padStart(2, '0') + (doc() ? ' h' : ' ساعة');
  N.wait = r => {
    const t = r.times; if (!t || !t.waiting || !on('waits')) return '';
    if (!t.in) return r.status === 'waiting' ? `<div class="wtm live" data-since="${t.waiting}">⏱ ${mtxt(mins(Date.now() - t.waiting))}</div>` : '';
    return `<div class="wtm" title="${doc() ? 'Waited before the visit' : 'الانتظار قبل الزيارة'}">⏱ ${mtxt(mins(t.in - t.waiting))}</div>`;
  };
  N.waitAvg = rows => {
    if (!on('waits')) return '';
    const w = rows.filter(r => r.times && r.times.waiting && r.times.in).map(r => mins(r.times.in - r.times.waiting));
    const a = w.length ? Math.round(w.reduce((x, y) => x + y, 0) / w.length) : null;
    return `<button class="small wavg" id="wAvg">⏱ ${doc() ? 'Average wait' : 'معدل الانتظار'}: ${a == null ? '—' : mtxt(a)}${w.length ? ` (${w.length})` : ''}</button>`;
  };
  setInterval(() => $$('.wtm.live').forEach(e => { e.textContent = '⏱ ' + mtxt(mins(Date.now() - e.dataset.since)); e.classList.toggle('long', Date.now() - e.dataset.since > 45 * 6e4); }), 20000);
  async function waitDialog() {
    const ds = (await api('GET', '/api/waits')).slice().reverse(), top = Math.max(1, ...ds.map(d => d.avg || 0));
    const all = ds.filter(d => d.n), n = all.reduce((a, d) => a + d.n, 0), avg = n ? Math.round(all.reduce((a, d) => a + d.avg * d.n, 0) / n) : null;
    modal(`<h2>${ic('time')} Waiting time — last 30 days<span class="sp"></span><button data-close>✕</button></h2>
      ${n ? `<p>On average <b>${mtxt(avg)}</b> from «Arrived» to «Start visit» (${n} patients).</p><table class="t"><thead><tr><th>Day</th><th>Average wait</th><th></th><th>Longest</th><th>Patients</th><th>Visit</th></tr></thead><tbody>
      ${ds.slice().reverse().map(d => `<tr><td style="white-space:nowrap">${DAY_AR[new Date(d.day + 'T12:00:00').getDay()]} ${dmy(d.day)}</td><td style="white-space:nowrap">${d.avg != null ? mtxt(Math.round(d.avg)) : '—'}</td><td style="width:38%"><i class="wbar" style="width:${Math.round((d.avg || 0) * 100 / top)}%"></i></td><td>${d.max != null ? mtxt(d.max) : '—'}</td><td>${d.n}</td><td>${d.visit ? mtxt(Math.round(d.visit)) : '—'}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">Nothing measured yet. The time runs from «Arrived» to «Start visit».</p>'}`);
  }
  N.today = date => { const b = $('#wAvg'); if (b && doc()) b.onclick = waitDialog; secMoney(date); };

  /* ============================================================ 11. requests without a result */
  N.ordered = (kind, items) => { if (on('orders') && P && P.patient && items.length) api('POST', '/api/orders', { patient_id: P.patient.id, visit_id: VIS.id, kind, items }, 30).catch(e => toast('The request was not noted: ' + e.message, true)); };
  function ordersStrip() {
    const os = P.orders || [], old = $('#ordS'); if (old) old.remove();
    if (!on('orders') || !os.length) return;
    const by = {}; os.forEach(o => (by[o.date] = by[o.date] || []).push(o));
    const d = document.createElement('div'); d.id = 'ordS'; d.className = 'ords';
    d.innerHTML = Object.keys(by).sort().reverse().map(k => { const late = by[k][0].days >= 14; return `<div class="ordr${late ? ' late' : ''}">${late ? '🔔' : '⏳'} <span>Requested ${dmy(k)}${late ? ` (${by[k][0].days} days ago)` : ''}, no result yet:</span> ${by[k].map(o => `<span class="chip">${esc(o.item)} <button class="link" data-o="${o.id}" title="The result came, or it is no longer needed">✓</button></span>`).join(' ')}${by[k].length > 1 ? ` <button class="small" data-all="${by[k].map(o => o.id).join(',')}">✓ All</button>` : ''}</div>`; }).join('');
    $('.pview .phd').after(d);
    d.onclick = async e => { const b = e.target.closest('[data-o],[data-all]'); if (!b) return; const ids = (b.dataset.o || b.dataset.all).split(',').map(Number);
      try { await api('PUT', '/api/orders', { ids }); P.orders = P.orders.filter(o => !ids.includes(o.id)); ordersStrip(); } catch (er) { toast(er.message, true); } };
  }

  /* ============================================================ start page: what waits for the doctor */
  N.home = d => {
    const h = [];
    if (unseen()) h.push(`<div class="card hnote nwh">${ic('star')} <span dir="rtl">ميزات جديدة وصلت مع التحديث — كلها مطفأة إلى أن تختار ما تريد. <span class="muted">New features, off until you switch them on.</span></span> <button class="small primary" data-go="#/settings?tab=news">ما الجديد</button></div>`);
    if (d.report) h.push(`<div class="card hnote nwh">${ic('report')} <span dir="rtl">تقرير شهر ${esc(d.report.name)} جاهز.</span> <button class="small primary" data-rep="${d.report.m}">فتح التقرير</button></div>`);
    if (d.orders) h.push(`<div class="card"><h3>${ic('bell')} Requested, no result after two weeks <span class="cnt">${d.orders.length}</span></h3>${d.orders.length ? d.orders.map(o => `<div class="hrow">${avatar(o.name)}<a href="#/p/${o.patient_id}" class="ar">${esc(o.name)}</a>
        <span class="muted small">${dmy(o.date)} · ${esc(o.items.slice(0, 4).join(', '))}${o.items.length > 4 ? ' +' + (o.items.length - 4) : ''}</span>${o.phone ? ` <a class="small" href="tel:${esc(o.phone)}">${esc(o.phone)}</a> <button class="small wa" data-owa="${esc(o.phone)}" data-n="${esc(o.name)}" title="WhatsApp">${ic('wa')}</button>` : ''}
        <button class="small" data-oid="${o.ids.join(',')}" title="The result came, or it is no longer needed">✓</button></div>`).join('') : '<div class="muted small">None.</div>'}</div>`);
    return h.join('');
  };
  N.homeBind = v => {
    $$('.nwh [data-go]', v).forEach(b => b.onclick = () => { location.hash = b.dataset.go; });
    $$('[data-rep]', v).forEach(b => b.onclick = async () => { await monthDialog(b.dataset.rep); api('POST', '/api/report_seen', {}).catch(() => { }); });
    $$('[data-oid]', v).forEach(b => b.onclick = async e => { e.stopPropagation(); try { await api('PUT', '/api/orders', { ids: b.dataset.oid.split(',').map(Number) }); b.closest('.hrow').remove(); } catch (er) { toast(er.message, true); } });
    $$('[data-owa]', v).forEach(b => b.onclick = e => { e.stopPropagation(); const n = waNumber(b.dataset.owa); if (!n) return toast('No valid phone', true);
      window.open('https://wa.me/' + n + '?text=' + encodeURIComponent(`مرحباً ${b.dataset.n}، نرجو تزويدنا بنتائج الفحوصات التي طلبها الطبيب، أو إحضارها عند المراجعة.`), '_blank'); });
  };

  /* ============================================================ 12. medicines over time */
  const FORMS = /\b(TAB(LET)?S?|CAP(SULE)?S?|INJ(ECTION)?|SYP|SYRUP|AMP(OULE)?S?|VIALS?|PEN|CREAM|OINT(MENT)?|GEL|DROPS?|SPRAY|INHALER|SACHETS?|SUPP)\b\.?/g;
  const medName = l => { const s = String(l).toUpperCase().replace(FORMS, ' ').replace(/[\u0600-\u06ff].*$/, '').replace(/^[\s\d.)\-–•]+/, ''); const m = /^[^\d(*×,:]+/.exec(s); return ((m ? m[0] : s).trim().split(/\s+/).filter(w => w.length > 1).slice(0, 3).join(' ')).slice(0, 26); };
  const medDose = l => { const s = String(l).toUpperCase(), d = /\d+(?:[.,]\d+)?(?:\s*[/+]\s*\d+(?:[.,]\d+)?)*\s*(?:MG|MCG|µG|UG|G|IU|UNITS?|ML|%)(?![A-Z])/.exec(s), f = /\d(?:\.\d)?\s*[*X×]\s*\d/.exec(s); return [d ? d[0].replace(/\s+/g, ' ') : '', f ? f[0].replace(/\s+/g, '').replace(/[X×]/, '*') : ''].filter(Boolean).join(' '); };
  // [{name, segs: [{from, to, dose}], open, n}] from the prescriptions, oldest first
  function medLines() {
    const vs = P.visits.filter(v => (v.meds || []).length).slice().sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : a.id - b.id), by = new Map();
    vs.forEach(v => {
      const here = new Map(); v.meds.forEach(l => { const n = medName(l); if (n) here.set(n, medDose(l)); });
      by.forEach((m, n) => { if (m.open && !here.has(n)) { m.open = false; m.segs[m.segs.length - 1].to = v.date; } });
      here.forEach((dose, n) => {
        let m = by.get(n); if (!m) by.set(n, m = { name: n, segs: [], n: 0 });
        const s = m.segs[m.segs.length - 1]; m.n++;
        if (m.open && (!dose || s.dose === dose)) return;
        if (m.open && !s.dose) { s.dose = dose; return; }
        if (m.open) { s.to = v.date; s.changed = true; }
        m.segs.push({ from: v.date, to: null, dose }); m.open = true;
      });
    });
    const last = vs.length ? vs[vs.length - 1].date : todayISO(), end = [todayISO(), addDays(last, 180)].sort()[0] < last ? last : [todayISO(), addDays(last, 180)].sort()[0];
    by.forEach(m => m.segs.forEach(s => { if (!s.to) s.to = end; }));
    return { meds: [...by.values()], end, first: vs.length ? vs[0].date : todayISO() };
  }
  N.medLines = medLines; N.medName = medName; N.medDose = medDose;
  function medChart(code, all) {
    const reg = (P.patient.long_meds || '').split('\n').map(medName).filter(Boolean), d = medLines();
    const meds = d.meds.filter(m => all || m.n > 1 || reg.includes(m.name)).sort((a, b) => a.segs[0].from < b.segs[0].from ? -1 : 1);
    const T = code === 'BP' ? { name: 'Blood pressure', target: 130 } : code === 'WT' ? { name: 'Weight' } : (L.lab_tests || []).find(t => t.code === code) || { name: code };
    const s = derivedSeries(code).filter(p => p.value != null);
    if (!meds.length && !s.length) return '<p class="muted">No medicines or results to draw.</p>';
    const nar = narrow(), W = nar ? 420 : 860, G = nar ? 96 : 170, R = 16, TH = 150, RH = nar ? 26 : 24;
    const ds = meds.map(m => m.segs[0].from).concat(s.map(p => p.date)).sort(), t0 = new Date(ds[0]).getTime(), t1 = Math.max(new Date(d.end).getTime(), s.length ? new Date(s[s.length - 1].date).getTime() : 0, t0 + 30 * 864e5);
    const X = x => G + (new Date(x).getTime() - t0) / (t1 - t0) * (W - G - R);
    const vals = s.flatMap(p => [p.value, p.value2]).concat(T.target).filter(v => v != null);
    let mn = Math.min(...vals), mx = Math.max(...vals); const r0 = (mx - mn) || 1; mn -= r0 * .15; mx += r0 * .18;
    const Y = v => 14 + (1 - (v - mn) / (mx - mn)) * (TH - 24), H = TH + 26 + meds.length * RH + 6;
    let g = `<svg class="mdc" width="100%" viewBox="0 0 ${W} ${H}" style="max-width:${W}px" role="img" aria-label="Medicines over time">`;
    const months = (t1 - t0) / 2629800000, step = [1, 2, 3, 6, 12, 24, 36].find(k => months / k <= (nar ? 5 : 9)) || 60, m0 = new Date(t0);
    for (let k = 0, y = m0.getFullYear(), m = Math.ceil((m0.getMonth() + 1) / step) * step; k < 40; k++, m += step) { const x = new Date(y, m, 1); if (x.getTime() > t1) break; const px = X(x.toISOString().slice(0, 10)); g += `<line x1="${px}" x2="${px}" y1="10" y2="${H - 4}" class="gl"/><text x="${px}" y="${TH + 12}" text-anchor="middle" class="ax">${String(x.getMonth() + 1).padStart(2, '0')}/${String(x.getFullYear()).slice(2)}</text>`; }
    if (s.length) {
      if (T.target != null) g += `<line x1="${G}" x2="${W - R}" y1="${Y(T.target)}" y2="${Y(T.target)}" class="tg"/><text x="${G - 6}" y="${Y(T.target) + 4}" text-anchor="end" class="ax">target ${T.target}</text>`;
      const path = k => s.filter(p => p[k] != null).map((p, i) => (i ? 'L' : 'M') + X(p.date).toFixed(1) + ' ' + Y(p[k]).toFixed(1)).join('');
      g += `<path d="${path('value')}" class="l1"/>` + (s.some(p => p.value2 != null) ? `<path d="${path('value2')}" class="l2"/>` : ''); let lx = -99;
      s.forEach(p => { const x = X(p.date); g += `<circle cx="${x}" cy="${Y(p.value)}" r="3.5" class="p1"><title>${dmy(p.date)}: ${p.value}${p.value2 != null ? '/' + p.value2 : ''}</title></circle>`; if (x - lx > (code === 'BP' ? 44 : 30)) { lx = x; g += `<text x="${x}" y="${Y(p.value) - 8}" text-anchor="middle" class="vl">${fnum(p.value, 1)}${p.value2 != null ? '/' + p.value2 : ''}</text>`; } });
    } else g += `<text x="${G}" y="${TH / 2}" class="ax">No ${esc(T.name)} on file</text>`;
    meds.forEach((m, i) => {
      const y = TH + 24 + i * RH; g += `<text x="${G - 6}" y="${y + 13}" text-anchor="end" class="mn">${esc(nar ? m.name.slice(0, 13) : m.name)}<title>${esc(m.name)}</title></text>`;
      m.segs.forEach((q, j) => { const a = X(q.from), b = Math.max(X(q.to), a + 5), last = j === m.segs.length - 1, stop = !(last && m.open) && !q.changed;
        g += `<rect x="${a}" y="${y + 1}" width="${b - a}" height="${RH - 9}" rx="3" class="mb${j % 2 ? ' alt' : ''}"><title>${esc(m.name + ' ' + q.dose)} · ${dmy(q.from)} → ${last && m.open ? 'now' : dmy(q.to)}</title></rect>`;
        if (q.dose && b - a > q.dose.length * 6 + 6) g += `<text x="${a + 4}" y="${y + 12.5}" class="ds">${esc(q.dose)}</text>`;
        if (stop) g += `<text x="${b + 3}" y="${y + 12.5}" class="st">■<title>Stopped ${dmy(q.to)}</title></text>`; });
    });
    return g + '</svg>';
  }
  function medChartDialog(code, all) {
    const dm = hasCond('dm'); code = code || (dm && derivedSeries('HBA1C').length ? 'HBA1C' : derivedSeries('BP').length ? 'BP' : 'HBA1C');
    const has = c => derivedSeries(c).some(p => p.value != null), opts = [['HBA1C', 'HbA1c'], ['BP', 'Blood pressure'], ['WT', 'Weight']].concat((L.lab_tests || []).filter(t => !['HBA1C'].includes(t.code) && has(t.code)).map(t => [t.code, t.name]));
    const close = modal(`<h2>${ic('pill')} Medicines over time<span class="sp"></span><select id="mcS">${opts.map(([c, n]) => `<option value="${c}"${c === code ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select><button data-close>✕</button></h2>
      <div style="overflow:auto">${medChart(code, all)}</div><label class="chk small" style="display:flex;gap:6px;margin-top:8px"><input type="checkbox" id="mcA"${all ? ' checked' : ''}> Show the medicines prescribed once too</label>
      <div class="small muted">From the prescriptions: a bar begins at the visit where the medicine was written, changes shade where the dose changed, and ends (■) at the visit where it was no longer written.</div>`);
    $('#mbox').classList.add('wide-labs');
    $('#mcS').onchange = e => medChartDialog(e.target.value, $('#mcA').checked); $('#mcA').onchange = e => medChartDialog($('#mcS').value, e.target.checked);
  }

  /* ============================================================ 9. one timeline */
  async function timelineDialog() {
    await saveVisitNow(); const pid = P.patient.id, get = async (f, u) => on(f) ? api('GET', u + pid).catch(() => []) : [];
    const [vac, hom] = await Promise.all([get('vaccines', '/api/vaccines/'), get('homebp', '/api/home/')]); if (!P || P.patient.id !== pid) return;
    const it = [], tests = Object.fromEntries((L.lab_tests || []).map(t => [t.code, t]));
    P.visits.forEach(v => it.push({ d: v.date, k: 'v', o: 0, h: `<a data-v="${v.id}"><b dir="auto">${esc((v.diagnosis || v.complaint || 'Visit').split('\n').slice(0, 3).join(' · '))}</b></a>${v.bp_sys || v.weight || v.rbs ? ` <span class="muted small">${[v.bp_sys ? `BP ${v.bp_sys}/${v.bp_dia || ''}` : '', v.weight ? fnum(v.weight) + ' kg' : '', v.rbs ? 'RBS ' + fnum(v.rbs, 0) : ''].filter(Boolean).join(' · ')}</span>` : ''}${v.plan ? `<div class="small muted" dir="auto">${esc(v.plan.split('\n')[0].slice(0, 140))}</div>` : ''}` }));
    const lb = {}; P.labs.forEach(l => (lb[l.date] = lb[l.date] || []).push(l));
    Object.keys(lb).forEach(d => it.push({ d, k: 'l', o: 1, h: lb[d].map(l => `<span class="${labCls(tests[l.code], l.value)}">${esc((tests[l.code] || {}).name || l.code)} <b>${esc(l.value != null ? fnum(l.value, 2) : l.text || '')}</b></span>`).join(' · ') }));
    (P.files || []).forEach(f => it.push({ d: f.date, k: 'f', o: 2, h: `<a data-f="${f.id}">${/^image/.test(f.mime || '') ? `<img src="/api/file/${f.id}" loading="lazy" alt="">` : '📄 '}<b>${esc([f.kind, f.title || f.name].filter(Boolean).join(' — '))}</b></a>${f.conclusion ? `<div class="small">${esc(f.conclusion.slice(0, 180))}</div>` : ''}` }));
    const mc = {}; const add = (d, t) => (mc[d] = mc[d] || []).push(t);
    medLines().meds.forEach(m => m.segs.forEach((s, j) => { const p = m.segs[j - 1]; add(s.from, p && p.changed ? `<span class="mch">⇄ ${esc(m.name)} ${esc(p.dose || '?')} → <b>${esc(s.dose || '?')}</b></span>` : `<span class="mst">▶ ${esc(m.name)} ${esc(s.dose)}</span>`); if (!s.changed && !(j === m.segs.length - 1 && m.open)) add(s.to, `<span class="mso">■ ${esc(m.name)}</span>`); }));
    Object.keys(mc).forEach(d => it.push({ d, k: 'm', o: 3, h: mc[d].join(' &nbsp; ') }));
    vac.forEach(v => it.push({ d: v.date, k: 'x', o: 4, h: `💉 <b>${esc(v.name)}</b> ${esc(v.dose || '')}` }));
    const hm = {}; hom.forEach(h => (hm[h.date.slice(0, 7)] = hm[h.date.slice(0, 7)] || []).push(h));
    Object.values(hm).forEach(a => { const bp = a.filter(h => h.kind === 'bp'), gl = a.filter(h => h.kind === 'glu'), av = (x, k) => Math.round(x.reduce((q, h) => q + (h[k] || 0), 0) / x.length); it.push({ d: a[a.length - 1].date, k: 'x', o: 5, h: `🏠 Home readings that month: ${[bp.length ? `BP ${av(bp, 'v1')}/${av(bp.filter(h => h.v2), 'v2') || '?'} (${bp.length})` : '', gl.length ? `sugar ${av(gl, 'v1')} (${gl.length})` : ''].filter(Boolean).join(' · ')}` }); });
    it.sort((a, b) => a.d < b.d ? 1 : a.d > b.d ? -1 : a.o - b.o);
    const K = [['v', '🩺', 'Visits'], ['l', '🧪', 'Labs'], ['f', '🖼️', 'Pictures'], ['m', '💊', 'Medicines']].concat(vac.length || hom.length ? [['x', '➕', 'Other']] : []), off = new Set();
    const close = modal(`<h2>${ic('line')} Timeline — <span class="ar">${esc(P.patient.name)}</span><span class="sp"></span><button data-close>✕</button></h2>
      <div class="tlf">${K.map(([k, i, l]) => `<button class="small on" data-k="${k}">${i} ${l} <span class="cnt">${it.filter(x => x.k === k).length}</span></button>`).join('')}</div><div class="tl" id="tlB"></div>`);
    $('#mbox').classList.add('wide-labs');
    const draw = () => { let y = '', d = ''; $('#tlB').innerHTML = it.filter(x => !off.has(x.k)).map(x => { let h = ''; if (x.d.slice(0, 4) !== y) { y = x.d.slice(0, 4); h += `<div class="tly">${y}</div>`; } const nd = x.d !== d; d = x.d;
      return h + `<div class="tli k-${x.k}${nd ? ' nd' : ''}"><span class="tld">${nd ? dmy(x.d) : ''}</span><span class="tlc">${K.find(z => z[0] === x.k)[1]}</span><div class="tlh">${x.h}</div></div>`; }).join('') || '<div class="muted">Nothing.</div>'; };
    draw();
    $$('.tlf [data-k]').forEach(b => b.onclick = () => { const k = b.dataset.k; off.has(k) ? off.delete(k) : off.add(k); b.classList.toggle('on', !off.has(k)); draw(); });
    $('#tlB').onclick = e => { const v = e.target.closest('[data-v]'), f = e.target.closest('[data-f]'); if (v) { close(); PT_TAB = 'visit'; const h = '#/p/' + pid + '?v=' + v.dataset.v; if (location.hash === h) ptShow('visit'); else location.hash = h; } else if (f) { const x = P.files.find(z => z.id === +f.dataset.f); if (x) fileDialog(x); } };
  }

  /* ============================================================ 13. vaccines of adults */
  const VAX = ['Influenza', 'Pneumococcal PCV20', 'Pneumococcal PCV21', 'Pneumococcal PCV15', 'Pneumococcal PCV13', 'Pneumococcal PPSV23', 'Hepatitis B', 'Zoster (RZV)', 'RSV', 'Tdap', 'Td', 'COVID-19', 'HPV', 'MMR', 'Varicella', 'Hepatitis A', 'Meningococcal ACWY', 'Meningococcal B', 'Rabies', 'Typhoid'];
  /* by age and conditions — the adult schedule of 2026 (AAFP): influenza yearly; pneumococcal from 50, or 19–49 with a risk; hepatitis B 19–59, and from 60 with a risk;
     zoster from 50 (or immunocompromised), 2 doses 2–6 months apart; RSV once from 75, or 50–74 with a risk; Td / Tdap every 10 years */
  N.vaxDue = (age, txt, list, today = todayISO()) => {
    if (age == null || age < 19) return [];
    const has = re => list.filter(v => re.test(v.name || '')).sort((a, b) => a.date < b.date ? 1 : -1), out = [], ago = v => daysBetween(v.date, today), t = txt || '';
    const im = /immuno(suppress|compromis|deficien)|transplant|\bhiv\b|chemotherap|leuk|lymphoma|myeloma|spleen|rituximab|cancer|carcinoma|malignan/i.test(t);
    const risk = im || /diabet|\bdm\b|heart failure|\bihd\b|isch(a)?emic heart|cardiomyopath|\bcopd\b|asthma|bronchiect|\bckd\b|chronic kidney|nephrotic|dialysis|cirrhosis|chronic liver|hepatitis (b|c)|alcohol|smok/i.test(t);
    const flu = has(/influenza|\bflu\b/i)[0]; if (!flu || ago(flu) > 330) out.push(['Influenza', flu ? 'last ' + dmy(flu.date) + ' — every year' : 'every year']);
    const pc = has(/pcv ?(15|20|21)|prevnar ?20|capvaxive|vaxneuvance/i), p15 = pc.filter(v => /15|vaxneuvance/i.test(v.name));
    if (!pc.length && (age >= 50 || risk)) out.push(['Pneumococcal', age >= 50 ? 'one dose of PCV20 or PCV21 (age 50 and over)' : 'one dose of PCV20 or PCV21 (19–49 with a risk condition)']);
    else if (p15.length && p15.length === pc.length && !has(/ppsv|pneumovax/i).some(v => v.date > p15[0].date) && ago(p15[0]) >= 365) out.push(['Pneumococcal PPSV23', 'a year after PCV15']);
    const hb = has(/hep(atitis)?\.? ?b|twinrix|engerix/i); if (hb.length < 3 && !(hb.length >= 2 && hb.some(v => /heplisav/i.test(v.name + ' ' + (v.note || ''))))) { if (age < 60 || /\bckd\b|chronic kidney|dialysis|chronic liver|cirrhosis|hepatitis c|\bhiv\b/i.test(t)) out.push(['Hepatitis B', hb.length ? hb.length + ' dose(s) recorded — complete the series (0, 1, 6 months)' : 'series of 3 doses (0, 1, 6 months), if not immune']); }
    const z = has(/zoster|rzv|shingrix/i); if ((age >= 50 || im) && z.length < 2) { if (!z.length) out.push(['Zoster (RZV)', '2 doses, 2–6 months apart']); else if (ago(z[0]) >= 60) out.push(['Zoster (RZV)', 'second dose']); }
    if ((age >= 75 || (age >= 50 && risk)) && !has(/rsv|arexvy|abrysvo|mresvia/i).length) out.push(['RSV', 'one dose, once']);
    const td = has(/\bt(d|dap)\b|tetanus/i)[0]; if (!td || ago(td) > 3650) out.push(['Td / Tdap', td ? 'last ' + dmy(td.date) + ' — every 10 years' : 'every 10 years']);
    return out;
  };
  async function vaccineDialog() {
    const pid = P.patient.id, ls = await api('GET', '/api/vaccines/' + pid); if (!P || P.patient.id !== pid) return;
    const due = N.vaxDue(P.patient.age, [patientText(), P.patient.smoking && /^current/i.test(P.patient.smoking) ? 'smoker' : '', (P.patient.long_meds || '')].join('\n'), ls);
    const close = modal(`<h2>${ic('syringe')} Vaccines — <span class="ar">${esc(P.patient.name)}</span><span class="sp"></span><button data-close>✕</button></h2>
      <div class="row"><label class="grow">Vaccine<input id="vxN" list="vxL" data-lang="en"><datalist id="vxL">${VAX.map(v => `<option value="${v}">`).join('')}</datalist></label><label>Given on<input type="date" id="vxD" value="${todayISO()}"></label>
        <label>Dose<input id="vxS" data-lang="en" style="width:80px" placeholder="1st…"></label><label>Next dose<input type="date" id="vxX"></label></div>
      <div class="row" style="margin-top:6px"><label class="grow">Note (place, batch, reaction)<input id="vxO" data-lang="en" dir="auto"></label><button class="primary" id="vxA">Add</button></div>
      ${due.length ? `<h3 style="margin-top:14px">To consider</h3>${due.map(([n, w]) => `<div class="vxd"><button class="small" data-n="${esc(n)}">+ ${esc(n)}</button> <span class="small">${esc(w)}</span></div>`).join('')}
        <div class="small muted">By age and the conditions in the file — US adult schedule 2026 (AAFP). A reminder, not an order: check contraindications, what he already took elsewhere, and what is available.</div>` : ''}
      <h3 style="margin-top:14px">Given</h3>${ls.length ? `<table class="t"><tbody>${ls.map(v => `<tr><td style="white-space:nowrap">${dmy(v.date)}</td><td><b>${esc(v.name)}</b> ${esc(v.dose || '')}${v.note ? `<div class="small muted" dir="auto">${esc(v.note)}</div>` : ''}</td><td class="small">${v.next ? 'next ' + dmy(v.next) : ''}</td><td style="text-align:right"><button class="small danger" data-del="${v.id}">✕</button></td></tr>`).join('')}</tbody></table>` : '<div class="muted small">None recorded.</div>'}`);
    const again = () => { close(); return vaccineDialog(); };
    $$('.vxd [data-n]').forEach(b => b.onclick = () => { const n = b.dataset.n; $('#vxN').value = n === 'Pneumococcal' ? 'Pneumococcal PCV20' : n === 'Td / Tdap' ? 'Td' : n; $('#vxD').focus(); $('#mbox').scrollTop = 0; });
    $('#vxA').onclick = () => once('vax', async () => { try { await api('POST', '/api/vaccine', { patient_id: pid, name: $('#vxN').value.trim(), date: $('#vxD').value, dose: $('#vxS').value.trim(), note: $('#vxO').value.trim(), next: $('#vxX').value }, 30); toast('Saved'); await again(); } catch (e) { toast(e.message, true); } });
    $$('[data-del]', $('#mbox')).forEach(b => b.onclick = async () => { if (!confirm('Remove this vaccine from the list?')) return; try { await api('DELETE', '/api/vaccine/' + b.dataset.del); await again(); } catch (e) { toast(e.message, true); } });
  }

  /* ============================================================ 14. two pictures side by side */
  function pairDialog(a, b) {
    const fs = (P.files || []).filter(f => /^image\//.test(f.mime || '')).slice().sort((x, y) => x.date < y.date ? -1 : x.date > y.date ? 1 : x.id - y.id);
    if (fs.length < 2) return toast('Two pictures are needed', true);
    const opt = s => fs.map(f => `<option value="${f.id}"${f.id === s ? ' selected' : ''}>${dmy(f.date)} — ${esc(f.title || f.name || 'picture')}</option>`).join('');
    modal(`<h2>${ic('compare')} Two pictures<span class="sp"></span><button class="small" data-z="-1">−</button><button class="small" data-z="1">+</button><button class="small" id="prX" title="Change places">⇄</button><button data-close>✕</button></h2>
      <div class="pair"><div><select id="prA">${opt(a || fs[0].id)}</select><div class="prv"><img alt=""></div></div><div><select id="prB">${opt(b || fs[fs.length - 1].id)}</select><div class="prv"><img alt=""></div></div></div>
      <div class="small muted">Before on the left, after on the right. + and − enlarge both; moving one moves the other.</div>`);
    $('#mbox').classList.add('wide-labs');
    const vs = $$('.prv'), im = vs.map(v => $('img', v)); let z = 1, lock = 0;
    const draw = () => { im[0].src = '/api/file/' + $('#prA').value; im[1].src = '/api/file/' + $('#prB').value; }, size = () => im.forEach(i => { i.style.width = z * 100 + '%'; });
    draw(); $('#prA').onchange = $('#prB').onchange = draw;
    $('#prX').onclick = () => { const x = $('#prA').value; $('#prA').value = $('#prB').value; $('#prB').value = x; draw(); };
    $$('[data-z]', $('#mbox')).forEach(b => b.onclick = () => { z = Math.min(6, Math.max(1, z * (b.dataset.z > 0 ? 1.4 : 1 / 1.4))); size(); });
    vs.forEach((v, i) => v.addEventListener('scroll', () => { if (lock === i + 1) { lock = 0; return; } const o = vs[1 - i]; lock = 2 - i; o.scrollLeft = v.scrollLeft / Math.max(1, v.scrollWidth - v.clientWidth) * (o.scrollWidth - o.clientWidth); o.scrollTop = v.scrollTop / Math.max(1, v.scrollHeight - v.clientHeight) * (o.scrollHeight - o.clientHeight); setTimeout(() => { lock = 0; }, 60); }));
    vs.forEach(v => { let s = null; v.onpointerdown = e => { if (e.pointerType !== 'mouse') return; s = [e.clientX, e.clientY, v.scrollLeft, v.scrollTop]; v.setPointerCapture(e.pointerId); }; v.onpointermove = e => { if (s) { v.scrollLeft = s[2] - (e.clientX - s[0]); v.scrollTop = s[3] - (e.clientY - s[1]); } }; v.onpointerup = v.onpointercancel = () => { s = null; }; });
  }
  N.files = () => {
    const h = $('#filesCard h3'); if (!h || !on('pair') || $('#fPair') || (P.files || []).filter(f => /^image\//.test(f.mime || '')).length < 2) return;
    const b = document.createElement('button'); b.id = 'fPair'; b.className = 'small'; b.style.textTransform = 'none'; b.innerHTML = ic('compare') + ' Before / after'; b.onclick = () => pairDialog(); h.appendChild(b);
  };

  /* ============================================================ 15. readings at home */
  function printFrame(html) {
    const f = document.createElement('iframe'); f.style.cssText = 'position:fixed;width:0;height:0;border:0;right:0;bottom:0'; document.body.appendChild(f);
    f.contentDocument.open(); f.contentDocument.write(html); f.contentDocument.close();
    setTimeout(() => { f.contentWindow.focus(); f.contentWindow.print(); setTimeout(() => f.remove(), 3000); }, 400);
  }
  N.printFrame = printFrame;
  function homeSheet(kind, days) {
    const bp = kind !== 'glu', gl = kind !== 'bp', p = P.patient, m = L.meta;
    printFrame(`<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8"><title>&nbsp;</title><style>@page{size:A4;margin:11mm 12mm}body{font:11pt/1.5 Tahoma,Arial,sans-serif;margin:0;color:#111;direction:rtl}
      h1{font-size:16pt;margin:0;text-align:center}.hd{display:flex;justify-content:space-between;border-bottom:1.5px solid #333;padding-bottom:2mm;margin:2mm 0 3mm;font-size:11pt}
      table{border-collapse:collapse;width:100%;table-layout:fixed}td,th{border:1.2px solid #333;text-align:center;height:${days > 14 ? 6.8 : 11.5}mm;padding:0}th{height:auto;padding:1.5mm 1mm;background:#eee;font-size:10.5pt;-webkit-print-color-adjust:exact;print-color-adjust:exact}
      .sl{color:#999;font-size:15pt}ul{margin:3mm 0 0;padding-right:5mm;font-size:10pt;line-height:1.7}</style></head><body><h1>جدول ${bp && gl ? 'الضغط والسكر' : bp ? 'ضغط الدم' : 'السكر'} في البيت</h1>
      <div class="hd"><span>الاسم: <b>${esc(p.name)}</b></span><span>${esc(m.clinic_name || '')}</span><span>رقم الملف: <b dir="ltr">${p.id}</b></span></div>
      <table><tr><th rowspan="2" style="width:24mm">التاريخ<br><small>يوم / شهر</small></th>${bp ? '<th colspan="2">ضغط الدم (الأعلى / الأدنى)</th>' : ''}${gl ? '<th colspan="2">السكر (ملغم/دسل)</th>' : ''}</tr>
      <tr>${bp ? '<th>صباحاً</th><th>مساءً</th>' : ''}${gl ? '<th>صائماً</th><th>بعد الأكل بساعتين</th>' : ''}</tr>
      ${Array.from({ length: days }, () => `<tr><td><span class="sl">/</span></td>${bp ? '<td><span class="sl">/</span></td><td><span class="sl">/</span></td>' : ''}${gl ? '<td></td><td></td>' : ''}</tr>`).join('')}</table>
      <ul>${bp ? '<li>اجلس مرتاحاً 5 دقائق قبل القياس، وظهرك مسنود وذراعك على مستوى القلب، ولا تتكلم أثناءه. لا تدخن ولا تشرب القهوة قبله بنصف ساعة.</li>' : ''}<li>اكتب الأرقام كاملة وواضحة كما تظهر في الجهاز، مثل 130 / 80، ولا تكتب من الذاكرة.</li>
      ${gl ? '<li>إذا كان السكر أقل من 70 تناول شيئاً حلواً فوراً وأعد الفحص بعد ربع ساعة.</li>' : ''}<li>أحضر هذه الورقة معك في المراجعة.</li></ul></body></html>`);
  }
  async function homeDialog() {
    const pid = P.patient.id, rs = await api('GET', '/api/home/' + pid); if (!P || P.patient.id !== pid) return;
    const avg = (a, k) => { a = a.filter(r => r[k] != null); return a.length ? Math.round(a.reduce((x, r) => x + r[k], 0) / a.length) : null; };
    const bp = rs.filter(r => r.kind === 'bp'), gl = rs.filter(r => r.kind === 'glu'), days = [...new Set(rs.map(r => r.date))].sort().reverse();
    const since = days.length ? addDays(days[0], -13) : '', nb = bp.filter(r => r.date >= since), ng = gl.filter(r => r.date >= since), fa = ng.filter(r => r.slot === 'fast'), pp = ng.filter(r => r.slot === 'pp');
    const cell = (d, k, s) => { const r = rs.find(x => x.date === d && x.kind === k && x.slot === s); if (!r) return '<td class="muted">—</td>'; const hi = k === 'bp' ? r.v1 >= 135 || r.v2 >= 85 : s === 'fast' ? r.v1 > 130 || r.v1 < 70 : r.v1 > 180 || r.v1 < 70; return `<td${hi ? ' class="lab-hi"' : ''}>${fnum(r.v1, 0)}${r.v2 != null ? '/' + fnum(r.v2, 0) : ''}</td>`; };
    const k = (t, v, x) => v == null ? '' : `<div class="kpi"><b>${v}</b><span>${t}${x ? '<br>' + x : ''}</span></div>`, mb = avg(nb, 'v1'), md = avg(nb, 'v2');
    const ser = bp.map(r => ({ date: r.date, value: r.v1, value2: r.v2 }));
    const close = modal(`<h2>${ic('home')} Home readings — <span class="ar">${esc(P.patient.name)}</span><span class="sp"></span><button data-close>✕</button></h2>
      <div class="actions" style="border:0;margin:0 0 10px;padding:0"><button class="primary" id="hmR">📷 Read the sheet</button><button id="hmT">✏️ Type</button><select id="hmK"><option value="both">BP + sugar</option><option value="bp">BP only</option><option value="glu">Sugar only</option></select><select id="hmN"><option>14</option><option>28</option></select><button id="hmP">🖨 Print a sheet</button></div>
      ${rs.length ? `<div class="kpis">${k('Mean BP, last 14 days', mb != null ? mb + '/' + (md != null ? md : '?') : null, `${nb.length} readings · ${mb >= 135 || md >= 85 ? '<b style="font-size:inherit;display:inline;color:var(--warn)">135/85 or more: high at home</b>' : 'below 135/85'}`)}${k('Readings 135/85 or more', nb.length ? Math.round(nb.filter(r => r.v1 >= 135 || r.v2 >= 85).length * 100 / nb.length) + '%' : null)}${k('Fasting sugar, mean', avg(fa, 'v1'), fa.length + ' readings · usual target 80–130')}${k('2 h after a meal, mean', avg(pp, 'v1'), pp.length + ' readings · usual target below 180')}${k('Lowest sugar', ng.length ? Math.min(...ng.map(r => r.v1)) : null)}</div>
        ${ser.length > 1 ? lineChart(ser, { target: 135 }, narrow() ? 420 : 820, 240) : ''}
        <table class="t"><thead><tr><th>Date</th><th>BP morning</th><th>BP evening</th><th>Fasting</th><th>After meal</th><th></th></tr></thead><tbody>${days.map(d => `<tr><td style="white-space:nowrap">${dmy(d)}</td>${cell(d, 'bp', 'am')}${cell(d, 'bp', 'pm')}${cell(d, 'glu', 'fast')}${cell(d, 'glu', 'pp')}<td style="text-align:right"><button class="small danger" data-del="${d}">✕</button></td></tr>`).join('')}</tbody></table>`
      : '<p class="muted">No readings yet. Print a sheet for the patient; at the next visit photograph it here.</p>'}`);
    $('#mbox').classList.add('wide-labs');
    $('#hmP').onclick = () => homeSheet($('#hmK').value, +$('#hmN').value);
    $('#hmT').onclick = () => homeTable(pid, [], '');
    $('#hmR').onclick = () => { if (typeof needKey === 'function' && needKey()) return; if (window.A4Cam) A4Cam.open(f => f && homeRead(pid, f)); else { const i = document.createElement('input'); i.type = 'file'; i.accept = 'image/*,application/pdf'; i.onchange = () => i.files[0] && homeRead(pid, i.files[0]); i.click(); } };
    $$('[data-del]', $('#mbox')).forEach(b => b.onclick = async () => { if (!confirm('Remove the readings of ' + dmy(b.dataset.del) + '?')) return; try { await api('DELETE', '/api/home', { patient_id: pid, date: b.dataset.del }); close(); homeDialog(); } catch (e) { toast(e.message, true); } });
  }
  async function homeRead(pid, f) {
    toast('Reading the sheet… (10–30 s)');
    try {
      const r = await api('POST', '/api/file', Object.assign(await fileToPayload(f), { patient_id: pid, visit_id: P && P.patient.id === pid ? VIS.id : null, date: todayISO(), name: f.name || 'home.jpg', title: 'Home readings' }), 120);
      if (P && P.patient.id === pid) reloadPatient(pid).catch(() => { });
      const d = await api('POST', '/api/ai_home', { file_id: r.id }, 180);
      if (!P || P.patient.id !== pid) return toast('The sheet is attached to its file; the readings were not saved — open Home readings there and read it again', true);
      homeTable(pid, d.rows || [], (d.unclear || []).join(' · '), r.id);
    } catch (e) { toast(e.message, true); }
  }
  function homeTable(pid, rows, unclear, fid) {
    const C = [['am', 'BP morning'], ['pm', 'BP evening'], ['fast', 'Fasting'], ['pp', 'After meal']], v = (a, b) => a == null ? '' : a + (b != null ? '/' + b : '');
    const row = r => `<tr><td><input type="date" data-c="date" value="${esc(r.date || '')}"></td>${[v(r.am_sys, r.am_dia), v(r.pm_sys, r.pm_dia), v(r.fasting), v(r.after_meal)].map((x, i) => `<td><input data-c="${C[i][0]}" data-lang="en" inputmode="numeric" value="${esc(x)}" style="width:86px" placeholder="${i < 2 ? '130/80' : ''}"></td>`).join('')}</tr>`;
    if (!rows.length) rows = Array.from({ length: 7 }, (_, i) => ({ date: addDays(todayISO(), -i) }));
    const close = modal(`<h2>${ic('home')} ${fid ? 'Check what was read' : 'Home readings'}<span class="sp"></span><button data-close>✕</button></h2>${fid ? `<div class="small muted" style="margin-bottom:6px">Compare with the sheet, correct, then save. Nothing is saved before that. ${unclear ? '<b class="lab-hi">Not clear: ' + esc(unclear) + '</b>' : ''}</div>` : ''}
      <div class="${fid ? 'hmc' : ''}">${fid ? `<div class="prv"><img src="/api/file/${fid}" alt="" style="width:100%"></div>` : ''}<div style="overflow:auto"><table class="t hmt"><thead><tr><th>Date</th>${C.map(c => `<th>${c[1]}</th>`).join('')}</tr></thead><tbody>${rows.map(row).join('')}</tbody></table><button class="small" id="hmM">+ Day</button></div></div>
      <div class="foot"><button data-close>Cancel</button><button class="primary" id="hmS">Save</button></div>`);
    $('#mbox').classList.add('wide-labs');
    $('#hmM').onclick = () => { const l = $$('.hmt [data-c=date]').pop(); $('.hmt tbody').insertAdjacentHTML('beforeend', row({ date: l && l.value ? addDays(l.value, 1) : '' })); };
    $('#hmS').onclick = () => once('home', async () => {
      const out = [], bad = []; $$('.hmt tbody tr').forEach(tr => { const g = c => $(`[data-c=${c}]`, tr).value.trim().replace(/[٠-٩]/g, x => '٠١٢٣٤٥٦٧٨٩'.indexOf(x)).replace(/[۰-۹]/g, x => '۰۱۲۳۴۵۶۷۸۹'.indexOf(x)), d = g('date');
        [['am', 'bp'], ['pm', 'bp'], ['fast', 'glu'], ['pp', 'glu']].forEach(([s, kind]) => { const t = g(s); if (!t) return; const m = kind === 'bp' ? /^(\d{2,3})\s*[/\\\-\s]\s*(\d{2,3})$/.exec(t) : /^(\d{2,3})$/.exec(t); if (!m || !d) { bad.push(t); $(`[data-c=${s}]`, tr).classList.add('abn'); return; } out.push({ date: d, kind, slot: s, v1: +m[1], v2: m[2] ? +m[2] : null }); }); });
      if (bad.length) return toast('Not understood: ' + bad.join(', ') + ' — write 130/80 or 125, with its date', true);
      if (!out.length) return toast('No readings', true);
      try { const r = await api('POST', '/api/home', { patient_id: pid, rows: out, source: fid ? 'sheet' : 'manual' }, 30); toast(r.n + ' readings saved'); close(); if (P && P.patient.id === pid) homeDialog(); } catch (e) { toast(e.message, true); }
    });
  }

  /* ============================================================ 16. QR code on the prescription · 17. WhatsApp after the visit */
  const rxLink = (x, meds) => api('POST', '/api/rx_link', { clinic: L.meta.clinic_name || L.meta.doctor_name || '', date: x.date, follow_up: x.follow_up || '', lines: meds }, 15).then(r => r.url);
  N.qrSvg = (text, mm) => {
    const q = qrcode(0, 'L'); q.addData(text, 'Byte'); q.make(); const n = q.getModuleCount(); let d = '';
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (q.isDark(r, c)) { let w = 1; while (c + w < n && q.isDark(r, c + w)) w++; d += `M${c} ${r}h${w}v1h-${w}z`; c += w - 1; }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-3 -3 ${n + 6} ${n + 6}" style="width:${mm}mm;height:${mm}mm;background:#fff;flex:none" shape-rendering="crispEdges"><path d="${d}" fill="#000"/></svg>`;
  };
  N.rxQr = async (x, meds) => {                    // under the medicines, where there is room for it
    if (!on('rxqr')) return '';
    const h = +rxLayout(L.meta.rx_header === '0').body.h || 100, room = h - meds.length * 7.5 - (x.follow_up ? 11 : 0); if (room < 27) return '';
    try { return `<div class="rxqr" dir="rtl" style="display:flex;gap:3mm;align-items:center;margin-top:5mm;font:8.5pt/1.4 Tahoma,Arial">${N.qrSvg(await rxLink(x, meds), Math.min(29, room - 5))}<span>صوّر الرمز بهاتفك<br>لقراءة أو سماع تعليمات الأدوية</span></div>`; } catch (e) { return ''; }
  };
  async function waAfter() {
    if (VIS.medTyped) saveMeds(true); await saveVisitNow();
    const x = curVisit(), p = P.patient, meds = currentMeds(); if (!x) return;
    const fu = x.follow_up ? `${DAY_AR[new Date(x.follow_up + 'T12:00:00').getDay()]} ${dmy(x.follow_up)}` : '', o = { m: true, p: false, f: true, q: on('rxqr') };
    const link = on('rxqr') && meds.length ? await rxLink(x, meds).catch(() => '') : '';
    const text = () => [`مرحباً ${p.name}،`, `شكراً لزيارتكم ${L.meta.clinic_name || 'العيادة'} بتاريخ ${dmy(x.date)}.`, o.m && meds.length ? '\n*العلاج:*\n' + meds.map((m, i) => `${i + 1}. ${m}`).join('\n') : '', o.p && x.plan ? '\n*التعليمات:*\n' + x.plan : '', o.f && fu ? `\n*موعد المراجعة:* ${fu}` : '', o.q && link ? '\nلقراءة التعليمات أو سماعها:\n' + link : '', '\n' + (L.meta.wa_after || 'نتمنى لكم الشفاء العاجل. لا توقفوا علاجاً مزمناً دون سؤال الطبيب، وعند أي أعراض شديدة راجعوا الطوارئ.')].filter(Boolean).join('\n');
    const close = modal(`<h2>${ic('wa')} WhatsApp after the visit<span class="sp"></span><button data-close>✕</button></h2>
      <div class="row waop">${[['m', 'Medicines', meds.length], ['f', 'Review date', fu], ['p', 'Plan', x.plan], ['q', 'Link to the instructions', link]].map(([k, l, has]) => has ? `<label class="chk" style="flex-direction:row;gap:6px;align-items:center"><input type="checkbox" data-o="${k}"${o[k] ? ' checked' : ''}> ${l}</label>` : '').join('')}</div>
      <textarea id="waX" class="nosc" rows="13" dir="rtl" style="width:100%"></textarea>
      <div class="small muted">${waNumber(p.phone) ? 'To ' + esc(p.phone) : '<b class="lab-hi">No mobile number in the file</b>'} · WhatsApp opens with the message ready; it is sent only when you press send there.</div>
      <div class="foot"><button id="waL" title="The last lines of every message">Closing words…</button><span class="sp"></span><button data-close>Cancel</button><button class="primary" id="waG"${waNumber(p.phone) ? '' : ' disabled'}>${ic('wa')} Open WhatsApp</button></div>`);
    const t = $('#waX'); t.value = text();
    $$('[data-o]', $('#mbox')).forEach(i => i.onchange = () => { o[i.dataset.o] = i.checked; t.value = text(); });
    $('#waL').onclick = async () => { const v = prompt('Closing words of every message:', L.meta.wa_after || 'نتمنى لكم الشفاء العاجل. لا توقفوا علاجاً مزمناً دون سؤال الطبيب، وعند أي أعراض شديدة راجعوا الطوارئ.'); if (v == null) return; try { await api('PUT', '/api/meta', { wa_after: v.trim() }); await loadLists(); t.value = text(); } catch (e) { toast(e.message, true); } };
    $('#waG').onclick = () => { window.open('https://wa.me/' + waNumber(p.phone) + '?text=' + encodeURIComponent(t.value), '_blank'); close(); };
  }

  /* ============================================================ 7. the same as the last visit */
  function likeLast() {
    const x = curVisit(), root = $('#vedit'); if (!x) return;
    const prev = P.visits.find(y => y.id !== x.id && (y.date < x.date || (y.date === x.date && y.id < x.id)) && ((y.meds || []).length || y.plan || y.diagnosis)); if (!prev) return toast('No visit before this one', true);
    const did = [], cur = currentMeds(), names = cur.map(medName), more = (prev.meds || []).filter(l => !cur.includes(l) && !names.includes(medName(l)));
    if (more.length) { renderMeds(cur.concat(more)); saveMeds(); did.push(more.length + ' medicine' + (more.length > 1 ? 's' : '')); }
    [['plan', 'plan'], ['diagnosis', 'diagnosis']].forEach(([k, l]) => { const el = $(`[data-k=${k}]`, root); if (el && !el.value.trim() && prev[k]) { el.value = prev[k]; visitChanged(k, el.value); el.dispatchEvent(new Event('input', { bubbles: true })); did.push(l); } });
    toast(did.length ? 'From ' + dmy(prev.date) + ': ' + did.join(', ') : 'Nothing to add — this visit has them already');
  }

  /* ============================================================ the patient's page and the visit: the buttons of what is on */
  N.patient = () => {
    ordersStrip(); N.files();
    const sep = $('.ptnav .ptsep'); if (!sep) return;
    [['timeline', 'line', 'Timeline', timelineDialog], ['medchart', 'pill', 'Med chart', () => medChartDialog()], ['homebp', 'home', 'Home readings', homeDialog], ['vaccines', 'syringe', 'Vaccines', vaccineDialog], ['history', 'history', 'Changes', historyDialog]].forEach(([f, i, l, fn]) => {
      if (!on(f)) return; const b = document.createElement('button'); b.id = 'nf_' + f; b.innerHTML = `<i class="pte">${ic(i)}</i><span>${l}</span>`; b.onclick = () => once('nf' + f, () => Promise.resolve(fn()).catch(e => toast(e.message, true))); sep.before(b);
    });
  };
  N.visit = () => {
    const t = $('#vedit .vtop'), rx = $('#pRx'); if (!t || !rx) return;
    const add = (id, html, title, fn, before) => { const b = document.createElement('button'); b.id = id; b.innerHTML = html; b.title = title; b.onclick = fn; before ? rx.before(b) : rx.after(b); };
    if (on('waafter')) add('pWaA', ic('wa') + ' WhatsApp', 'The treatment and the review date in a WhatsApp message', () => once('waA', waAfter));
    if (on('likelast') && P.visits.length > 1) add('pLike', '⏮️ Like last visit', 'The medicines, plan and diagnosis of the visit before — fills what is empty only', likeLast, true);
  };

  /* ============================================================ 20. monthly reports */
  async function monthDialog(m) {
    const [r, c] = await Promise.all([api('GET', '/api/month_html?m=' + m, null, 60), api('GET', '/api/months')]);
    modal(`<h2>${ic('report')} ${esc((c.months.find(x => x.m === m) || {}).name || m)}<span class="sp"></span><button id="mrP">🖨 Print</button>${c.can_pdf ? `<button class="primary" id="mrF">PDF</button>` : ''}<button data-close>✕</button></h2>
      <iframe id="mrI" title="Report" style="width:100%;height:70vh;border:1px solid var(--line);border-radius:8px;background:#fff"></iframe>${c.can_pdf ? '' : '<div class="small muted">For a PDF: Print, then choose «Save as PDF» as the printer.</div>'}`);
    $('#mbox').classList.add('wide-labs');
    $('#mrI').srcdoc = r.html.replace('<style>', '<style>body{padding:16px!important}'); $('#mrP').onclick = () => printFrame(r.html);
    if ($('#mrF')) $('#mrF').onclick = () => once('pdf', async () => { const b = $('#mrF'); b.disabled = true; b.textContent = '…'; try { const x = await fetch('/api/month_pdf?m=' + m); if (!x.ok) throw new Error((await x.json()).error); const u = URL.createObjectURL(await x.blob()), a = document.createElement('a'); a.href = u; a.download = 'Report ' + m + '.pdf'; a.click(); setTimeout(() => URL.revokeObjectURL(u), 60000); } catch (e) { toast(e.message, true); } if (b.isConnected) { b.disabled = false; b.textContent = 'PDF'; } });
  }
  EXTRA_TABS.monthly = async (pane, card) => {
    const d = await api('GET', '/api/months'); if (!pane.isConnected || localStorageGet('setTab') !== 'monthly') return;
    pane.innerHTML = card('Monthly reports · التقارير الشهرية', `<div class="small muted" style="margin-bottom:8px">New patients, the commonest diagnoses, income and the comparison with the month before. Numbers only, no names. ${d.can_pdf ? `The report of the month that ended is saved by itself as a PDF in <b dir="ltr">${esc(d.folder)}</b>.` : 'On this device a report is printed, or saved as PDF from the print window.'}</div>
      ${d.months.length ? d.months.map((m, i) => `<div class="trr"><b class="ar">${esc(m.name)}</b>${i === 0 && m.m === todayISO().slice(0, 7) ? ' <span class="cnt">not finished</span>' : ''}${m.pdf ? ' <span class="cnt">PDF</span>' : ''}<span class="sp"></span><button class="small primary" data-m="${m.m}">Open</button></div>`).join('') : '<div class="muted">No visits yet.</div>'}`, ' style="max-width:640px"');
    $$('[data-m]', pane).forEach(b => b.onclick = () => once('mon', () => monthDialog(b.dataset.m).catch(e => toast(e.message, true))));
  };
  N.health = h => { const t = h.bktest; if (!t) return null; return ['Test of the backup (weekly)', t.t ? `<span style="color:${t.ok ? 'var(--ok)' : 'var(--warn)'};font-weight:600">${t.ok ? '✅ can be restored' : '⚠️ ' + esc(t.error || 'failed')}</span> · ${agoMin(t.t)}${t.ok ? ` · ${t.patients} patients, ${t.visits} visits` : ''}` : '<span class="muted">not tested yet</span>']; };

  N.lists();
})();
