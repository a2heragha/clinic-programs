# -*- coding: utf-8 -*-
"""Shared helpers (server + import script). Python standard library only."""
import json, os, re, sqlite3, hashlib, secrets, time

HERE = os.path.dirname(os.path.abspath(__file__))
_AR_DIAC = re.compile(r'[ً-ْـ]')
_AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
# the same letters typed on a Persian / Kurdish keyboard, and marks nobody sees (they come with a pasted name)
_AR_SAME = str.maketrans({'ی': 'ي', 'ې': 'ي', 'ێ': 'ي', 'ک': 'ك', 'ڪ': 'ك', 'ھ': 'ه', 'ہ': 'ه', 'ە': 'ه', 'ۆ': 'و', '\u00a0': ' ',
                          **{c: None for c in '\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff'}})


def norm_name(s):
    s = str(s or '').translate(_AR_SAME).strip()
    s = re.sub('[أإآٱ]', 'ا', s)
    s = s.replace('ة', 'ه').replace('ى', 'ي').replace('ؤ', 'و').replace('ئ', 'ي')
    s = _AR_DIAC.sub('', s)
    s = re.sub(r'\s+', ' ', s)
    return s.lower()


def norm_phone(p):
    d = re.sub(r'\D', '', str(p or '').translate(_AR_DIGITS))
    return d[-10:] if len(d) >= 9 else ''


def read_json(path, default=None):
    """a small settings file; when it is damaged (power cut while writing in an older version) its last good copy"""
    for p in (path, path + '.bak'):
        try:
            with open(p, encoding='utf-8') as f:
                v = json.load(f)
            if v is not None:
                return v
        except Exception:
            continue
    return default


def write_json(path, obj, indent=None):
    """written under another name first, then put in place at once — a power cut never leaves half a file —
    with the previous good version kept beside it (.bak)"""
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    try:
        with open(path, encoding='utf-8') as f:
            old = f.read()
        json.loads(old)                         # only a readable file becomes the spare copy
        with open(path + '.bak', 'w', encoding='utf-8') as f:
            f.write(old)
    except Exception:
        pass
    for n in range(20):                         # Windows: an antivirus can hold the file for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if n == 19:
                raise
            time.sleep(0.1)


def connect(path):
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA synchronous=NORMAL')
    conn.execute('PRAGMA cache_size=-16000')        # 16 MB of the database kept in memory
    conn.execute('PRAGMA temp_store=MEMORY')
    return conn


