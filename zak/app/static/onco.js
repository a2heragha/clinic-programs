/* فهو يشفين — Oncology module (clinics whose specialty is oncology).
   Kept in the patient file (patients.onc) and in each visit (visits.onc), so it travels with the normal sync.
   Diagnosis & staging · regimens with BSA / AUC / mg-kg dosing and per-cycle reductions · day-1 checks ·
   CTCAE toxicity per cycle · radiotherapy · tumour-marker trends · chemotherapy order sheet.
   The regimen list is a starting point aligned with common NCCN / ESMO schedules — the doctor confirms every dose. */
(function () {
  const ONC = window.ONC = {};
  const isOnc = () => typeof L !== 'undefined' && L && L.meta && L.meta.specialty === 'oncology';

  // ------------------------------------------------------------------ the regimen library (editable copy per patient)
  // dose units: mg/m2 · mg/kg · AUC (carboplatin, Calvert) · mg (flat); days of the cycle
  const D = (drug, dose, unit, days, route, note) => ({ drug, dose, unit, days, route: route || 'IV', note: note || '' });
  ONC.REGIMENS = [
    { id: 'AC', name: 'AC (dose-dense or q21)', site: 'Breast', every: 21, cycles: 4, drugs: [D('Doxorubicin', 60, 'mg/m2', '1'), D('Cyclophosphamide', 600, 'mg/m2', '1')], emeto: 'High' },
    { id: 'Tw', name: 'Paclitaxel weekly', site: 'Breast', every: 7, cycles: 12, drugs: [D('Paclitaxel', 80, 'mg/m2', '1')], emeto: 'Low' },
    { id: 'TC', name: 'TC (docetaxel + cyclophosphamide)', site: 'Breast', every: 21, cycles: 4, drugs: [D('Docetaxel', 75, 'mg/m2', '1'), D('Cyclophosphamide', 600, 'mg/m2', '1')], emeto: 'Moderate' },
    { id: 'TCHP', name: 'TCHP', site: 'Breast HER2+', every: 21, cycles: 6, drugs: [D('Docetaxel', 75, 'mg/m2', '1'), D('Carboplatin', 6, 'AUC', '1'), D('Trastuzumab', 6, 'mg/kg', '1', 'IV', 'loading 8 mg/kg cycle 1'), D('Pertuzumab', 420, 'mg', '1', 'IV', 'loading 840 mg cycle 1')], emeto: 'Moderate' },
    { id: 'H', name: 'Trastuzumab q21', site: 'Breast HER2+', every: 21, cycles: 17, drugs: [D('Trastuzumab', 6, 'mg/kg', '1', 'IV', 'loading 8 mg/kg')], emeto: 'Minimal' },
    { id: 'mFOLFOX6', name: 'mFOLFOX6', site: 'Colorectal / GI', every: 14, cycles: 12, drugs: [D('Oxaliplatin', 85, 'mg/m2', '1'), D('Leucovorin', 400, 'mg/m2', '1'), D('Fluorouracil bolus', 400, 'mg/m2', '1'), D('Fluorouracil infusion', 2400, 'mg/m2', '1–2', 'IV 46 h')], emeto: 'Moderate' },
    { id: 'CAPOX', name: 'CAPOX', site: 'Colorectal / GI', every: 21, cycles: 8, drugs: [D('Oxaliplatin', 130, 'mg/m2', '1'), D('Capecitabine', 1000, 'mg/m2', '1–14', 'PO bid')], emeto: 'Moderate' },
    { id: 'FOLFIRI', name: 'FOLFIRI', site: 'Colorectal', every: 14, cycles: 12, drugs: [D('Irinotecan', 180, 'mg/m2', '1'), D('Leucovorin', 400, 'mg/m2', '1'), D('Fluorouracil bolus', 400, 'mg/m2', '1'), D('Fluorouracil infusion', 2400, 'mg/m2', '1–2', 'IV 46 h')], emeto: 'Moderate' },
    { id: 'CAPE', name: 'Capecitabine', site: 'Breast / GI', every: 21, cycles: 8, drugs: [D('Capecitabine', 1250, 'mg/m2', '1–14', 'PO bid')], emeto: 'Low' },
    { id: 'CP', name: 'Carboplatin + Paclitaxel', site: 'Lung / Ovary', every: 21, cycles: 6, drugs: [D('Paclitaxel', 175, 'mg/m2', '1'), D('Carboplatin', 5, 'AUC', '1')], emeto: 'Moderate' },
    { id: 'CisPem', name: 'Cisplatin + Pemetrexed', site: 'Lung (non-squamous) / Mesothelioma', every: 21, cycles: 4, drugs: [D('Pemetrexed', 500, 'mg/m2', '1', 'IV', 'folic acid + B12'), D('Cisplatin', 75, 'mg/m2', '1')], emeto: 'High' },
    { id: 'GC', name: 'Gemcitabine + Cisplatin', site: 'Bladder / Biliary / Lung', every: 21, cycles: 6, drugs: [D('Gemcitabine', 1000, 'mg/m2', '1, 8'), D('Cisplatin', 70, 'mg/m2', '1')], emeto: 'High' },
    { id: 'EP', name: 'Etoposide + Cisplatin', site: 'SCLC / Germ cell', every: 21, cycles: 4, drugs: [D('Cisplatin', 75, 'mg/m2', '1'), D('Etoposide', 100, 'mg/m2', '1–3')], emeto: 'High' },
    { id: 'DocP', name: 'Docetaxel + Prednisone', site: 'Prostate', every: 21, cycles: 10, drugs: [D('Docetaxel', 75, 'mg/m2', '1'), D('Prednisone', 5, 'mg', '1–21', 'PO bid')], emeto: 'Low' },
    { id: 'CisRT', name: 'Cisplatin weekly with RT', site: 'Head & neck / Cervix', every: 7, cycles: 6, drugs: [D('Cisplatin', 40, 'mg/m2', '1')], emeto: 'High' },
    { id: 'TMZRT', name: 'Temozolomide with RT', site: 'Glioma', every: 42, cycles: 1, drugs: [D('Temozolomide', 75, 'mg/m2', '1–42', 'PO daily')], emeto: 'Moderate' },
    { id: 'Pembro', name: 'Pembrolizumab', site: 'Immunotherapy', every: 21, cycles: 35, drugs: [D('Pembrolizumab', 200, 'mg', '1')], emeto: 'Minimal' },
    { id: 'RCHOP', name: 'R-CHOP', site: 'Lymphoma', every: 21, cycles: 6, drugs: [D('Rituximab', 375, 'mg/m2', '1'), D('Cyclophosphamide', 750, 'mg/m2', '1'), D('Doxorubicin', 50, 'mg/m2', '1'), D('Vincristine', 1.4, 'mg/m2', '1', 'IV', 'max 2 mg'), D('Prednisone', 100, 'mg', '1–5', 'PO')], emeto: 'High' },
    { id: 'custom', name: 'Custom regimen', site: '', every: 21, cycles: 6, drugs: [], emeto: '' },
  ];
  const SITES = ['Breast', 'Lung', 'Colon', 'Rectum', 'Stomach', 'Oesophagus', 'Pancreas', 'Liver', 'Biliary', 'Ovary', 'Cervix', 'Endometrium', 'Prostate', 'Bladder', 'Kidney', 'Testis', 'Head & neck', 'Thyroid', 'Brain', 'Lymphoma', 'Leukaemia', 'Myeloma', 'Sarcoma', 'Melanoma', 'Unknown primary', 'Other'];
  const MARKERS = ['ER', 'PR', 'HER2', 'Ki-67', 'EGFR', 'ALK', 'ROS1', 'PD-L1', 'KRAS', 'NRAS', 'BRAF', 'MSI / MMR', 'BRCA1/2', 'PSA', 'Other'];
  const TOX = ['Neutropenia', 'Febrile neutropenia', 'Anaemia', 'Thrombocytopenia', 'Nausea', 'Vomiting', 'Diarrhoea', 'Mucositis', 'Peripheral neuropathy', 'Fatigue', 'Hand-foot syndrome', 'Rash', 'Alopecia', 'Nephrotoxicity', 'Hepatotoxicity', 'Infusion reaction', 'Immune-related'];
  // day-1 limits (defaults; each regimen copy can change them)
  const CHECKS = [['ANC', 'ANC', '≥', 1.5, '×10⁹/L'], ['PLT', 'Platelets', '≥', 100, '×10⁹/L'], ['HB', 'Haemoglobin', '≥', 8, 'g/dL'], ['TBIL', 'Bilirubin', '≤', 1.5, 'mg/dL'], ['CRCL', 'CrCl', '≥', 50, 'mL/min']];

  // ------------------------------------------------------------------ helpers
  const onc = () => { try { return JSON.parse(P.patient.onc || '{}') || {}; } catch (e) { return {}; } };
  const vonc = v => { try { return JSON.parse((v || {}).onc || '{}') || {}; } catch (e) { return {}; } };
  const r1 = x => Math.round(x * 10) / 10;
  const lastLab = code => { const xs = (P.labs || []).filter(l => l.code === code && l.value != null && l.value !== ''); return xs.length ? xs[xs.length - 1] : null; };
  const lastVital = k => { for (const v of P.visits || []) if (v[k]) return +v[k]; return null; };
  const ageNow = () => ageAt(P.patient, new Date().toISOString().slice(0, 10));
  function body() {
    const w = lastVital('weight'), h = lastVital('height') || P.patient.height;
    const cr = lastLab('CREAT'), age = ageNow();
    const bsa = C.bsa(w, h), crcl = cr ? C.crcl(+cr.value, age, w, P.patient.gender) : null;
    return { w, h, bsa, crcl, cr: cr ? +cr.value : null, age };
  }
  // one drug's dose: mg/m2 × BSA (cap 2.0 when chosen) · AUC × (CrCl + 25), CrCl capped at 125 · mg/kg × weight · flat
  function doseOf(d, b, cap) {
    const n = +d.dose; if (!n) return null;
    if (d.unit === 'mg/m2') return b.bsa ? n * Math.min(b.bsa, cap ? 2 : 99) : null;
    if (d.unit === 'AUC') return b.crcl ? n * (Math.min(b.crcl, 125) + 25) : null;
    if (d.unit === 'mg/kg') return b.w ? n * b.w : null;
    return n;
  }
  // the file as the program has it now (another device may have changed it since this page was opened), then the change on top of it
  async function freshOnc() {
    const pid = P.patient.id, d = await api('GET', '/api/patient/' + pid, null, 30);
    if (d && P.patient.id === pid) P.patient.onc = d.patient.onc;
    return onc();
  }
  async function saveOnc(o) {
    const pid = P.patient.id;
    await api('PUT', '/api/patient/' + pid, { onc: JSON.stringify(o) }, 30);
    if (P.patient.id === pid) P.patient.onc = JSON.stringify(o);
  }

  // ------------------------------------------------------------------ the Oncology tab
  ONC.render = function () {
    const box = document.getElementById('oncPane'); if (!box || !P) return;
    const o = onc(), dx = o.dx || {}, regs = o.regimens || [], rt = o.rt || [], b = body();
    const cycles = (P.visits || []).map(v => ({ v, c: vonc(v) })).filter(x => x.c.reg);
    box.innerHTML = `
    <div class="card onc"><h3>🎗️ Diagnosis &amp; staging<span class="sp"></span><button class="small" id="oDx">✏️ Edit</button></h3>
      ${dx.site ? `<div class="odx"><b>${esc(dx.site)}</b>${dx.histology ? ' — ' + esc(dx.histology) : ''}${dx.date ? ` <span class="muted">· diagnosed ${dmy(dx.date)}</span>` : ''}</div>
        <div class="ochips">${dx.t || dx.n || dx.m ? `<span>T${esc(dx.t || 'x')} N${esc(dx.n || 'x')} M${esc(dx.m || 'x')}</span>` : ''}${dx.stage ? `<span class="st">Stage ${esc(dx.stage)}</span>` : ''}
        ${dx.ecog !== undefined && dx.ecog !== '' ? `<span>ECOG ${esc(dx.ecog)}</span>` : ''}${dx.intent ? `<span>${esc(dx.intent)}</span>` : ''}${dx.plan ? `<span>Treatment: ${esc(dx.plan)}</span>` : ''}${dx.note ? `<span class="st">${esc(dx.note)}</span>` : ''}
        ${Object.entries(dx.bio || {}).filter(e => e[1]).map(([k, v]) => `<span class="bio">${esc(k)}: ${esc(v)}</span>`).join('')}</div>`
        : '<div class="muted">No oncology diagnosis yet — press Edit.</div>'}
      <div class="olinks"><button class="primary" id="oGuide">📘 Guidelines for this patient</button><span class="muted small">NCCN / ESMO summary · ${esc(ONC.GUIDE_VER || '')}</span></div></div>
    <div class="card onc" id="oFuCard"></div>
    <div class="card onc"><h3>🏥 Hospital &amp; blood<span class="sp"></span>${dx.abo ? `<span class="ochips"><span class="st">🩸 ${esc(dx.abo)}</span></span>` : ''}</h3>
      <div class="orow"><button id="oAdm">🏥 Admission request</button><button id="oTx">🩸 Blood transfusion request</button></div></div>
    <div class="card onc"><h3>💉 Regimens<span class="sp"></span><button class="small primary" id="oReg">+ Start a regimen</button></h3>
      <div class="obody">BSA <b>${b.bsa ? b.bsa.toFixed(2) + ' m²' : '—'}</b> · Weight <b>${b.w || '—'}</b> kg · Height <b>${b.h || '—'}</b> cm · CrCl <b>${b.crcl ? Math.round(b.crcl) + ' mL/min' : '—'}</b>
        ${!b.bsa ? '<span class="warn"> — enter weight and height in a visit</span>' : ''}</div>
      ${regs.length ? regs.map((r, i) => { const n = cycles.filter(x => x.c.reg === r.uid).length;
        return `<div class="oreg${r.status === 'stopped' || r.status === 'completed' ? ' done' : ''}"><div><b>${esc(r.name)}</b> <span class="muted">q${r.every}d · ${n}/${r.cycles} cycles · from ${dmy(r.start)}</span>
          ${r.status && r.status !== 'active' ? `<span class="tagx">${esc(r.status)}</span>` : ''}</div>
          <div class="muted small">${r.drugs.map(d => `${esc(d.drug)} ${d.dose} ${d.unit} d${esc(d.days)}`).join(' · ')}</div>
          <div class="orow"><button class="small" data-cyc="${i}">➕ Cycle ${n + 1} today</button><button class="small" data-redit="${i}">✏️</button>
          <button class="small" data-rstat="${i}">${r.status === 'active' || !r.status ? '⏹ Stop / complete' : '▶ Resume'}</button></div></div>`; }).join('')
        : '<div class="muted">No regimen yet.</div>'}</div>
    <div class="card onc"><h3>🗓️ Cycles</h3>${cycles.length ? `<table class="t otab"><tr><th>Date</th><th>Regimen</th><th>Cycle</th><th>Doses</th><th>Day-1</th><th>Toxicity</th><th></th></tr>
      ${cycles.map(({ v, c }) => `<tr><td>${dmy(v.date)}</td><td>${esc(c.regName || '')}</td><td>${c.no || ''}</td>
        <td class="small">${(c.doses || []).map(d => `${esc(d.drug)} <b>${d.final ?? ''}</b>${d.red ? ` <span class="warn">−${d.red}%</span>` : ''}`).join('<br>')}</td>
        <td>${c.ok === false ? '<span class="warn">held</span>' : c.ok ? '✓' : ''}</td>
        <td class="small">${Object.entries(c.tox || {}).filter(e => +e[1] > 0).map(([k, g]) => `${esc(k)} G${g}`).join(', ')}</td>
        <td><button class="small" data-cv="${v.id}">Open</button> <button class="small" data-pr="${v.id}">🖨</button></td></tr>`).join('')}</table>` : '<div class="muted">Cycles appear here once given.</div>'}</div>
    <div class="card onc"><h3>☢️ Radiotherapy<span class="sp"></span><button class="small" id="oRt">+ Course</button></h3>
      ${rt.length ? rt.map((x, i) => `<div class="oreg"><b>${esc(x.site)}</b> — ${esc(x.dose)} Gy / ${esc(x.fx)} fx ${x.technique ? '· ' + esc(x.technique) : ''}
        <span class="muted">${x.start ? dmy(x.start) : ''}${x.end ? ' → ' + dmy(x.end) : ''}</span> <button class="small" data-rt="${i}">✏️</button></div>`).join('') : '<div class="muted">No radiotherapy recorded.</div>'}</div>
    <div class="card onc"><h3>📈 Tumour markers</h3><div class="ochips">${['CEA', 'CA153', 'CA125', 'CA199', 'AFP', 'BHCG', 'LDH', 'PSA'].map(c => { const l = lastLab(c);
      const t = (L.lab_tests || []).find(x => x.code === c); return t ? `<button class="small" data-mk="${c}">${esc(t.name)}${l ? ` <b>${esc(l.value)}</b> <span class="muted">${dmy(l.date)}</span>` : ''}</button>` : ''; }).join('')}</div></div>`;
    $('#oDx').onclick = editDx;
    $('#oGuide').onclick = () => ONC.showGuide(dx.site, ONC.treatments());
    fuCard();
    $('#oAdm').onclick = admissionDialog;
    $('#oTx').onclick = transfusionDialog;
    $('#oReg').onclick = () => editReg(null);
    $('#oRt').onclick = () => editRt(null);
    $$('[data-redit]', box).forEach(x => x.onclick = () => editReg(+x.dataset.redit));
    $$('[data-rstat]', box).forEach(x => x.onclick = async () => { const o2 = await freshOnc(), r = (o2.regimens || [])[+x.dataset.rstat]; if (!r) return ONC.render();
      r.status = !r.status || r.status === 'active' ? (prompt('Stopped or completed? (type: stopped / completed)', 'completed') || 'completed') : 'active'; await saveOnc(o2); ONC.render(); });
    $$('[data-cyc]', box).forEach(x => x.onclick = () => cycleDialog(+x.dataset.cyc));
    $$('[data-cv]', box).forEach(x => x.onclick = () => { ptShow('visit'); const v = P.visits.find(y => y.id === +x.dataset.cv); if (v && typeof openVisit === 'function') openVisit(v.id); });
    $$('[data-pr]', box).forEach(x => x.onclick = () => printOrder(P.visits.find(y => y.id === +x.dataset.pr)));
    $$('[data-rt]', box).forEach(x => x.onclick = () => editRt(+x.dataset.rt));
    $$('[data-mk]', box).forEach(x => x.onclick = () => chartDialog(x.dataset.mk));
    const n = document.getElementById('ptn_onc'); if (n) n.textContent = cycles.length || '';
  };

  function editDx() {
    const o = onc(), dx = o.dx || {};
    const close = modal(`<h2>Diagnosis &amp; staging<span class="sp"></span><button data-close>✕</button></h2>
      <div class="row"><label class="grow">Primary site<input id="dSite" list="dSites" value="${esc(dx.site || '')}"><datalist id="dSites">${SITES.map(s => `<option>${s}</option>`).join('')}</datalist></label>
        <label class="grow">Histology<input id="dHist" value="${esc(dx.histology || '')}" placeholder="e.g. Invasive ductal carcinoma, grade 2"></label></div>
      <div class="row"><label>Date of diagnosis<input type="date" id="dDate" value="${esc(dx.date || '')}"></label>
        <label>T<input id="dT" value="${esc(dx.t || '')}" style="width:70px"></label><label>N<input id="dN" value="${esc(dx.n || '')}" style="width:70px"></label><label>M<input id="dM" value="${esc(dx.m || '')}" style="width:70px"></label>
        <label>Stage<input id="dSt" value="${esc(dx.stage || '')}" style="width:90px" placeholder="IIA"></label>
        <label>ECOG<select id="dEcog"><option></option>${[0, 1, 2, 3, 4].map(e => `<option${String(dx.ecog) === String(e) ? ' selected' : ''}>${e}</option>`).join('')}</select></label>
        <label>Blood group<select id="dAbo"><option></option>${['O+', 'O−', 'A+', 'A−', 'B+', 'B−', 'AB+', 'AB−'].map(e => `<option${dx.abo === e ? ' selected' : ''}>${e}</option>`).join('')}</select></label>
        <label>Intent<select id="dInt"><option></option>${['Curative', 'Adjuvant', 'Neoadjuvant', 'Palliative'].map(e => `<option${dx.intent === e ? ' selected' : ''}>${e}</option>`).join('')}</select></label></div>
      <div class="small muted" style="margin-top:8px">Biomarkers</div>
      <div class="obio">${MARKERS.map(m => `<label>${m}<input data-bio="${esc(m)}" value="${esc((dx.bio || {})[m] || '')}" placeholder="—"></label>`).join('')}</div>
      <div class="foot"><span class="sp"></span><button data-close>Cancel</button><button class="primary" id="dSave">Save</button></div>`);
    $('#dSave').onclick = async () => {
      const bio = {}; $$('[data-bio]').forEach(i => { if (i.value.trim()) bio[i.dataset.bio] = i.value.trim(); });
      const o2 = await freshOnc(); o2.dx = { ...(o2.dx || {}), site: $('#dSite').value.trim(), histology: $('#dHist').value.trim(), date: $('#dDate').value, t: $('#dT').value.trim(), n: $('#dN').value.trim(),
        m: $('#dM').value.trim(), stage: $('#dSt').value.trim(), ecog: $('#dEcog').value, intent: $('#dInt').value, abo: $('#dAbo').value, bio };
      await saveOnc(o2); close(); ONC.render(); toast('Saved');
    };
  }

  function editReg(i) {
    const o = onc(); const cur = i == null ? null : o.regimens[i];
    let r = cur ? JSON.parse(JSON.stringify(cur)) : null;
    const close = modal(`<h2>${cur ? 'Edit regimen' : 'Start a regimen'}<span class="sp"></span><button data-close>✕</button></h2>
      ${cur ? '' : `<label>From the list<select id="rPick"><option value="">— choose —</option>${ONC.REGIMENS.map(x => `<option value="${x.id}">${esc(x.name)}${x.site ? ' — ' + esc(x.site) : ''}</option>`).join('')}</select></label>`}
      <div id="rForm"></div>
      <div class="small muted" style="margin-top:8px">Doses are a starting point from common NCCN / ESMO schedules — confirm each one for this patient.</div>
      <div class="foot"><span class="sp"></span><button data-close>Cancel</button><button class="primary" id="rSave">Save</button></div>`);
    const form = () => {
      if (!r) { $('#rForm').innerHTML = ''; return; }
      $('#rForm').innerHTML = `<div class="row"><label class="grow">Name<input id="rName" value="${esc(r.name)}"></label><label>Every (days)<input id="rEvery" type="number" value="${r.every}" style="width:80px"></label>
        <label>Cycles<input id="rCyc" type="number" value="${r.cycles}" style="width:70px"></label><label>Start<input id="rStart" type="date" value="${r.start || (typeof todayISO === 'function' ? todayISO() : '')}"></label>
        <label><input type="checkbox" id="rCap"${r.cap ? ' checked' : ''}> BSA cap 2.0</label></div>
        <table class="t otab" id="rDrugs"><tr><th>Drug</th><th>Dose</th><th>Unit</th><th>Days</th><th>Route</th><th>Note</th><th></th></tr>
        ${r.drugs.map((d, k) => `<tr data-k="${k}"><td><input data-f="drug" value="${esc(d.drug)}"></td><td><input data-f="dose" value="${esc(d.dose)}" style="width:70px"></td>
          <td><select data-f="unit">${['mg/m2', 'AUC', 'mg/kg', 'mg'].map(u => `<option${u === d.unit ? ' selected' : ''}>${u}</option>`).join('')}</select></td>
          <td><input data-f="days" value="${esc(d.days)}" style="width:60px"></td><td><input data-f="route" value="${esc(d.route)}" style="width:80px"></td><td><input data-f="note" value="${esc(d.note)}"></td>
          <td><button class="small danger" data-x="${k}">✕</button></td></tr>`).join('')}</table>
        <button class="small" id="rAdd">+ Drug</button>`;
      $('#rAdd').onclick = () => { read(); r.drugs.push(D('', '', 'mg/m2', '1')); form(); };
      $$('[data-x]', $('#rForm')).forEach(x => x.onclick = () => { read(); r.drugs.splice(+x.dataset.x, 1); form(); });
    };
    const read = () => {
      if (!r) return;
      r.name = $('#rName').value.trim(); r.every = +$('#rEvery').value || 21; r.cycles = +$('#rCyc').value || 1; r.start = $('#rStart').value; r.cap = $('#rCap').checked;
      r.drugs = $$('#rDrugs tr[data-k]').map(tr => { const g = f => $(`[data-f=${f}]`, tr).value.trim(); return { drug: g('drug'), dose: g('dose'), unit: g('unit'), days: g('days'), route: g('route'), note: g('note') }; }).filter(d => d.drug);
    };
    if ($('#rPick')) $('#rPick').onchange = () => { const t = ONC.REGIMENS.find(x => x.id === $('#rPick').value); r = t ? JSON.parse(JSON.stringify(t)) : null; form(); };
    form();
    $('#rSave').onclick = () => once('reg', async () => {
      read(); if (!r || !r.name || !r.drugs.length) return toast('Choose a regimen and its drugs', true);
      const o2 = await freshOnc(); o2.regimens = o2.regimens || [];
      const at = cur ? o2.regimens.findIndex(y => y.uid === cur.uid) : -1;
      if (cur) o2.regimens[at >= 0 ? at : i] = Object.assign({}, cur, r); else o2.regimens.push(Object.assign({ uid: Date.now().toString(36), status: 'active', doctor: (L.user || {}).name }, r));
      await saveOnc(o2); close(); ONC.render(); toast('Saved');
    });
  }

  // a cycle given today: doses (with reductions), day-1 checks, toxicity of the previous cycle — kept in today's visit
  async function cycleDialog(i) {
    const o = onc(), r = o.regimens[i], b = body();
    const done = (P.visits || []).filter(v => vonc(v).reg === r.uid).length;
    const lab = c => { const l = lastLab(c); return l ? +l.value : null; };
    const vals = { ANC: lab('ANC'), PLT: lab('PLT'), HB: lab('HB'), TBIL: lab('TBIL'), CRCL: b.crcl };
    const prev = (P.visits || []).map(v => vonc(v)).filter(c => c.reg === r.uid)[0];
    const close = modal(`<h2>${esc(r.name)} — cycle ${done + 1}<span class="sp"></span><button data-close>✕</button></h2>
      <div class="row obody"><label>Weight today (kg)<input id="cW" value="${b.w || ''}" inputmode="decimal" style="width:90px"></label>
        <label>Height (cm)<input id="cH" value="${b.h || ''}" inputmode="decimal" style="width:90px"></label>
        <span id="cBody"></span></div>
      <h4>Day-1 checks</h4><div class="ochk">${CHECKS.map(([k, n, op, lim, u]) => { const v = vals[k], ok = v == null ? null : op === '≥' ? v >= lim : v <= lim;
        return `<span class="${ok === false ? 'bad' : ok ? 'good' : ''}">${n} ${v == null ? '—' : r1(v)} <small>${op} ${lim} ${u}</small></span>`; }).join('')}</div>
      <h4>Doses</h4><table class="t otab"><tr><th>Drug</th><th>Dose</th><th>Calculated</th><th>Reduction %</th><th>Final</th><th>Days / route</th></tr>
      ${r.drugs.map((d, k) => { const c = doseOf(d, b, r.cap); const pr = prev && (prev.doses || []).find(x => x.drug === d.drug);
        return `<tr data-k="${k}"><td>${esc(d.drug)}${d.note ? `<div class="muted small">${esc(d.note)}</div>` : ''}</td><td>${d.dose} ${d.unit}</td><td data-calc></td>
          <td><input data-red value="${pr && pr.red ? pr.red : ''}" style="width:60px" inputmode="numeric"></td><td><input data-final style="width:80px"> mg</td>
          <td class="small">d${esc(d.days)} ${esc(d.route)}</td></tr>`; }).join('')}</table>
      <h4>Toxicity since the last cycle (CTCAE grade)</h4><div class="otox">${TOX.map(t => `<label>${t}<select data-tox="${t}">${[0, 1, 2, 3, 4].map(g => `<option>${g}</option>`).join('')}</select></label>`).join('')}</div>
      <label style="display:flex;gap:6px;margin-top:8px"><input type="checkbox" id="cHold"> Hold this cycle (not given today)</label>
      <div class="foot"><span class="sp"></span><button data-close>Cancel</button><button class="primary" id="cSave">Save in today's visit</button></div>`);
    const recalc = () => {   // weight / height typed here recompute BSA, CrCl and every dose
      b.w = +$('#cW').value || null; b.h = +$('#cH').value || null; b.bsa = C.bsa(b.w, b.h);
      b.crcl = b.cr ? C.crcl(b.cr, b.age, b.w, P.patient.gender) : null;
      $('#cBody').innerHTML = `BSA <b>${b.bsa ? b.bsa.toFixed(2) : '—'}</b> m² · CrCl <b>${b.crcl ? Math.round(b.crcl) : '—'}</b> mL/min${b.cr ? '' : ' <span class="warn">(no creatinine — carboplatin cannot be calculated)</span>'}${r.cap ? ' · BSA capped at 2.0' : ''}`;
      $$('tr[data-k]').forEach(tr => { const d = r.drugs[+tr.dataset.k], c = doseOf(d, b, r.cap), red = +$('[data-red]', tr).value || 0;
        $('[data-calc]', tr).innerHTML = c ? Math.round(c) + ' mg' : '<span class="warn">—</span>';
        $('[data-final]', tr).value = c ? Math.round(c * (1 - red / 100)) : ''; });
    };
    $('#cW').oninput = $('#cH').oninput = recalc;
    $$('[data-red]').forEach(inp => inp.oninput = recalc);
    recalc();
    $('#cSave').onclick = () => once('cycle', async () => {
      const doses = $$('tr[data-k]').map(tr => { const d = r.drugs[+tr.dataset.k]; return { drug: d.drug, dose: d.dose, unit: d.unit, calc: Math.round(doseOf(d, b, r.cap) || 0) || null,
        red: +$('[data-red]', tr).value || 0, final: +$('[data-final]', tr).value || null }; });
      if (!$('#cHold').checked && doses.some(d => !d.final)) return toast('A dose is missing — enter weight, height and creatinine, or type the final dose', true);
      const tox = {}; $$('[data-tox]').forEach(s => { if (+s.value) tox[s.dataset.tox] = +s.value; });
      const c = { reg: r.uid, regName: r.name, no: done + 1, bsa: b.bsa ? r1(b.bsa * 100) / 100 : null, w: b.w, crcl: b.crcl ? Math.round(b.crcl) : null,
        doses, tox, checks: vals, ok: !$('#cHold').checked, by: (L.user || {}).name };
      const today = todayISO(), pid = P.patient.id;
      await saveVisitNow();                                                   // what is typed in the open visit goes first
      let v = (P.visits || []).find(x => x.date === today && !vonc(x).reg);   // today's visit, unless it already holds a cycle
      if (!v) { const id = (await api('POST', '/api/visit', { patient_id: pid }, 30)).id; P = await api('GET', '/api/patient/' + pid, null, 30); v = P.visits.find(x => x.id === id); }
      const line = `Cycle ${c.no} ${r.name}${c.ok ? '' : ' — HELD'}: ` + doses.map(d => `${d.drug} ${d.final || ''} mg`).join(', ');
      const vb = { onc: JSON.stringify(c) }; if (b.w && !v.weight) vb.weight = b.w; if (b.h && !v.height) vb.height = b.h;
      await api('PUT', '/api/visit/' + v.id, { ...vb, plan: ((v.plan || '') + (v.plan ? '\n' : '') + line) });
      close(); await reloadPatient(pid); if (VIS.id === v.id) openVisit(v.id); ONC.render(); toast('Cycle saved');      // (its line is in the open visit's plan now)
    });
  }

  function editRt(i) {
    const o = onc(), x = i == null ? {} : (o.rt || [])[i] || {};
    const close = modal(`<h2>Radiotherapy course<span class="sp"></span><button data-close>✕</button></h2>
      <div class="row"><label class="grow">Site<input id="tSite" value="${esc(x.site || '')}"></label><label>Dose (Gy)<input id="tDose" value="${esc(x.dose || '')}" style="width:80px"></label>
      <label>Fractions<input id="tFx" value="${esc(x.fx || '')}" style="width:70px"></label><label>Technique<input id="tTech" value="${esc(x.technique || '')}" placeholder="IMRT / VMAT / 3D"></label></div>
      <div class="row"><label>Start<input type="date" id="tS" value="${esc(x.start || '')}"></label><label>End<input type="date" id="tE" value="${esc(x.end || '')}"></label><label class="grow">Concurrent<input id="tCon" value="${esc(x.concurrent || '')}" placeholder="e.g. weekly cisplatin"></label></div>
      <div class="foot">${i != null ? '<button class="danger" id="tDel">Delete</button>' : ''}<span class="sp"></span><button data-close>Cancel</button><button class="primary" id="tSave">Save</button></div>`);
    $('#tSave').onclick = () => once('rt', async () => { const o2 = await freshOnc(); o2.rt = o2.rt || [];
      const y = { site: $('#tSite').value.trim(), dose: $('#tDose').value.trim(), fx: $('#tFx').value.trim(), technique: $('#tTech').value.trim(), start: $('#tS').value, end: $('#tE').value, concurrent: $('#tCon').value.trim() };
      if (i == null) o2.rt.push(y); else o2.rt[i] = y; await saveOnc(o2); close(); ONC.render(); });
    if ($('#tDel')) $('#tDel').onclick = async () => { if (!confirm('Delete this course?')) return; const o2 = await freshOnc(); (o2.rt || []).splice(i, 1); await saveOnc(o2); close(); ONC.render(); };
  }


  // ------------------------------------------------------------------ hospital admission & blood transfusion requests
  // filled from the file (diagnosis, stage, regimen, last cycle, latest Hb / platelets, blood group), editable, printed on the clinic sheet
  const LS = (k, v) => { try { if (v === undefined) return localStorage.getItem('onc_' + k) || ''; localStorage.setItem('onc_' + k, v); } catch (e) { return ''; } };
  const docName = () => L.meta.multi_doctor === '1' && L.user && L.user.role === 'doctor' ? L.user.name : (L.meta.doctor_name || (L.user || {}).name || '');
  const sign = ar => `<div class="sig" style="text-align:${ar ? 'left' : 'right'}">${esc(docName())}</div>`;
  const G = p => p.gender === 'F' ? { pt: 'المريضة', age: 'البالغة', dx: 'المشخّصة', en: 'Mrs.' } : { pt: 'المريض', age: 'البالغ', dx: 'المشخّص', en: 'Mr.' };
  function facts() {
    const o = onc(), dx = o.dx || {}, p = P.patient, age = ageNow();
    const reg = (o.regimens || []).filter(r => !r.status || r.status === 'active').slice(-1)[0];
    const last = (P.visits || []).map(v => ({ v, c: vonc(v) })).find(x => x.c.reg);
    const lab = c => { const l = lastLab(c); return l ? `${l.value} (${dmy(l.date)})` : ''; };
    const dxEn = [dx.site && (dx.site + (dx.histology ? ' — ' + dx.histology : '')), (dx.t || dx.n || dx.m) && `T${dx.t || 'x'}N${dx.n || 'x'}M${dx.m || 'x'}`, dx.stage && 'stage ' + dx.stage].filter(Boolean).join(', ');
    return { o, dx, p, age, g: G(p), reg, last, dxEn, hb: lab('HB'), plt: lab('PLT'), anc: lab('ANC'), wbc: lab('WBC') };
  }
  function letter(title, build, extra) {
    const f = facts();
    const close = modal(`<h2>${title}<span class="sp"></span><select id="lgL"><option value="ar">العربية</option><option value="en">English</option></select><button data-close>✕</button></h2>
      ${extra(f)}
      <textarea id="lgT" rows="13" style="width:100%;margin-top:8px"></textarea>
      <div class="foot"><span class="sp"></span><button data-close>Cancel</button><button class="primary" id="lgP">🖨 Print</button></div>`);
    const lang = LS('lang_' + title) || 'ar'; $('#lgL').value = lang;
    const fill = () => { const ar = $('#lgL').value === 'ar'; const t = $('#lgT'); t.value = build(f, ar); t.dir = ar ? 'rtl' : 'ltr'; t.dataset.lang = ar ? 'ar' : 'en'; };
    $$('.modal [data-f]').forEach(i => i.addEventListener(i.tagName === 'SELECT' || i.type === 'checkbox' ? 'change' : 'input', fill));
    $('#lgL').onchange = () => { LS('lang_' + title, $('#lgL').value); fill(); };
    fill();
    $('#lgP').onclick = () => {
      const ar = $('#lgL').value === 'ar', dir = ar ? 'rtl' : 'ltr', al = ar ? 'right' : 'left';
      $$('.modal [data-keep]').forEach(i => LS(i.dataset.keep, i.value));
      const h = ar ? $('#lgT').dataset.ttlAr : $('#lgT').dataset.ttlEn;
      printDoc(typeof todayISO === 'function' ? todayISO() : '', `<h1>${esc(h || title)}</h1><p dir="${dir}" style="text-align:${al}">${esc($('#lgT').value)}</p>${sign(ar)}`, { rtl: ar });
      close();
    };
  }
  const val = k => { const i = document.querySelector(`.modal [data-f="${k}"]`); return i ? (i.type === 'checkbox' ? i.checked : i.value.trim()) : ''; };

  const ADM = [['chemo', 'إعطاء العلاج الكيميائي', 'administration of chemotherapy'], ['tx', 'نقل الدم', 'blood transfusion'],
    ['fn', 'علاج الحمى مع قلة العدلات', 'management of febrile neutropenia'], ['sup', 'العلاج الداعم ومعالجة الأعراض', 'supportive care and symptom control'],
    ['work', 'استكمال الفحوصات والتقييم', 'completion of investigations and staging'], ['surg', 'التحضير للعملية الجراحية', 'preparation for surgery'], ['other', 'أخرى', 'other']];
  function admissionDialog() {
    letter('Admission request', (f, ar) => {
      const why = ADM.find(x => x[0] === val('why')) || ADM[0], ward = val('ward'), hosp = val('hosp'), more = val('more'), dur = val('dur');
      const reg = f.reg ? `${f.reg.name}${f.last && f.last.c.reg === f.reg.uid ? (ar ? ` (الكورس ${f.last.c.no + 1})` : ` (cycle ${f.last.c.no + 1})`) : ''}` : '';
      $('#lgT').dataset.ttlAr = 'طلب إدخال مريض'; $('#lgT').dataset.ttlEn = 'Admission request';
      const labs = [f.hb && 'Hb ' + f.hb, f.plt && 'PLT ' + f.plt, f.anc && 'ANC ' + f.anc].filter(Boolean).join(' · ');
      if (ar) return `إلى / إدارة ${hosp || 'مستشفى ...........'}${ward ? ' — ' + ward : ''}\nم/ إدخال ${f.g.pt}\n\nيرجى التفضل بإدخال ${f.g.pt} (${f.p.name}) ${f.g.age} من العمر ${f.age != null ? f.age : '...'} سنة`
        + `${f.dxEn ? '، ' + f.g.dx + ' بـ ' + f.dxEn : ''}، وذلك لغرض ${why[0] === 'other' ? (more || '...........') : why[1]}${reg && why[0] === 'chemo' ? ' حسب بروتوكول ' + reg : ''}${dur ? ' لمدة ' + dur : ''}.`
        + `${f.dx.ecog !== undefined && f.dx.ecog !== '' ? '\nECOG ' + f.dx.ecog : ''}${labs ? '\nآخر الفحوصات: ' + labs : ''}${f.p.allergies ? '\nالحساسية: ' + f.p.allergies : ''}`
        + `${more && why[0] !== 'other' ? '\n' + more : ''}\n\nمع التقدير`;
      return `To: ${hosp || '..........'} Hospital${ward ? ' — ' + ward : ''}\nRe: admission request\n\nKindly admit ${f.g.en} ${f.p.name}, ${f.age != null ? f.age + ' years old' : ''}${f.dxEn ? ', a known case of ' + f.dxEn : ''}, for ${why[0] === 'other' ? (more || '..........') : why[2]}`
        + `${reg && why[0] === 'chemo' ? ' (' + reg + ')' : ''}${dur ? ' for ' + dur : ''}.${f.dx.ecog !== undefined && f.dx.ecog !== '' ? '\nECOG ' + f.dx.ecog + '.' : ''}${labs ? '\nLatest labs: ' + labs + '.' : ''}`
        + `${f.p.allergies ? '\nAllergies: ' + f.p.allergies + '.' : ''}${more && why[0] !== 'other' ? '\n' + more : ''}\n\nWith thanks.`;
    }, f => `<div class="row"><label class="grow">Hospital<input data-f="hosp" data-keep="hosp" value="${esc(LS('hosp'))}" placeholder="e.g. مستشفى ابن سينا التعليمي"></label>
        <label class="grow">Ward / unit<input data-f="ward" data-keep="ward" value="${esc(LS('ward'))}" placeholder="e.g. ردهة الأورام"></label></div>
      <div class="row"><label class="grow">Reason<select data-f="why">${ADM.map(x => `<option value="${x[0]}">${x[1]} — ${x[2]}</option>`).join('')}</select></label>
        <label>Duration<input data-f="dur" placeholder="e.g. 3 days / ٣ أيام" style="width:150px"></label></div>
      <div class="row"><label class="grow">Add (optional)<input data-f="more" placeholder="extra line, e.g. hydration, antiemetics, G-CSF"></label></div>
      ${f.dxEn ? '' : '<div class="warn small">No oncology diagnosis in the file — fill it in the Diagnosis card first, or type it in the text.</div>'}`);
  }

  const PROD = [['prbc', 'Packed RBCs', 'كريات دم حمراء مركّزة (Packed RBCs)', 'قنينة'], ['wb', 'Whole blood', 'دم كامل (Whole blood)', 'قنينة'],
    ['plt', 'Platelet concentrate', 'صفائح دموية (Platelets)', 'وحدة'], ['sdp', 'Single-donor platelets (apheresis)', 'صفائح من متبرع واحد (Apheresis)', 'وحدة'],
    ['ffp', 'Fresh frozen plasma', 'بلازما طازجة مجمدة (FFP)', 'وحدة'], ['cryo', 'Cryoprecipitate', 'كرايو (Cryoprecipitate)', 'وحدة']];
  function transfusionDialog() {
    letter('Blood transfusion request', (f, ar) => {
      const pr = PROD.find(x => x[0] === val('prod')) || PROD[0], n = val('n') || '1', abo = val('abo'), why = val('why'), urg = val('urg');
      const sp = [val('irr') && (ar ? 'مشعّع (Irradiated)' : 'irradiated'), val('lr') && (ar ? 'مفلتر / منزوع الكريات البيض (Leukoreduced)' : 'leukoreduced')].filter(Boolean).join(ar ? ' و' : ' and ');
      const lab = ['plt', 'sdp'].includes(pr[0]) && f.plt ? 'PLT ' + f.plt : f.hb ? 'Hb ' + f.hb : '';
      $('#lgT').dataset.ttlAr = 'طلب دم'; $('#lgT').dataset.ttlEn = 'Blood transfusion request';
      if (ar) return `إلى / مصرف الدم${val('hosp') ? ' — ' + val('hosp') : ''}\n\nيرجى التفضل بتجهيز (${n}) ${pr[3]} ${pr[2]}${abo ? ' فصيلة ' + abo : ''}${sp ? '، ' + sp : ''}\n${f.p.gender === 'F' ? 'للمريضة' : 'للمريض'} (${f.p.name}) ${f.g.age} من العمر ${f.age != null ? f.age : '...'} سنة`
        + `${f.dxEn ? '\nالتشخيص: ' + f.dxEn : ''}${lab ? '\nآخر نتيجة: ' + lab : ''}\nالسبب: ${why || '...........'}${urg === 'urgent' ? '\nالطلب: عاجل' : ''}`
        + `\nمع إجراء فحص التوافق (Cross-match)${f.reg ? '\n' + f.g.pt + (f.p.gender === 'F' ? ' تتلقى' : ' يتلقى') + ' علاجاً كيميائياً (' + f.reg.name + ')' : ''}\n\nمع التقدير`;
      return `To: Blood bank${val('hosp') ? ' — ' + val('hosp') : ''}\n\nKindly prepare ${n} unit(s) of ${pr[1]}${abo ? ', group ' + abo : ''}${sp ? ', ' + sp : ''}\nfor ${f.g.en} ${f.p.name}, ${f.age != null ? f.age + ' years old' : ''}.`
        + `${f.dxEn ? '\nDiagnosis: ' + f.dxEn + '.' : ''}${lab ? '\nLatest: ' + lab + '.' : ''}\nIndication: ${why || '..........'}.${urg === 'urgent' ? '\nUrgency: URGENT.' : ''}\nPlease cross-match.`
        + `${f.reg ? '\nOn chemotherapy (' + f.reg.name + ').' : ''}\n\nWith thanks.`;
    }, f => `<div class="row"><label class="grow">Product<select data-f="prod">${PROD.map(x => `<option value="${x[0]}">${x[1]}</option>`).join('')}</select></label>
        <label>Units<input data-f="n" value="1" inputmode="numeric" style="width:70px"></label>
        <label>Blood group<select data-f="abo"><option value="${esc(f.dx.abo || '')}">${f.dx.abo ? esc(f.dx.abo) : '— unknown'}</option>${['O+', 'O−', 'A+', 'A−', 'B+', 'B−', 'AB+', 'AB−'].filter(x => x !== f.dx.abo).map(x => `<option>${x}</option>`).join('')}</select></label>
        <label>Urgency<select data-f="urg"><option value="routine">Routine</option><option value="urgent">Urgent</option></select></label></div>
      <div class="row"><label class="grow">Indication<input data-f="why" list="txWhy" placeholder="e.g. chemotherapy-induced anaemia, symptomatic"><datalist id="txWhy">
        <option>فقر دم ناتج عن العلاج الكيميائي مع أعراض</option><option>فقر دم قبل الكورس القادم</option><option>نقص الصفائح مع نزف</option><option>نقص الصفائح الشديد (أقل من 10)</option>
        <option>Chemotherapy-induced anaemia, symptomatic</option><option>Severe thrombocytopenia</option><option>Bleeding</option></datalist></label>
        <label>Blood bank / hospital<input data-f="hosp" data-keep="bank" value="${esc(LS('bank'))}"></label></div>
      <div class="row" style="align-items:center"><label style="flex-direction:row;gap:6px"><input type="checkbox" data-f="irr"> Irradiated</label><label style="flex-direction:row;gap:6px"><input type="checkbox" data-f="lr"> Leukoreduced</label>
        <span class="muted small">Hb ${esc(f.hb || '—')} · PLT ${esc(f.plt || '—')}</span></div>
      ${f.dx.abo ? '' : '<div class="small muted">Tip: save the blood group in the Diagnosis card once — it then fills itself here.</div>'}`);
  }

  // chemotherapy order sheet (A5 / A4 through the usual print)
  function printOrder(v) {
    const c = vonc(v); if (!c.reg) return;
    printDoc(v.date, `<h1>Chemotherapy order — ${esc(c.regName)} · cycle ${c.no}</h1>
      <p>BSA ${c.bsa || '—'} m² · Weight ${c.w || '—'} kg · CrCl ${c.crcl || '—'} mL/min</p>
      <table style="width:100%;border-collapse:collapse" border="1" cellpadding="4"><tr><th>Drug</th><th>Dose</th><th>Reduction</th><th>Final dose</th></tr>
      ${(c.doses || []).map(d => `<tr><td>${esc(d.drug)}</td><td>${d.dose} ${d.unit}</td><td>${d.red ? d.red + '%' : '—'}</td><td><b>${d.final || ''} mg</b></td></tr>`).join('')}</table>
      ${c.ok === false ? '<p><b>Cycle held.</b></p>' : ''}<p style="margin-top:4mm">${esc(c.by || '')}</p>`);
  }


  // ------------------------------------------------------------------ what the patient received, and the follow-up after it
  ONC.treatments = function () {
    const o = onc(), dx = o.dx || {}, plan = String(dx.plan || '').toLowerCase(), out = [];
    if ((o.regimens || []).length || /chemo|كيمي|biolog|بايولوج|immuno|hormon|هرمون/.test(plan)) out.push('chemo');
    if ((o.rt || []).length || /radio|اشعاع|إشعاع|iodine|اليود/.test(plan)) out.push('radio');
    return out;
  };
  function treatmentEnd() {      // the last cycle or the end of the last radiotherapy course
    const o = onc(); let d = '';
    for (const v of P.visits || []) if (vonc(v).reg && v.date > d) d = v.date;
    for (const x of o.rt || []) if ((x.end || x.start || '') > d) d = x.end || x.start;
    return d;
  }
  function fuCard() {
    const box = document.getElementById('oFuCard'); if (!box) return;
    const o = onc(), g = ONC.guideFor((o.dx || {}).site), end = o.fu_end || treatmentEnd();
    const today = typeof todayISO === 'function' ? todayISO() : new Date().toISOString().slice(0, 10);
    const sch = g && end ? ONC.schedule(g, end, 5) : [];
    const booked = new Set((P.appointments || []).map(a => a.date));
    const next = sch.filter(x => x.date >= today).slice(0, 6);
    box.innerHTML = `<h3>🗓️ Follow-up after treatment<span class="sp"></span>${g ? `<span class="muted small">${esc(g.title)}</span>` : ''}</h3>
      <div class="row" style="align-items:flex-end"><label>End of treatment<input type="date" id="fuEnd" value="${esc(end)}"></label>
        <span class="muted small">${o.fu_end ? 'entered by hand' : end ? 'from the last cycle / radiotherapy' : 'enter the date the last treatment ended'}</span></div>
      ${!g ? '<div class="muted">Record the primary site in Diagnosis &amp; staging to get the schedule.</div>' : !end ? '' :
        `<table class="t otab"><tr><th>Date</th><th>After</th><th>Visit</th><th></th></tr>${next.map(x => `<tr><td>${dmy(x.date)}</td><td>${x.month < 24 ? Math.round(x.month) + ' months' : (Math.round(x.month / 6) / 2) + ' years'}</td><td>${esc(x.what)}</td>
          <td>${booked.has(x.date) ? '✓ booked' : `<button class="small" data-book="${x.date}" data-what="${esc(x.what)}">📅 Book</button>`}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">No visit left in the first 5 years.</td></tr>'}</table>
        <div class="small muted">${sch.length} visits planned over 5 years · extra tests: open 📘 Guidelines.</div>`}`;
    $('#fuEnd').onchange = async () => { const o2 = await freshOnc(); o2.fu_end = $('#fuEnd').value; await saveOnc(o2); fuCard(); };
    $$('[data-book]', box).forEach(b => b.onclick = () => once('appt', async () => {
      const pid = P.patient.id;
      try { await api('POST', '/api/appt', { date: b.dataset.book, patient_id: pid, name: P.patient.name, phone: P.patient.phone || '', note: 'Oncology follow-up: ' + b.dataset.what }, 30);
        toast('Booked ' + dmy(b.dataset.book)); await reloadPatient(pid); fuCard(); } catch (e) { toast(e.message, true); }
    }));
  }

  // ------------------------------------------------------------------ the oncology visit: referral → investigations → history → plan
  // the same fields and saving as every visit, set out in the order the oncologist works
  const refsHtml = () => (P.files || []).filter(f => /^referral/i.test(f.title || '')).map(f => `<button class="small" data-of="${f.id}">📄 ${esc(f.title)} <span class="muted">${dmy(f.date)}</span></button>`).join('');
  const docsHtml = () => (P.files || []).filter(f => !/^referral/i.test(f.title || '')).sort((a, b) => (b.date || '').localeCompare(a.date || '')).map(f => `<div class="ostudy" data-of="${f.id}">
          <div>${f.kind ? `<span class="kd">${esc(f.kind)}</span>` : (/pdf/.test(f.mime || '') ? '📄 ' : '🖼️ ')}<b>${esc(f.title || f.name || 'file')}</b> <span class="muted small">${dmy(f.date)}</span>
          ${f.conclusion || f.findings ? '' : '<span class="muted small"> · no report typed — open to add it</span>'}</div>
          ${f.conclusion ? `<div class="oc">${esc(f.conclusion)}</div>` : f.findings ? `<div class="small">${esc(f.findings.slice(0, 220))}${f.findings.length > 220 ? '…' : ''}</div>` : ''}</div>`).join('') || '<span class="muted small">No pathology or imaging yet — 📎 add the picture, then type or read its report.</span>';
  // a file added, read or deleted shows at once in the visit's own lists too (before: only after opening the visit again)
  const _rf = window.renderFiles;
  window.renderFiles = function () {
    const r = _rf.apply(this, arguments);
    const a = document.getElementById('oRefList'), b = document.getElementById('oDocList');
    if (a && P) a.innerHTML = refsHtml(); if (b && P) b.innerHTML = docsHtml();
    return r;
  };
  function oncVisit() {
    const card = document.querySelector('#vedit .vcard');
    if (!card || card.dataset.onc === '1' || !P || !P.patient) return;
    card.dataset.onc = '1';
    const x = (P.visits || []).find(v => v.id === (typeof VIS !== 'undefined' && VIS.id)) || {};
    const soap = $('.soap2', card), sf = c => $('.sf-' + c, card);
    const step = (n, icon, title, body, tools) => `<section class="ostep" data-step="${n}"><div class="osh"><span class="onum">${n}</span>${icon} ${title}<span class="sp"></span>${tools || ''}</div><div class="osb">${body}</div></section>`;
    const flow = document.createElement('div'); flow.className = 'oflow';
    flow.innerHTML =
      step(1, '📨', 'Referral', `<div class="row" style="align-items:center"><label class="grow">Referred by<input id="oRefBy" data-lang="ar" dir="rtl" list="refList2" value="${esc(P.patient.referred_by || '')}" placeholder="الطبيب أو الجهة المرسلة"><datalist id="refList2">${(L.referrers || []).map(r => `<option>${esc(r)}</option>`).join('')}</datalist></label></div>
        ${(() => { const d = onc().dx || {}; const bits = [d.site, d.histology, d.stage && 'Stage ' + d.stage, d.note, d.plan && 'Treatment: ' + d.plan].filter(Boolean);
          return bits.length ? `<div class="ochips"><span class="muted small">In the file:</span>${bits.map(b => `<span>${esc(b)}</span>`).join('')}</div>` : ''; })()}
        <textarea id="oRefTx" rows="3" dir="auto" placeholder="What the referral letter says — diagnosis, pathology, treatment so far, the question asked">${esc(x.referral || '')}</textarea>
        <div class="ofiles" id="oRefList">${refsHtml()}</div>`,
        `<label class="small filebtn">📎 Attach the letter<input type="file" id="oRefF" accept="image/*,application/pdf" multiple hidden></label>`) +
      step(2, '🔬', 'Investigations', `<div id="oInvLabs"></div>
        <div class="ofiles" id="oDocList" style="flex-direction:column">${docsHtml()}</div><div id="oInvImg"></div>`,
        `<label class="small filebtn">📎 Add pathology / imaging<input type="file" id="oInvF" accept="image/*,application/pdf" multiple hidden></label>`) +
      step(3, '📝', 'History & examination', `<div id="oHist"></div>`) +
      step(4, '🎯', 'Treatment plan', `<div id="oPlan"></div><div class="orow"><button class="small primary" id="oVGuide">📘 Guidelines for this patient</button><button class="small" id="oVTab">🎗️ Staging · regimens · follow-up</button></div>`);
    soap.prepend(flow);
    // the visit's own fields move into their steps (their typing and saving stay as they are)
    const inv = $('#oInvImg', flow), hist = $('#oHist', flow), plan = $('#oPlan', flow);
    if (sf('i')) inv.append(sf('i'));
    const vit = $('.vitals', card); if (vit) hist.append(vit);
    if (sf('s')) hist.append(sf('s')); if (sf('o')) hist.append(sf('o'));
    if (sf('a')) plan.append(sf('a')); if (sf('p')) plan.append(sf('p'));
    const labs = document.getElementById('labsCard'); if (labs) $('#oInvLabs', flow).append(labs);
    const sum = document.getElementById('summary'); if (sum) hist.prepend(sum);
    const due = document.getElementById('dueCard'); if (due) due.classList.add('hidden');      // the internist's care gaps
    // saving
    const pid = P.patient.id, vid = VIS.id;
    $('#oRefTx', flow).addEventListener('input', e => { if (VIS.id === vid) visitChanged('referral', e.target.value); });
    $('#oRefBy', flow).addEventListener('change', e => { const by = e.target.value.trim(); enqueue(() => api('PUT', '/api/patient/' + pid, { referred_by: by }, 30)); if (P.patient.id === pid) P.patient.referred_by = by; });
    const up = async (inp, title) => {
      const fs = Array.from(inp.files); inp.value = ''; if (!fs.length) return; toast('Uploading ' + fs.length + ' file(s)…');
      const bad = await sendFiles(title ? fs.map(f => new File([f], title + (/\.[^.]+$/.exec(f.name) || ['.jpg'])[0], { type: f.type })) : fs, { patient_id: pid, visit_id: vid, date: x.date || todayISO() });
      await reloadPatient(pid); if (!bad.length) toast('Attached');
    };
    $('#oRefF', flow).onchange = e => up(e.target, 'Referral letter');
    $('#oInvF', flow).onchange = e => up(e.target);
    flow.addEventListener('click', e => { const b = e.target.closest('[data-of]'); if (!b) return; const f = P.files.find(y => y.id === +b.dataset.of); if (f) fileDialog(f); });
    $('#oVGuide', flow).onclick = () => ONC.showGuide((onc().dx || {}).site, ONC.treatments());
    $('#oVTab', flow).onclick = () => { ptShow('onc'); ONC.render(); };
  }
  new MutationObserver(() => { if (isOnc()) oncVisit(); }).observe(document.body, { childList: true, subtree: true });

  // ------------------------------------------------------------------ joining the patient screen (oncology clinics only)
  const _ll = window.loadLists;
  window.loadLists = async function () {
    const r = await _ll.apply(this, arguments);
    if (isOnc() && typeof PT_TABS !== 'undefined' && !PT_TABS.some(t => t[0] === 'onc')) PT_TABS.splice(1, 0, ['onc', 'Oncology', '🎗️']);
    return r;
  };
  new MutationObserver(() => {
    if (!isOnc()) return;
    const main = document.querySelector('.ptmain');
    if (main && !main.querySelector('[data-pane="onc"]')) {
      const d = document.createElement('div'); d.dataset.pane = 'onc'; d.className = 'hidden'; d.innerHTML = '<div id="oncPane"></div>';
      main.appendChild(d);
      if (typeof PT_TAB !== 'undefined' && PT_TAB === 'onc') { d.classList.remove('hidden'); ONC.render(); }
      else setTimeout(() => { try { ONC.render(); } catch (e) { } }, 50);
    }
  }).observe(document.body, { childList: true, subtree: true });
  document.addEventListener('click', e => { if (e.target.closest && e.target.closest('[data-pt="onc"]')) setTimeout(() => ONC.render(), 0); }, true);
})();
