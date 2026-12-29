# -*- coding: utf-8 -*-
"""The features of Settings → «What's new · ما الجديد» (from 25/12/2026).

RULE: every new feature is OFF until the doctor switches it on there. To add one:
  1. static/news.json — a new release at the top of «releases» (id, date, corrections), and the feature with that release in «rel»: its id,
     Arabic name and text (the page is made from this file; its switch is the setting f_<id>). A feature is never taken out of its
     release, switched on or not: what is on is listed above too
  2. here / in static/new.js — nothing of it runs unless on(conn, '<id>') / NEW.on('<id>')
  3. a new table that the devices exchange: common.init_schema (id: rid) + opsync.ID_TABLES and OWN, or KEY_TABLES; FK; LATE
Corrections of the program are only listed there («fixes»), without a switch.

The switches are settings of the clinic: they reach every device."""
import base64, datetime, html, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, threading, time, zlib

import errlog, opsync, sheets
from common import connect, read_json

HERE = os.path.dirname(os.path.abspath(__file__))
S = None                                         # the server module (set by it): its functions save visits, patients …
NEWS = read_json(os.path.join(HERE, 'static', 'news.json'), {}) or {}
FEATS = {f['id']: f for f in NEWS.get('features') or [] if f.get('id')}
KEYS = {i: f.get('key') or 'f_' + i for i, f in FEATS.items()}
META = sorted(set(KEYS.values())) + ['sec_perm', 'shortcuts', 'wa_after']          # settings copied between the devices
TRASH_DAYS = 30


def here(x):
    """some features and releases are made for one clinic («only»): the others do not see them"""
    return not x.get('only') or (S.CFG.get('clinic_code') or '') in x['only']


def on(conn, fid):
    if not here(FEATS.get(fid) or {}):
        return False
    r = conn.execute('SELECT v FROM meta WHERE k=?', (KEYS.get(fid) or 'f_' + fid,)).fetchone()
    return bool(r and r[0] == '1')


def _today():
    return datetime.date.today().isoformat()


def _json(conn, k, default):
    r = conn.execute('SELECT v FROM meta WHERE k=?', (k,)).fetchone()
    try:
        v = json.loads(r[0]) if r and r[0] else None
    except ValueError:
        v = None
    return v if isinstance(v, type(default)) else default


def _local(conn, k, v=None):
    """a value of this device only (not among the settings that are copied)"""
    if v is not None:
        conn.execute('INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)', (k, str(v)))
        return v
    r = conn.execute('SELECT v FROM meta WHERE k=?', (k,)).fetchone()
    return r[0] if r else None


def ins(conn, t, **f):
    """a new row of one of these tables; its number is made here (opsync.OWN)"""
    f['id'] = opsync.new_id()
    conn.execute('INSERT INTO %s(%s) VALUES(%s)' % (t, ','.join(f), ','.join('?' * len(f))), list(f.values()))
    return f['id']


# ------------------------------------------------------------------ 1. recycle bin
def to_trash(conn, kind, rid, user):
    """before a patient or a visit is deleted: everything that goes with it is kept for 30 days"""
    if not on(conn, 'trash'):
        return
    t = 'patients' if kind == 'patient' else 'visits'
    if not conn.execute('SELECT 1 FROM %s WHERE id=?' % t, (rid,)).fetchone():
        return
    tree = opsync._tree(conn, t, rid)
    row = tree[0][1]
    pid = rid if kind == 'patient' else row['patient_id']
    p = dict(conn.execute('SELECT * FROM patients WHERE id=?', (pid,)).fetchone())
    d = {'rows': tree, 'patient': {k: p.get(k) for k in ('id', 'name', 'name_norm', 'created_at')}, 'soft': [], 'appts': []}
    mine = {(x, r['id']) for x, r in tree}
    for x, r in tree:                                                  # rows that stay, and lose their visit
        for ct, c in sorted(opsync.SOFT):
            if opsync.FK[ct][c] == x:
                d['soft'] += [[ct, c, q['id'], q['created_at'], r['id']] for q in conn.execute('SELECT id, created_at FROM %s WHERE %s=?' % (ct, c), (r['id'],))
                              if (ct, q['id']) not in mine]
    if kind == 'patient':
        d['appts'] = [[r['uid'], 1 if r['date'] >= _today() and not r['deleted'] else 0] for r in
                      conn.execute('SELECT uid, date, COALESCE(deleted,0) deleted FROM appointments WHERE patient_id=?', (rid,))]
    title = p['name'] if kind == 'patient' else '%s — %s' % (p['name'], row['date'])
    ins(conn, 'trash', kind=kind, title=title, data=json.dumps(d, ensure_ascii=False), by=(user or {}).get('name'))


def trash_list(conn):
    out = []
    for r in conn.execute('SELECT id, kind, title, data, by, created_at FROM trash ORDER BY created_at DESC, rowid DESC'):
        try:
            rows = json.loads(r['data'])['rows']
        except (ValueError, KeyError, TypeError):
            continue
        n = {}
        for t, x in rows:
            n[t] = n.get(t, 0) + 1
        left = TRASH_DAYS - (datetime.datetime.now() - datetime.datetime.strptime(r['created_at'][:19], '%Y-%m-%d %H:%M:%S')).days
        v = next((x for t, x in rows if t == 'visits'), {}) if r['kind'] == 'visit' else {}
        out.append({'id': r['id'], 'kind': r['kind'], 'title': r['title'], 'by': r['by'], 'at': r['created_at'], 'left': max(0, left), 'n': n,
                    'text': (v.get('diagnosis') or v.get('complaint') or '')[:120]})
    return out