# code, name, unit, low, high, target, group
LAB_TESTS = [
    ('HBA1C', 'HbA1c', '%', None, 5.7, 7.0, 'Diabetes'),
    ('FBS', 'Fasting blood sugar', 'mg/dL', 70, 100, None, 'Diabetes'),
    ('RBS', 'Random blood sugar', 'mg/dL', 70, 140, None, 'Diabetes'),
    ('TC', 'Total cholesterol', 'mg/dL', None, 200, None, 'Lipids'),
    ('LDL', 'LDL-C', 'mg/dL', None, 100, 70, 'Lipids'),
    ('HDL', 'HDL-C', 'mg/dL', 40, None, None, 'Lipids'),
    ('TG', 'Triglycerides', 'mg/dL', None, 150, None, 'Lipids'),
    ('CREAT', 'Creatinine', 'mg/dL', 0.6, 1.3, None, 'Renal'),
    ('UREA', 'Blood urea', 'mg/dL', 15, 45, None, 'Renal'),
    ('EGFR', 'eGFR (CKD-EPI 2021)', 'mL/min/1.73m²', 60, None, None, 'Renal'),
    ('UACR', 'Urine albumin/creatinine', 'mg/g', None, 30, None, 'Renal'),
    ('NA', 'Sodium', 'mmol/L', 135, 145, None, 'Electrolytes'),
    ('K', 'Potassium', 'mmol/L', 3.5, 5.1, None, 'Electrolytes'),
    ('CA', 'Calcium', 'mg/dL', 8.5, 10.5, None, 'Electrolytes'),
    ('UA', 'Uric acid', 'mg/dL', 3.5, 7.2, None, 'Electrolytes'),
    ('TSH', 'TSH', 'mIU/L', 0.4, 4.0, None, 'Thyroid'),
    ('FT4', 'Free T4', 'ng/dL', 0.8, 1.8, None, 'Thyroid'),
    ('TT4', 'Total T4', 'µg/dL', 5.0, 12.0, None, 'Thyroid'),
    ('TT3', 'Total T3', 'ng/dL', 80, 200, None, 'Thyroid'),
    ('HB', 'Haemoglobin', 'g/dL', 12, 16.5, None, 'CBC'),
    ('WBC', 'WBC', '×10⁹/L', 4, 11, None, 'CBC'),
    ('PLT', 'Platelets', '×10⁹/L', 150, 450, None, 'CBC'),
    ('RBC', 'RBC count', '×10¹²/L', 4.0, 5.9, None, 'CBC'),
    ('MCV', 'MCV', 'fL', 80, 100, None, 'CBC'),
    ('MCH', 'MCH', 'pg', 27, 33, None, 'CBC'),
    ('MCHC', 'MCHC', 'g/dL', 32, 36, None, 'CBC'),
    ('NEUTP', 'Neutrophils %', '%', 40, 75, None, 'CBC'),
    ('EOS', 'Eosinophil count', 'cells/µL', None, 500, None, 'CBC'),
    ('FERRITIN', 'Ferritin', 'ng/mL', 15, 300, None, 'Haematinics'),
    ('VITD', 'Vitamin D', 'ng/mL', 30, 100, None, 'Haematinics'),
    ('B12', 'Vitamin B12', 'pg/mL', 200, 900, None, 'Haematinics'),
    ('ALT', 'ALT', 'U/L', None, 40, None, 'Liver'),
    ('AST', 'AST', 'U/L', None, 40, None, 'Liver'),
    ('ALP', 'ALP', 'U/L', 40, 130, None, 'Liver'),
    ('TBIL', 'Total bilirubin (TSB)', 'mg/dL', 0.2, 1.2, None, 'Liver'),
    ('DBIL', 'Direct bilirubin', 'mg/dL', 0.0, 0.3, None, 'Liver'),
    ('IBIL', 'Indirect bilirubin', 'mg/dL', 0.2, 0.9, None, 'Liver'),
    ('ALB', 'Albumin', 'g/dL', 3.5, 5.0, None, 'Liver'),
    ('CRP', 'CRP', 'mg/L', None, 5, None, 'Inflammation'),
    ('ESR', 'ESR', 'mm/h', None, 20, None, 'Inflammation'),
    ('INR', 'INR', '', 0.8, 1.2, None, 'Coagulation'),
    ('PSA', 'PSA', 'ng/mL', None, 4, None, 'Other'),
    ('ANC', 'ANC (neutrophils)', '×10⁹/L', 1.5, 8, None, 'CBC'),
    ('CEA', 'CEA', 'ng/mL', None, 5, None, 'Tumour markers'),
    ('CA153', 'CA 15-3', 'U/mL', None, 30, None, 'Tumour markers'),
    ('CA125', 'CA-125', 'U/mL', None, 35, None, 'Tumour markers'),
    ('CA199', 'CA 19-9', 'U/mL', None, 37, None, 'Tumour markers'),
    ('AFP', 'AFP', 'ng/mL', None, 10, None, 'Tumour markers'),
    ('BHCG', 'β-hCG', 'mIU/mL', None, 5, None, 'Tumour markers'),
    ('LDH', 'LDH', 'U/L', 120, 246, None, 'Tumour markers'),
]

# a new clinic starts with empty names: its own come from its activation (activate.apply_profile). They used to be the
# first clinic's (Dr. Zakaria's) for everybody — OLD_DEFAULTS recognises those, so they are replaced where they stayed
OLD_DEFAULTS = {
    'clinic_name': 'عيادة الدكتور زكريا سمير العزو',
    'doctor_name': 'د. زكريا سمير العزو',
    'doctor_degree': 'دكتوراه (بورد) في الطب الباطني — زميل المجلس العربي للاختصاصات الطبية',
    'clinic_address': 'موصل - شارع المصارف - مجاور صيدلية رؤية',
    'clinic_phone': '0776 942 8730 - 0750 022 7803',
}
DEFAULT_META = {
    'clinic_name': '', 'doctor_name': '', 'doctor_degree': '', 'clinic_address': '', 'clinic_phone': '',
    'visit_price': '15',        # in thousands IQD (15 = 15,000)
    # A5 paper with a pre-printed header / patient line / footer (positions measured from the clinic's sheet)
    'rx_header': '0',           # 0 = paper is pre-printed, 1 = plain paper (the program prints the header)
    'rx_line_mm': '55',         # height of the dotted patient line (name / date / age) from the top edge
    'rx_top_mm': '80',          # where the medications start (below the printed Rx sign)
    'rx_bottom_mm': '27',       # stop above the printed footer
    'rx_side_mm': '14',
    'rx_off_x': '0',            # printer calibration: shift everything right (+) / left (−) in mm
    'rx_off_y': '0',            # shift down (+) / up (−) in mm
    'rx_font_pt': '12',
}


