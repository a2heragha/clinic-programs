# -*- coding: utf-8 -*-
"""«The AI reads every result and files it after the doctor's look» (feature aisheet, made for Dr. Zakaria's clinic, 29/12/2026).

A photo or PDF is read the moment it is attached, on the device that attached it: is it a laboratory sheet or a report, whose name
is on it, its date, the numbers, the text. What was read waits in files.ai (it reaches the other devices with the row) and nothing
of it is in the patient's file yet. The doctor sees it beside the picture, corrects it, and with one button the numbers go to the
laboratory table, the report to the reports, its conclusion to the Imaging box of today's visit."""
import datetime, json, os, re, threading, time

import bell, errlog, features
from common import connect, norm_name

S = None                                         # the server module (set by it)
KINDS = ('PET-CT', 'CT', 'MRI', 'US', 'Bone scan', 'X-ray', 'Mammogram', 'Echo', 'Endoscopy', 'Pathology', 'Lab', 'Referral', 'Other')
BUSY = set()
AGAIN = (0, 15, 60, 240)                         # seconds before each try (a weak line)


def _js(t):
    try:
        v = json.loads(t or '')
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def _model(m):
    """the model of «read lab values»; when its company has no key here, the light one of the company that has"""
    x = m.get('ai_model_ocr') or m.get('ai_model') or features.DEFAULT_MODEL
    if features.has_key(m, x):
        return x
    return next((y for y in ('claude-haiku-5-5', 'gpt-6-luna') if features.has_key(m, y)), None)


def _clean(out, tests, fdate):
    """what came from the AI, in the shape the page expects; nothing that the program does not know"""
    known, seen = {t['code'] for t in tests}, set()
    d = str(out.get('date') or '')
    try:
        ok = datetime.date(1990, 1, 1) <= datetime.date.fromisoformat(d) <= datetime.date.today() + datetime.timedelta(days=1)
    except ValueError:
        ok = False
    val = lambda v: ('%g' % v if isinstance(v, float) else str(v)).strip()[:60] if v is not None and not isinstance(v, (dict, list, bool)) else ''
    txt = lambda k, n: str(out.get(k) or '').strip()[:n]
    labs = []
    for x in out.get('labs') or []:
        c = str((x or {}).get('code') or '').strip().upper()
        if c in known and c not in seen and val(x.get('value')):
            seen.add(c)
            labs.append({'code': c, 'value': val(x['value']), 'as': str(x.get('as_written') or '')[:120]})
    other = [{'name': str(x['name']).strip()[:60], 'value': val(x.get('value')), 'unit': str(x.get('unit') or '').strip()[:20], 'range': str(x.get('range') or '').strip()[:40]}
             for x in out.get('other') or [] if isinstance(x, dict) and str(x.get('name') or '').strip() and val(x.get('value'))][:60]
    rep = None
    if txt('findings', 9) or txt('conclusion', 9):
        k = txt('kind', 40)
        rep = {'kind': k if k in KINDS else 'Other', 'title': txt('title', 80), 'findings': txt('findings', 12000), 'conclusion': txt('conclusion', 4000)}
    return {'type': 'both' if labs and rep else 'lab' if labs or other else 'report' if rep else 'other', 'date': d if ok else fdate, 'dated': ok,
            'patient': txt('patient', 90), 'labs': labs, 'other': other, 'report': rep, 'unclear': [str(x)[:120] for x in out.get('unclear') or []][:12]}


def _read(conn, r):
    m = S.meta(conn)
    model = _model(m)
    if not model:
        raise S.ApiError('Add the AI key first: Settings → AI features')
    full = S.file_full(conn, r)
    if not os.path.isfile(full):
        raise S.ApiError('The picture has not reached this device yet — try again in a moment', 404)
    if not (r['mime'] or '').startswith('image/') and r['mime'] != 'application/pdf':
        raise S.ApiError('Only images or PDF can be read')
    with open(full, 'rb') as fh:
        data = fh.read()
    tests = [dict(t) for t in conn.execute("SELECT code, name, unit FROM lab_tests WHERE code != 'EGFR'")]
    features.set_keys(m)
    features.CTX.task = 'ocr'
    out = _clean(features.ai_read_sheet(m.get('ai_key'), model, data, r['mime'], tests, m.get('ai_prompt_ocr')), tests, r['date'])
    out.update(s='ready' if out['type'] != 'other' else 'none', at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), model=model)
    return out


