/* Clinic add-ons: icons, colour themes, prescribing safety, care gaps, registries, statistics,
   WhatsApp reminders, backup monitor, AI helpers (lab-sheet reading, visit summary). Loaded after app.js. */

/* ============================================================ icons (24×24 line icons) */
const ICONS = {
  today: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M8 2v4M16 2v4M3 10h18M8 14h3M8 18h6"/>',
  new: '<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6.5 7-6.5s7 2.5 7 6.5M19 8v6M16 11h6"/>',
  log: '<path d="M9 6h12M9 12h12M9 18h12"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
  calc: '<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M8 6h8M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15h.01M8 19h.01M12 19h.01M16 19h.01"/>',
  reg: '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8z"/><path d="M3.5 12h4l2-3 3 6 2-3h5.5"/>',
  stats: '<path d="M3 3v18h18"/><path d="M8 17v-5M13 17V8M18 17v-9"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M2 12h3M19 12h3M4.9 19.1 7 17M17 7l2.1-2.1"/>',
  clinic: '<path d="M3 21h18M5 21V8l7-5 7 5v13M10 21v-5h4v5M12 8v4M10 10h4"/>',
  look: '<circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1.3"/><circle cx="12" cy="7.5" r="1.3"/><circle cx="16" cy="10" r="1.3"/><path d="M12 21a2.5 2.5 0 0 1 0-5h2a3 3 0 0 0 3-3"/>',
  print: '<path d="M6 9V2h12v7"/><rect x="2" y="9" width="20" height="8" rx="2"/><path d="M6 14h12v8H6z"/>',
  hours: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  users: '<circle cx="9" cy="7" r="4"/><path d="M2 21v-1a7 7 0 0 1 14 0v1M16 3.2a4 4 0 0 1 0 7.6M22 21v-1a6 6 0 0 0-4-5.6"/>',
  tpl: '<path d="M6 3h6a4 4 0 0 1 0 8H6zM6 11v10M11 11l7 10M18 13l-6 8"/>',
  spark: '<path d="M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',
  labs: '<path d="M9 3h6M10 3v6L4.5 19a2 2 0 0 0 1.8 3h11.4a2 2 0 0 0 1.8-3L14 9V3M7 15h10"/>',
  labreq: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2M9 12h6M9 16h6"/>',
  drugs: '<path d="M10.5 20.5l-7-7a5 5 0 0 1 7-7l7 7a5 5 0 0 1-7 7zM8.5 8.5l7 7"/>',
  dx: '<path d="M6 3v6a5 5 0 0 0 10 0V3M11 14v3a4 4 0 0 0 8 0v-2"/><circle cx="19" cy="13" r="2"/>',
  areas: '<path d="M12 22s-7-6.5-7-12a7 7 0 0 1 14 0c0 5.5-7 12-7 12z"/><circle cx="12" cy="10" r="2.5"/>',
  occ: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
  dups: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M4 16V5a2 2 0 0 1 2-2h11"/>',
  online: '<path d="M7 18a5 5 0 1 1 .9-9.9A6 6 0 0 1 19 9.5a4.5 4.5 0 0 1-.5 8.5z"/>',
  data: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2"/>',
  wa: '<path d="M20.5 12a8.5 8.5 0 0 1-12.6 7.4L3.5 20.5l1.2-4.2A8.5 8.5 0 1 1 20.5 12z"/><path d="M9 8.5c0 3.5 2.8 6.5 6.5 6.5l.9-1.6-2-1-1 .9a5 5 0 0 1-2.7-2.7l.9-1-1-2z"/>',
  alert: '<path d="M12 3 2 21h20zM12 10v5M12 18h.01"/>',
  check: '<path d="M5 12l5 5L20 7"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
  heart: '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8z"/>',
  kidney: '<path d="M9 3C5 3 3 7 3 11s2 9 6 9c2.5 0 3-2 3-4 0-1.5-1.5-2.5-1.5-4S12 9.5 12 8c0-2.5-1-5-3-5zM15 3c4 0 6 4 6 8s-2 9-6 9"/>',
  body: '<circle cx="12" cy="4.5" r="2"/><path d="M12 7v7M7 9.5h10M9 22l3-8 3 8"/>',
  lung: '<path d="M12 3v8M12 11c-1 1-3 1.5-4 1M12 11c1 1 3 1.5 4 1M8 6C5 7 3 12 3 16c0 3 2 4 4 4s3-1 3-3V9M16 6c3 1 5 6 5 10 0 3-2 4-4 4s-3-1-3-3V9"/>',
  drop: '<path d="M12 3s-6 7-6 11a6 6 0 0 0 12 0c0-4-6-11-6-11z"/>',
  restore: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5"/>',
  logout: '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3"/>',
  dot: '<circle cx="12" cy="12" r="3"/>',
};
function ic(n, cls = '') { return `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n] || ICONS.dot}</svg>`; }
const TAB_ICON = { clinic: 'clinic', look: 'look', print: 'print', hours: 'hours', users: 'users', tpl: 'tpl', ai: 'spark', labs: 'labs', labreq: 'labreq',
  drugs: 'drugs', dx: 'dx', areas: 'areas', occ: 'occ', dups: 'dups', online: 'online', data: 'data' };
const NAV_ICON = { '#/today': 'today', '#/new': 'new', '#/log': 'log', '#/calc': 'calc', '#/reg': 'reg', '#/stats': 'stats', '#/settings': 'settings' };
function decorateNav() {
  $$('#nav [data-go]').forEach(b => { if (!b.querySelector('svg')) { b.title = b.textContent.trim(); b.innerHTML = ic(NAV_ICON[b.dataset.go] || 'dot') + '<span>' + b.textContent.trim() + '</span>'; } });
}
const CALC_ICON = { prevent: 'heart', bmi: 'body', egfr: 'kidney', crcl: 'kidney', ldl: 'drop', homa: 'drop', ca: 'labs', ag: 'labs', qtc: 'heart', fib4: 'labs', meld: 'labs', child: 'labs',
  cha: 'heart', hasbled: 'drop', curb: 'lung', wpe: 'lung', wdvt: 'body', ascvd: 'heart' };

/* ============================================================ colour themes */
const THEMES = { blue: '#1d4f8a', navy: '#1b2f5e', teal: '#0f6b6b', green: '#2f6b3a', purple: '#5b3a8c', maroon: '#8a1d3b', brown: '#7a4a1e', graphite: '#3b4652' };
function themeCfg() {
  let t = { accent: THEMES.blue, mode: 'light', size: 14, density: 'normal' }, d = {};
  try { t = Object.assign(t, JSON.parse(L.meta.theme || '{}')); } catch (e) { }
  try { d = JSON.parse(localStorageGet('display') || '{}') || {}; } catch (e) { }
  if (d.dark !== undefined) t.mode = d.dark ? 'dark' : 'light';           // chosen on this device («Aa»): it wins over the clinic's
  return t;
}
function mix(hex, other, t) {   // blend two #rrggbb colours
  const a = hex.match(/\w\w/g).map(x => parseInt(x, 16)), b = other.match(/\w\w/g).map(x => parseInt(x, 16));
  return '#' + a.map((x, i) => Math.round(x + (b[i] - x) * t).toString(16).padStart(2, '0')).join('');
}
function applyTheme(cfg) {
  cfg = cfg || themeCfg();
  const r = document.documentElement.style, dark = cfg.mode === 'dark', acc = /^#[0-9a-f]{6}$/i.test(cfg.accent) ? cfg.accent : THEMES.blue;
  document.documentElement.classList.toggle('dark', dark);
  const set = (k, v) => r.setProperty(k, v);
  set('--accent', dark ? mix(acc, '#ffffff', .25) : acc);
  set('--accent-ink', dark ? mix(acc, '#000000', .35) : acc);
  if (dark) {
    set('--bg', '#10151c'); set('--card', '#18202a'); set('--card-2', '#1f2834'); set('--ink', '#e4e9ef'); set('--muted', '#97a4b3'); set('--line', '#2c3744');
    set('--accent-2', mix(acc, '#18202a', .72)); set('--warn', '#ff7b8f'); set('--warn-bg', '#3a1d25'); set('--amber', '#f0b44c'); set('--amber-bg', '#3a2e17');
    set('--ok', '#6fd18a'); set('--ok-bg', '#173322'); set('--focus', '#c9a100');
  } else {
    set('--bg', '#f3f5f8'); set('--card', '#ffffff'); set('--card-2', '#fbfcfe'); set('--ink', '#1c2633'); set('--muted', '#687586'); set('--line', '#dbe1e8');
    set('--accent-2', mix(acc, '#ffffff', .9)); set('--warn', '#b4233c'); set('--warn-bg', '#fdecef'); set('--amber', '#8a5a00'); set('--amber-bg', '#fff4dc');
    set('--ok', '#2c7a3f'); set('--ok-bg', '#e8f6ec'); set('--focus', '#ffd75e');
  }
  set('--fs', (+cfg.size || 14) + 'px');
}

/* ============================================================ patient conditions (chronic list + all diagnoses) */
const CONDS = {
  dm: /diabet|\bt[12]?dm\b|\bdm\b|\bniddm\b|\biddm\b/i, htn: /hypertens|\bhtn\b|\bht\b/i,
  ckd: /\bckd\b|chronic kidney|renal impairment|renal failure|nephropathy|\besrd\b|\beskd\b|dialysis/i,
  lipid: /lipid|cholesterol|hypertriglycerid/i, ihd: /\bihd\b|ischa?emic heart|angina|\bcad\b|\bmi\b|myocardial infarction|\bpci\b|cabg|\bacs\b|stent/i,
  hf: /heart failure|\bhf\b|hfref|hfpef|cardiomyopathy/i, af: /atrial fibrillation|\baf\b/i, thyroid: /hypothyroid|hashimoto|thyroidectomy/i,
  asthma: /asthma|\bcopd\b/i, pud: /peptic ulcer|\bpud\b|gi bleed|upper gi bleeding|melaena|duodenal ulcer|gastric ulcer/i, gout: /\bgout\b/i,
  stroke: /stroke|\bcva\b|\btia\b/i, preg: /pregnan|gestation/i,
};
function patientText() { return [P.patient.chronic || '', P.patient.past_history || ''].concat(P.visits.map(v => v.diagnosis || '')).join('\n'); }
const NOT_DM = /gestational|\bgdm\b|pre-?diabet|insulin resistance|impaired (fasting|glucose)/i;
function hasCond(k, txt) { const t = txt != null ? txt : patientText(); return k === 'dm' ? t.split('\n').some(l => CONDS.dm.test(l) && !NOT_DM.test(l)) : CONDS[k].test(t); }
function daysAgo(iso, ref) { return Math.round((new Date((ref || todayISO()) + 'T12:00:00') - new Date(iso + 'T12:00:00')) / 864e5); }
function curEgfr(refDate) {
  const cr = latestLab('CREAT', refDate); if (!cr) return null;
  const e = C.egfr(cr.value, ageAt(P.patient, cr.date), P.patient.gender);
  return e ? { egfr: Math.round(e), cr: cr.value, date: cr.date } : null;
}
function curWeight() { const v = P.visits.find(y => y.weight); return v ? v.weight : null; }