VISIT_TPLS = [
    ('Follow-up · Diabetes', '[]', 'Type 2 diabetes mellitus',
     'HbA1c, FBS, lipid profile, creatinine/eGFR, urine ACR every 3-6 mo; yearly fundus & foot exam. Diet, walking 30 min/day.',
     'DM follow-up. Hypoglycaemia: no. Compliance: good. Home glucose readings: ',
     'Feet: pulses +, no ulcer, monofilament intact.', 90),
    ('Follow-up · Hypertension', '[]', 'Essential hypertension',
     'Target BP <130/80. Low salt diet. Home BP log. Creatinine, K+, urine ACR, lipids yearly.',
     'HTN follow-up. Headache / chest pain / dyspnoea: no. Home BP: ', 'CVS: S1 S2 normal, no oedema.', 60),
    ('Follow-up · Thyroid', '[]', 'Hypothyroidism',
     'TSH (± FT4) after 6-8 weeks of any dose change, then every 6-12 mo. Take levothyroxine fasting, 30-60 min before breakfast.',
     'Thyroid follow-up. Fatigue / weight change / palpitations: ', 'Thyroid: no goitre. Pulse regular.', 60),
]


_LATIN = re.compile(r'(?<![µμ])[a-z]+')     # µg stays µg


def drug_caps(s):
    """drug lines in capitals: only the Latin letters change (Arabic instructions, numbers and µ stay as they are)"""
    return _LATIN.sub(lambda m: m.group(0).upper(), str(s or ''))


def caps_all_drugs(conn):
    """one time: every drug already in the database in capitals (prescriptions, suggestions, ready prescriptions, regular medicines)"""
    import json
    for vid, seq, line in conn.execute('SELECT id, seq, line FROM visit_meds').fetchall():
        if line and drug_caps(line) != line:
            conn.execute('UPDATE visit_meds SET line=? WHERE id=?', (drug_caps(line), vid))
    for did, line, uses in conn.execute('SELECT id, line, uses FROM drugs').fetchall():
        up = drug_caps(line)
        if up == line:
            continue
        ex = conn.execute('SELECT id FROM drugs WHERE line=? AND id<>?', (up, did)).fetchone()
        if ex:                                   # the capital form exists already: merge the use counts
            conn.execute('UPDATE drugs SET uses=uses+? WHERE id=?', (uses or 0, ex[0]))
            conn.execute('DELETE FROM drugs WHERE id=?', (did,))
        else:
            conn.execute('UPDATE drugs SET line=? WHERE id=?', (up, did))
    for tid, lines in conn.execute('SELECT id, lines FROM rx_templates').fetchall():
        try:
            ls = json.loads(lines or '[]')
        except ValueError:
            continue
        up = [drug_caps(x) for x in ls]
        if up != ls:
            conn.execute('UPDATE rx_templates SET lines=? WHERE id=?', (json.dumps(up, ensure_ascii=False), tid))
    for pid, lm in conn.execute("SELECT id, long_meds FROM patients WHERE COALESCE(long_meds,'')<>''").fetchall():
        if drug_caps(lm) != lm:
            conn.execute('UPDATE patients SET long_meds=? WHERE id=?', (drug_caps(lm), pid))