def _keep(path, out):
    """the row is found by the picture's name: its number can have changed while the AI was reading"""
    with S.WRITE_LOCK:
        c = connect(S.DB_PATH)
        try:
            r = c.execute('SELECT id, ai FROM files WHERE path=?', (path,)).fetchone()
            if r and not _js(r['ai']).get('done'):
                c.execute('UPDATE files SET ai=?, ocr=? WHERE id=?', (json.dumps(out, ensure_ascii=False), out['at'] + ' · read', r['id']))
                c.commit()
        finally:
            c.close()
    S.handoff.wake(now=True)                      # to the doctor's device now
    bell.ticked()


def read_later(fid):
    """in the background, the moment the picture is attached"""
    def work():
        path = None
        try:
            for wait in AGAIN:
                time.sleep(wait)
                conn = connect(S.DB_PATH)
                try:
                    r = conn.execute('SELECT * FROM files WHERE ' + ('path=?' if path else 'id=?'), (path or fid,)).fetchone()
                    if not r or r['ai'] or not _model(S.meta(conn)):
                        return
                    path = r['path']
                    BUSY.add(path)
                    try:
                        _keep(path, _read(conn, r))
                        return
                    except Exception as e:
                        err = e
                finally:
                    conn.close()
            errlog.log('api', 'A result sheet was not read by itself (%s): %s' % (path, err))
        except Exception as e:
            errlog.log('api', 'A result sheet was not read by itself: %s' % e)
        finally:
            BUSY.discard(path)
    threading.Thread(target=work, name='sheet', daemon=True).start()


def read_now(conn, fid, again=False):
    r = conn.execute('SELECT * FROM files WHERE id=?', (fid,)).fetchone()
    if not r:
        raise S.ApiError('File not found', 404)
    if not again and _js(r['ai']).get('s'):
        return one(conn, fid)
    out = _read(conn, r)
    if _js(r['ai']).get('done'):                                       # filed before: only shown, the note stays
        return dict(one(conn, fid), ai=out)
    _keep(r['path'], out)
    return one(conn, fid)


# ------------------------------------------------------------------ for the doctor's page
def waiting(conn):
    """what waits for the doctor: read and not filed yet, or brought and not opened yet — the oldest of today first"""
    out = []
    for r in conn.execute("SELECT f.id, f.patient_id, p.name, f.title, f.date, f.created_at, f.created_by, f.mime, f.path, COALESCE(f.seen,1) seen, f.ai FROM files f "
                          "JOIN patients p ON p.id=f.patient_id WHERE COALESCE(f.seen,1)=0 OR (f.ai LIKE '%\"s\": \"ready\"%' AND f.ai NOT LIKE '%\"done\"%') "
                          "ORDER BY f.created_at, f.id LIMIT 200"):
        a = _js(r['ai'])
        d = {k: r[k] for k in ('id', 'patient_id', 'name', 'title', 'date', 'created_at', 'created_by', 'mime', 'seen')}
        d.update(st='done' if a.get('done') else a.get('s') or ('reading' if r['path'] in BUSY else ''), type=a.get('type') or '', n=len(a.get('labs') or []),
                 kind=(a.get('report') or {}).get('title') or (a.get('report') or {}).get('kind') or '')
        out.append(d)
    return out


def _same(a, b):
    """does the name on the sheet look like the patient's? None: cannot be said (another alphabet, no name)"""
    ar = lambda t: [w for w in norm_name(re.sub(r'[^\u0600-\u06ff ]', ' ', t or '')).split() if len(w) > 1]
    a, b = ar(a), ar(b)
    if not a or not b:
        return None
    return a[0] == b[0] or len(set(a) & set(b)) >= 2


def one(conn, fid):
    r = conn.execute('SELECT f.*, p.name pname FROM files f JOIN patients p ON p.id=f.patient_id WHERE f.id=?', (fid,)).fetchone()
    if not r:
        return None
    a = _js(r['ai'])
    d = a.get('date') or r['date']
    have, prev = {}, {}
    for x in conn.execute('SELECT code, date, value, text FROM labs WHERE patient_id=? ORDER BY date, id', (r['patient_id'],)):
        v = '%g' % x['value'] if x['value'] is not None else x['text']
        if x['date'] == d:
            have[x['code']] = v
        elif x['date'] < d:
            prev[x['code']] = [v, x['date']]
    return {'file': {k: r[k] for k in ('id', 'patient_id', 'visit_id', 'date', 'title', 'name', 'mime', 'created_by', 'created_at', 'kind', 'findings', 'conclusion')},
            'patient': r['pname'], 'ai': a, 'reading': r['path'] in BUSY, 'same': _same(a.get('patient'), r['pname']), 'have': have, 'prev': prev}