def trash_back(conn, tid):
    r = conn.execute('SELECT * FROM trash WHERE id=?', (tid,)).fetchone()
    if not r:
        raise S.ApiError('It is no longer in the recycle bin', 404)
    d = json.loads(r['data'])
    new, have = {}, opsync._tables(conn)
    root = (d['rows'][0][0], d['rows'][0][1]['id'])
    if r['kind'] == 'visit':
        p = d['patient']                                       # his number can have changed since: known by the time his file was made
        x = conn.execute('SELECT id FROM patients WHERE id=? AND COALESCE(created_at,\'\')=?', (p['id'], p['created_at'] or '')).fetchone() or \
            conn.execute('SELECT id FROM patients WHERE name_norm=? AND COALESCE(created_at,\'\')=?', (p['name_norm'], p['created_at'] or '')).fetchone()
        if not x:
            raise S.ApiError('The file of this patient is not here any more — restore the patient first', 409)
        new[('patients', p['id'])] = x[0]
    for t, row in d['rows']:
        if t not in have:
            continue
        cols, old = set(opsync._cols(conn, t)), row['id']
        row = {c: v for c, v in row.items() if c in cols and c != 'id'}
        ok = True
        for c, pt in opsync.FK.get(t, {}).items():
            if row.get(c) is None:
                continue
            if (pt, row[c]) in new:
                row[c] = new[(pt, row[c])]
            elif (t, c) in opsync.SOFT:
                row[c] = None
            elif not conn.execute('SELECT 1 FROM %s WHERE id=?' % pt, (row[c],)).fetchone():      # a relative deleted meanwhile
                ok = False
        if ok:
            new[(t, old)] = ins(conn, t, **row) if t in opsync.OWN else \
                conn.execute('INSERT INTO %s(%s) VALUES(%s)' % (t, ','.join(row), ','.join('?' * len(row))), list(row.values())).lastrowid
    for ct, c, i, born, vid in d.get('soft') or []:
        if ('visits', vid) in new:
            conn.execute('UPDATE %s SET %s=? WHERE id=? AND COALESCE(created_at,\'\')=? AND %s IS NULL' % (ct, c, c), (new[('visits', vid)], i, born or ''))
    now = S.cloudsync.now_ms()
    for uid, live in d.get('appts') or []:
        a = conn.execute('SELECT id, date, name, patient_id FROM appointments WHERE uid=?', (uid,)).fetchone()
        if not a or a['patient_id']:
            continue
        live = live and a['date'] >= _today() and not S.cloudsync.dup_of(conn, a['date'], new[root], a['name'], exclude=a['id'])
        conn.execute('UPDATE appointments SET patient_id=?%s, updated_at=? WHERE id=?' % (', deleted=0' if live else ''), (new[root], now, a['id']))
    if r['kind'] == 'visit':
        S.auto_appt(conn, new[root])
    conn.execute('DELETE FROM trash WHERE id=?', (tid,))
    pid = new[root] if r['kind'] == 'patient' else new[('patients', d['patient']['id'])]
    return {'ok': True, 'patient_id': pid, 'visit_id': new[root] if r['kind'] == 'visit' else None}


# ------------------------------------------------------------------ 2. record of changes
HIST, SESSION = {}, 1800                         # (table, row, field) → [last change, by whom, the longest text of this sitting]
PAT_TRACK = ('name', 'phone', 'gender', 'dob', 'birth_year', 'address', 'occupation', 'marital', 'smoking', 'alcohol', 'chronic', 'allergies',
             'long_meds', 'past_history', 'personal_note', 'referred_by', 'doctor')
VIS_TRACK = ('date', 'complaint', 'exam', 'diagnosis', 'plan', 'imaging', 'notes', 'referral', 'bp_sys', 'bp_dia', 'hr', 'rr', 'spo2', 'temp',
             'weight', 'height', 'waist', 'rbs', 'follow_up', 'price', 'fee_type')


def _text(v):
    if v is None:
        return ''
    if isinstance(v, float) and v == int(v):
        v = int(v)
    return str(v).strip()


def note(conn, pid, vid, tbl, row, field, old, new, item=None, force=False):
    """a value that was there is replaced: the old one is kept. What one person types in one sitting is one change — but a text
    that is emptied, or cut to less than half, is kept also within the sitting"""
    old, new = _text(old), _text(new)
    if old == new:
        return
    by = ((getattr(S.REQ, 'user', None) or {}).get('name')) or ''
    k, now, keep = (tbl, row, field), time.time(), None
    h = HIST.get(k)
    if force or not h or now - h[0] > SESSION or h[1] != by:
        keep = old
        HIST[k] = [now, by, new]
    else:
        h[0] = now
        if len(new) >= len(h[2]):
            h[2] = new
        elif len(h[2]) >= 15 and len(new) * 2 < len(h[2]):
            keep, h[2] = h[2], new
    while len(HIST) > 3000:
        HIST.pop(next(iter(HIST)))
    if keep:
        ins(conn, 'history', patient_id=pid, visit_id=vid, tbl=tbl, field=field, item=item, old=keep, by=by)


def note_row(conn, pid, vid, tbl, cur, change):
    """cur: the row before · change: {column: new value}"""
    if not on(conn, 'history'):
        return
    for c in (PAT_TRACK if tbl == 'patients' else VIS_TRACK):
        if c in change:
            note(conn, pid, vid, tbl, cur['id'], c, cur[c], change[c], force=tbl == 'patients')      # (his form is saved by its button, not while typing)


def note_meds(conn, vid, before, after):
    if on(conn, 'history') and before != after:
        r = conn.execute('SELECT patient_id FROM visits WHERE id=?', (vid,)).fetchone()
        if r:
            note(conn, r[0], vid, 'visits', vid, 'meds', '\n'.join(before), '\n'.join(after))


def note_lab(conn, lid, new):
    """a result changed (new: its value / text) or deleted (None)"""
    if not on(conn, 'history'):
        return
    r = conn.execute('SELECT * FROM labs WHERE id=?', (lid,)).fetchone()
    if r and r['code']:
        old = r['value'] if r['value'] is not None else r['text']
        note(conn, r['patient_id'], r['visit_id'], 'labs', lid, 'value', old, new, '%s|%s' % (r['code'], r['date']), True)


def history(conn, pid):
    vis = {r['id']: r['date'] for r in conn.execute('SELECT id, date FROM visits WHERE patient_id=?', (pid,))}
    return [dict(r, visit=vis.get(r['visit_id'])) for r in conn.execute('SELECT * FROM history WHERE patient_id=? ORDER BY created_at DESC, rowid DESC LIMIT 400', (pid,))]


def history_back(conn, hid, user):
    r = conn.execute('SELECT * FROM history WHERE id=?', (hid,)).fetchone()
    if not r:
        raise S.ApiError('This change is no longer in the list', 404)
    f, old = r['field'], r['old']
    if r['tbl'] == 'visits':
        if not r['visit_id']:
            raise S.ApiError('That visit was deleted', 409)
        HIST.pop(('visits', r['visit_id'], f), None)                    # (what is there now is kept in the list too)
        S.save_visit(conn, r['visit_id'], {'meds': old.split('\n'), 'commit_meds': 1} if f == 'meds' else {f: old})
    elif r['tbl'] == 'patients':
        HIST.pop(('patients', r['patient_id'], f), None)
        S.save_patient(conn, r['patient_id'], {f: old}, user)
    else:
        code, date = (r['item'] or '|').split('|', 1)
        x = conn.execute('SELECT id FROM labs WHERE patient_id=? AND code=? AND date=? ORDER BY id DESC', (r['patient_id'], code, date)).fetchone()
        S.save_lab(conn, x[0] if x else None, {'value': old} if x else {'patient_id': r['patient_id'], 'visit_id': r['visit_id'], 'date': date, 'code': code, 'value': old})
    return {'ok': True}