def half_typed_drugs(conn):
    """one time: half-typed names that got into the drug suggestions ("NEFO", "NEFOPA" …: a pause while typing used to
    save the unfinished line) are taken out — only lines that stand in no prescription and are the beginning of a
    fuller line, or a short word without a dose"""
    lines = [(r[0], r[1] or '') for r in conn.execute('SELECT id, line FROM drugs WHERE uses>0 AND line NOT IN (SELECT line FROM visit_meds)').fetchall()]
    if not lines:
        return 0
    full = sorted((r[0] or '') for r in conn.execute('SELECT line FROM drugs').fetchall())
    import bisect
    n = 0
    for did, line in lines:
        i = bisect.bisect_right(full, line)
        begins = i < len(full) and full[i].startswith(line)
        short = len(line) <= 12 and not re.search(r'\d|\s', line)
        if begins or short:
            conn.execute('DELETE FROM drugs WHERE id=?', (did,))
            n += 1
    return n


def names_again(conn):
    """one time: the search form of names typed with Persian / Kurdish letters or with hidden marks"""
    n = 0
    for i, name, nn in conn.execute('SELECT id, name, name_norm FROM patients').fetchall():
        if norm_name(name) != nn:
            conn.execute('UPDATE patients SET name_norm=? WHERE id=?', (norm_name(name), i))
            n += 1
    return n