/* ============================================================ care gaps before the visit */
function renderDue(vid) {
  const box = $('#dueCard'); if (!box) return;
  const cur = P.visits.find(y => y.id === vid), ref = cur ? cur.date : todayISO(), txt = patientText();
  const items = [];   // [level, text]
  const lab = c => latestLab(c, ref);
  // the tests that are due are suggestions too: only when switched on (Settings → Lab tests). The alerts about results stay
  const sug = L.meta.lab_suggest === '1';
  const due = (code, days, label) => { if (!sug) return; const l = lab(code); if (!l) items.push(['mid', `${label} — never recorded`]); else { const d = daysAgo(l.date, ref); if (d > days) items.push(['mid', `${label} due — last ${dmy(l.date)} (${Math.round(d / 30)} mo)`]); } };
  const dm = hasCond('dm', txt), htn = hasCond('htn', txt), ckd = hasCond('ckd', txt), ihd = hasCond('ihd', txt) || hasCond('stroke', txt);
  const statin = /statin|crestor|lipitor|avas\b|atorva|rosuva|simva/i.test((P.patient.long_meds || '') + (P.visits.slice(0, 3).map(v => (v.meds || []).join(' ')).join(' ')));
  if (dm) { due('HBA1C', 100, 'HbA1c'); due('UACR', 400, 'Urine ACR'); due('CREAT', 400, 'Creatinine'); }
  if (dm || hasCond('lipid', txt) || ihd || statin) due('LDL', 400, 'Lipid profile');
  if (htn && !dm) { due('CREAT', 400, 'Creatinine'); due('K', 400, 'Potassium'); }
  if (ckd) { due('CREAT', 190, 'Creatinine'); due('HB', 400, 'Hb'); if (!dm) due('UACR', 400, 'Urine ACR'); }
  if (hasCond('thyroid', txt) || /thyrox|euthyrox|levothyrox/i.test(P.patient.long_meds || '')) due('TSH', 400, 'TSH');
  // targets
  const a1c = lab('HBA1C'); if (dm && a1c && a1c.value > 7) items.push([a1c.value >= 9 ? 'abn' : 'mid', `HbA1c ${fnum(a1c.value, 1)}% above target 7 (${dmy(a1c.date)})`]);
  const ldl = lab('LDL'), tgt = ihd || dm ? (ihd ? 55 : 70) : 100;
  if (ldl && (dm || ihd || statin || hasCond('lipid', txt)) && ldl.value > tgt) items.push(['mid', `LDL ${Math.round(ldl.value)} above target ${tgt} (${dmy(ldl.date)})`]);
  const lastBP = P.visits.find(y => y.id !== vid && y.bp_sys && y.date <= ref);
  if (lastBP && (lastBP.bp_sys >= 140 || (lastBP.bp_dia || 0) >= 90)) items.push(['mid', `Last BP ${lastBP.bp_sys}/${lastBP.bp_dia || '?'} (${dmy(lastBP.date)}) above 140/90`]);
  const e = curEgfr(ref);
  if (e && e.egfr < 60) items.push([e.egfr < 30 ? 'abn' : 'mid', `eGFR ${e.egfr} (${C.ckd(e.egfr)}) — check renal dosing (Cr ${e.cr}, ${dmy(e.date)})`]);
  const k = lab('K'); if (k && (k.value > 5.5 || k.value < 3.5) && daysAgo(k.date, ref) < 180) items.push(['abn', `Potassium ${k.value} (${dmy(k.date)})`]);
  // abnormal results of the last 6 months not covered above
  const tests = Object.fromEntries((L.lab_tests || []).map(t => [t.code, t]));
  const shown = new Set(['HBA1C', 'LDL', 'K', 'CREAT', 'EGFR']);
  const abn = (L.lab_tests || []).filter(t => !shown.has(t.code)).map(t => [t, lab(t.code)]).filter(([t, l]) => l && daysAgo(l.date, ref) <= 183 && labCls(t, l.value));
  abn.forEach(([t, l]) => items.push(['info', `${t.name} ${fnum(l.value, 2)} ${labCls(t, l.value) === 'lab-hi' ? '↑' : '↓'} (${dmy(l.date)})`]));
  // follow-up
  const prev = P.visits.find(y => y.id !== vid && y.date < ref);
  if (prev && prev.follow_up && prev.follow_up < ref) { const late = daysAgo(prev.follow_up, ref); if (late > 14) items.push(['info', `Follow-up was due ${dmy(prev.follow_up)} — came ${late} days late`]); }
  if (prev && prev.plan && /(ogd|endoscop|colonoscop|echo|ct\b|mri|biopsy|refer|ultrasound|\bus\b|doppler|holter|spirometr)/i.test(prev.plan)) items.push(['info', `Planned last time: ${prev.plan.split('\n')[0].slice(0, 120)}`]);
  const cls = { abn: 'd-abn', mid: 'd-mid', info: 'd-info' }, icn = { abn: 'alert', mid: 'alert', info: 'info' };
  box.classList.toggle('hidden', !sug && !items.length);
  box.innerHTML = `<h3>${ic('check')} ${sug ? 'Care gaps &amp; alerts' : 'Alerts'}</h3>${items.length ? `<ul class="duel">${items.map(([lv, t]) => `<li class="${cls[lv]}">${ic(icn[lv])}<span>${esc(t)}</span></li>`).join('')}</ul>` : '<div class="muted small">Nothing overdue for this patient ✓</div>'}`;
}

