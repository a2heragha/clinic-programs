# -*- coding: utf-8 -*-
"""Patients from an Excel list (.xlsx) — read with the standard library only.
The columns are found by their Arabic or English headings (name, gender, age, phone, governorate, district,
quarter, diagnosis, treatment, referring doctor …); every sheet is read. A patient already in the file
(same name) is not added twice: only its empty fields are filled in (so a list can be imported again safely). All the new patients are given to the chosen doctor."""
import zipfile, re, json, datetime
import xml.etree.ElementTree as ET

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RNS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(data):
    """[(sheet name, [row lists])] from the bytes of an .xlsx file"""
    import io
    z = zipfile.ZipFile(io.BytesIO(data))
    shared = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).iter(NS + 'si'):
            shared.append(''.join(t.text or '' for t in si.iter(NS + 't')))
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    target = {r.get('Id'): r.get('Target') for r in rels}
    out = []
    for sh in wb.iter(NS + 'sheet'):
        t = target.get(sh.get(RNS + 'id'), '')
        path = 'xl/' + t.lstrip('/').replace('xl/', '', 1) if not t.startswith('/xl/') else t.lstrip('/')
        if path not in z.namelist():
            continue
        rows = []
        for r in ET.fromstring(z.read(path)).iter(NS + 'row'):
            row = []
            for c in r.iter(NS + 'c'):
                i = _col(c.get('r')) if c.get('r') else len(row)
                while len(row) < i:
                    row.append(None)
                typ, v = c.get('t'), c.find(NS + 'v')
                if typ == 's' and v is not None:
                    val = shared[int(v.text)]
                elif typ == 'inlineStr':
                    val = ''.join(x.text or '' for x in c.iter(NS + 't'))
                elif v is not None:
                    val = v.text
                    try:
                        f = float(val)
                        val = int(f) if f == int(f) else f
                    except (TypeError, ValueError):
                        pass
                else:
                    val = None
                row.append(val)
            rows.append(row)
        out.append((sh.get('name'), rows))
    return out


HEAD = {   # what each column is called (any of these words in the heading)
    'name': ['الاسم', 'اسم', 'name'], 'gender': ['الجنس', 'جنس', 'gender', 'sex'], 'age': ['العمر', 'عمر', 'age'],
    'gov': ['المحافظة', 'governorate'], 'district': ['القضاء', 'district', 'city'], 'quarter': ['الحي', 'المنطقة', 'quarter', 'area'],
    'address': ['العنوان', 'address'], 'dx': ['التشخيص', 'diagnosis'], 'tx': ['العلاج', 'treatment'],
    'phone': ['الهاتف', 'الموبايل', 'رقم', 'phone', 'mobile'], 'ref': ['الطبيب المرسل', 'المرسل', 'referr'],
    'dxnote': ['ملاحظة', 'الانتشار', 'note'],
}
TX = {'اشعاعي': 'radiotherapy', 'إشعاعي': 'radiotherapy', 'كيمياوي': 'chemotherapy', 'كيميائي': 'chemotherapy',
      'اشعاعي وكيمياوي': 'chemoradiotherapy', 'كيمياوي واشعاعي': 'chemoradiotherapy', 'بايولوجي': 'biological therapy',
      'اشعاعي وبايولوجي': 'radiotherapy + biological therapy', 'اليود المشع': 'radioactive iodine', 'متابعة': 'follow-up', 'هرموني': 'hormonal therapy', 'مناعي': 'immunotherapy', 'جراحي': 'surgery'}


def _phone(v):
    if v in (None, ''):
        return ''
    s = re.sub(r'\D', '', str(v))
    if len(s) == 10 and s.startswith('7'):       # Excel drops the leading 0 of Iraqi mobiles
        s = '0' + s
    return s


def _map(header):
    m = {}
    for i, h in enumerate(header):
        h = str(h or '').strip().lower()
        if not h:
            continue
        for k in ['dxnote', 'ref', 'name', 'gender', 'age', 'gov', 'district', 'quarter', 'address', 'dx', 'tx', 'phone']:
            if any(w in h for w in HEAD[k]) and not (k == 'name' and 'طبيب' in h):
                if k == 'phone' and k in m:      # «الهاتف 2»: a second number
                    m.setdefault('phone2', []).append(i)
                elif k not in m:
                    m[k] = i
                break
    return m