def init_schema(conn):
    with open(os.path.join(HERE, 'schema.sql'), encoding='utf-8') as f:
        conn.executescript(f.read())
    # columns added for the online version (older databases are upgraded in place)
    def add(table, col, decl):
        if col not in [r[1] for r in conn.execute('PRAGMA table_info(%s)' % table)]:
            conn.execute('ALTER TABLE %s ADD COLUMN %s %s' % (table, col, decl))
    add('files', 'ocr', 'TEXT')          # result sheet read automatically (when, how many values) — the secretary's photos
    add('appointments', 'uid', 'TEXT')
    add('appointments', 'updated_at', 'INTEGER DEFAULT 0')
    add('appointments', 'synced_at', 'INTEGER')
    add('appointments', 'deleted', 'INTEGER DEFAULT 0')
    add('patients', 'online_uid', 'TEXT')
    add('appointments', 'weight', 'REAL')
    add('appointments', 'kind', "TEXT DEFAULT ''")         # 'auto' = made from the follow-up date of a visit
    add('appointments', 'call', "TEXT DEFAULT ''")         # secretary's phone call: yes / no / noans
    add('appointments', 'hold', 'INTEGER DEFAULT 0')        # 1 = moved to the waiting (recall) list, no date yet
    add('appointments', 'visit_id', 'INTEGER')
    add('appointments', 'reminded', 'INTEGER')               # WhatsApp reminder sent (ms)
    add('appointments', 'bp_sys', 'INTEGER')                 # taken by the secretary before the visit (copied into the visit)
    add('appointments', 'bp_dia', 'INTEGER')
    add('appointments', 'rbs', 'REAL')
    add('appointments', 'wait_pid', 'TEXT')                  # number of its patient, whose file has not reached this device yet
    # a change is always newer than the version it was made on, also on a computer whose clock is behind — otherwise the
    # server and the other devices would take it for an old one and drop it
    conn.execute('DROP TRIGGER IF EXISTS appt_stamp')
    conn.execute('CREATE TRIGGER appt_stamp AFTER UPDATE OF updated_at ON appointments WHEN NEW.updated_at <= OLD.updated_at '
                 'BEGIN UPDATE appointments SET updated_at = OLD.updated_at + 1 WHERE id = NEW.id; END')
    add('visits', 'waist', 'REAL')
    add('visits', 'imaging', 'TEXT')                       # X-ray / US / CT / MRI / echo findings
    add('visits', 'fee_type', "TEXT DEFAULT ''")            # '' paid · review · free
    add('visits', 'ai_chat', 'TEXT')                       # the doctor's conversation with the AI about this visit (JSON)
    add('visits', 'ai_plan', 'TEXT')                       # the last "AI suggestions for today" of this visit (JSON)
    add('visits', 'doctor', 'TEXT')                        # the doctor who wrote the visit (a clinic of two doctors shows it)
    add('visits', 'onc', 'TEXT')                           # oncology: the cycle given in this visit (JSON)
    add('patients', 'onc', 'TEXT')                         # oncology: diagnosis, staging, regimens, radiotherapy (JSON)
    add('patients', 'doctor', 'TEXT')                      # shared clinics: whose patient this is (set by the doctor who first sees him)
    add('patients', 'referred_by', 'TEXT')                 # who sent the patient
    add('files', 'kind', 'TEXT')                           # the study: PET-CT, CT, MRI, US, bone scan, X-ray, pathology, lab, other
    add('files', 'findings', 'TEXT')                       # the report text of an imaging / pathology result
    add('files', 'conclusion', 'TEXT')                     # its conclusion / impression
    add('files', 'ai', 'TEXT')                             # what the AI read on it, waiting for the doctor's look (sheets.py, JSON)
    conn.execute('CREATE TABLE IF NOT EXISTS file_mirror (path TEXT PRIMARY KEY, local TEXT, at TEXT)')   # this PC's copy under the patient's name
    add('visits', 'referral', 'TEXT')                      # oncology: what the referral letter says (step 1 of the visit)
    move_referrals(conn)
    add('files', 'seen', 'INTEGER DEFAULT 1')                # 0 = brought by the secretary, not opened by the doctor yet
    add('rx_templates', 'complaint', 'TEXT')
    add('rx_templates', 'exam', 'TEXT')
    add('rx_templates', 'follow_days', 'INTEGER')
    conn.execute('CREATE INDEX IF NOT EXISTS ix_appt_visit ON appointments(visit_id)')
    conn.execute('CREATE INDEX IF NOT EXISTS ix_appt_pat ON appointments(patient_id, date)')
    conn.execute('''CREATE TABLE IF NOT EXISTS ai_usage(day TEXT, task TEXT, model TEXT, calls INTEGER DEFAULT 0, tin INTEGER DEFAULT 0,
                    tout INTEGER DEFAULT 0, secs REAL DEFAULT 0, PRIMARY KEY(day, task, model))''')
    conn.execute('CREATE TABLE IF NOT EXISTS errlog (id INTEGER PRIMARY KEY, t TEXT, pc TEXT, ver TEXT, src TEXT, msg TEXT, detail TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS file_archive (path TEXT PRIMARY KEY, local TEXT, at TEXT)')   # attached file → its place in «صور المرضى»
    conn.execute('CREATE TABLE IF NOT EXISTS ai_summaries (patient_id INTEGER PRIMARY KEY, h TEXT, text TEXT, at TEXT)')
    if not conn.execute("SELECT 1 FROM meta WHERE k='visit_tpl_seeded'").fetchone():
        for t in VISIT_TPLS:
            if not conn.execute('SELECT 1 FROM rx_templates WHERE name=?', (t[0],)).fetchone():
                conn.execute('INSERT INTO rx_templates(name,lines,diagnosis,plan,complaint,exam,follow_days) VALUES(?,?,?,?,?,?,?)', t)
        conn.execute("INSERT INTO meta(k,v) VALUES('visit_tpl_seeded','1')")
    conn.execute('''CREATE TABLE IF NOT EXISTS links (id INTEGER PRIMARY KEY, a_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                    b_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE, relation TEXT, created_at TEXT DEFAULT (datetime('now','localtime')))''')
    conn.execute('CREATE INDEX IF NOT EXISTS ix_links_a ON links(a_id)')
    conn.execute('CREATE INDEX IF NOT EXISTS ix_links_b ON links(b_id)')
    conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS ux_appt_uid ON appointments(uid)')
    conn.execute('CREATE INDEX IF NOT EXISTS ix_pat_online ON patients(online_uid)')
    conn.execute('CREATE TABLE IF NOT EXISTS sync_clinical (patient_id INTEGER PRIMARY KEY, h TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS to_tidy (visit_id INTEGER, t INTEGER)')      # empty visits to remove later (server.tidy_visit)
    # the features of 25/12/2026 (newfeats.py). A new table that the devices exchange goes into opsync.ID_TABLES and OWN
    # (or KEY_TABLES), FK, and LATE
    now = "created_at TEXT DEFAULT (datetime('now','localtime'))"
    rid = 'id INT PRIMARY KEY NOT NULL DEFAULT (abs(random()) % 562949953421312 + 562949953421312)'         # (opsync.new_id)
    conn.execute('CREATE TABLE IF NOT EXISTS trash (%s, kind TEXT, title TEXT, data TEXT, by TEXT, %s)' % (rid, now))
    conn.execute('''CREATE TABLE IF NOT EXISTS history (%s, patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                    visit_id INTEGER REFERENCES visits(id) ON DELETE SET NULL, tbl TEXT, field TEXT, item TEXT, old TEXT, by TEXT, %s)''' % (rid, now))
    conn.execute('''CREATE TABLE IF NOT EXISTS orders (%s, patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                    visit_id INTEGER REFERENCES visits(id) ON DELETE SET NULL, date TEXT, kind TEXT, item TEXT, done TEXT, by TEXT, %s)''' % (rid, now))
    conn.execute('''CREATE TABLE IF NOT EXISTS vaccines (%s, patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                    date TEXT, name TEXT, dose TEXT, note TEXT, next TEXT, by TEXT, %s)''' % (rid, now))
    conn.execute('''CREATE TABLE IF NOT EXISTS home (%s, patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                    date TEXT, kind TEXT, slot TEXT, v1 REAL, v2 REAL, source TEXT, by TEXT, %s)''' % (rid, now))
    conn.execute('CREATE TABLE IF NOT EXISTS appt_times (uid TEXT NOT NULL, st TEXT NOT NULL, at INTEGER, day TEXT, PRIMARY KEY (uid, st))')
    for t, cols in (('history', 'patient_id'), ('orders', 'patient_id'), ('vaccines', 'patient_id'), ('home', 'patient_id, date'), ('appt_times', 'day')):
        conn.execute('CREATE INDEX IF NOT EXISTS ix_%s ON %s(%s)' % (t, t, cols))
    import uuid, time
    for (aid,) in conn.execute('SELECT id FROM appointments WHERE uid IS NULL').fetchall():
        conn.execute('UPDATE appointments SET uid=?, updated_at=? WHERE id=?', (uuid.uuid4().hex, int(time.time() * 1000), aid))
    try:                                          # a built-in test the doctor deleted does not come back at the next start
        off = set(json.loads((conn.execute("SELECT v FROM meta WHERE k='labs_removed'").fetchone() or ['[]'])[0] or '[]'))
    except ValueError:
        off = set()
    for i, t in enumerate(LAB_TESTS):
        if t[0] not in off:
            conn.execute('INSERT OR IGNORE INTO lab_tests(code,name,unit,low,high,target,grp,seq) VALUES(?,?,?,?,?,?,?,?)', t + (i,))
    for k, v in DEFAULT_META.items():
        conn.execute('INSERT OR IGNORE INTO meta(k,v) VALUES(?,?)', (k, v))
    if not conn.execute("SELECT 1 FROM meta WHERE k='drugs_caps_done'").fetchone():
        caps_all_drugs(conn)
        conn.execute("INSERT INTO meta(k,v) VALUES('drugs_caps_done','1')")
    if not conn.execute("SELECT 1 FROM meta WHERE k='drugs_partial_done'").fetchone():
        half_typed_drugs(conn)
        conn.execute("INSERT INTO meta(k,v) VALUES('drugs_partial_done','1')")
    if not conn.execute("SELECT 1 FROM meta WHERE k='names_norm2_done'").fetchone():
        names_again(conn)
        conn.execute("INSERT INTO meta(k,v) VALUES('names_norm2_done','1')")
    conn.commit()


def hash_pin(pin, salt=None):
    salt = salt or secrets.token_hex(8)
    return salt + '$' + hashlib.sha256((salt + str(pin)).encode()).hexdigest()


def check_pin(stored, pin):
    if not stored or '$' not in stored:
        return False
    salt = stored.split('$', 1)[0]
    return secrets.compare_digest(hash_pin(pin, salt), stored)


def move_referrals(conn, pid=None):
    """an Excel import before the «Referred by» field wrote it as the first line of the past history: moved to its place
    (at start, every few minutes for rows that came from another PC, and when a patient is opened)"""
    w, a = ("AND id=?", (pid,)) if pid else ('', ())
    n = 0
    for i, ph in conn.execute("SELECT id, past_history FROM patients WHERE COALESCE(referred_by,'')='' AND "
                              "(past_history LIKE 'Referred by: %%' OR past_history LIKE 'Came by himself / herself%%') %s" % w, a).fetchall():
        first, _, rest = ph.partition('\n')
        ref = first[len('Referred by: '):].strip() if first.startswith('Referred by: ') else 'جاء بنفسه'
        conn.execute('UPDATE patients SET referred_by=?, past_history=? WHERE id=?', (ref, rest.strip() or None, i))
        n += 1
    return n