# ------------------------------------------------------------------ 3. what the secretary sees and may do
PERM = {'phone': 1, 'address': 1, 'family': 1, 'visits': 0, 'files': 0, 'money': 0, 'add': 1, 'edit': 1, 'upload': 1, 'appt_del': 1, 'fam_del': 1}
NEEDS = {('GET', 'family_suggest'): 'family', ('POST', 'link'): 'family', ('POST', 'patient'): 'add', ('PUT', 'patient'): 'edit',
         ('POST', 'file'): 'upload', ('DELETE', 'appt'): 'appt_del', ('DELETE', 'link'): 'fam_del'}
EXTRA = {('GET', 'file'): 'files', ('GET', 'files_here'): 'files', ('GET', 'sec_money'): 'money'}
SEC_ALWAYS = {('GET', 'waits')}


def perms(conn):
    """{name: 0 / 1}, or None while the feature is off (then everything is as it always was)"""
    if not on(conn, 'secperm'):
        return None
    p = _json(conn, 'sec_perm', {})
    return {k: 1 if p.get(k, d) else 0 for k, d in PERM.items()}


def sec_may(conn, method, p0, allowed):
    """allowed: by the program's fixed list"""
    p = perms(conn)
    if (method, p0) in SEC_ALWAYS:
        return True
    if not p:
        return allowed
    if (method, p0) in EXTRA:
        return bool(p[EXTRA[(method, p0)]])
    if allowed and (method, p0) in NEEDS and not p[NEEDS[(method, p0)]]:
        raise S.ApiError('الطبيب لم يسمح بهذا للسكرتيرة', 403)
    return allowed


def sec_body(conn, method, p0, b):
    """what her page could not show her comes back empty from it: it must not be written over what is in the file"""
    p = perms(conn)
    if p and method == 'PUT' and p0 in ('patient', 'appt') and isinstance(b, dict):
        for k in (() if p['phone'] else ('phone',)) + (() if p['address'] else ('address', 'occupation')):
            b.pop(k, None)


def sec_hide(conn, res):
    """what she may not see is not sent to her page"""
    p = perms(conn)
    if not p:
        return res
    if isinstance(res, dict) and isinstance(res.get('patients'), list):          # the phone page: [id, name, birth year, phone, address, last visit]
        for r in res['patients']:
            for i, k in ((3, 'phone'), (4, 'address')):
                if isinstance(r, list) and len(r) > 4 and not p[k]:
                    r[i] = ''
    drop = set(() if p['phone'] else ('phone', 'pphone')) | set(() if p['address'] else ('address', 'occupation', 'area'))
    fam = not p['family']

    def walk(x):
        if isinstance(x, dict):
            if fam and 'family' in x:
                x['family'] = []
            for k in drop & set(x):
                if isinstance(x[k], (str, type(None))):
                    x[k] = ''
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    if drop or fam:
        walk(res)
    return res


def sec_patient(conn, pid, out):
    """more than her page had, when the doctor gave it"""
    p = perms(conn)
    if p and p['visits']:
        out['visit_list'] = [dict(r) for r in conn.execute('SELECT id, date, doctor, diagnosis FROM visits WHERE patient_id=? ORDER BY date DESC, id DESC LIMIT 100', (pid,))]
    if p and p['files']:
        out['files'] = [dict(r) for r in conn.execute('SELECT id, date, title, name, mime FROM files WHERE patient_id=? ORDER BY date DESC, id DESC LIMIT 100', (pid,))]
    return out


def sec_money(conn, day):
    rows = [dict(r) for r in conn.execute("SELECT v.id, p.name, v.price, v.fee_type FROM visits v JOIN patients p ON p.id=v.patient_id WHERE v.date=? AND COALESCE(v.legacy,0)=0 ORDER BY v.id", (day,))]
    return {'rows': rows, 'total': sum(r['price'] or 0 for r in rows)}


# ------------------------------------------------------------------ 4. the backup tests itself
def newest_backup():
    d = S.CFG['backup_dir'] if os.path.isabs(S.CFG['backup_dir']) else os.path.join(S.ROOT, S.CFG['backup_dir'])
    try:
        fs = [os.path.join(d, f) for f in os.listdir(d) if f.startswith('clinic_') and f.endswith('.db')]
    except OSError:
        return None
    return max(fs, key=os.path.getmtime) if fs else None


def backup_test(again=False):
    """a rehearsal of a restore: the newest copy is copied aside, opened, checked page by page and counted"""
    out, f, tmp = {'t': int(time.time())}, newest_backup(), None
    try:
        if not f:
            raise ValueError('لا توجد نسخة احتياطية على هذا الجهاز')
        out.update(file=os.path.basename(f), made=int(os.path.getmtime(f)))
        fd, tmp = tempfile.mkstemp(prefix='bktest_', suffix='.tmp', dir=os.path.dirname(S.DB_PATH))         # (beside the data: the phone has no other place)
        os.close(fd)
        shutil.copyfile(f, tmp)
        c = sqlite3.connect(tmp)
        try:
            bad = c.execute('PRAGMA integrity_check(3)').fetchone()[0]
            if bad != 'ok':
                raise ValueError('النسخة تالفة: %s' % bad)
            n = lambda c, t: c.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
            out.update(patients=n(c, 'patients'), visits=n(c, 'visits'))
            names = [r[0] for r in c.execute('SELECT name FROM patients ORDER BY id DESC LIMIT 5')]
            if out['patients'] and not any(names):
                raise ValueError('أسماء المرضى لا تُقرأ من النسخة')
        finally:
            c.close()
        live = connect(S.DB_PATH)
        try:
            out.update(now_patients=n(live, 'patients'), now_visits=n(live, 'visits'))
        finally:
            live.close()
        if out['now_patients'] > 20 and out['patients'] < out['now_patients'] * 0.8:
            if not again and any(p != f for p in S.do_backup('check')):        # many arrived since that copy was made (a new device, an import): a new copy is judged
                return backup_test(again=True)
            raise ValueError('النسخة ناقصة: فيها %d مريضاً وفي البرنامج %d' % (out['patients'], out['now_patients']))
        out['ok'] = True
    except Exception as e:
        out.update(ok=False, error=str(e))
        errlog.log('backup', 'The test of the backup failed: %s' % e)
    finally:
        for x in (tmp, tmp + '-wal', tmp + '-shm') if tmp else ():
            try:
                os.remove(x)
            except OSError:
                pass
    with S.WRITE_LOCK:
        c = connect(S.DB_PATH)
        try:
            _local(c, 'bk_test', json.dumps(out, ensure_ascii=False))
            c.commit()
        finally:
            c.close()
    return out