/* ============================================================ prescribing safety */
const DRUG = {   // class → name patterns (generic + common brands in Iraq)
  nsaid: /diclofen|voltaren|ibupro|brufen|naproxen|meloxic|mobic|celecox|celebrex|etoric|arcoxia|ketorol|piroxic|indometh|mefenamic|ponstan|lornoxicam|xefo|aceclofenac|nimesulide|myogesic/i,
  aspirin: /aspirin|aspocid|\basa\b|cardio-?aspirin|jusprin/i,
  anticoag: /warfarin|rivaroxaban|xarelto|apixaban|eliquis|dabigatran|pradaxa|edoxaban|enoxaparin|clexane|heparin|fondaparinux/i,
  clopid: /clopidogrel|plavix|ticagrelor|brilinta|prasugrel/i,
  warfarin: /warfarin/i, rivaroxaban: /rivaroxaban|xarelto/i, apixaban: /apixaban|eliquis/i, dabigatran: /dabigatran|pradaxa/i, enox: /enoxaparin|clexane/i,
  acei: /\w+pril\b|triplixam|coversyl|tritace|zestril/i,
  arb: /\w+sartan|diovan|co-?diovan|exforge|angizar|newstar|diostar|cotareg|olmetec|atacand|micardis|aprovel|cozaar|hyzaar|entresto|savesto|lotid|angiosar|cotabuvan/i,
  aldo: /spironolact|aldactone|eplerenone|inspra|finerenone/i,
  kspar: /amiloride|triamterene/i,
  ksupp: /potassium chloride|slow-?k|\bkcl\b|kalinor/i,
  thiazide: /hydrochlorothiazide|\bhct\b|\bhctz\b|indapamide|natrilix|chlorthalidone|hygroton|hygriton|\/12\.5|\/25\b|plus\b/i,
  loop: /furosemide|lasix|torsemide|bumetanide/i,
  metformin: /metformin|glucophage|piophage|janumet|eucreas|galvus ?met|vildapride|xigduo|synjardy|empamet|dapamet|dapzin ?m|sitaglemet|glucovance|clovance|sitavia|\/(500|850|1000)\b/i,
  sglt2: /gliflozin|jardiance|forxiga|dapzin|empamet|dapamet|xigduo|synjardy/i,
  su: /glimepiride|amaryl|glemax|gliclazide|diamicron|glibenclamide|daonil|glipizide|clovance|glucovance/i,
  glib: /glibenclamide|daonil|glucovance|clovance/i,
  dpp4_s: /sitagliptin|januvia|janumet|sitavia|sitaglemet/i, dpp4_v: /vildagliptin|galvus|vildapride|eucreas/i,
  insulin: /insulin|lantus|novorapid|mixtard|humulin|tresiba|levemir|apidra|actrapid|toujeo|ryzodeg|humalog|lente/i,
  pioglit: /pioglitazone|actos/i,
  statin: /statin|crestor|lipitor|avas\b|atorva|rosuva|simva|zocor/i, simva: /simvastatin|zocor/i,
  fibrate: /fenofibrate|lipanthyl|gemfibrozil|lopid/i, gemfib: /gemfibrozil|lopid/i,
  macrolide: /clarithro|klacid|erythromycin/i, azithro: /azithro|zithromax/i,
  azole: /fluconazole|itraconazole|ketoconazole|voriconazole|posaconazole/i,
  quinolone: /floxacin|ciprobay|tavanic/i, cipro: /ciprofloxacin|ciprobay/i,
  metronid: /metronidazole|flagyl|tinidazole/i,
  cotrim: /trimethoprim|co-?trimox|septrin|bactrim/i,
  nitrofur: /nitrofurantoin|furadantin|macrobid/i,
  ssri: /sertraline|lustral|fluoxetine|prozac|paroxetine|seroxat|escitalopram|cipralex|citalopram|fluvoxamine|faverin|venlafaxine|efexor|duloxetine|cymbalta|deanxit/i,
  tca: /amitriptyline|tryptizol|imipramine|tofranil|clomipramine|nortriptyline|deanxit/i,
  tramadol: /tramadol|tramal|ultracet|co-?codamol|codeine/i, tramadolOnly: /tramadol|tramal|ultracet/i,
  triptan: /triptan|imigran|relpax|zomig/i,
  digoxin: /digoxin|lanoxin/i, amiodarone: /amiodarone|cordarone/i,
  ndhp: /verapamil|isoptin|diltiazem|altiazem|tildiem/i,
  bb: /\w+olol\b|concor|becore|carvedilol|dilatrend|bisoprolol|nebivolol|nebilet|inderal|tenormin/i, nsbb: /propranolol|inderal|carvedilol|dilatrend|nadolol|sotalol/i,
  nitrate: /nitrate|isosorbide|imdur|nitroglycerin|glyceryl trinitrate|\bgtn\b|nitro/i,
  pde5: /sildenafil|viagra|tadalafil|cialis|vardenafil|levitra/i,
  allopurinol: /allopurinol|zyloric|febuxostat/i, allop: /allopurinol|zyloric/i,
  aza: /azathioprine|imuran|mercaptopurine/i, mtx: /methotrexate/i,
  steroid: /prednisolone|prednisone|dexameth|decadron|hydrocortisone|methylpred|medrol|depo-?medrol|betamethasone|diprofos/i,
  lithium: /lithium|priadel/i, colchicine: /colchicine/i, theoph: /theophylline|aminophylline/i,
  thyrox: /thyroxine|levothyrox|euthyrox|eltroxin/i, cafe: /calcium|ferrous|iron|ferro|maltofer|caltrate|sucralfate|antacid/i,
  ppi: /\w+prazole|nexium|losec|controloc|pantoloc/i, omep: /omeprazole|esomeprazole|nexium|losec/i,
  gaba: /gabapentin|neurontin|pregabalin|lyrica|laryca/i,
  qt: /azithro|zithromax|clarithro|klacid|erythromycin|levofloxacin|tavanic|moxifloxacin|ciprofloxacin|ondansetron|zofran|domperidone|motilium|haloperidol|amiodarone|cordarone|citalopram|escitalopram|cipralex|hydroxychloroquine|plaquenil|sotalol|quetiapine|fluconazole/i,
  clozap: /clozapine/i,
};
const BETA2 = /salbutamol|ventolin|formoterol|salmeterol|seretide|symbicort|bufomix|airtide|budesonide\/formoterol/i;
// [classA, classB, level, message] — level: 3 contraindicated, 2 major, 1 moderate
const DDI = [
  ['anticoag', 'nsaid', 3, 'Anticoagulant + NSAID: high bleeding risk — avoid; use paracetamol'],
  ['anticoag', 'clopid', 2, 'Anticoagulant + P2Y12 inhibitor: bleeding risk — confirm indication and duration, add PPI'],
  ['anticoag', 'aspirin', 2, 'Anticoagulant + aspirin: bleeding risk — confirm the indication, add PPI'],
  ['clopid', 'nsaid', 2, 'Antiplatelet + NSAID: GI bleeding risk — avoid or add PPI'],
  ['aspirin', 'nsaid', 1, 'Aspirin + NSAID: GI bleeding, NSAID may block aspirin effect'],
  ['clopid', 'omep', 1, 'Clopidogrel + omeprazole/esomeprazole: reduced antiplatelet effect — prefer pantoprazole'],
  ['warfarin', 'macrolide', 2, 'Warfarin + macrolide: INR rises — check INR in 3–5 days'],
  ['warfarin', 'azole', 2, 'Warfarin + azole antifungal: INR rises markedly — check INR'],
  ['warfarin', 'quinolone', 2, 'Warfarin + quinolone: INR rises — check INR'],
  ['warfarin', 'metronid', 2, 'Warfarin + metronidazole: INR rises markedly — avoid or reduce dose'],
  ['warfarin', 'cotrim', 2, 'Warfarin + co-trimoxazole: INR rises — avoid or check INR'],
  ['warfarin', 'amiodarone', 2, 'Warfarin + amiodarone: reduce warfarin dose, check INR'],
  ['rivaroxaban', 'azole', 2, 'Rivaroxaban + azole antifungal: raised levels, bleeding risk'],
  ['rivaroxaban', 'macrolide', 1, 'Rivaroxaban + clarithromycin: raised levels'],
  ['acei', 'arb', 3, 'ACE inhibitor + ARB: dual RAAS blockade — hyperkalaemia and AKI; avoid'],
  ['acei', 'aldo', 1, 'ACE inhibitor + MRA: monitor potassium and creatinine'],
  ['arb', 'aldo', 1, 'ARB + MRA: monitor potassium and creatinine'],
  ['acei', 'ksupp', 2, 'ACE inhibitor + potassium supplement: hyperkalaemia'],
  ['arb', 'ksupp', 2, 'ARB + potassium supplement: hyperkalaemia'],
  ['aldo', 'ksupp', 3, 'MRA + potassium supplement: dangerous hyperkalaemia'],
  ['aldo', 'kspar', 3, 'MRA + potassium-sparing diuretic: dangerous hyperkalaemia'],
  ['acei', 'nsaid', 1, 'ACE inhibitor + NSAID: AKI and reduced BP control'],
  ['arb', 'nsaid', 1, 'ARB + NSAID: AKI and reduced BP control'],
  ['loop', 'nsaid', 1, 'Diuretic + NSAID: reduced diuretic effect, AKI'],
  ['statin', 'macrolide', 2, 'Statin + clarithromycin/erythromycin: myopathy — hold the statin during the course'],
  ['simva', 'azole', 3, 'Simvastatin + azole antifungal: rhabdomyolysis — contraindicated'],
  ['statin', 'gemfib', 2, 'Statin + gemfibrozil: myopathy — use fenofibrate instead'],
  ['simva', 'amiodarone', 1, 'Simvastatin + amiodarone: max simvastatin 20 mg'],
  ['simva', 'ndhp', 1, 'Simvastatin + verapamil/diltiazem: max simvastatin 10 mg'],
  ['ssri', 'tramadolOnly', 2, 'SSRI/SNRI + tramadol: serotonin syndrome and seizures'],
  ['ssri', 'triptan', 1, 'SSRI + triptan: serotonin syndrome (rare) — warn the patient'],
  ['ssri', 'nsaid', 1, 'SSRI + NSAID: GI bleeding — consider PPI'],
  ['ssri', 'anticoag', 1, 'SSRI + anticoagulant: bleeding risk'],
  ['bb', 'ndhp', 2, 'β-blocker + verapamil/diltiazem: bradycardia, heart block, hypotension'],
  ['digoxin', 'amiodarone', 2, 'Digoxin + amiodarone: halve the digoxin dose, check level'],
  ['digoxin', 'ndhp', 1, 'Digoxin + verapamil/diltiazem: raised digoxin, bradycardia'],
  ['digoxin', 'macrolide', 1, 'Digoxin + clarithromycin: raised digoxin level'],
  ['nitrate', 'pde5', 3, 'Nitrate + PDE-5 inhibitor: severe hypotension — contraindicated'],
  ['allop', 'aza', 3, 'Allopurinol + azathioprine: severe myelosuppression — avoid or cut azathioprine to 25%'],
  ['mtx', 'cotrim', 3, 'Methotrexate + trimethoprim: severe myelosuppression — avoid'],
  ['mtx', 'nsaid', 1, 'Methotrexate + NSAID: methotrexate toxicity — monitor'],
  ['colchicine', 'macrolide', 3, 'Colchicine + clarithromycin: fatal colchicine toxicity — avoid'],
  ['theoph', 'cipro', 2, 'Theophylline + ciprofloxacin: theophylline toxicity'],
  ['lithium', 'acei', 2, 'Lithium + ACE inhibitor: lithium toxicity'], ['lithium', 'arb', 2, 'Lithium + ARB: lithium toxicity'],
  ['lithium', 'nsaid', 2, 'Lithium + NSAID: lithium toxicity'], ['lithium', 'thiazide', 2, 'Lithium + thiazide: lithium toxicity'],
  ['thyrox', 'cafe', 1, 'Levothyroxine + calcium/iron/antacid: separate by 4 hours'],
  ['su', 'insulin', 1, 'Sulfonylurea + insulin: hypoglycaemia risk — review doses'],
  ['steroid', 'nsaid', 1, 'Steroid + NSAID: GI ulcer risk — add PPI'],
  ['tca', 'ssri', 1, 'TCA + SSRI: raised TCA level, serotonin effects'],
];
const DUP = { acei: 'ACE inhibitors', arb: 'ARBs', statin: 'statins', ppi: 'PPIs', nsaid: 'NSAIDs', su: 'sulfonylureas', bb: 'β-blockers', ssri: 'SSRIs/SNRIs', anticoag: 'anticoagulants', metformin: 'metformin products', sglt2: 'SGLT2 inhibitors' };
const ALLERGY_MAP = [
  [/penicil|amoxi|ampicil|augmentin/i, /amoxi|ampicil|penicil|augmentin|amoxiclav|clavulan|cloxa|flucloxa|piperacil|tazocin|megamox|curam|e-?moxclav|benzathine/i, 'penicillin'],
  [/cephalo|cef|ceph/i, /\bcef|ceph|ceftri|rocephin|cefix|suprax|cefur|zinnat|cefpo|cefaz|cefota|ceftaz|cefepime/i, 'cephalosporin'],
  [/penicil|amoxi/i, /\bcef|ceph|ceftri|cefix|cefur|zinnat|suprax/i, 'cephalosporin (cross-reactivity with penicillin allergy — low but real)', 1],
  [/sulf/i, /sulfa|co-?trimox|septrin|bactrim|sulfameth|sulfasalaz/i, 'sulfonamide'],
  [/nsaid|aspirin|diclofen|ibupro|voltaren/i, DRUG.nsaid, 'NSAID'],
  [/aspirin|nsaid/i, DRUG.aspirin, 'aspirin'],
  [/quinolon|floxacin|cipro/i, DRUG.quinolone, 'quinolone'],
  [/macrolid|azithro|clarithro|erythro/i, /azithro|clarithro|erythro|zithromax|klacid/i, 'macrolide'],
  [/metronid|flagyl/i, DRUG.metronid, 'metronidazole'],
  [/opioid|morphin|tramadol|codein/i, /morphin|tramadol|tramal|codein|pethidin|fentanyl|oxycod/i, 'opioid'],
  [/statin/i, DRUG.statin, 'statin'], [/ace inhib|pril\b/i, DRUG.acei, 'ACE inhibitor (angioedema risk)'],
  [/metformin/i, DRUG.metformin, 'metformin'], [/allopurin/i, DRUG.allop, 'allopurinol'], [/ceftriax/i, /ceftri|rocephin/i, 'ceftriaxone'],
  [/contrast|iodine/i, /iohexol|omnipaque|ultravist|contrast/i, 'iodinated contrast'],
];
function rxCheck() {
  const box = $('#rxAlerts'); if (!box || !P) return;
  const meds = currentMeds(), regular = (P.patient.long_meds || '').split('\n').map(s => s.trim()).filter(Boolean);
  const all = meds.map(m => ({ line: m, cur: true })).concat(regular.filter(r => !meds.some(m => m.toLowerCase().includes(r.toLowerCase().split(' ')[0]))).map(m => ({ line: m, cur: false })));
  const cls = k => all.filter(x => DRUG[k] && DRUG[k].test(x.line));
  const out = [];   // [level, text]
  const tag = xs => xs.map(x => x.cur ? x.line.split(/\s{2,}| \d/)[0] : x.line.split(/\s{2,}| \d/)[0] + ' (regular)').join(', ');
  // allergies
  const allergies = (P.patient.allergies || '').split('\n').map(s => s.trim()).filter(Boolean);
  allergies.forEach(a => {
    ALLERGY_MAP.forEach(([ra, rd, name, lvl]) => { if (ra.test(a)) meds.filter(m => rd.test(m)).forEach(m => out.push([lvl || 3, `ALLERGY "${a}": ${m} is a ${name}`])); });
    const w = a.toLowerCase().split(/[\s,(]/)[0]; if (w.length > 4) meds.filter(m => m.toLowerCase().includes(w)).forEach(m => { if (!out.some(o => o[1].includes(m))) out.push([3, `ALLERGY "${a}": ${m}`]); });
  });
  // interactions (at least one of the two is in today's prescription)
  DDI.forEach(([a, b, lvl, msg]) => { const A = cls(a), B = cls(b); if (A.length && B.length && (A.some(x => x.cur) || B.some(x => x.cur)) && !(A.length === 1 && B.length === 1 && A[0] === B[0])) out.push([lvl, msg + ' — ' + tag([...new Set(A.concat(B))])]); });
  Object.entries(DUP).forEach(([k, n]) => { const xs = cls(k).filter(x => x.cur); if (xs.length > 1) out.push([2, `Duplicate therapy — two ${n}: ${tag(xs)}`]); });
  // the same medicine written twice in today's prescription (a copied line, a repeated template)
  const firstWord = m => m.toLowerCase().replace(/[^a-z\u0600-\u06ff ]/g, ' ').trim().split(/\s+/)[0] || '';
  const seenW = {}; meds.forEach(m => { const w = firstWord(m); if (w.length > 3) (seenW[w] = seenW[w] || []).push(m); });
  Object.values(seenW).forEach(xs => { if (xs.length > 1) out.push([2, `Written ${xs.length} times: ${xs[0].split(/\s{2,}| \d/)[0]} — remove the repeated line`]); });
  const qt = cls('qt'); if (qt.length >= 2 && qt.some(x => x.cur)) out.push([2, 'Two QT-prolonging drugs — check QTc and potassium: ' + tag(qt)]);
  if (cls('acei').length + cls('arb').length && cls('loop').length + cls('thiazide').length && cls('nsaid').some(x => x.cur)) out.push([2, '"Triple whammy" (ACEi/ARB + diuretic + NSAID): high AKI risk']);
  // conditions
  const txt = patientText();
  if (hasCond('asthma', txt) && cls('nsbb').some(x => x.cur)) out.push([2, 'Asthma/COPD + non-selective β-blocker (propranolol/carvedilol): bronchospasm — use bisoprolol/nebivolol']);
  if (hasCond('hf', txt)) { if (cls('nsaid').some(x => x.cur)) out.push([2, 'Heart failure + NSAID: fluid retention, decompensation']); if (cls('pioglit').some(x => x.cur)) out.push([3, 'Heart failure + pioglitazone: contraindicated']); if (cls('ndhp').some(x => x.cur)) out.push([2, 'HFrEF + verapamil/diltiazem: avoid']); }
  if (hasCond('pud', txt) && cls('nsaid').some(x => x.cur) && !cls('ppi').length) out.push([2, 'History of peptic ulcer/GI bleed + NSAID without PPI']);
  if (hasCond('preg', P.visits.slice(0, 2).map(v => v.diagnosis || '').join('\n'))) {
    const tera = meds.filter(m => /pril\b|sartan|statin|warfarin|methotrexate|valpro|isotretinoin|tetracycl|doxycycl|misoprostol|carbimazole/i.test(m)); if (tera.length) out.push([3, 'Pregnancy (recent diagnosis): contraindicated in pregnancy — ' + tera.join(', ')]);
  }
  // kidney function
  const e = curEgfr(), age = ageAt(P.patient, todayISO()), wt = curWeight();
  const crcl = e && wt && age ? C.crcl(e.cr, age, wt, P.patient.gender) : null;
  if (e) {
    const g = e.egfr, has = k => cls(k).some(x => x.cur);
    const R = (cond, lvl, msg) => { if (cond) out.push([lvl, `eGFR ${g}: ${msg}`]); };
    R(has('metformin') && g < 30, 3, 'metformin contraindicated (eGFR < 30)');
    R(has('metformin') && g >= 30 && g < 45, 2, 'metformin max 1000 mg/day; do not start new');
    R(has('sglt2') && g < 20, 2, 'do not start SGLT2 inhibitor below eGFR 20; glucose-lowering effect is small below 45');
    R(has('glib') && g < 60, 2, 'glibenclamide — avoid in CKD (prolonged hypoglycaemia); prefer gliclazide');
    R(has('su') && !has('glib') && g < 30, 1, 'sulfonylurea — start low, hypoglycaemia risk');
    R(has('dpp4_s') && g < 45, 1, `sitagliptin ${g < 30 ? '25' : '50'} mg daily`);
    R(has('dpp4_v') && g < 50, 1, 'vildagliptin 50 mg once daily');
    R(has('nsaid') && g < 30, 3, 'NSAIDs — avoid');
    R(has('nsaid') && g >= 30 && g < 60, 2, 'NSAIDs — avoid or shortest course, monitor creatinine');
    R(has('aldo') && g < 30, 2, 'spironolactone — avoid below 30 (hyperkalaemia)');
    R(has('nitrofur') && g < 45, 2, 'nitrofurantoin — avoid (ineffective, toxic) below 45');
    R(has('gaba') && g < 60, 1, 'gabapentin/pregabalin — reduce the dose');
    R(has('allopurinol') && g < 60, 1, 'allopurinol — start ≤ 100 mg (50 mg if eGFR < 30) and titrate');
    R(has('colchicine') && g < 30, 2, 'colchicine — reduce dose / avoid repeated courses');
    R(has('quinolone') && g < 50, 1, 'quinolone — reduce dose');
    R(has('digoxin') && g < 60, 1, 'digoxin — reduce dose, check level');
    R(has('tramadolOnly') && g < 30, 1, 'tramadol — max 200 mg/day, longer interval');
    R(has('cotrim') && g < 30, 2, 'co-trimoxazole — halve dose or avoid');
    const cc = crcl ? Math.round(crcl) : null;
    if (has('rivaroxaban')) out.push([cc != null && cc < 15 ? 3 : 1, cc != null ? `CrCl ${cc}: rivaroxaban ${cc < 15 ? 'avoid' : cc <= 50 ? '15 mg daily for AF' : '20 mg daily for AF'}` : 'Rivaroxaban: add weight to calculate CrCl for the dose']);
    if (has('dabigatran') && cc != null && cc < 30) out.push([3, `CrCl ${cc}: dabigatran contraindicated`]);
    if (has('apixaban')) { const n = (age >= 80) + (wt && wt <= 60) + (e.cr >= 1.5); if (n >= 2) out.push([2, `Apixaban: ${n} of age ≥ 80 / weight ≤ 60 / Cr ≥ 1.5 → 2.5 mg twice daily`]); }
    if (has('enox') && cc != null && cc < 30) out.push([2, `CrCl ${cc}: enoxaparin 1 mg/kg once daily (not twice)`]);
  }
  const k = latestLab('K');
  if (k && k.value > 5.5 && (cls('acei').length || cls('arb').length || cls('aldo').length) && daysAgo(k.date) < 120) out.push([2, `Potassium ${k.value} (${dmy(k.date)}) on ACEi/ARB/MRA`]);
  out.sort((a, b) => b[0] - a[0]);
  const seen = new Set(), rows = out.filter(o => !seen.has(o[1]) && seen.add(o[1]));
  const lv = { 3: ['rx3', 'alert', 'Avoid'], 2: ['rx2', 'alert', 'Major'], 1: ['rx1', 'info', 'Check'] };
  box.innerHTML = rows.length ? `<div class="rxal">${rows.map(([l, t]) => `<div class="${lv[l][0]}">${ic(lv[l][1])}<b>${lv[l][2]}</b><span>${esc(t)}</span></div>`).join('')}</div>` : '';
}

/* ============================================================ WhatsApp reminders */
const WA_DEF = 'مرحباً {name}، نذكّركم بموعدكم في {clinic} يوم {day} {date}{time}. يرجى الاتصال بنا إذا تعذّر الحضور.';
function waNumber(ph) {
  let d = String(ph || '').replace(/[٠-٩]/g, c => '٠١٢٣٤٥٦٧٨٩'.indexOf(c)).replace(/[۰-۹]/g, c => '۰۱۲۳۴۵۶۷۸۹'.indexOf(c)).replace(/\D/g, '');
  if (d.startsWith('00')) d = d.slice(2);
  if (d.startsWith('0') && d.length === 11) d = '964' + d.slice(1);
  else if (d.length === 10 && d.startsWith('7')) d = '964' + d;
  return d.length >= 11 ? d : null;
}
function waText(name, date, time) {
  const days = ['الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'];
  const t = time ? (() => { const [h, m] = time.split(':').map(Number); return ' الساعة ' + ((h % 12) || 12) + ':' + String(m).padStart(2, '0') + (h < 12 ? ' صباحاً' : ' مساءً'); })() : '';
  return (L.meta.wa_template || WA_DEF).replace(/\{name\}/g, name || '').replace(/\{clinic\}/g, L.meta.clinic_name || 'العيادة')
    .replace(/\{day\}/g, days[new Date(date + 'T12:00:00').getDay()]).replace(/\{date\}/g, dmy(date)).replace(/\{time\}/g, t);
}
function waRemind(r, date) {
  const n = waNumber(r.pphone || r.phone);
  if (!n) return toast('The phone number is not a valid mobile number', true);
  window.open('https://wa.me/' + n + '?text=' + encodeURIComponent(waText(r.pname || r.name, date, r.time)), '_blank');
}

/* ============================================================ backup monitor + restore */
async function healthCheck() {
  let h; try { h = await api('GET', '/api/health', null, 30); } catch (e) { return; }
  if (!ME || !$('#net')) return;
  const old = s => !s || (Date.now() - new Date(s.replace(' ', 'T')).getTime()) > 26 * 3600e3;
  const probs = [];
  if (h.local_error) probs.push('Local backup error: ' + h.local_error);
  else if (old(h.local_last)) probs.push('No local backup in the last 24 hours');
  if (h.drive && (!h.drive_last_ms || Date.now() - h.drive_last_ms > 26 * 3600e3)) probs.push('No Google Drive backup in the last 24 hours' + (h.sync_error ? ' — ' + h.sync_error : ''));
  let el = $('#bkWarn');
  if (!probs.length) { if (el) el.remove(); return; }
  if (!el) { el = document.createElement('button'); el.id = 'bkWarn'; el.className = 'bkwarn'; $('#net').before(el); el.onclick = () => location.hash = '#/settings?tab=data'; }
  el.innerHTML = ic('alert') + '<span>Backup</span>'; el.title = probs.join('\n');
}
async function renderBackups(pane) {
  const list = await api('GET', '/api/backups', null, 60); if (!pane.isConnected || localStorageGet('setTab') !== 'data') return;
  const box = document.createElement('div');
  box.className = 'card'; box.style.maxWidth = '820px';
  box.innerHTML = `<h3>${ic('restore')} Restore a backup</h3><div class="small muted" style="margin-bottom:6px">Replaces ALL current data with the chosen copy. A safety copy of the current data is made first. Other computers must refresh after restoring.</div>
    ${list.length ? `<table class="t"><thead><tr><th>Date</th><th>File</th><th>Size</th><th></th></tr></thead><tbody>${list.slice(0, 60).map(b => `<tr><td>${esc(b.time)}</td><td class="small muted">${esc(b.name)}</td><td class="small">${(b.size / 1048576).toFixed(1)} MB</td><td style="text-align:right"><button class="small danger" data-rs="${esc(b.name)}">Restore</button></td></tr>`).join('')}</tbody></table>` : '<div class="muted small">No backups found yet.</div>'}`;
  pane.appendChild(box);
  $$('[data-rs]', box).forEach(b => b.onclick = async () => {
    if (!confirm('Restore ' + b.dataset.rs + '?\n\nAll changes made after this backup will be replaced.')) return;
    if (!confirm('Are you sure? This cannot be undone (except by restoring the safety copy).')) return;
    try { await api('POST', '/api/restore', { name: b.dataset.rs }); alert('Restored. The program will reload now.'); location.reload(); } catch (e) { toast(e.message, true); }
  });
}

/* ============================================================ AI helpers */
function needKey() { if (L.meta.ai_has_key) return false; toast('Add the AI key first: Settings → AI features', true); return true; }
const AI_CACHE = {};
async function aiSummary() {
  if (needKey()) return;
  const box = $('#aiSumBox'), pid = P.patient.id;
  box.innerHTML = '<div class="aibox muted">' + ic('spark') + ' Reading all previous visits…</div>';
  try {
    const r = await api('POST', '/api/ai_summary', { patient_id: pid });   // the server reuses the saved summary until the file changes
    box.innerHTML = `<div class="aibox"><div style="white-space:pre-wrap">${esc(r.text)}</div><div class="muted small" style="margin-top:4px">AI summary · ${esc(r.at)}${r.cached ? ' (saved — file unchanged)' : ''} · check against the record</div></div>`;
  } catch (e) { delete AI_CACHE[pid]; box.innerHTML = `<div class="aibox" style="color:var(--warn)">${esc(e.message)}</div>`; }
}
// a date read from a sheet: a real date, not in the future, not before 1990
function okDate(d) { return !!d && /^\d{4}-\d\d-\d\d$/.test(d) && !isNaN(new Date(d + 'T00:00:00')) && d <= todayISO() && d >= '1990-01-01'; }
async function aiReadLabs(f) {
  if (needKey()) return;
  const pid = P.patient.id, who = P.patient.name, vid = VIS.id;         // of this patient, whoever is on the screen when the answer comes
  const close = modal(`<h2>${ic('spark')} Reading lab values<span class="sp"></span><button data-close>✕</button></h2><div class="muted" style="padding:20px 0">Reading the sheet… (10–30 seconds)</div>`);
  let r; try { r = await api('POST', '/api/ai_ocr', { file_id: f.id }); } catch (e) { close(); return toast(e.message, true); }
  close();
  if (okDate(r.date) && r.date !== f.date) {      // the date written on the sheet is the date of the test
    try { await api('PUT', '/api/file/' + f.id, { date: r.date }); f.date = r.date; } catch (e) { }
  }
  const tests = Object.fromEntries((L.lab_tests || []).map(t => [t.code, t]));
  const c2 = modal(`<h2>${ic('spark')} Lab values found${P && P.patient.id === pid ? '' : ` — <span class="ar">${esc(who)}</span>`}<span class="sp"></span><label class="small">Test date <input type="date" id="oDate" value="${okDate(r.date) ? r.date : f.date}"></label><button data-close>✕</button></h2>
    ${r.items.length ? `<table class="t"><thead><tr><th></th><th>Test</th><th>Value</th><th>Unit</th><th>As written</th></tr></thead><tbody>
      ${r.items.map((it, i) => `<tr><td><input type="checkbox" data-ok="${i}" checked></td><td>${esc((tests[it.code] || {}).name || it.code)}</td><td><input data-v="${i}" value="${it.value}" style="width:80px;text-align:right" inputmode="decimal"></td><td class="muted small">${esc((tests[it.code] || {}).unit || '')}</td><td class="muted small" dir="auto">${esc(it.as_written || '')}</td></tr>`).join('')}</tbody></table>` : '<div class="muted">No matching values were found on this sheet.</div>'}
    ${(r.other || []).length ? `<div class="small muted" style="margin-top:8px"><b>Other results (not saved):</b> ${r.other.map(esc).join(' · ')}</div>` : ''}
    <div class="foot"><span class="muted small" style="margin-right:auto">Check every value against the sheet before saving.</span><button data-close>Cancel</button><button class="primary" id="oSave"${r.items.length ? '' : ' disabled'}>Save checked values</button></div>`);
  const s = $('#oSave'); if (s) s.onclick = () => once('ocr', async () => {
    const items = r.items.map((it, i) => ({ code: it.code, value: $(`[data-v="${i}"]`).value.trim(), source: 'ocr' })).filter((it, i) => $(`[data-ok="${i}"]`).checked && it.value);
    await api('POST', '/api/lab', { patient_id: pid, visit_id: vid, date: $('#oDate').value || f.date, items }, 30);
    c2(); toast(items.length + ' results saved'); reloadPatient(pid);
  });
}

/* ============================================================ extra settings tabs */
const EXTRA_TABS = {
  async errors(pane, card) {
    const d = await api('GET', '/api/errors?n=400', null, 60); if (localStorageGet('setTab') !== 'errors' || !pane.isConnected) return; const SRC = { server: '🖥️ Server', api: '⚙️ Request', browser: '🌐 Screen', sync: '☁️ Sync', handoff: '🔁 Hand-over', update: '⬇️ Update', backup: '💾 Backup', crash: '💥 Crash', thread: '💥 Background', freeze: '🧊 Freeze', slow: '🐢 Slow' };
    const now = Object.entries(d.state).filter(([, v]) => v);
    pane.innerHTML = card('Error log — ' + esc(d.pc) + ' · version ' + esc(d.ver || '?'), `
      <div class="small muted" style="margin-bottom:8px">Errors of this computer. They are also kept inside the database, so they reach Google Drive with the hand-over copy and the backups.</div>
      ${now.length ? `<div class="flag allergy" style="display:block;margin-bottom:8px">Now: ${now.map(([k, v]) => esc(SRC[k] || k) + ' — ' + esc(v)).join(' · ')}</div>` : '<div class="flag noall" style="display:inline-block;margin-bottom:8px">✅ No error right now</div>'}
      ${d.rows.length ? `<table class="tbl"><tr><th>Time</th><th>Where</th><th>Error</th></tr>${d.rows.map((r, i) => `<tr><td class="small" style="white-space:nowrap">${esc(r.t)}</td><td class="small" style="white-space:nowrap">${esc(SRC[r.src] || r.src)}</td><td dir="auto">${esc(r.msg)}${r.detail ? ` <button class="small" data-ed="${i}">details</button><pre class="small hidden" id="ed${i}" style="white-space:pre-wrap;max-height:240px;overflow:auto">${esc(r.detail)}</pre>` : ''}</td></tr>`).join('')}</table>` : '<div class="muted">No errors recorded. 🎉</div>'}`);
    $$('[data-ed]', pane).forEach(b => b.onclick = () => $('#ed' + b.dataset.ed).classList.toggle('hidden'));
  },
  look(pane, card) {
    const t = themeCfg(); try { t.mode = (JSON.parse(L.meta.theme || '{}') || {}).mode || 'light'; } catch (e) { }
    pane.innerHTML = card('Appearance', `
      <div class="small muted" style="margin-bottom:8px">Applies to every computer of the clinic (and the secretary's phone page on Wi-Fi).</div>
      <div class="lbl">Main colour</div>
      <div class="swatches">${Object.entries(THEMES).map(([k, c]) => `<button class="sw${t.accent === c ? ' on' : ''}" data-c="${c}" style="background:${c}" title="${k}"></button>`).join('')}
        <label class="small" style="margin-left:8px">Custom <input type="color" id="thC" value="${t.accent}"></label></div>
      <div class="row" style="margin-top:12px"><label>Mode<select id="thM"><option value="light"${t.mode !== 'dark' ? ' selected' : ''}>Light</option><option value="dark"${t.mode === 'dark' ? ' selected' : ''}>Dark</option></select></label>
        <label>Text size<select id="thS">${[13, 14, 15, 16, 17].map(n => `<option value="${n}"${+t.size === n ? ' selected' : ''}>${n}${n === 14 ? ' (default)' : ''}</option>`).join('')}</select></label></div>
      <div class="lbl" style="margin-top:12px">Colour coding used in the program</div>
      <div class="legend"><span class="chip abn">Abnormal / avoid</span><span class="chip mid">Needs attention</span><span class="chip">Normal</span><span class="flag allergy">⚠ Allergy</span><span class="flag chronic">Chronic condition</span><span class="status st-waiting">Waiting</span><span class="status st-in">With doctor</span><span class="status st-done">Done</span><span class="status st-noshow">No-show</span><span class="lab-hi">High value</span> <span class="lab-lo">Low value</span></div>
      <div class="actions"><button class="primary" id="thSave">Save</button><button id="thReset">Reset to default</button></div>`, ' style="max-width:820px"');
    const cur = () => ({ accent: $('#thC').value, mode: $('#thM').value, size: +$('#thS').value });
    const live = () => applyTheme(cur());
    $$('.sw', pane).forEach(b => b.onclick = () => { $('#thC').value = b.dataset.c; $$('.sw', pane).forEach(x => x.classList.toggle('on', x === b)); live(); });
    ['#thC', '#thM', '#thS'].forEach(s => $(s).addEventListener('input', live));
    $('#thSave').onclick = async () => { await api('PUT', '/api/meta', { theme: JSON.stringify(cur()) }); await loadLists(); toast('Saved'); };
    $('#thReset').onclick = async () => { await api('PUT', '/api/meta', { theme: '' }); await loadLists(); showSetTab('look'); };
  },
  async ai(pane, card) {
    const m = L.meta;
    let U = { tasks: {} }; try { U = await api('POST', '/api/ai_usage', {}, 30); } catch (e) { }
    if (localStorageGet('setTab') !== 'ai' || !pane.isConnected) return;        // another tab was opened meanwhile
    const cur = k => m['ai_model_' + k] || (k === 'ocr' || k === 'sum' ? m.ai_model : '') || (AI_SVC.find(x => x[0] === k) || [])[2];
    const keyRow = (id, name, has, ph, note) => `<div class="row aikey"><b style="width:80px">${name}</b><label class="grow"><input id="${id}" type="password" data-lang="en" autocomplete="off" placeholder="${has ? 'Saved — type only to replace it' : ph}"></label>
        <span class="small" id="${id}St">${has ? '<span style="color:var(--ok)">● saved</span>' : '<span class="muted">none</span>'}</span><button class="small" data-test="${id}">Test</button>${has ? `<button class="small danger" data-del="${id}">Remove</button>` : ''}<span class="small muted">${note}</span></div>`;
    pane.innerHTML = card('AI features', `
      <div class="small muted" style="margin-bottom:8px">Each task below can use <b>Claude</b> (Anthropic) or <b>OpenAI</b>: choose its model — the program uses the key of that company. You can keep both keys and mix them. Without a key everything else works normally. When used, that patient's data (or the sound of the visit, turned into text and dropped) is sent to the company over the internet.</div>
      <div class="lbl">🔑 Keys</div>
      ${keyRow('aiK', 'Claude', m.ai_has_claude, 'sk-ant-…  (console.anthropic.com)', 'Haiku · Sonnet · Opus')}
      ${keyRow('aiKo', 'OpenAI', m.ai_has_openai, 'sk-…  (platform.openai.com — API, not the ChatGPT subscription)', 'GPT-6 Luna · Sol · speech → text')}
      <div class="lbl" style="margin-top:14px">🎙️ Listening to the visit</div>
      <div class="row"><label>Findings<select id="scrMode"><option value="live"${(m.scribe_mode || 'live') === 'live' ? ' selected' : ''}>Live — every ~20 seconds while talking</option><option value="button"${m.scribe_mode === 'button' ? ' selected' : ''}>Only when I press «💡 Analyse now»</option></select></label>
        <label class="grow">Words the speech model should know (empty = the clinic's commonest medicines and diagnoses)<input id="scrVoc" data-lang="en" value="${esc(m.scribe_vocab || '')}" placeholder="e.g. Glucophage, Concor, Lasix, HbA1c, eGFR, NT-proBNP"></label></div>
      <div class="lbl" style="margin-top:14px">🧩 Which AI does each task — model, cost, and your own instructions</div>
      <div class="small muted" style="margin-bottom:6px">Your instructions are added after the program's own and <b>win over them</b>. «Last 30 days» is this computer's use; «per use» is the usual cost of one use with the chosen model.</div>
      <table class="tbl aisvc"><tr><th>Task</th><th>Model</th><th>Per use</th><th>Last 30 days</th><th>Your instructions</th></tr>${AI_SVC.map(([k, t, def, hint]) => { const u = U.tasks[k] || {}, c = cur(k);
        return `<tr><td style="width:190px"><b>${t}</b></td>
        <td style="width:210px"><select data-aim="${k}" style="width:100%">${AI_MODELS.filter(x => (k === 'stt') === !!x[4]).map(([id, n, , pv]) => `<option value="${id}"${id === c ? ' selected' : ''}>${pv === 'openai' ? '🟢' : '🟠'} ${n}</option>`).join('')}</select></td>
        <td class="small" data-pu="${k}" style="white-space:nowrap">${perUse(k, c)}</td>
        <td class="small" style="white-space:nowrap">${u.calls ? `${k === 'stt' ? Math.round(u.minutes) + ' min' : u.calls + ' uses'}<br><b>$${u.cost.toFixed(2)}</b>` : '<span class="muted">—</span>'}</td>
        <td>${k === 'stt' ? '<span class="small muted">—</span>' : `<textarea data-aip="${k}" rows="2" dir="auto" style="width:100%" placeholder="${esc(hint)}">${esc(m['ai_prompt_' + k] || '')}</textarea>`}</td></tr>`; }).join('')}</table>
      <div class="tot aitot">${(() => { const t = Object.values(U.tasks).reduce((a, x) => a + (x.cost || 0), 0); return `Last 30 days on this computer: <b>$${t.toFixed(2)}</b>`; })()}</div>
      <div class="small muted" style="margin-top:6px">🟠 Claude · 🟢 OpenAI. ${AI_MODELS.map(([, n, note]) => `<b>${n}</b> — ${note}`).join(' · ')}.</div>
      <div class="actions"><button class="primary" id="aiSave">Save</button></div>`, ' style="max-width:1100px"');
    $$('[data-aim]', pane).forEach(sl => sl.onchange = () => { $(`[data-pu="${sl.dataset.aim}"]`, pane).innerHTML = perUse(sl.dataset.aim, sl.value); });
    const keysBody = () => { const b = {}; const a = $('#aiK').value.replace(/\s+/g, ''), o = $('#aiKo').value.replace(/\s+/g, ''); if (a) b.ai_key = a; if (o) b.ai_key_openai = o; return b; };
    $('#aiSave').onclick = async () => {
      const b = Object.assign({ ai_model: '', scribe_mode: $('#scrMode').value, scribe_vocab: $('#scrVoc').value.trim() }, keysBody());
      if (b.ai_key && !/^sk-ant-/.test(b.ai_key)) { toast('The Claude key must start with sk-ant-', true); return; }
      $$('[data-aim]', pane).forEach(x => b['ai_model_' + x.dataset.aim] = x.value);
      $$('[data-aip]', pane).forEach(x => b['ai_prompt_' + x.dataset.aip] = x.value.trim());
      const need = new Set($$('[data-aim]', pane).map(x => /^(gpt-|o\d)/.test(x.value) ? 'openai' : 'claude'));
      await api('PUT', '/api/meta', b); await loadLists();
      const miss = [...need].filter(p => !(p === 'openai' ? L.meta.ai_has_openai : L.meta.ai_has_claude));
      toast(miss.length ? 'Saved — some tasks use ' + miss.map(p => p === 'openai' ? 'OpenAI' : 'Claude').join(' and ') + ' but that key is missing' : 'Saved', !!miss.length); showSetTab('ai'); };
    $$('[data-test]', pane).forEach(bt => bt.onclick = async () => { const id = bt.dataset.test, st = $('#' + id + 'St'), b = keysBody();
      st.innerHTML = '<span class="muted">testing…</span>';
      if (Object.keys(b).length) { await api('PUT', '/api/meta', b); await loadLists(); }
      try { await api('POST', '/api/ai_test', { provider: id === 'aiKo' ? 'openai' : 'claude' }); st.innerHTML = '<span style="color:var(--ok)">● works</span>'; } catch (e) { st.innerHTML = `<span style="color:var(--warn)">● ${esc(e.message)}</span>`; } });
    $$('[data-del]', pane).forEach(bt => bt.onclick = async () => { if (!confirm('Remove this key?')) return; await api('PUT', '/api/meta', bt.dataset.del === 'aiKo' ? { ai_key_openai: '' } : { ai_key: '' }); await loadLists(); showSetTab('ai'); });
  },
};

/* ============================================================ chronic-disease registries */
const REG = [['dm', 'Diabetes', 'drop'], ['htn', 'Hypertension', 'heart'], ['ckd', 'Chronic kidney disease', 'kidney'], ['lipid', 'Dyslipidaemia', 'drop'], ['ihd', 'Ischaemic heart disease', 'heart'],
  ['hf', 'Heart failure', 'heart'], ['af', 'Atrial fibrillation', 'heart'], ['thyroid', 'Hypothyroidism', 'labs'], ['asthma', 'Asthma / COPD', 'lung']];
async function viewRegistry(v, params) {
  const cond = REG.some(r => r[0] === params.c) ? params.c : (localStorageGet('regTab') || 'dm');
  const flt = params.f || 'all';
  v.innerHTML = `<div class="tabsview"><nav class="vtabs card">${REG.map(([k, l, i]) => `<button data-tab="${k}"${k === cond ? ' class="on"' : ''}>${ic(i)}<span>${l}</span><small class="cnt" data-n="${k}"></small></button>`).join('')}</nav><div id="regPane"><div class="card muted">Loading…</div></div></div>`;
  $$('.vtabs [data-tab]').forEach(b => b.onclick = () => location.hash = '#/reg?c=' + b.dataset.tab);
  const here = onPage();
  api('GET', '/api/registry_counts').then(c => Object.entries(c).forEach(([k, n]) => { const el = $(`[data-n="${k}"]`); if (el) el.textContent = n; })).catch(() => { });
  localStorageSet('regTab', cond);
  const d = await api('GET', '/api/registry?cond=' + cond, null, 90); if (!here() || !$('#regPane')) return;
  const F = { all: ['All', () => true], off: ['Off target', r => r.flags.length], due: ['Tests due', r => r.due.length], lost: ['No visit > 6 months', r => r.lost], fu: ['Missed follow-up', r => r.missed_fu && r.lost] };
  const rows = d.rows.filter((F[flt] || F.all)[1]);
  const val = (x, f = 1) => x ? `${fnum(x[1], f)} <span class="muted small">${dmy(x[0]).slice(3)}</span>` : '<span class="muted">—</span>';
  const cols = { dm: [['HbA1c', r => val(r.hba1c)], ['LDL', r => val(r.ldl, 0)], ['eGFR', r => val(r.egfr, 0)], ['UACR', r => val(r.uacr, 0)]], htn: [['BP', r => r.bp ? `${r.bp[1]}/${r.bp[2] || '?'} <span class="muted small">${dmy(r.bp[0]).slice(3)}</span>` : '—'], ['eGFR', r => val(r.egfr, 0)], ['K', r => val(r.k)]],
    ckd: [['eGFR', r => val(r.egfr, 0)], ['Creatinine', r => val(r.creat, 2)], ['UACR', r => val(r.uacr, 0)], ['K', r => val(r.k)]], lipid: [['LDL', r => val(r.ldl, 0)]], ihd: [['LDL', r => val(r.ldl, 0)], ['BP', r => r.bp ? `${r.bp[1]}/${r.bp[2] || '?'}` : '—']],
    hf: [['eGFR', r => val(r.egfr, 0)], ['K', r => val(r.k)], ['BP', r => r.bp ? `${r.bp[1]}/${r.bp[2] || '?'}` : '—']], af: [['eGFR', r => val(r.egfr, 0)], ['BP', r => r.bp ? `${r.bp[1]}/${r.bp[2] || '?'}` : '—']], thyroid: [['TSH', r => val(r.tsh, 2)]], asthma: [] }[cond];
  $('#regPane').innerHTML = `<div class="card"><h3>${ic(REG.find(r => r[0] === cond)[2])} ${esc(d.label)} <span class="muted small" style="text-transform:none">· ${d.rows.length} patients</span><span class="sp"></span>
      ${Object.entries(F).map(([k, [l, fn]]) => `<button class="small${k === flt ? ' primary' : ''}" data-f="${k}" style="text-transform:none">${l} <b>${d.rows.filter(fn).length}</b></button>`).join('')}
      <button class="small" id="regCsv" style="text-transform:none">Export CSV</button></h3>
    <table class="t reg"><thead><tr><th>Patient</th><th>Age</th><th>Phone</th><th>Last visit</th>${cols.map(c => `<th>${c[0]}</th>`).join('')}<th>Off target</th><th>Due</th></tr></thead><tbody>
    ${rows.slice(0, 500).map(r => `<tr><td><a href="#/p/${r.id}" class="ar">${esc(r.name)}</a></td><td>${r.age != null ? r.age : ''}</td>
      <td style="white-space:nowrap">${esc(r.phone || '')}${r.phone && (r.lost || r.missed_fu) ? ` <button class="small wa" data-wa="${r.id}" title="WhatsApp: ask the patient to come for follow-up">${ic('wa')}</button>` : ''}</td>
      <td style="white-space:nowrap">${r.last_visit ? dmy(r.last_visit) : '—'}${r.lost ? ' <span class="chip abn">lost</span>' : ''}</td>
      ${cols.map(c => `<td style="white-space:nowrap">${c[1](r)}</td>`).join('')}
      <td>${r.flags.map(f => `<span class="chip abn">${esc(f)}</span>`).join(' ')}</td><td class="small">${r.due.map(esc).join(', ')}</td></tr>`).join('') || `<tr><td colspan="9" class="muted">No patients.</td></tr>`}
    </tbody></table>${rows.length > 500 ? `<div class="muted small">Showing 500 of ${rows.length} — use the filters.</div>` : ''}
    <div class="muted small" style="margin-top:6px">Patients are found from the chronic-condition list and from every visit diagnosis. Targets: HbA1c ≤ 7, LDL < 70 (diabetes/IHD) or < 100, BP < 140/90.</div></div>`;
  $$('#regPane [data-f]').forEach(b => b.onclick = () => location.hash = '#/reg?c=' + cond + '&f=' + b.dataset.f);
  $$('#regPane [data-wa]').forEach(b => b.onclick = () => { const r = rows.find(x => x.id === +b.dataset.wa), n = waNumber(r.phone); if (!n) return toast('Not a valid mobile number', true);
    window.open('https://wa.me/' + n + '?text=' + encodeURIComponent(`مرحباً ${r.name}، نذكّركم بموعد المراجعة الدورية في ${L.meta.clinic_name || 'العيادة'}. يرجى الاتصال بنا لتحديد موعد.`), '_blank'); });
  $('#regCsv').onclick = () => {
    const head = ['File', 'Name', 'Age', 'Phone', 'Last visit'].concat(cols.map(c => c[0]), ['Off target', 'Due']);
    const strip = h => String(h).replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
    const lines = [head].concat(rows.map(r => [r.id, r.name, r.age != null ? r.age : '', r.phone || '', r.last_visit || ''].concat(cols.map(c => strip(c[1](r))), [r.flags.join('; '), r.due.join('; ')])));
    const csv = '﻿' + lines.map(l => l.map(x => '"' + String(x).replace(/"/g, '""') + '"').join(',')).join('\r\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' })); a.download = d.label.replace(/\W+/g, '_') + '_' + todayISO() + '.csv'; a.click();
  };
}

/* ============================================================ statistics */
async function viewStats(v, params) {
  const t = todayISO(), per = params.per || '30';
  const from = params.from || (per === 'all' ? '2000-01-01' : per === 'year' ? t.slice(0, 4) + '-01-01' : addDays(t, -(+per - 1))), to = params.to || t;
  const here = onPage(), d = await api('GET', `/api/stats?from=${from}&to=${to}`, null, 90); if (!here()) return;
  const bars = (pairs, lab) => { const mx = Math.max(1, ...pairs.map(p => p[1])); const every = Math.ceil(pairs.length / 14); return `<div class="bars">${pairs.map(([k, n], i) => `<div class="bar" title="${esc(lab(k))}: ${n}"><div style="height:${Math.max(2, n / mx * 100)}%"></div>${i % every === 0 ? `<span>${esc(lab(k))}</span>` : ''}</div>`).join('')}</div>`; };
  const hbars = list => { const mx = Math.max(1, ...list.map(x => x[1])); return list.map(([k, n]) => `<div class="hb"><span dir="auto">${esc(k)}</span><div><i style="width:${n / mx * 100}%"></i></div><b>${n}</b></div>`).join('') || '<div class="muted small">—</div>'; };
  const series = d.per_day.length > 62 ? d.per_month : d.per_day;
  const WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const ns = d.appts.total ? Math.round(d.appts.noshow / d.appts.total * 100) : 0;
  v.innerHTML = `<div class="card slim"><h3>${ic('stats')} Clinic statistics<span class="sp"></span>
      ${[['7', '7 days'], ['30', '30 days'], ['90', '3 months'], ['365', '12 months'], ['year', 'This year'], ['all', 'All']].map(([k, l]) => `<button class="small${!params.from && per === k ? ' primary' : ''}" data-per="${k}" style="text-transform:none">${l}</button>`).join('')}
      <input type="date" id="sF" value="${from}"> – <input type="date" id="sT" value="${to}"></h3></div>
    <div class="kpis">
      <div class="kpi"><b>${d.visits}</b><span>Visits</span></div><div class="kpi"><b>${d.patients}</b><span>Patients seen</span></div>
      <div class="kpi"><b>${d.new}</b><span>New patients</span></div><div class="kpi"><b>${d.visits ? (d.visits / Math.max(1, d.per_day.length)).toFixed(1) : 0}</b><span>Visits per working day</span></div>
      <div class="kpi"><b>${d.appts.total}</b><span>Appointments</span></div><div class="kpi${ns > 15 ? ' bad' : ''}"><b>${ns}%</b><span>No-show</span></div>
      <div class="kpi"><b>${d.all_patients}</b><span>Files in total</span></div></div>
    <div class="sgrid"><div class="card"><h3>Visits per ${d.per_day.length > 62 ? 'month' : 'day'}</h3>${series.length ? bars(series, k => k.length === 7 ? k.slice(5) + '/' + k.slice(2, 4) : k.slice(8) + '/' + k.slice(5, 7)) : '<div class="muted small">No visits in this period.</div>'}</div>
      <div class="card"><h3>By weekday</h3>${bars(d.weekday.map((n, i) => [i, n]), i => WD[i])}</div>
      <div class="card"><h3>Top diagnoses</h3>${hbars(d.top_dx)}</div>
      <div class="card"><h3>Top medications</h3>${hbars(d.top_meds)}</div></div>`;
  $$('[data-per]').forEach(b => b.onclick = () => location.hash = '#/stats?per=' + b.dataset.per);
  const cust = () => location.hash = `#/stats?from=${$('#sF').value}&to=${$('#sT').value}`;
  $('#sF').onchange = cust; $('#sT').onchange = cust;
}

/* ============================================================ calculator: ASCVD 10-year risk (Pooled Cohort Equations) */
C.ascvd = (v) => {
  const { age, sex, tc, hdl, sbp } = v; if (!age || !sex || !tc || !hdl || !sbp) return null;
  const la = Math.log(age), lt = Math.log(tc), lh = Math.log(hdl), ls = Math.log(sbp), smk = v.smk ? 1 : 0, dm = v.dm ? 1 : 0, trt = v.trt, aa = +v.race === 1;
  let s, s0, mean;
  if (sex === 'F' && !aa) { s = -29.799 * la + 4.884 * la * la + 13.54 * lt - 3.114 * la * lt - 13.578 * lh + 3.149 * la * lh + (trt ? 2.019 * ls : 1.957 * ls) + 7.574 * smk - 1.665 * la * smk + 0.661 * dm; s0 = 0.9665; mean = -29.18; }
  else if (sex === 'F') { s = 17.114 * la + 0.94 * lt - 18.92 * lh + 4.475 * la * lh + (trt ? 29.291 * ls - 6.432 * la * ls : 27.82 * ls - 6.087 * la * ls) + 0.691 * smk + 0.874 * dm; s0 = 0.9533; mean = 86.61; }
  else if (!aa) { s = 12.344 * la + 11.853 * lt - 2.664 * la * lt - 7.99 * lh + 1.769 * la * lh + (trt ? 1.797 * ls : 1.764 * ls) + 7.837 * smk - 1.795 * la * smk + 0.658 * dm; s0 = 0.9144; mean = 61.18; }
  else { s = 2.469 * la + 0.302 * lt - 0.307 * lh + (trt ? 1.916 * ls : 1.809 * ls) + 0.549 * smk + 0.645 * dm; s0 = 0.8954; mean = 19.54; }
  return (1 - Math.pow(s0, Math.exp(s - mean))) * 100;
};
CALCS.push({ id: 'ascvd', t: 'ASCVD 10-year risk (PCE)', f: [['age', 'Age (40–79)'], ['sex', 'Sex', 'sex'], ['race', 'Equation', ['White / other (use for Iraqi patients)', 'African American']], ['tc', 'Total cholesterol (mg/dL)'], ['hdl', 'HDL (mg/dL)'], ['sbp', 'Systolic BP'],
  ['trt', 'On BP treatment', 'ck'], ['dm', 'Diabetes', 'ck'], ['smk', 'Current smoker', 'ck']],
  r: v => { if (v.age && (v.age < 40 || v.age > 79)) return ['Valid for age 40–79 only', 'mid']; const r = C.ascvd(v); if (r == null) return null;
    return [`10-year ASCVD risk ${r.toFixed(1)}% — ${r < 5 ? 'low' : r < 7.5 ? 'borderline' : r < 20 ? 'intermediate: moderate/high-intensity statin' : 'high: high-intensity statin'}`, r >= 20 ? 'abn' : r >= 7.5 ? 'mid' : 'ok']; },
  n: 'Pooled Cohort Equations (ACC/AHA 2013). For known ASCVD (MI, stroke, PCI) the patient is already high risk — do not use.' });
/* AHA PREVENT (Khan et al., Circulation 2023) — base model, sex-specific, race-free.
   coefficient order: const, age, age², non-HDL, HDL, SBP<110, SBP>110, DM, smoker, eGFR<60, eGFR>60, BP drugs, statin,
   BP drugs×SBP>110, statin×non-HDL, age×non-HDL, age×HDL, age×SBP>110, age×DM, age×smoker, age×eGFR<60, BMI<30, BMI>30, age×BMI>30 */
const PREVENT = {
  cvd10: { F: [-3.307728, 0.7939329, 0, 0.0305239, -0.1606857, -0.2394003, 0.3600781, 0.8667604, 0.5360739, 0.6045917, 0.0433769, 0.3151672, -0.1477655, -0.0663612, 0.1197879, -0.0819715, 0.0306769, -0.0946348, -0.27057, -0.078715, -0.1637806, 0, 0, 0],
           M: [-3.031168, 0.7688528, 0, 0.0736174, -0.0954431, -0.4347345, 0.3362658, 0.7692857, 0.4386871, 0.5378979, 0.0164827, 0.288879, -0.1337349, -0.0475924, 0.150273, -0.0517874, 0.0191169, -0.1049477, -0.2251948, -0.0895067, -0.1543702, 0, 0, 0] },
  ascvd10: { F: [-3.819975, 0.719883, 0, 0.1176967, -0.151185, -0.0835358, 0.3592852, 0.8348585, 0.4831078, 0.4864619, 0.0397779, 0.2265309, -0.0592374, -0.0395762, 0.0844423, -0.0567839, 0.0325692, -0.1035985, -0.2417542, -0.0791142, -0.1671492, 0, 0, 0],
             M: [-3.500655, 0.7099847, 0, 0.1658663, -0.1144285, -0.2837212, 0.3239977, 0.7189597, 0.3956973, 0.3690075, 0.0203619, 0.2036522, -0.0865581, -0.0322916, 0.114563, -0.0300005, 0.0232747, -0.0927024, -0.2018525, -0.0970527, -0.1217081, 0, 0, 0] },
  hf10: { F: [-4.310409, 0.8998235, 0, 0, 0, -0.4559771, 0.3576505, 1.038346, 0.583916, 0.7451638, 0.0557087, 0.3534442, 0, -0.0981511, 0, 0, 0, -0.0946663, -0.3581041, -0.1159453, -0.1884289, -0.0072294, 0.2997706, -0.003878],
          M: [-3.946391, 0.8972642, 0, 0, 0, -0.6811466, 0.3634461, 0.923776, 0.5023736, 0.6926917, 0.0251827, 0.2980922, 0, -0.0497731, 0, 0, 0, -0.1289201, -0.3040924, -0.1401688, -0.1797778, -0.0485841, 0.3726929, 0.0068126] },
  cvd30: { F: [-1.318827, 0.5503079, -0.0928369, 0.0409794, -0.1663306, -0.1628654, 0.3299505, 0.6793894, 0.3196112, 0.1857101, 0.0553528, 0.2894, -0.075688, -0.056367, 0.1071019, -0.0751438, 0.0301786, -0.0998776, -0.3206166, -0.1607862, -0.1450788, 0, 0, 0],
           M: [-1.148204, 0.4627309, -0.0984281, 0.0836088, -0.1029824, -0.2140352, 0.2904325, 0.5331276, 0.2141914, 0.1155556, 0.0603775, 0.232714, -0.0272112, -0.0384488, 0.134192, -0.0511759, 0.0165865, -0.1101437, -0.2585943, -0.1566406, -0.1166776, 0, 0, 0] },
  ascvd30: { F: [-1.974074, 0.4669202, -0.0893118, 0.1256901, -0.1542255, -0.0018093, 0.322949, 0.6296707, 0.268292, 0.100106, 0.0499663, 0.1875292, 0.0152476, -0.0276123, 0.0736147, -0.0521962, 0.0316918, -0.1046101, -0.2727793, -0.1530907, -0.1299149, 0, 0, 0],
             M: [-1.736444, 0.3994099, -0.0937484, 0.1744643, -0.120203, -0.0665117, 0.2753037, 0.4790257, 0.1782635, -0.0218789, 0.0602553, 0.1421182, 0.0135996, -0.0218265, 0.1013148, -0.0312619, 0.020673, -0.0920935, -0.2159947, -0.1548811, -0.0712547, 0, 0, 0] },
  hf30: { F: [-2.205379, 0.6254374, -0.0983038, 0, 0, -0.3919241, 0.3142295, 0.8330787, 0.3438651, 0.2981642, 0.0667159, 0.333921, 0, -0.0893177, 0, 0, 0, -0.0974299, -0.404855, -0.1982991, -0.1564215, 0.0594874, 0.2525536, -0.0035619],
          M: [-1.95751, 0.5681541, -0.1048388, 0, 0, -0.4761564, 0.30324, 0.6840338, 0.2656273, 0.2541805, 0.0638923, 0.2583631, 0, -0.0391938, 0, 0, 0, -0.1269124, -0.3273572, -0.2043019, -0.1342618, 0.0833107, 0.26999, -0.0182831] },
};
C.prevent = (k, v) => {   // risk % ; cholesterol in mg/dL (× 0.02586 → mmol/L)
  const b = PREVENT[k][v.sex], a = (v.age - 55) / 10, nh = 0.02586 * (v.tc - v.hdl) - 3.5, h = (0.02586 * v.hdl - 1.3) / 0.3;
  const sl = (Math.min(v.sbp, 110) - 110) / 20, sh = (Math.max(v.sbp, 110) - 130) / 20;
  const el = (Math.min(v.egfr, 60) - 60) / -15, eh = (Math.max(v.egfr, 60) - 90) / -15;
  const bl = v.bmi ? (Math.min(v.bmi, 30) - 25) / 5 : 0, bh = v.bmi ? (Math.max(v.bmi, 30) - 30) / 5 : 0;
  const dm = v.dm ? 1 : 0, sm = v.smk ? 1 : 0, rx = v.trt ? 1 : 0, st = v.statin ? 1 : 0;
  const t = [1, a, a * a, nh, h, sl, sh, dm, sm, el, eh, rx, st, rx * sh, st * nh, a * nh, a * h, a * sh, a * dm, a * sm, a * el, bl, bh, a * bh];
  const x = t.reduce((s, ti, i) => s + ti * b[i], 0);
  return 100 * Math.exp(x) / (1 + Math.exp(x));
};
CALCS.push({ id: 'prevent', t: 'PREVENT score (AHA 2023)', f: [['age', 'Age (30–79)'], ['sex', 'Sex', 'sex'], ['tc', 'Total cholesterol (mg/dL)'], ['hdl', 'HDL (mg/dL)'], ['sbp', 'Systolic BP'],
  ['bmi', 'BMI (kg/m²) — for heart failure'], ['egfr', 'eGFR (mL/min/1.73m²)'], ['dm', 'Diabetes', 'ck'], ['smk', 'Current smoker', 'ck'], ['trt', 'On BP treatment', 'ck'], ['statin', 'On a statin', 'ck']],
  r: v => {
    const { age, sex, tc, hdl, sbp, egfr, bmi } = v;
    if (!age || !sex || !tc || !hdl || !sbp || !egfr) return null;
    const bad = [age < 30 || age > 79 ? 'age 30–79' : '', tc < 130 || tc > 320 ? 'TC 130–320' : '', hdl < 20 || hdl > 100 ? 'HDL 20–100' : '', sbp < 90 || sbp > 200 ? 'SBP 90–200' : '',
      egfr < 15 || egfr > 140 ? 'eGFR 15–140' : '', bmi && (bmi < 18.5 || bmi > 39.9) ? 'BMI 18.5–39.9' : ''].filter(Boolean);
    if (bad.length) return ['Outside the range of the equations: ' + bad.join(', '), 'mid'];
    const f = k => C.prevent(k, v).toFixed(1) + '%';
    const cvd = C.prevent('cvd10', v), asc = C.prevent('ascvd10', v);
    let out = `10-year: total CVD ${f('cvd10')} · ASCVD ${f('ascvd10')}` + (bmi ? ` · heart failure ${f('hf10')}` : ' · heart failure: enter BMI');
    if (age <= 59) out += ` — 30-year: total CVD ${f('cvd30')} · ASCVD ${f('ascvd30')}` + (bmi ? ` · heart failure ${f('hf30')}` : '');
    out += ` — ${cvd < 5 ? 'low risk (< 5%)' : cvd < 7.5 ? 'borderline (5–7.5%)' : cvd < 20 ? 'intermediate (7.5–20%)' : 'high (≥ 20%)'}`;
    return [out, cvd >= 20 ? 'abn' : cvd >= 7.5 ? 'mid' : 'ok'];
  },
  n: 'AHA PREVENT equations (Khan et al., Circulation 2023), base model: no race, includes eGFR, BMI (heart failure) and statin use. Categories by 10-year total CVD risk. 30-year risk only for age 30–59. Not for patients with known CVD.' });
CALCS.push({ id: 'ganzoni', t: 'Iron deficit — Ganzoni', f: [['w', 'Weight (kg)'], ['hb', 'Actual Hb (g/dL)'], ['thb', 'Target Hb (g/dL) — empty = 15 (13 if < 35 kg)'], ['st', 'Iron stores (mg) — empty = 500 (15 mg/kg if < 35 kg)']],
  r: v => { if (!v.w || !v.hb) return null; const small = v.w < 35, t = v.thb || (small ? 13 : 15), st = v.st != null ? v.st : (small ? 15 * v.w : 500);
    if (t <= v.hb) return [`Hb is at or above the target (${t} g/dL) — iron deficit = stores only: ${Math.round(st)} mg`, 'ok'];
    const d = v.w * (t - v.hb) * 2.4 + st, fcm = Math.min(1000, 20 * v.w);
    return [`Total iron deficit ${Math.round(d)} mg · iron sucrose 100 mg ampoules: ${Math.ceil(d / 100)} (max 200 mg per dose) · ferric carboxymaltose: ${Math.ceil(d / fcm)} infusion(s) of up to ${Math.round(fcm)} mg (≤ 20 mg/kg, max 1000 mg each, ≥ 7 days apart)`, 'mid']; },
  n: 'Ganzoni: deficit (mg) = weight (kg) × (target Hb − actual Hb) (g/dL) × 2.4 + iron stores. Check the product leaflet for the maximum single dose.' });
CALCS.forEach(c => c.ic = c.ic || CALC_ICON[c.id] || 'calc');

/* every date box shows and accepts day/month/year (dd/mm/yyyy) whatever the language of Windows / the phone;
   the real <input type=date> stays hidden underneath, so .value is still yyyy-mm-dd for the program */
(function () {
  const D = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  const p2 = n => String(n).padStart(2, '0');
  const fmt = v => /^\d{4}-\d{2}-\d{2}$/.test(v || '') ? v.slice(8, 10) + '/' + v.slice(5, 7) + '/' + v.slice(0, 4) : '';
  const parse = t => {
    const m = String(t || '').trim().replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).match(/^(\d{1,2})\D+(\d{1,2})\D+(\d{2}|\d{4})$/) ||
      String(t || '').trim().replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).match(/^(\d{2})(\d{2})(\d{4})$/);
    if (!m) return null;
    let y = +m[3]; if (y < 100) y += 2000;
    const d = new Date(y, +m[2] - 1, +m[1]);
    if (d.getMonth() !== +m[2] - 1 || d.getDate() !== +m[1]) return null;
    return y + '-' + p2(m[2]) + '-' + p2(m[1]);
  };
  function enhance(inp) {
    if (inp.dataset.dmy) return; inp.dataset.dmy = '1';
    const w = document.createElement('span'), t = document.createElement('input'), b = document.createElement('button');
    w.className = 'dmy'; if (inp.getAttribute('style')) w.setAttribute('style', inp.getAttribute('style'));
    t.type = 'text'; t.className = inp.className; t.placeholder = 'dd/mm/yyyy'; t.inputMode = 'numeric'; t.autocomplete = 'off'; t.dir = 'ltr'; t.setAttribute('data-lang', 'en');
    if (inp.title) t.title = inp.title;
    b.type = 'button'; b.className = 'dmy-b'; b.tabIndex = -1; b.title = 'Calendar'; b.textContent = '📅';
    inp.parentNode.insertBefore(w, inp); w.append(t, b, inp); inp.classList.add('dmy-h'); inp.tabIndex = -1;
    const show = () => { t.value = fmt(D.get.call(inp)); t.classList.remove('bad'); };
    Object.defineProperty(inp, 'value', { configurable: true, get() { return D.get.call(inp); }, set(v) { D.set.call(inp, v); show(); } });
    Object.defineProperty(inp, 'disabled', { configurable: true, get() { return t.disabled; }, set(v) { t.disabled = b.disabled = !!v; } });
    inp.focus = () => t.focus();
    show();
    const fire = () => { inp.dispatchEvent(new Event('input', { bubbles: true })); inp.dispatchEvent(new Event('change', { bubbles: true })); };
    inp.addEventListener('change', show);
    const commit = () => {
      if (!t.value.trim()) { if (D.get.call(inp)) { D.set.call(inp, ''); fire(); } return true; }
      const v = parse(t.value);
      if (!v) { t.classList.add('bad'); return false; }
      t.classList.remove('bad'); t.value = fmt(v);
      if (v !== D.get.call(inp)) { D.set.call(inp, v); fire(); }
      return true;
    };
    t.addEventListener('input', () => {        // 09112026 → 09/11/2026 while typing
      const d = t.value.replace(/[٠-٩]/g, x => '٠١٢٣٤٥٦٧٨٩'.indexOf(x));
      if (/^\d{8}$/.test(d)) t.value = d.slice(0, 2) + '/' + d.slice(2, 4) + '/' + d.slice(4);
      if (/^\d{1,2}\D\d{1,2}\D\d{4}$/.test(t.value)) commit();
    });
    t.addEventListener('change', commit);
    t.addEventListener('blur', () => { if (!commit()) setTimeout(show, 1500); });
    t.addEventListener('keydown', e => { if (e.key === 'Enter') commit(); });
    b.onclick = () => { try { inp.showPicker(); } catch (e) { t.focus(); } };
  }
  const scan = () => document.querySelectorAll('input[type=date]:not([data-dmy])').forEach(enhance);
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  scan();
})();

/* ============================================================ AI model choice with prices */
const AI_DEF = 'claude-haiku-5-5';
const AI_SVC = [   // [key, service, default model, example instructions]
  ['stt', '🎙️ Speech → text (listening)', 'gpt-4o-mini-transcribe', ''],
  ['scribe', '💡 Findings while listening', 'claude-haiku-5-5', 'e.g. Write the findings in my style: short lines, no full sentences. Never suggest medicines I did not say.'],
  ['ocr', '🧪 Reading lab sheets and reports', 'claude-haiku-5-5', 'e.g. The lab "Al-Hayat" writes HbA1c in mmol/mol — convert to %. Ignore the reference ranges.'],
  ['sum', 'Summary before this visit', 'claude-haiku-5-5', 'e.g. Max 80 words. Bullet points. Start with active problems and their control; then medicines changed in the last 3 visits; skip normal results.'],
  ['plan', '✨ AI suggestions for today', 'claude-sonnet-5-5', 'e.g. Focus on diabetes and kidney protection; give at most 3 tests; prefer drugs available in Mosul pharmacies; no lifestyle advice.'],
  ['chat', '💬 Chat about the patient', 'claude-sonnet-5-5', 'e.g. Short answers, bullet points; cite the guideline (ADA, KDIGO, ESC) when you recommend a drug.'],
  ['ref', 'Referral letter', 'claude-sonnet-5-5', 'e.g. Short and formal. Always state the eGFR and the last HbA1c. End with my phone number for contact.'],
  ['rep', 'Medical report (case report)', 'claude-sonnet-5-5', 'e.g. For employer / court: diagnoses and dates only, no lab values, no prognosis.'],
  ['echo', 'Echo request', 'claude-sonnet-5-5', 'e.g. One line indication, then the questions for the echo doctor as a numbered list.'],
  ['lab', 'Lab request (suggested tests)', 'claude-haiku-5-5', 'e.g. Use the names of our lab sheet; no tests done in the last 3 months unless abnormal.'],
];
const AI_MODELS = [   // [id, name, note, company, speech] — prices of December 2026, $ per million tokens in / out
  ['claude-haiku-5-5', 'Claude Haiku 5.5', 'fast and cheapest ($0.10 / $0.50)', 'claude'],
  ['claude-sonnet-5-5', 'Claude Sonnet 5.5', 'better clinical reasoning ($2 / $10)', 'claude'],
  ['claude-opus-5-5', 'Claude Opus 5.5', 'most capable ($4 / $20)', 'claude'],
  ['gpt-6-luna', 'GPT-6 Luna', 'fast and cheapest ($0.10 / $0.50)', 'openai'],
  ['gpt-6-sol', 'GPT-6 Sol', 'stronger reasoning ($2 / $10)', 'openai'],
  ['gpt-4o-mini-transcribe', 'GPT-4o mini Transcribe', 'speech → text, $0.003 a minute', 'openai', 1],
  ['gpt-4o-transcribe', 'GPT-4o Transcribe', 'speech → text, more accurate, $0.006 a minute', 'openai', 1],
];
const AI_PRICE = { 'claude-haiku-5-5': [0.10, 0.50], 'claude-sonnet-5-5': [2, 10], 'claude-opus-5-5': [4, 20], 'gpt-6-luna': [0.10, 0.50], 'gpt-6-sol': [2, 10], 'gpt-4o-mini-transcribe': 0.003, 'gpt-4o-transcribe': 0.006 };
const AI_TOK = { scribe: [60000, 15000, 'a visit'], ocr: [3000, 600, 'a sheet'], sum: [3500, 400, 'a summary'], plan: [7000, 1500, 'a suggestion'], chat: [6000, 600, 'a question'], ref: [6000, 900, 'a letter'], rep: [6000, 1200, 'a report'], echo: [5000, 600, 'a request'], lab: [5000, 400, 'a request'] };
function perUse(k, model) {
  const p = AI_PRICE[model]; if (p == null) return '—';
  if (k === 'stt') return typeof p === 'number' ? `$${p.toFixed(3)} / min<br><small class="muted">≈ $${(p * 3).toFixed(3)} a 3-min visit</small>` : '—';
  const t = AI_TOK[k] || [5000, 800, 'a use']; if (typeof p === 'number') return '—';
  const c = (t[0] * p[0] + t[1] * p[1]) / 1e6;
  return `≈ $${c < 0.01 ? c.toFixed(4) : c.toFixed(3)}<br><small class="muted">${t[2]}</small>`;
}
function aiModelPick(k, title, cur) {
  const known = AI_MODELS.some(x => x[0] === cur);
  return `<div class="aim"><div class="aim-t">${title}</div>
    ${AI_MODELS.map(([id, n, note, c1, c2, m1, m2, c3, m3]) => `<label class="aim-o${id === cur ? ' on' : ''}"><input type="radio" name="aim_${k}" value="${id}"${id === cur ? ' checked' : ''}>
      <span class="aim-n"><b>${n}</b><small>${note}</small></span>
      <span class="aim-p">${k === 'ocr' ? `${c1}<small>per lab sheet</small>` : k === 'sum' ? `${c2}<small>per summary</small>` : `${c3}<small>per suggestion</small>`}</span><span class="aim-p">${k === 'ocr' ? m1 : k === 'sum' ? m2 : m3}<small>per month*</small></span></label>`).join('')}
    ${known ? '' : `<label class="aim-o on"><input type="radio" name="aim_${k}" value="${esc(cur)}" checked><span class="aim-n"><b>${esc(cur)}</b><small>set before</small></span></label>`}</div>`;
}
document.addEventListener('change', e => { if (e.target.matches('.aim input[type=radio]')) $$(`[name="${e.target.name}"]`).forEach(r => r.closest('.aim-o').classList.toggle('on', r.checked)); });