def get(conn, p0, arg):
    if p0 == 'sheets':
        return waiting(conn) if S.newfeats.on(conn, 'aisheet') else [x for x in waiting(conn) if not x['seen']]
    return one(conn, S.follow(conn, 'files', arg)) if arg else None


def _code(conn, name):
    """a code for a test the program does not have yet"""
    base = re.sub(r'[^A-Z0-9]', '', name.upper())[:10] or 'TEST'
    c, n = base, 1
    while conn.execute('SELECT 1 FROM lab_tests WHERE code=?', (c,)).fetchone():
        n += 1
        c = '%s%d' % (base[:9], n)
    return c


def write(conn, method, fid, b, user):
    """the doctor agrees (POST: everything goes to its place, in one step) or it is not a result (DELETE)"""
    r = conn.execute('SELECT * FROM files WHERE id=?', (fid,)).fetchone()
    if not r:
        raise S.gone('file')
    a = _js(r['ai'])
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    if method == 'DELETE':
        a.update(done='skip', done_at=now, by=user['name'])
        conn.execute('UPDATE files SET ai=?, seen=1 WHERE id=?', (json.dumps(a, ensure_ascii=False), fid))
        bell.ticked()
        return {'ok': True}
    pid, d = r['patient_id'], S.iso(b.get('date')) or r['date']
    vid = r['visit_id']
    if not vid:
        v = conn.execute('SELECT id FROM visits WHERE patient_id=? AND date=? ORDER BY id DESC', (pid, S.today())).fetchone()
        vid = v[0] if v else None
    n = new = 0
    for x in b.get('add') or []:                          # tests the program did not have: added to the list, then saved like the others
        name = str(x.get('name') or '').strip()[:60]
        if not name or not str(x.get('value') or '').strip():
            continue
        t = conn.execute('SELECT code FROM lab_tests WHERE LOWER(name)=LOWER(?)', (name,)).fetchone()
        code = t[0] if t else _code(conn, name)
        if not t:
            lo = re.match(r'^\s*(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*\D*$', str(x.get('range') or ''))
            conn.execute('INSERT INTO lab_tests(code,name,unit,low,high,seq) VALUES(?,?,?,?,?,999)',
                         (code, name, str(x.get('unit') or '').strip()[:20] or None, float(lo.group(1)) if lo else None, float(lo.group(2)) if lo else None))
            new += 1
        b.setdefault('labs', []).append({'code': code, 'value': x['value']})
    for x in b.get('labs') or []:
        code, v = str(x.get('code') or '').upper(), str(x.get('value') or '').strip()
        if not v:
            continue
        old = conn.execute('SELECT id FROM labs WHERE patient_id=? AND date=? AND code=? ORDER BY id DESC', (pid, d, code)).fetchone()
        if old:                                           # the same test of the same day: corrected, not written twice
            S.save_lab(conn, old[0], {'value': v})
        else:
            S.save_lab(conn, None, {'patient_id': pid, 'visit_id': vid, 'date': d, 'code': code, 'value': v, 'source': 'ocr'})
        n += 1
    rep, line = b.get('report') or None, ''
    conn.execute('UPDATE files SET date=?, seen=1 WHERE id=?', (d, fid))
    if rep:
        k = rep.get('kind') if rep.get('kind') in KINDS else 'Other'
        f, c, t = (str(rep.get(x) or '').strip() for x in ('findings', 'conclusion', 'title'))
        conn.execute('UPDATE files SET kind=?, findings=?, conclusion=? WHERE id=?', (k, f or None, c or None, fid))
        line = '%s (%s/%s/%s): %s' % (' — '.join(x for x in (k, t) if x), d[8:10], d[5:7], d[:4], ' '.join((c or f[:300]).split()))
    elif n:
        conn.execute("UPDATE files SET kind=COALESCE(NULLIF(kind,''),'Lab') WHERE id=?", (fid,))
    title = str((rep or {}).get('title') or b.get('title') or '').strip()[:80]
    if title:
        conn.execute('UPDATE files SET title=? WHERE id=?', (title, fid))
    a.update(done='filed', done_at=now, by=user['name'], filed=n)
    conn.execute('UPDATE files SET ai=? WHERE id=?', (json.dumps(a, ensure_ascii=False), fid))
    bell.ticked()
    return {'ok': True, 'labs': n, 'new': new, 'line': line, 'patient_id': pid}