def backup_state(conn):
    return _json(conn, 'bk_test', {}) if on(conn, 'bktest') else None


# ------------------------------------------------------------------ 10. waiting time
def note_status(conn, uid, day, was, st):
    """waiting = arrived · in = the visit started · done. The first moment counts (of «done»: the last)"""
    if not uid or was == st or not on(conn, 'waits'):
        return
    if not st or st == 'noshow':
        conn.execute('DELETE FROM appt_times WHERE uid=?', (uid,))
        return
    at = S.cloudsync.now_ms()
    if day != _today():
        return
    if st == 'done':
        conn.execute("DELETE FROM appt_times WHERE uid=? AND st='done'", (uid,))
    conn.execute('INSERT OR IGNORE INTO appt_times(uid,st,at,day) VALUES(?,?,?,?)', (uid, st, at, day))


def times_of(conn, day):
    out = {}
    if on(conn, 'waits'):
        for r in conn.execute('SELECT uid, st, at FROM appt_times WHERE day=?', (day,)):
            out.setdefault(r['uid'], {})[r['st']] = r['at']
    return out


def waits(conn, days):
    """per day: how many waited, on average and at most (minutes), and how long a visit took"""
    since = (datetime.date.today() - datetime.timedelta(days)).isoformat()
    by = {}
    for r in conn.execute('SELECT uid, st, at, day FROM appt_times WHERE day>=?', (since,)):
        by.setdefault((r['day'], r['uid']), {})[r['st']] = r['at']
    out = {}
    for (day, _), t in by.items():
        d = out.setdefault(day, {'day': day, 'w': [], 'v': []})
        if t.get('waiting') and t.get('in') and 0 <= t['in'] - t['waiting'] < 12 * 3600e3:
            d['w'].append((t['in'] - t['waiting']) / 60000)
        if t.get('in') and t.get('done') and 0 < t['done'] - t['in'] < 6 * 3600e3:
            d['v'].append((t['done'] - t['in']) / 60000)
    avg = lambda x: round(sum(x) / len(x), 1) if x else None
    return [{'day': d['day'], 'n': len(d['w']), 'avg': avg(d['w']), 'max': round(max(d['w'])) if d['w'] else None, 'visit': avg(d['v'])}
            for d in sorted(out.values(), key=lambda d: d['day'], reverse=True) if d['w'] or d['v']]


# ------------------------------------------------------------------ 11. requests without a result
LAB_WORDS = [  # what is written on the request → the results that answer it
    (r'hb ?a1c|a1c|glycated', ['HBA1C']), (r'\bfbs\b|fasting (blood )?(sugar|glucose)', ['FBS']), (r'\brbs\b|random (blood )?(sugar|glucose)', ['RBS']),
    (r'lipid|cholesterol|triglycer|\bldl\b|\bhdl\b|\btg\b', ['LDL', 'TC', 'TG', 'HDL']), (r'albumin ?[/:] ?creat|\bu?acr\b|microalbumin', ['UACR']),
    (r'creatinine|\brft\b|(renal|kidney) function', ['CREAT']), (r'\burea\b(?! breath)|\bbun\b', ['UREA']), (r'electrolyte|sodium|potassium|\bna\b|\bk\b', ['NA', 'K']),
    (r'calcium', ['CA']), (r'uric', ['UA']), (r'\btsh\b|thyroid', ['TSH']), (r'\bf(ree )?t4', ['FT4']), (r'\bcbc\b|blood (count|picture)|ha?emoglobin|\bhb\b', ['HB', 'WBC', 'PLT']),
    (r'ferritin', ['FERRITIN']), (r'vit(amin)? ?d', ['VITD']), (r'b ?12', ['B12']), (r'liver|\blft\b', ['ALT', 'AST', 'ALP', 'TBIL']), (r'\balt\b', ['ALT']), (r'\bast\b', ['AST']),
    (r'\balp\b|alkaline', ['ALP']), (r'bilirubin|\btsb\b', ['TBIL']), (r's\.? ?albumin|^albumin', ['ALB']), (r'\bcrp\b', ['CRP']), (r'\besr\b', ['ESR']), (r'\binr\b|prothrombin', ['INR']),
    (r'\bpsa\b', ['PSA'])]
IMG_WORDS = {'US': r'ultra ?sound|\bus\b|u/s|doppler|سونار', 'CT': r'\bct\b|مفراس', 'MRI': r'\bmri?\b|mrcp|رنين', 'Echo': r'echo|إيكو|ايكو', 'X-ray': r'x-?ray|cxr|أشعة'}
WAIT_DAYS, FORGET_DAYS = 14, 180


def codes_of(item, tests=()):
    s = item.lower().strip()
    out = [c for c, n in tests if s in (c.lower(), (n or '').lower())]
    for rx, cs in LAB_WORDS:
        if re.search(rx, s):
            out += cs
            if cs == ['UACR']:
                break
    return out


def add_orders(conn, b, user):
    ids, kind, day = [], 'img' if b.get('kind') == 'img' else 'lab', _today()
    pid = int(b['patient_id'])
    for x in b.get('items') or []:
        x = re.sub(r'\s+', ' ', str(x or '')).strip()[:200]
        if x and not conn.execute("SELECT 1 FROM orders WHERE patient_id=? AND date=? AND kind=? AND item=?", (pid, day, kind, x)).fetchone():       # (printed twice)
            ids.append(ins(conn, 'orders', patient_id=pid, visit_id=b.get('visit_id') or None, date=day, kind=kind, item=x, by=user['name']))
    return {'ids': ids}