def patients_from(data):
    """the rows of every sheet as patient dicts, with a short report of what was found"""
    out, report = [], []
    for sheet, rows in read_xlsx(data):
        hi = next((i for i, r in enumerate(rows[:10]) if 'name' in _map(r)), None)
        if hi is None:
            continue
        m = _map(rows[hi])
        n = 0
        for r in rows[hi + 1:]:
            g = lambda k: (r[m[k]] if k in m and m[k] < len(r) else None)
            name = re.sub(r'\s+', ' ', str(g('name') or '')).strip()
            if not name:
                continue
            p = {'name': name, 'phones': []}
            p['gender'] = {'ذكر': 'M', 'انثى': 'F', 'أنثى': 'F', 'male': 'M', 'female': 'F', 'm': 'M', 'f': 'F'}.get(str(g('gender') or '').strip().lower())
            try:
                age = int(float(g('age')))
                if 0 <= age < 120:
                    p['birth_year'] = datetime.date.today().year - age
            except (TypeError, ValueError):
                pass
            p['address'] = ' - '.join(str(x).strip() for x in [g('gov'), g('district'), g('quarter'), g('address')] if x not in (None, '') and str(x).strip())
            ph = _phone(g('phone'))
            if ph:
                p['phones'].append(ph)
            hdr = rows[hi]
            for j in range(len(r)):      # a second number: in a «الهاتف 2» column or an unnamed one
                if (j in m.get('phone2', []) or not str(hdr[j] if j < len(hdr) else '' or '').strip()) and j != m.get('phone'):
                    x = _phone(r[j])
                    if len(x) == 11 and x.startswith('07') and x not in p['phones']:
                        p['phones'].append(x)
            p['dx'] = str(g('dx') or '').strip()
            # an extra unnamed column right after the diagnosis (e.g. «منتشر»)
            if 'dx' in m and m['dx'] + 1 < len(r) and not str((hdr[m['dx'] + 1] if m['dx'] + 1 < len(hdr) else '') or '').strip() and r[m['dx'] + 1] and not _phone(r[m['dx'] + 1]).startswith('07'):
                p['dx_note'] = str(r[m['dx'] + 1]).strip()
            if g('dxnote'):
                p['dx_note'] = str(g('dxnote')).strip()
            p['tx'] = str(g('tx') or '').strip()
            p['ref'] = str(g('ref') or '').strip()
            out.append(p)
            n += 1
        report.append('%s: %d' % (sheet, n))
    return out, report


def import_into(conn, data, doctor, user_name):
    from common import norm_name, norm_phone
    rows, report = patients_from(data)
    have = {r[1]: r[0] for r in conn.execute('SELECT id, name_norm FROM patients')}
    added = updated = skipped = 0
    for p in rows:
        nn = norm_name(p['name'])
        pn = [norm_phone(x) for x in p['phones']]
        ref = p.get('ref') or ''
        ref = 'جاء بنفسه' if ref in ('نفسه', 'نفسها') else ref
        onc = {}
        if p.get('dx') or p.get('tx'):
            metas = (p.get('dx_note') or '').startswith('منتشر')
            onc = {'dx': {'site': p.get('dx') or '', 'histology': '', 'stage': 'IV' if metas else '', 'm': '1' if metas else '',
                          'intent': '', 'bio': {}, 'plan': TX.get(p.get('tx') or '', p.get('tx') or ''), 'note': p.get('dx_note') or ''}}
        vals = {'gender': p.get('gender'), 'birth_year': p.get('birth_year'), 'phone': ' / '.join(p['phones']) or None,
                'phone_norm': pn[0] if pn else None, 'address': p.get('address') or None, 'referred_by': ref or None,
                'onc': json.dumps(onc, ensure_ascii=False) if onc else None, 'doctor': doctor or None}
        if nn in have:
            # already in the file (imported before, or the same name twice in the list): only its EMPTY fields are filled
            pid = have[nn]
            cur = conn.execute('SELECT gender, birth_year, phone, phone_norm, address, referred_by, onc, doctor FROM patients WHERE id=?', (pid,)).fetchone()
            put = {k: v for (k, v), c in zip(vals.items(), cur) if v not in (None, '') and c in (None, '')}
            if put:
                conn.execute("UPDATE patients SET %s, updated_at=datetime('now','localtime') WHERE id=?" % ', '.join('%s=?' % k for k in put), list(put.values()) + [pid])
                updated += 1
            else:
                skipped += 1
            continue
        cols = ['name', 'name_norm', 'created_by'] + list(vals)
        have[nn] = conn.execute('INSERT INTO patients(%s) VALUES(%s)' % (', '.join(cols), ', '.join('?' * len(cols))),
                                [p['name'], nn, user_name] + list(vals.values())).lastrowid
        added += 1
    conn.commit()
    return {'added': added, 'updated': updated, 'skipped': skipped, 'sheets': report}