def _came(conn, o, tests):
    """entered or attached after the request (old results brought the same day, before it, are no answer to it)"""
    a = (o['patient_id'], o['date'])
    if o['kind'] == 'lab':
        cs = codes_of(o['item'], tests)
        if cs and conn.execute('SELECT 1 FROM labs WHERE patient_id=? AND (date>? OR date=? AND created_at>=?) AND code IN (%s)' % ','.join('?' * len(cs)), a + (o['date'], o['created_at']) + tuple(cs)).fetchone():
            return True
        # the sheet itself was attached (its values may not have been typed)
        return conn.execute("SELECT 1 FROM files WHERE patient_id=? AND created_at>=? AND COALESCE(kind,'') IN ('','lab','Lab','Other')", (o['patient_id'], o['created_at'])).fetchone() is not None
    k = next((k for k, rx in IMG_WORDS.items() if re.search(rx, o['item'].lower())), None)
    for f in conn.execute('SELECT kind, title FROM files WHERE patient_id=? AND created_at>=?', (o['patient_id'], o['created_at'])):
        if not f['kind'] and not f['title'] or k and ((f['kind'] or '') == k or re.search(IMG_WORDS[k], ((f['title'] or '') + ' ' + (f['kind'] or '')).lower())):
            return True
    if k and any(re.search(IMG_WORDS[k], (r[0] or '').lower()) for r in conn.execute('SELECT imaging FROM visits WHERE patient_id=? AND date>?', a)):
        return True
    return False


def open_orders(conn, pid=None, late=False):
    """requests that have no answer yet (of one patient, or — late — of everybody after two weeks)"""
    if not on(conn, 'orders'):
        return []
    t = datetime.date.today()
    q, a = "SELECT o.*, p.name, p.phone FROM orders o JOIN patients p ON p.id=o.patient_id WHERE COALESCE(o.done,'')='' AND o.date>=?", [(t - datetime.timedelta(FORGET_DAYS)).isoformat()]
    if pid:
        q, a = q + ' AND o.patient_id=?', a + [pid]
    if late:
        q, a = q + ' AND o.date<=?', a + [(t - datetime.timedelta(WAIT_DAYS)).isoformat()]
    tests = [(r[0], r[1]) for r in conn.execute('SELECT code, name FROM lab_tests')]
    return [dict(o, days=(t - datetime.date.fromisoformat(o['date'])).days) for o in conn.execute(q + ' ORDER BY o.date DESC, o.created_at, o.rowid LIMIT 1500', a).fetchall()
            if not _came(conn, o, tests)]


def late_patients(conn):
    out = {}
    for o in open_orders(conn, late=True):
        x = out.setdefault(o['patient_id'], {'patient_id': o['patient_id'], 'name': o['name'], 'phone': o['phone'], 'date': o['date'], 'days': o['days'], 'items': [], 'ids': []})
        x['items'].append(o['item'])
        x['ids'].append(o['id'])
        if o['date'] < x['date']:
            x['date'], x['days'] = o['date'], o['days']
    return sorted(out.values(), key=lambda x: x['date'], reverse=True)[:100]


# ------------------------------------------------------------------ 13. vaccines · 15. home readings
def save_vaccine(conn, vid, b, user):
    f = {'date': S.iso(b.get('date')) or _today(), 'name': S.s(b.get('name')), 'dose': S.s(b.get('dose')), 'note': S.s(b.get('note')), 'next': S.iso(b.get('next'))}
    if not f['name']:
        raise S.ApiError('Write the name of the vaccine')
    if vid:
        conn.execute('UPDATE vaccines SET %s WHERE id=?' % ', '.join('%s=?' % k for k in f), list(f.values()) + [vid])
        return vid
    return ins(conn, 'vaccines', patient_id=int(b['patient_id']), by=user['name'], **f)


SLOTS = {'bp': ('am', 'pm'), 'glu': ('fast', 'pp')}


def save_home(conn, b, user):
    """readings of the patient at home. The same day and time once: read again, it is replaced"""
    pid, n = int(b['patient_id']), 0
    if not conn.execute('SELECT 1 FROM patients WHERE id=?', (pid,)).fetchone():
        raise S.gone()
    for r in b.get('rows') or []:
        d, kind, slot = S.iso(r.get('date')), r.get('kind'), r.get('slot')
        if not d or kind not in SLOTS or slot not in SLOTS[kind]:
            continue
        v1, v2 = S.num(r.get('v1')), S.num(r.get('v2')) if kind == 'bp' else None
        if v1 is None or not ((40 <= v1 <= 300) if kind == 'bp' else (20 <= v1 <= 900)) or (v2 is not None and not 20 <= v2 <= 200):
            continue
        x = conn.execute('SELECT id FROM home WHERE patient_id=? AND date=? AND kind=? AND slot=?', (pid, d, kind, slot)).fetchone()
        if x:
            conn.execute('UPDATE home SET v1=?, v2=? WHERE id=?', (v1, v2, x[0]))
        else:
            ins(conn, 'home', patient_id=pid, date=d, kind=kind, slot=slot, v1=v1, v2=v2, source=S.s(b.get('source')) or 'manual', by=user['name'])
        n += 1
    return {'n': n}


def ai_read_home(conn, b, m):
    import features
    r = conn.execute('SELECT * FROM files WHERE id=?', (int(b.get('file_id') or 0),)).fetchone()
    if not r:
        raise S.ApiError('File not found', 404)
    full = S.file_full(conn, r)
    if not os.path.isfile(full):
        raise S.ApiError('File is missing on disk', 404)
    with open(full, 'rb') as fh:
        data = base64.b64encode(fh.read()).decode()
    mime = r['mime'] or 'image/jpeg'
    block = {'type': 'document', 'source': {'type': 'base64', 'media_type': mime, 'data': data}} if mime == 'application/pdf' else \
        {'type': 'image', 'source': {'type': 'base64', 'media_type': mime if mime in ('image/jpeg', 'image/png', 'image/gif', 'image/webp') else 'image/jpeg', 'data': data}}
    prompt = ('This is a sheet on which a patient in Iraq wrote his home readings by hand: one row per day; columns: date (التاريخ), blood pressure in the morning (الضغط صباحاً), '
              'blood pressure in the evening (الضغط مساءً), fasting blood sugar (السكر صائماً), blood sugar two hours after a meal (السكر بعد الأكل بساعتين). '
              'The digits can be Arabic-Indic (٠١٢٣٤٥٦٧٨٩). Dates are day/month or day/month/year; today is %s and the readings are recent, never in the future. '
              'Blood pressure is systolic/diastolic; a patient may write 13/8 or 14.5/9 (cmHg): multiply those by 10 (130/80, 145/90). Sugar in mg/dL; values below 35 are mmol/L: multiply by 18. '
              'Copy only what is written. A cell that is empty or cannot be read with confidence: null — never guess. Answer with the answer tool.') % _today()
    num = {'type': ['number', 'null']}
    schema = {'type': 'object', 'properties': {'rows': {'type': 'array', 'items': {'type': 'object', 'properties': {
        'date': {'type': ['string', 'null'], 'description': 'YYYY-MM-DD'}, 'am_sys': num, 'am_dia': num, 'pm_sys': num, 'pm_dia': num, 'fasting': num, 'after_meal': num}, 'required': ['date']}},
        'unclear': {'type': 'array', 'items': {'type': 'string'}, 'description': 'cells that could not be read'}}, 'required': ['rows']}
    return features.ai_tool(m.get('ai_key'), m.get('ai_model_ocr') or m.get('ai_model'), [block, {'type': 'text', 'text': prompt}], schema, 4000)


# ------------------------------------------------------------------ 16. the QR code of a prescription
# The page rx/ (GitHub Pages of this repository) shows the medicines written in the address itself, after «#»: that part of an
# address is never sent to a server. This text is the dictionary of the compression — the same one, letter by letter, is in that
# page; never change it: the codes already printed need it (a new one gets another letter in place of «A»)
RX_URL = 'https://a2heragha.github.io/clinic-programs/rx/#A'
RX_DICT = ('حبة واحدة يوميا مرتين يوميا ثلاث مرات يوميا مرة واحدة يوميا كل 12 ساعة كل 8 ساعات صباحا ومساءا صباحا مساءا ظهرا قبل النوم عند الحاجة اسبوعيا لمدة شهر لمدة اسبوع '
           'على معدة فارغة قبل الاكل بنصف ساعة بعد الاكل قبل الأكل بعد الأكل مع الأكل حبة كبسولة ابرة تحت الجلد ملعقة بخاخ قطرة نصف حبة 1*1 1*2 1*3 1X1 1X2 1X3 '
           'INSULIN UNITS IU/ML SYRUP CREAM DROP SPRAY INHALER VIAL AMP INJ SUPP SACHET CAPSULE TABLET 1000 MG 850 MG 500 MG 400 MG 250 MG 200 MG 160 MG 150 MG 125 MG 100 MG 80 MG 75 MG 60 MG '
           '50 MG 40 MG 30 MG 25 MG 20 MG 12.5 MG 10 MG 5 MG 2.5 MG 1.25 MG MCG XR SR CAP TAB METFORMIN AMLODIPINE BISOPROLOL ATORVASTATIN ROSUVASTATIN ASPIRIN CLOPIDOGREL VALSARTAN LOSARTAN '
           'OMEPRAZOLE ESOMEPRAZOLE PANTOPRAZOLE LEVOTHYROXINE GLIMEPIRIDE GLICLAZIDE EMPAGLIFLOZIN DAPAGLIFLOZIN SITAGLIPTIN VILDAGLIPTIN FUROSEMIDE SPIRONOLACTONE AMOXICILLIN AZITHROMYCIN PARACETAMOL')


def rx_link(b):
    """[clinic, date, follow-up, lines] → the address in the QR code. No name, no number of the patient"""
    lines = [re.sub(r'\s+', ' ', str(x)).strip()[:120] for x in b.get('lines') or [] if str(x).strip()][:20]
    data = '\n'.join([str(b.get('clinic') or '')[:60], S.iso(b.get('date')) or '', S.iso(b.get('follow_up')) or ''] + lines).encode('utf-8')
    z = zlib.compressobj(9, zlib.DEFLATED, -15, 9, zlib.Z_DEFAULT_STRATEGY, RX_DICT.encode('utf-8'))
    return {'url': RX_URL + base64.urlsafe_b64encode(z.compress(data) + z.flush()).decode().rstrip('=')}


# ------------------------------------------------------------------ 20. the monthly report
AR_MONTHS = ['كانون الثاني', 'شباط', 'آذار', 'نيسان', 'أيار', 'حزيران', 'تموز', 'آب', 'أيلول', 'تشرين الأول', 'تشرين الثاني', 'كانون الأول']


def _month(m, n=0):
    y, k = int(m[:4]), int(m[5:7]) - 1 + n
    return '%04d-%02d' % (y + k // 12, k % 12 + 1)


def last_month():
    return _month(_today(), -1)


def month_data(conn, m):
    one = lambda q, *a: conn.execute(q, a).fetchone()
    V = "FROM visits WHERE substr(date,1,7)=? AND COALESCE(legacy,0)=0"
    r = one("SELECT COUNT(*) n, COUNT(DISTINCT patient_id) p, COALESCE(SUM(price),0) t, SUM(fee_type='review') rv, SUM(fee_type='free') fr, COUNT(DISTINCT date) d " + V, m)
    out = {'m': m, 'visits': r['n'], 'patients': r['p'], 'income': r['t'], 'review': r['rv'] or 0, 'free': r['fr'] or 0, 'days': r['d']}
    # new: whose first visit was in that month (the files registered without a visit are not counted)
    out['new'] = one("SELECT COUNT(*) FROM (SELECT patient_id, MIN(date) d FROM visits GROUP BY patient_id) WHERE substr(d,1,7)=?", m)[0]
    dx = {}
    for (t,) in conn.execute("SELECT diagnosis " + V + " AND COALESCE(diagnosis,'')<>''", (m,)):
        for x in {re.sub(r'\s+', ' ', x).strip(' .-•') for x in t.split('\n')}:
            if x:
                k = x.lower()
                dx.setdefault(k, [x, 0])[1] += 1
    out['dx'] = sorted(dx.values(), key=lambda x: (-x[1], x[0]))[:12]
    out['wd'] = [0] * 7                                       # Sunday first
    for d, n in conn.execute("SELECT date, COUNT(*) " + V + " GROUP BY date", (m,)):
        out['wd'][(datetime.date.fromisoformat(d).weekday() + 1) % 7] += n
    out['docs'] = [[r[0], r[1], r[2]] for r in conn.execute("SELECT doctor, COUNT(*), COALESCE(SUM(price),0) " + V + " AND COALESCE(doctor,'')<>'' GROUP BY doctor ORDER BY 2 DESC", (m,))]
    a = one("SELECT COUNT(*) n, SUM(status='noshow') ns FROM appointments WHERE substr(date,1,7)=? AND COALESCE(deleted,0)=0 AND COALESCE(hold,0)=0", m)
    out['appts'], out['noshow'] = a['n'], a['ns'] or 0
    w = {}
    for r in conn.execute('SELECT uid, st, at FROM appt_times WHERE substr(day,1,7)=?', (m,)):
        w.setdefault(r['uid'], {})[r['st']] = r['at']
    ws = [(t['in'] - t['waiting']) / 60000 for t in w.values() if 'in' in t and 'waiting' in t and 0 <= t['in'] - t['waiting'] < 12 * 3600e3]
    out['wait'] = round(sum(ws) / len(ws)) if ws else None
    return out


def months(conn):
    now = _today()[:7]
    return [r[0] for r in conn.execute("SELECT DISTINCT substr(date,1,7) m FROM visits WHERE COALESCE(legacy,0)=0 AND substr(date,1,7)<=? ORDER BY m DESC LIMIT 24", (now,))]


def month_html(conn, m):
    d, p = month_data(conn, m), month_data(conn, _month(m, -1))
    e, meta = html.escape, S.meta(conn)
    n = lambda v: '{:,}'.format(int(round(v or 0)))

    def cmp(a, b):
        if not b:
            return ''
        c = round((a - b) * 100 / b)
        return '<small class="%s">%s%d%% عن الشهر السابق</small>' % ('up' if c > 0 else 'dn' if c < 0 else '', '▲ ' if c > 0 else '▼ ' if c < 0 else '', abs(c))
    box = lambda t, v, x='': '<div class="k"><span>%s</span><b dir="ltr">%s</b>%s</div>' % (t, v, x)
    bars = lambda rows: '<table class="b">%s</table>' % ''.join(
        '<tr><td class="l" dir="auto">%s</td><td class="v"><i style="width:%d%%"></i></td><td class="n">%s</td></tr>' % (e(str(t)), max(2, round(v * 100 / max(x[1] for x in rows))) if v else 0, n(v))
        for t, v in rows) if rows and any(x[1] for x in rows) else '<p class="m">لا يوجد</p>'
    y, k = m[:4], int(m[5:7])
    body = ['<h1>التقرير الشهري — %s %s</h1><p class="m">%s%s · أُعدّ في %s</p>' % (
        AR_MONTHS[k - 1], y, e(meta.get('clinic_name') or ''), ' · ' + e(meta['doctor_name']) if meta.get('doctor_name') else '', datetime.date.today().strftime('%d/%m/%Y')),
        '<div class="ks">', box('الزيارات', n(d['visits']), cmp(d['visits'], p['visits'])), box('مرضى مختلفون', n(d['patients']), cmp(d['patients'], p['patients'])),
        box('مرضى جدد', n(d['new']), cmp(d['new'], p['new'])), box('الدخل (ألف دينار)', n(d['income']), cmp(d['income'], p['income'])),
        box('أيام العمل', n(d['days']), '<small>%s زيارة في اليوم</small>' % (n(d['visits'] / d['days']) if d['days'] else 0)),
        box('مراجعات · مجاني', '%s · %s' % (n(d['review']), n(d['free']))), box('مواعيد · لم يحضر', '%s · %s' % (n(d['appts']), n(d['noshow'])))]
    if d['wait'] is not None:
        body.append(box('معدل الانتظار', '%d د' % d['wait']))
    body += ['</div><h2>أكثر التشخيصات</h2>', bars(d['dx']), '<h2>الزيارات حسب أيام الأسبوع</h2>',
             bars([(x, v) for x, v in zip(['الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'], d['wd']) if v])]
    if len(d['docs']) > 1:
        body += ['<h2>حسب الطبيب</h2><table class="t"><tr><th>الطبيب</th><th>الزيارات</th><th>الدخل (ألف دينار)</th></tr>'] + \
                ['<tr><td>%s</td><td>%s</td><td>%s</td></tr>' % (e(a), n(b), n(c)) for a, b, c in d['docs']] + ['</table>']
    body.append('<p class="m">التقرير أعداد فقط، بلا أسماء مرضى. «جديد» = أول زيارة له كانت في هذا الشهر.</p>')
    return ('<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8"><title>تقرير %s</title><style>@page{size:A4;margin:14mm}'
            'body{font:11pt/1.6 Tahoma,Arial,sans-serif;color:#1b2430;margin:0;direction:rtl;-webkit-print-color-adjust:exact;print-color-adjust:exact}h1{font-size:17pt;margin:0;color:#1d4f8a}'
            'h2{font-size:12.5pt;margin:7mm 0 2mm;color:#1d4f8a;border-bottom:1.5px solid #cfdcec;padding-bottom:1mm}.m{color:#667;font-size:9.5pt;margin:1mm 0}'
            '.ks{display:flex;flex-wrap:wrap;gap:3mm;margin-top:5mm}.k{border:1px solid #d5dfec;border-radius:3mm;padding:2.5mm 4mm;min-width:30mm;flex:1 1 30mm}.k span{display:block;color:#556;font-size:9.5pt}'
            '.k b{font-size:17pt;display:block;text-align:right}.k small{color:#667;font-size:8.5pt}.k .up{color:#177245}.k .dn{color:#a8321d}'
            'table{border-collapse:collapse;width:100%%}.b td{padding:.8mm 1mm}.b .l{width:44%%}.b .v i{display:block;height:3.6mm;background:#3a7fc4;border-radius:1mm}.b .n{width:14mm;text-align:left;font-weight:700}'
            '.t td,.t th{border:1px solid #d5dfec;padding:1.5mm 3mm;text-align:right}</style></head><body>%s</body></html>') % (m, ''.join(body))


def pdf_browser():
    """Edge (every Windows has it) or Chrome: it turns the report into a PDF without opening a window"""
    if os.environ.get('CLINIC_PDF_BROWSER'):
        return os.environ['CLINIC_PDF_BROWSER']
    if os.name != 'nt':
        return None
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')):
        for x in (r'Microsoft\Edge\Application\msedge.exe', r'Google\Chrome\Application\chrome.exe'):
            if base and os.path.isfile(os.path.join(base, x)):
                return os.path.join(base, x)
    return None


def report_dir():
    return os.path.join(S.ROOT, 'reports')


def month_pdf(conn, m, again=False):
    """the report of a month as a PDF in the folder reports, or None where it cannot be made (the phone: printed from the page)"""
    out, exe = os.path.join(report_dir(), 'Report %s.pdf' % m), pdf_browser()
    if os.path.isfile(out) and not again:
        return out
    if not exe:
        return None
    os.makedirs(report_dir(), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='report_')
    try:
        src = os.path.join(tmp, 'report.html')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(month_html(conn, m))
        part = os.path.join(tmp, 'report.pdf')
        subprocess.run([exe, '--headless', '--disable-gpu', '--no-first-run', '--no-pdf-header-footer', '--print-to-pdf-no-header', '--user-data-dir=' + os.path.join(tmp, 'p')]
                       + (['--no-sandbox'] if os.name != 'nt' else []) + ['--print-to-pdf=' + part, 'file:///' + src.replace('\\', '/').lstrip('/')],
                       timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                       creationflags=0x08000000 if os.name == 'nt' else 0)
        if not os.path.isfile(part) or os.path.getsize(part) < 800:
            raise RuntimeError('the browser made no PDF')
        shutil.copyfile(part, out)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def month_notice(conn):
    """the report of last month, until the doctor has opened it on this device"""
    m = last_month()
    if not on(conn, 'monthly') or _local(conn, 'report_seen') == m or m not in months(conn):
        return None
    return {'m': m, 'name': AR_MONTHS[int(m[5:7]) - 1] + ' ' + m[:4]}


# ------------------------------------------------------------------ in the background
def loop():
    time.sleep(90)
    while True:
        try:
            c = connect(S.DB_PATH)
            try:
                old = (datetime.datetime.now() - datetime.timedelta(TRASH_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
                if c.execute('SELECT 1 FROM trash WHERE created_at<?', (old,)).fetchone():
                    with S.WRITE_LOCK:
                        c.execute('DELETE FROM trash WHERE created_at<?', (old,))
                        c.commit()
                test = on(c, 'bktest') and time.time() - (_json(c, 'bk_test', {}).get('t') or 0) > 7 * 86400
                m = last_month()
                if on(c, 'monthly') and pdf_browser() and m in months(c) and not os.path.isfile(os.path.join(report_dir(), 'Report %s.pdf' % m)):
                    month_pdf(c, m)
            finally:
                c.close()
            if test:
                backup_test()
        except Exception as e:
            errlog.log('server', 'The new features, in the background: %s' % e)
        time.sleep(3 * 3600)


def start():
    threading.Thread(target=loop, name='newfeats', daemon=True).start()


# ------------------------------------------------------------------ the pages ask
def get(conn, p0, arg, qs, user):
    if p0 == 'news':
        m = S.meta(conn)
        return {'features': [dict(f, on=1 if m.get(KEYS[i]) == '1' else 0) for i, f in FEATS.items() if here(f)], 'releases': [r for r in NEWS.get('releases') or [] if here(r)], 'bktest': backup_state(conn)}
    if p0 in ('sheets', 'sheet'):
        return sheets.get(conn, p0, arg)
    if p0 == 'trash':
        return trash_list(conn)
    if p0 == 'history' and arg:
        return history(conn, S.follow(conn, 'patients', arg))
    if p0 == 'sec_money':
        return sec_money(conn, S.iso(qs.get('date')) or _today())
    if p0 == 'waits':
        return waits(conn, 31 if user['role'] == 'doctor' else 0) if on(conn, 'waits') else []
    if p0 == 'orders_late':
        return late_patients(conn)
    if p0 == 'vaccines' and arg:
        return [dict(r) for r in conn.execute('SELECT * FROM vaccines WHERE patient_id=? ORDER BY date DESC, rowid DESC', (S.follow(conn, 'patients', arg),))]
    if p0 == 'home' and arg:
        return [dict(r) for r in conn.execute('SELECT * FROM home WHERE patient_id=? ORDER BY date, rowid', (S.follow(conn, 'patients', arg),))]
    if p0 == 'months':
        return {'months': [{'m': m, 'name': AR_MONTHS[int(m[5:7]) - 1] + ' ' + m[:4], 'pdf': os.path.isfile(os.path.join(report_dir(), 'Report %s.pdf' % m))} for m in months(conn)],
                'can_pdf': bool(pdf_browser()), 'folder': report_dir() if pdf_browser() else ''}
    if p0 in ('month_html', 'month_pdf'):
        m = qs.get('m') or ''
        if not re.match(r'^20\d\d-(0[1-9]|1[0-2])$', m):
            raise S.ApiError('Unknown month')
        if p0 == 'month_html':
            return {'html': month_html(conn, m), 'm': m}
        f = month_pdf(conn, m, again=m >= _today()[:7] or bool(qs.get('again')))
        if not f:
            raise S.ApiError('A PDF cannot be made here — use Print and choose «Save as PDF»')
        with open(f, 'rb') as fh:
            return S.Raw(fh.read(), 'application/pdf')
    return None


def write(conn, method, p0, arg, b, user):
    if p0 == 'sheet' and arg:
        return sheets.write(conn, method, S.follow(conn, 'files', arg), b, user)
    if p0 == 'trash':
        if method == 'POST' and arg:
            return trash_back(conn, arg)
        if method == 'DELETE':
            conn.execute('DELETE FROM trash' + (' WHERE id=?' if arg else ''), (arg,) if arg else ())
            return {'ok': True}
    if p0 == 'history' and method == 'POST' and arg:
        return history_back(conn, arg, user)
    if p0 == 'orders' and method == 'POST':
        return add_orders(conn, b, user) if on(conn, 'orders') else {'ids': []}
    if p0 == 'orders' and method == 'PUT':                      # the result came / no longer wanted
        for i in b.get('ids') or []:
            conn.execute('UPDATE orders SET done=? WHERE id=?', ((b.get('done') or 'came') + ' ' + _today(), S.follow(conn, 'orders', int(i))))
        return {'ok': True}
    if p0 == 'vaccine':
        arg = S.follow(conn, 'vaccines', arg) if arg else None
        if method in ('POST', 'PUT'):
            return {'id': save_vaccine(conn, arg, b, user)}
        if method == 'DELETE':
            conn.execute('DELETE FROM vaccines WHERE id=?', (arg,))
            return {'ok': True}
    if p0 == 'home':
        if method == 'POST':
            return save_home(conn, b, user)
        if method == 'DELETE' and b.get('date'):
            conn.execute('DELETE FROM home WHERE patient_id=? AND date=?', (int(b['patient_id']), b['date']))
            return {'ok': True}
    if p0 == 'rx_link' and method == 'POST':
        return rx_link(b)
    if p0 == 'report_seen' and method == 'POST':
        _local(conn, 'report_seen', last_month())
        return {'ok': True}
    return None
