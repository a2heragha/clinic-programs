# -*- coding: utf-8 -*-
"""
Two (or more) clinic PCs and the phone app working at the same time, each on its own copy, with or without internet.

Every change made on a device is written by SQLite triggers into the table `oplog` (the row as it is now, and as it was).
About every 20 seconds the device
  1. sends its changes to the online script (ops_push): the script numbers them (one order for every device) and
     gives a new number to a new row whose number another device has already used (the device renumbers its row);
  2. fetches the changes of the other devices (ops_pull) and applies them.

Rules when the changes of two devices meet
  * a new patient / visit / lab / file / medicine line from any device is simply added — nothing is overwritten;
  * a changed field is copied to the other devices; different fields of the same row merge;
  * the same field changed on two devices before either of them received the other's change: the change that
    reached the script last is kept everywhere, the other value is written to the error log (src 'conflict');
  * a deletion is copied (and wins over a later change of the deleted row) — but what somebody wrote meanwhile on another
    device, and the one who deleted had not received, is not lost with it: that device writes it again as new rows
    (in the other file, when the patient's two files were made one).

Not copied this way: appointments (they have their own sync through the Google sheet, by uid), log-ins,
the error log, AI summary cache and the local sync bookkeeping.
"""
import json, random, sqlite3, time, uuid

# tables whose rows are identified by their number (id), and the columns that point to another of them
ID_TABLES = ['patients', 'visits', 'visit_meds', 'labs', 'files', 'links', 'rx_templates', 'users', 'trash', 'history', 'orders', 'vaccines', 'home']
FK = {'visits': {'patient_id': 'patients'}, 'visit_meds': {'visit_id': 'visits'},
      'labs': {'patient_id': 'patients', 'visit_id': 'visits'}, 'files': {'patient_id': 'patients', 'visit_id': 'visits'},
      'links': {'a_id': 'patients', 'b_id': 'patients'},
      'history': {'patient_id': 'patients', 'visit_id': 'visits'}, 'orders': {'patient_id': 'patients', 'visit_id': 'visits'},
      'vaccines': {'patient_id': 'patients'}, 'home': {'patient_id': 'patients'}}
# tables whose rows get their number on the device that writes them, once for ever: a long random one (new_id). The server's
# function gives the numbers of the first eight tables only; so a new table needs nothing new there
OWN = {'trash', 'history', 'orders', 'vaccines', 'home'}
# rows referring to a renumbered row that are not copied by this module (kept consistent locally)
LOCAL_REFS = {'patients': [('appointments', 'patient_id'), ('ai_summaries', 'patient_id'), ('sync_clinical', 'patient_id')],
              'visits': [('appointments', 'visit_id'), ('to_tidy', 'visit_id')], 'users': [('sessions', 'user_id')]}
SOFT = {('labs', 'visit_id'), ('files', 'visit_id'), ('history', 'visit_id'), ('orders', 'visit_id')}      # when that row is deleted, the row stays without it
CACHES = ('ai_summaries', 'sync_clinical')                # kept only to save work: made again when needed
UNIQUE = {'users': ['name']}                              # tables that refuse two equal rows
# what counts as written, in a row deleted with its patient or visit on another device (None: the row itself; not named: nothing)
WRITTEN = {'visits': ['complaint', 'exam', 'diagnosis', 'plan', 'imaging', 'notes', 'onc', 'referral', 'bp_sys', 'bp_dia', 'hr', 'rr', 'spo2',
                      'temp', 'weight', 'height', 'rbs', 'waist', 'follow_up', 'ai_chat', 'ai_plan'],
           'patients': ['smoking', 'alcohol', 'chronic', 'allergies', 'long_meds', 'past_history', 'personal_note', 'onc'],
           'visit_meds': None, 'labs': None, 'files': None, 'links': None, 'vaccines': None, 'home': None}
# tables whose rows nothing points to, and the columns by which one of their rows is known (compare)
LEAVES = {'visit_meds': ['visit_id', 'seq', 'line'], 'labs': ['patient_id', 'date', 'code', 'value', 'text', 'created_at']}
# tables identified by a natural key (the same on every device)
KEY_TABLES = {'lab_tests': ['code'], 'drugs': ['line'], 'diagnoses': ['name'], 'vocab': ['kind', 'name'], 'meta': ['k'], 'appt_times': ['uid', 'st']}
# tables that came with a later version: a device that is updated after the others has passed over their rows in the list — they
# are fetched from it once (compare). Another table added one day goes here too, and COMPARE gets the next number
LATE = ['trash', 'history', 'orders', 'vaccines', 'home', 'appt_times']
COMPARE = '2'
SKIP_COLS = {'drugs': {'id'}, 'diagnoses': {'id'}}       # local numbers of suggestion lists are not copied
PUSH_MAX = 400
PARENTS = [t for t in ID_TABLES if any(pt == t and (ct, c) not in SOFT for ct, m in FK.items() for c, pt in m.items())]      # rows that take others with them


def _cols(conn, t):
    return [r[1] for r in conn.execute('PRAGMA table_info(%s)' % t)]


def _tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def install(conn, meta_keys=()):
    """bookkeeping tables + triggers (made again at every start, so new columns are included)"""
    conn.execute('CREATE TABLE IF NOT EXISTS oplog (lid INTEGER PRIMARY KEY, tbl TEXT NOT NULL, k TEXT NOT NULL, op TEXT NOT NULL, '
                 'new TEXT, old TEXT, t INTEGER)')
    conn.execute('CREATE TABLE IF NOT EXISTS sync_ctl (v INTEGER NOT NULL)')
    # a sent batch whose answer did not arrive (no internet / time-out): sent again with the same number, so the script
    # answers it from its memory instead of adding the same new rows a second time
    conn.execute('CREATE TABLE IF NOT EXISTS sync_batch (batch TEXT NOT NULL, last INTEGER NOT NULL, lids TEXT)')
    # old → new number of this device's rows renumbered by the sync: an open page still sending the old number follows it
    # (n: the moment, in ms, always growing; the rows that changed together have the same one)
    conn.execute('DROP TABLE IF EXISTS renum')
    conn.execute('CREATE TABLE IF NOT EXISTS renumbered (n INTEGER NOT NULL, tbl TEXT NOT NULL, old INTEGER NOT NULL, new INTEGER NOT NULL, '
                 'PRIMARY KEY (tbl, old, n))')
    # rows that belong to a row which is not here (its patient was deleted): kept aside, because a change that comes later can
    # move them to another one (two files of a patient were made one on another device)
    conn.execute('CREATE TABLE IF NOT EXISTS orphans (tbl TEXT NOT NULL, k TEXT NOT NULL, data TEXT, at INTEGER, PRIMARY KEY (tbl, k))')
    conn.execute('CREATE TABLE IF NOT EXISTS softrefs (tbl TEXT NOT NULL, k TEXT NOT NULL, col TEXT NOT NULL, val INTEGER, PRIMARY KEY (tbl, k, col))')
    # the place in the change list of the last thing written by this device in a row (a deletion made elsewhere before that
    # was received does not take it along) · two files of a patient made one here: which went into which
    conn.execute('CREATE TABLE IF NOT EXISTS wrote (tbl TEXT NOT NULL, k INTEGER NOT NULL, seq INTEGER, t INTEGER, PRIMARY KEY (tbl, k))')
    conn.execute('CREATE TABLE IF NOT EXISTS put_into (old INTEGER PRIMARY KEY, new INTEGER)')
    conn.execute("DELETE FROM wrote WHERE t < CAST((julianday('now') - 2440587.5 - 30) * 86400000 AS INTEGER)")
    conn.execute("DELETE FROM orphans WHERE at < CAST((julianday('now') - 2440587.5 - 60) * 86400000 AS INTEGER)")
    conn.execute("DELETE FROM renumbered WHERE n < CAST((julianday('now') - 2440587.5 - 7) * 86400000 AS INTEGER)")
    # the place in the change list of this device's own latest value of a field: an older change of another device
    # that arrives later must not overwrite it
    conn.execute('CREATE TABLE IF NOT EXISTS sync_mine (tbl TEXT, k TEXT, col TEXT, seq INTEGER, PRIMARY KEY (tbl, k, col))')
    if not conn.execute('SELECT 1 FROM sync_ctl').fetchone():
        conn.execute('INSERT INTO sync_ctl VALUES(0)')
    conn.execute('UPDATE sync_ctl SET v=0')
    have = _tables(conn)
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'ol\\_%' ESCAPE '\\'").fetchall():
        conn.execute('DROP TRIGGER IF EXISTS %s' % name)
    when = '(SELECT v FROM sync_ctl) = 0'
    for t in ID_TABLES + list(KEY_TABLES):
        if t not in have:
            continue
        cols = _cols(conn, t)
        js = lambda R: 'json_object(%s)' % ', '.join("'%s', %s.%s" % (c, R, c) for c in cols)
        if t in KEY_TABLES:
            kc = KEY_TABLES[t]
            key = lambda R: ('%s.%s' % (R, kc[0])) if len(kc) == 1 else 'json_array(%s)' % ', '.join('%s.%s' % (R, c) for c in kc)
        else:
            key = lambda R: 'CAST(%s.id AS TEXT)' % R
        w = when
        if t == 'meta':
            keys = "'" + "','".join(k.replace("'", "''") for k in meta_keys) + "'" if meta_keys else "''"
            w_new, w_old = '%s AND NEW.k IN (%s)' % (when, keys), '%s AND OLD.k IN (%s)' % (when, keys)
        else:
            w_new = w_old = w
        stamp = "CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)"
        conn.execute('CREATE TRIGGER ol_%s_i AFTER INSERT ON %s WHEN %s BEGIN INSERT INTO oplog(tbl,k,op,new,t) '
                     "VALUES('%s', %s, 'i', %s, %s); END" % (t, t, w_new, t, key('NEW'), js('NEW'), stamp))
        conn.execute('CREATE TRIGGER ol_%s_u AFTER UPDATE ON %s WHEN %s BEGIN INSERT INTO oplog(tbl,k,op,new,old,t) '
                     "VALUES('%s', %s, 'u', %s, %s, %s); END" % (t, t, w_new, t, key('NEW'), js('NEW'), js('OLD'), stamp))
        # with the deletion of a patient or a visit goes how far the change list was known here, and the file he was put into
        knew = 'NULL' if t not in PARENTS else "json_object('_at', (SELECT CAST(v AS INTEGER) FROM meta WHERE k='ops_cursor')%s)" % (
            ", '_into', (SELECT new FROM put_into WHERE old=OLD.id)" if t == 'patients' else '')
        conn.execute('CREATE TRIGGER ol_%s_d AFTER DELETE ON %s WHEN %s BEGIN INSERT INTO oplog(tbl,k,op,new,old,t) '
                     "VALUES('%s', %s, 'd', %s, %s, %s); %sEND" % (t, t, w_old, t, key('OLD'), knew, js('OLD'), stamp,
                                                                  'DELETE FROM put_into WHERE old=OLD.id; ' if t == 'patients' else ''))


def put_into(conn, old, new):
    """two files of a patient are made one: `old` is about to be deleted. The other devices are told with its deletion, so that
    what they write in it meanwhile goes into the other file; the pages open on it here go on in the other one"""
    if 'put_into' in _tables(conn):                              # (not there: one device, no exchange)
        conn.execute('INSERT OR REPLACE INTO put_into(old, new) VALUES(?,?)', (old, new))
        _tell_pages(conn, {('patients', old): new})


def dedupe(conn):
    """(also the same sugar typed in the vitals and among the results)
    remove the copies made by a batch that was sent twice (before 2026-12-10 an unanswered batch was sent again as
    a new one): the same medicine line twice in one visit, the same lab result twice. The newest copy is kept — it is
    the one the device that wrote the line has too. Deleted the normal way, so every device deletes the same rows."""
    n = 0
    have = _tables(conn)
    if 'visit_meds' in have:
        n += conn.execute('DELETE FROM visit_meds WHERE id NOT IN (SELECT MAX(id) FROM visit_meds GROUP BY visit_id, line)').rowcount
    if 'labs' in have:
        n += conn.execute('DELETE FROM labs WHERE id NOT IN (SELECT MAX(id) FROM labs GROUP BY patient_id, date, code, '
                          "COALESCE(value, ''), COALESCE(text, ''))").rowcount
    return n


def pending(conn):
    try:
        return conn.execute('SELECT COUNT(*) FROM oplog').fetchone()[0]
    except sqlite3.Error:
        return 0


def new_id():
    """the number of a new row of the tables OWN (it fits a page's numbers: below 2^53)"""
    return random.SystemRandom().getrandbits(49) + (1 << 49)


def id_max(conn, synced_only=False):
    """highest row number per table. synced_only: leave out this device's new rows not sent yet (the floor for the script)"""
    have, out = _tables(conn), {}
    for t in ID_TABLES:
        if t not in have or t in OWN:
            continue
        q = 'SELECT COALESCE(MAX(id),0) FROM %s' % t
        if synced_only:
            q += " WHERE id NOT IN (SELECT CAST(k AS INTEGER) FROM oplog WHERE tbl='%s' AND op='i')" % t
        out[t] = conn.execute(q).fetchone()[0]
    return out


# ------------------------------------------------------------------ sending
def _diff(new, old):
    return {c: v for c, v in new.items() if old.get(c) != v}


def outgoing(conn, limit=PUSH_MAX, upto=None, merge=True):
    """the waiting changes, ready to send: [{lid, tbl, k, op, data}] — an update carries only the changed columns.
    upto: only the changes up to this number (a batch sent again must be exactly the same one)"""
    out, fresh = [], set()
    for r in conn.execute('SELECT * FROM oplog WHERE lid<=? ORDER BY lid LIMIT ?', (upto if upto is not None else 1 << 62, limit)).fetchall():
        new = json.loads(r['new']) if r['new'] else None
        old = json.loads(r['old']) if r['old'] else None
        t, op, k = r['tbl'], r['op'], r['k']
        if t in OWN:                                          # it points to a new patient or visit whose number is not final yet: in the
            if new and any((pt, str(new.get(c))) in fresh for c, pt in FK.get(t, {}).items()):      # next batch, after the answer (renumber)
                break
        elif op == 'i' and t in ID_TABLES:
            fresh.add((t, k))
        if op == 'u':
            if t in KEY_TABLES and old is not None:
                ok = _key_of(t, old)
                if ok != k:                                   # the key itself changed: old row gone, new row made
                    out.append({'lid': r['lid'], 'tbl': t, 'k': ok, 'op': 'd', 'data': None})
                    out.append({'lid': r['lid'], 'tbl': t, 'k': k, 'op': 'i', 'data': _strip(t, new)})
                    continue
            d = _strip(t, _diff(new, old or {}))
            if not d:
                out.append({'lid': r['lid'], 'tbl': t, 'k': k, 'op': 'n', 'data': None})     # nothing really changed
                continue
            out.append({'lid': r['lid'], 'tbl': t, 'k': k, 'op': 'u', 'data': d})
        elif op == 'i':
            out.append({'lid': r['lid'], 'tbl': t, 'k': k, 'op': 'i', 'data': _strip(t, new)})
        else:
            d = {c: v for c, v in (new or {}).items() if v is not None}
            if d.get('_into') and _own_insert(conn, t, str(d['_into'])):
                d.pop('_into')                                # (a file the others do not know yet: its number can still change)
            out.append({'lid': r['lid'], 'tbl': t, 'k': k, 'op': 'd', 'data': d or None})
    return _merge(out) if merge else out


def _merge(ops):
    """a row saved many times while somebody types in it is sent once: an update takes in the earlier update of the same
    row (at the later place, so whatever it points to comes before it), or goes into the row's own insert. A change that
    puts the row in another file stays where it is: what comes after it can be the deletion of the first file"""
    last = {}                                             # (table, key) → the row's latest change in the list
    gone = set()
    for i, o in enumerate(ops):
        key = (o['tbl'], o['k'])
        if o['op'] == 'n':
            continue
        j = last.get(key)
        if o['op'] == 'u' and j is not None:
            p, fk = ops[j], set(FK.get(o['tbl'], ()))
            if p['op'] == 'u' and not set(p['data']) & fk:
                o['data'] = dict(p['data'], **o['data'])
                gone.add(j)
            elif p['op'] in ('i', 'u') and not set(o['data']) & fk:
                p['data'] = dict(p['data'], **o['data'])
                o['op'], o['data'] = 'n', None            # (stays in the list as «nothing to send»: its number counts)
                continue
        last[key] = i
    return [o for i, o in enumerate(ops) if i not in gone]


def _strip(t, d):
    s = SKIP_COLS.get(t)
    return {c: v for c, v in d.items() if c not in s} if s else d


def _key_of(t, row):
    kc = KEY_TABLES[t]
    return str(row.get(kc[0])) if len(kc) == 1 else json.dumps([row.get(c) for c in kc], ensure_ascii=False, separators=(',', ':'))


def _ranges(conn):
    """[[from, to], …]: places in the change list of what this database itself has sent and not met again yet"""
    r = conn.execute("SELECT v FROM meta WHERE k='ops_mine'").fetchone()
    try:
        return [[int(a), int(b)] for a, b in json.loads(r[0])] if r and r[0] else []
    except (ValueError, TypeError):
        return []


def _save_ranges(conn, rs):
    conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('ops_mine', ?)", (json.dumps(rs),))


def push(conn, call, write_lock, device):
    """send the waiting changes. Returns the number sent."""
    with write_lock:
        prev = conn.execute('SELECT batch, last, lids FROM sync_batch').fetchone()
        ops = None
        if prev:                                            # the same changes as the unanswered try, nothing more
            for merge in (True, False):                     # (a try made before changes were joined together: as it was)
                ops = outgoing(conn, upto=prev[1], merge=merge)
                if json.dumps(sorted({o['lid'] for o in ops})) == (prev[2] or ''):
                    break
            else:
                prev, ops = None, None                      # those changes are no longer all waiting: a new batch
        if ops is None:
            ops = outgoing(conn)
        floor = id_max(conn, synced_only=True)
        if ops and not prev:
            lids = sorted({o['lid'] for o in ops})
            prev = (uuid.uuid4().hex, lids[-1], json.dumps(lids))
            conn.execute('DELETE FROM sync_batch')
            conn.execute('INSERT INTO sync_batch(batch, last, lids) VALUES(?,?,?)', prev)
            conn.commit()
    if not ops:
        if prev:
            with write_lock:
                conn.execute('DELETE FROM sync_batch')
                conn.commit()
        return 0
    batch = prev[0]
    sent = [o for o in ops if o['op'] != 'n']
    r = call('ops_push', timeout=180, batch=batch, device=device, floor=floor, idt=[t for t in ID_TABLES if t not in OWN], fk=FK,
             ops=[{'tbl': o['tbl'], 'k': o['k'], 'op': o['op'], 'data': o['data']} for o in sent]) if sent else {'remap': []}
    last = max(o['lid'] for o in ops)
    with write_lock:
        _ctl(conn, 1)
        try:
            conn.execute('PRAGMA defer_foreign_keys=ON')
            conn.execute('DELETE FROM oplog WHERE lid<=?', (last,))
            conn.execute('DELETE FROM sync_batch')
            seq = int(r.get('from') or 0)
            if sent and seq:
                rs, end = _ranges(conn), int(r.get('last') or seq + len(sent) - 1)
                if rs and rs[-1][1] + 1 == seq:
                    rs[-1][1] = end
                else:
                    rs.append([seq, end])
                _save_ranges(conn, rs)
            remap = {(m['tbl'], str(m['old'])): str(m['new']) for m in r.get('remap') or []}
            for o in sent:                                  # remember where our values stand in the change list
                k = remap.get((o['tbl'], o['k']), o['k'])
                if seq and o['data'] and o['op'] != 'd':
                    conn.executemany('INSERT OR REPLACE INTO sync_mine(tbl,k,col,seq) VALUES(?,?,?,?)',
                                     [(o['tbl'], k, c, seq) for c in o['data']])
                    if _written(o['tbl'], o['data']) or _moved(o):
                        conn.execute('INSERT OR REPLACE INTO wrote(tbl,k,seq,t) VALUES(?,?,?,?)', (o['tbl'], int(k), seq, int(time.time() * 1000)))
                seq += 1
            by = {}                                         # another device used that number first: ours gets the new one
            for m in r.get('remap') or []:                  # (a number used twice in the list — a line removed and written
                by.setdefault(m['tbl'], {})[int(m['old'])] = int(m['new'])      # again — stands for its last use)
            for t, pairs in by.items():
                renumber(conn, t, pairs)
        finally:
            _ctl(conn, 0)
        conn.commit()
    return len(sent)


# ------------------------------------------------------------------ receiving
def pull(conn, call, write_lock, device, get_cursor, set_cursor, log=None):
    """fetch and apply the changes of the other devices. Returns the number applied.

    What this device sent itself comes back in the list and is passed over — but only what this very database sent. After
    the data were fetched again (a damaged file, an older backup put back, the program installed anew) the device's own
    changes since then are missing here like anyone else's: they used to be passed over too, and were never seen again on
    this device"""
    n = 0
    mine = _ranges(conn)
    if conn.execute('SELECT 1 FROM sync_batch').fetchone() and pending(conn):
        return 0                                          # sent, the answer not received: it is asked for again first (push)
    known = lambda o: o.get('dev') == device and any(a <= int(o.get('seq') or 0) <= b for a, b in mine)
    for _ in range(20):                                   # up to 20 × 1000 changes per round
        since = get_cursor()
        r = call('ops_pull', timeout=180, since=since, device=device)
        ops = [o for o in r.get('ops') or [] if not known(o)]
        again = sum(1 for o in ops if o.get('dev') == device)
        last = int(r.get('last') or since)
        if again and log:
            log('sync', '%d changes of this device were missing in its data (an older copy was put back): added again' % again)
        if not ops and last == since:                     # nothing new: nothing to write
            break
        with write_lock:
            try:
                n += _apply_all(conn, ops, last, set_cursor, log, since)
                conn.commit()
            except sqlite3.IntegrityError as e:
                # one change does not fit this device's data (it points to a row deleted here): the others must not
                # wait for it for ever — each one on its own, the odd one is left out and written to the error log
                conn.rollback()
                if log:
                    log('sync', 'a set of %d changes did not fit together (%s): applied one by one' % (len(ops), e))
                for i, o in enumerate(ops):
                    try:
                        n += _apply_all(conn, [o], int(o.get('seq') or 0) if i + 1 < len(ops) else last, set_cursor, log, since)
                        conn.commit()
                    except sqlite3.IntegrityError as e2:
                        conn.rollback()
                        if log:
                            log('sync', 'change %s %s %s left out: %s' % (o.get('seq'), o.get('tbl'), o.get('k'), e2))
                set_cursor(conn, last)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            if again:                                     # its appointments too (their own exchange, cloudsync.py)
                conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('appts_all', '1')")
            if any(b <= last for a, b in mine):
                mine = [x for x in mine if x[1] > last]
                _save_ranges(conn, mine)
            conn.commit()
        if not r.get('more'):
            break
    return n


def _apply_all(conn, ops, last, set_cursor, log, since=0):
    n, kept = 0, []
    conn.execute('UPDATE sync_ctl SET v=1')               # (begins the transaction; the triggers rest)
    conn.execute('PRAGMA defer_foreign_keys=ON')
    try:
        _make_room(conn, ops)
        kept = _written_meanwhile(conn, ops, since)
        for o in ops:
            conn.execute('SAVEPOINT one')
            try:
                if apply(conn, o, log):
                    n += 1
                conn.execute('RELEASE one')
            except sqlite3.Error as e:
                conn.execute('ROLLBACK TO one')
                conn.execute('RELEASE one')
                if log:
                    log('sync', 'change %s %s %s not applied: %s' % (o.get('seq'), o.get('tbl'), o.get('k'), e))
        if last > 0:
            set_cursor(conn, last)
            conn.execute('DELETE FROM sync_mine WHERE seq<=?', (last,))      # every older change is applied now
    finally:
        _ctl(conn, 0)
    if kept:
        gone = lambda t, i: not conn.execute('SELECT 1 FROM %s WHERE id=?' % t, (i,)).fetchone()
        top, new = {}, {}
        for x in kept:                                    # (all looked up before the first is written: the numbers of deleted rows are free again)
            x['lost'] = [(t, r) for t, r in x['tree'] if gone(t, r['id'])] if gone(x['t'], x['k']) else []
            for t, r in x['tree']:
                top[t] = max(top.get(t, 0), r['id'], _top(conn, t))
        for x in kept:                                    # (the triggers work again: ordinary new rows of this device)
            if x['lost']:
                _write_again(conn, x, top, new, gone, log)
        _tell_pages(conn, new)
    return n


def _make_room(conn, ops):
    """numbers named in the coming changes that this device's own new rows (not sent yet) use too: ours move aside, all at
    once (they get their final numbers from the server when they are sent). Also the numbers the coming rows only point to:
    a result written elsewhere for patient 22, deleted here meanwhile, must not land in the file of the new patient who
    got the free number 22 on this device"""
    come = {}
    for o in ops:
        if o['tbl'] in ID_TABLES and o['tbl'] not in OWN:
            come.setdefault(o['tbl'], set()).add(int(o['k']))
        d = o.get('data')
        d = json.loads(d) if isinstance(d, str) and d else d
        for c, pt in FK.get(o['tbl'], {}).items():
            if d and d.get(c) is not None:
                come.setdefault(pt, set()).add(int(d[c]))
    for t, ks in come.items():
        hit = ks & {int(r[0]) for r in conn.execute("SELECT DISTINCT k FROM oplog WHERE tbl=? AND op='i'", (t,))}
        if hit:
            renumber(conn, t, {}, hit, max(ks))


def _ctl(conn, v):
    conn.execute('UPDATE sync_ctl SET v=?', (v,))


def _pending_cols(conn, t, k):
    """columns of this row changed here and not sent yet (they win over an incoming change)"""
    cols = set()
    for r in conn.execute('SELECT op, new, old FROM oplog WHERE tbl=? AND k=?', (t, k)):
        if r['op'] == 'i':
            cols |= set(json.loads(r['new']))
        elif r['op'] == 'u':
            cols |= set(_diff(json.loads(r['new']), json.loads(r['old'] or '{}')))
        else:
            cols.add('*deleted*')
    return cols


def _own_insert(conn, t, k):
    return conn.execute("SELECT 1 FROM oplog WHERE tbl=? AND k=? AND op='i'", (t, k)).fetchone() is not None


def _where(t, k):
    if t in KEY_TABLES:
        kc = KEY_TABLES[t]
        vals = [k] if len(kc) == 1 else json.loads(k)
        return ' AND '.join('%s IS ?' % c for c in kc), vals
    return 'id=?', [int(k)]


# A row is here only while the rows it belongs to are here. When it arrives after its patient was deleted, or its patient goes,
# it is kept aside (orphans); it comes back when a later change gives it a patient who is here — so that the order in which
# the changes reach a device makes no difference
def _here(conn, t, i):
    """is the row that the others call `i` here? (a new row of this device can have the same number, until it is sent)"""
    return conn.execute('SELECT 1 FROM %s WHERE id=?' % t, (int(i),)).fetchone() is not None and not _own_insert(conn, t, str(i))


def _alive(conn, t, d):
    return all(d.get(c) is None or _here(conn, pt, d[c]) for c, pt in FK.get(t, {}).items() if (t, c) not in SOFT)


def _soften(conn, t, k, d):
    """a column that can stay empty points to a row that is not here: empty, and remembered in case that row comes back"""
    for c, pt in FK.get(t, {}).items():
        if (t, c) in SOFT and c in d:
            conn.execute('DELETE FROM softrefs WHERE tbl=? AND k=? AND col=?', (t, str(k), c))
            if d[c] is not None and not _here(conn, pt, d[c]):
                conn.execute('INSERT INTO softrefs(tbl, k, col, val) VALUES(?,?,?,?)', (t, str(k), c, d[c]))
                d[c] = None


def _aside(conn, t, k, d):
    for r in conn.execute('SELECT col, val FROM softrefs WHERE tbl=? AND k=?', (t, str(k))).fetchall():
        if d.get(r['col']) is None:                              # (emptied here, because that row went first)
            d = dict(d, **{r['col']: r['val']})
    conn.execute('INSERT OR REPLACE INTO orphans(tbl, k, data, at) VALUES(?,?,?,?)', (t, str(k), json.dumps(d, ensure_ascii=False), int(time.time() * 1000)))


def _void(conn, t, k):
    """this device's changes of a row that is gone are not sent — but the deletion of another row that had this number before is"""
    conn.execute("DELETE FROM oplog WHERE tbl=? AND k=? AND lid >= COALESCE((SELECT MAX(lid) FROM oplog WHERE tbl=? AND k=? AND op='i'), 0)", (t, str(k), t, str(k)))


def _take_out(conn, t, k):
    """before a row goes: the rows that go with it are kept aside. (Those of this device that nobody has seen yet go for good,
    and are not sent any more)"""
    soft = []
    for ct, m in FK.items():
        for c, pt in m.items():
            if pt == t and (ct, c) in SOFT:
                conn.execute('INSERT OR REPLACE INTO softrefs(tbl, k, col, val) SELECT ?, id, ?, ? FROM %s WHERE %s=?' % (ct, c), (ct, c, int(k), int(k)))
                soft.append((ct, c))
            elif pt == t:
                for r in conn.execute('SELECT * FROM %s WHERE %s=?' % (ct, c), (int(k),)).fetchall():
                    _take_out(conn, ct, r['id'])
                    if _own_insert(conn, ct, str(r['id'])):
                        _void(conn, ct, r['id'])
                    else:                                        # (what was changed in it here is still sent: it can come back)
                        _aside(conn, ct, r['id'], dict(r))
    for ct, c in soft:
        conn.execute('UPDATE %s SET %s=NULL WHERE %s=?' % (ct, c, c), (int(k),))
    conn.execute('DELETE FROM softrefs WHERE EXISTS (SELECT 1 FROM orphans o WHERE o.tbl=softrefs.tbl AND o.k=softrefs.k)')      # (it is written there)


def _with_it(conn, t, k, back):
    """what was kept aside and belongs to row k. back: that row itself was aside, and is here again — they come back with it.
    Otherwise it is a new row that happens to have the number of one deleted before: nothing of that one is its own"""
    for ct, m in FK.items():
        for c, pt in m.items():
            if pt != t:
                continue
            if (ct, c) in SOFT:
                for r in conn.execute('SELECT k FROM softrefs WHERE tbl=? AND col=? AND val=?', (ct, c, int(k))).fetchall() if back else ():
                    conn.execute('UPDATE %s SET %s=? WHERE id=? AND %s IS NULL' % (ct, c, c), (int(k), int(r['k'])))
                conn.execute('DELETE FROM softrefs WHERE tbl=? AND col=? AND val=?', (ct, c, int(k)))
                continue
            for r in conn.execute("SELECT k, data FROM orphans WHERE tbl=? AND json_extract(data, '$.%s')=?" % c, (ct, int(k))).fetchall():
                if not back:
                    conn.execute('DELETE FROM orphans WHERE tbl=? AND k=?', (ct, r['k']))
                elif _alive(conn, ct, json.loads(r['data'])):
                    _put(conn, ct, r['k'], json.loads(r['data']), True)


def _put(conn, t, k, d, back=False):
    if t not in OWN and _own_insert(conn, t, str(k)):            # a new row of this device has that number for the time being
        renumber(conn, t, {}, {int(k)})
    d = dict(d, id=int(k))
    if t in UNIQUE:                                              # the same row written on two devices: the lower number stays, everywhere
        u = UNIQUE[t]
        r = conn.execute('SELECT id FROM %s WHERE %s' % (t, ' AND '.join('%s IS ?' % c for c in u)), [d.get(c) for c in u]).fetchone()
        if r and r[0] < int(k) and not _own_insert(conn, t, str(r[0])):
            conn.execute('DELETE FROM orphans WHERE tbl=? AND k=?', (t, str(k)))
            return False
        if r and r[0] != int(k):
            _void(conn, t, r[0])
            conn.execute('DELETE FROM %s WHERE id=?' % t, (r[0],))
    _soften(conn, t, k, d)
    have = set(_cols(conn, t))
    d = {c: v for c, v in d.items() if c in have}
    conn.execute('INSERT OR REPLACE INTO %s(%s) VALUES(%s)' % (t, ','.join(d), ','.join('?' * len(d))), list(d.values()))
    conn.execute('DELETE FROM orphans WHERE tbl=? AND k=?', (t, str(k)))
    _with_it(conn, t, k, back)
    return True


# ------------------------------------------------------------------ a deletion elsewhere, and something written here meanwhile
def _written(t, d):
    """is there anything somebody wrote in this row (or in this change of it)?"""
    if t not in WRITTEN:
        return False
    return WRITTEN[t] is None or any(str(d.get(c) if d.get(c) is not None else '').strip() not in ('', 'null', '[]', '{}') for c in WRITTEN[t])


def _moved(o):
    """this change puts the row in another file (two files of a patient were made one here)"""
    return o['op'] == 'u' and any(o['data'].get(c) is not None for c in FK.get(o['tbl'], {}) if (o['tbl'], c) not in SOFT)


def _tree(conn, t, k):
    """the row and everything that goes with it: [(table, row, column that points to its parent)], parents first"""
    r = conn.execute('SELECT * FROM %s WHERE id=?' % t, (int(k),)).fetchone()
    out, seen = [(t, dict(r))], {(t, int(k))}
    for pt, row in out:                                          # (grows while it is read)
        for ct, m in FK.items():
            for c, x in m.items():
                if x == pt and (ct, c) not in SOFT:
                    for r in conn.execute('SELECT * FROM %s WHERE %s=?' % (ct, c), (row['id'],)).fetchall():
                        if (ct, r['id']) not in seen:
                            seen.add((ct, r['id']))
                            out.append((ct, dict(r)))
    return out


def _written_meanwhile(conn, ops, since):
    """patients and visits deleted on another device while something was being written in them here, that the one who deleted
    had not received: a copy of them, as they are now"""
    out, done, knew = [], set(), {}
    data = lambda o: (json.loads(o['data']) if isinstance(o.get('data'), str) and o['data'] else o.get('data')) or {}
    for o in ops:                                                # how far the list was known to the one who deleted it
        if o['op'] == 'd' and o['tbl'] in PARENTS:               # (the program before 24/12/2026 does not tell it)
            x, at = (o['tbl'], int(o['k'])), data(o).get('_at')
            knew[x] = min(knew.get(x, 1 << 60), since if at is None else int(at))
    for o in sorted((o for o in ops if o['op'] == 'd' and o['tbl'] in PARENTS), key=lambda o: PARENTS.index(o['tbl'])):
        t, k = o['tbl'], int(o['k'])
        if (t, k) in done or not _here(conn, t, k):
            continue
        tree, at = _tree(conn, t, k), {}
        for x, r in tree:                                        # (a visit deleted first, and then its patient: the earlier of the two)
            at[(x, r['id'])] = min([knew.get((x, r['id']), 1 << 60)] + [at[(pt, r[c])] for c, pt in FK.get(x, {}).items() if (pt, r.get(c)) in at])
        done |= set(at)
        mine = {(x, r['id']) for x, r in tree if _written(x, r) and (
            conn.execute('SELECT 1 FROM wrote WHERE tbl=? AND k=? AND seq>?', (x, r['id'], at[(x, r['id'])])).fetchone() or
            any(_written(x, json.loads(p['new'])) for p in conn.execute("SELECT new FROM oplog WHERE tbl=? AND k=? AND op='i'", (x, str(r['id'])))) or
            any(_written(x, y) or _moved({'tbl': x, 'op': 'u', 'data': y}) for y in (_diff(json.loads(p['new']), json.loads(p['old'] or '{}')) for p in
                conn.execute("SELECT new, old FROM oplog WHERE tbl=? AND k=? AND op='u'", (x, str(r['id']))))))}
        if not mine:
            continue
        soft, refs, ids = [], [], {}
        for x, r in tree:
            ids.setdefault(x, []).append(r['id'])
        for x, ks in ids.items():
            q = ','.join(map(str, ks))
            for ct, c in SOFT:
                if FK[ct][c] == x:
                    soft += [(ct, c, r[0], x, r[1]) for r in conn.execute('SELECT id, %s FROM %s WHERE %s IN (%s)' % (c, ct, c, q))]
            for lt, c in LOCAL_REFS.get(x, []):
                if lt == 'appointments':
                    refs += [(lt, c, r[0], x, r[1]) for r in conn.execute('SELECT id, %s FROM %s WHERE %s IN (%s)' % (c, lt, c, q))]
        # (not what somebody else, who did not delete the whole, took out of it at the same time: lines of medicines written anew)
        by = {p.get('dev') for p in ops if p['op'] == 'd' and (p['tbl'], str(p['k'])) == (t, str(k))}
        other = {(p['tbl'], int(p['k'])) for p in ops if p['op'] == 'd' and p['tbl'] in FK and p.get('dev') not in by}
        for x, r in reversed(tree):                              # (but what was written here stays, and what it belongs to)
            if (x, r['id']) in mine or (x, r['id']) not in other:
                other -= {(x, r['id'])} | {(pt, r[c]) for c, pt in FK.get(x, {}).items() if (x, c) not in SOFT}
        out.append({'t': t, 'k': k, 'into': data(o).get('_into'), 'tree': [x for x in tree if (x[0], x[1]['id']) not in other],
                    'mine': mine, 'soft': soft, 'refs': refs})
    return out


def _write_again(conn, x, top, new, gone, log):
    t, k, tree, lost = x['t'], x['k'], x['tree'], x['lost']
    if x['into'] and _here(conn, t, x['into']):                  # his two files were made one: into the other file, only what is this device's
        new[(t, k)] = int(x['into'])
        want = set(x['mine'])
        for ct, r in reversed(lost):                             # … with the visit that a line belongs to
            if (ct, r['id']) in want:
                want |= {(pt, r[c]) for c, pt in FK.get(ct, {}).items() if (ct, c) not in SOFT and r.get(c) is not None}
        own = lambda ct, r: (ct, r['id']) in want or any((pt, r[c]) in want and (pt, r[c]) != (t, k) for c, pt in FK.get(ct, {}).items()
                                                         if (ct, c) not in SOFT and r.get(c) is not None)
        lost = [(ct, r) for ct, r in lost if (ct, r['id']) != (t, k) and own(ct, r)]
        if (t, k) in x['mine']:                                  # and what was written about him, where the other file has nothing
            a, b = tree[0][1], conn.execute('SELECT * FROM %s WHERE id=?' % t, (x['into'],)).fetchone()
            f = {c: a[c] for c in WRITTEN.get(t) or () if a.get(c) not in (None, '') and b[c] in (None, '')}
            if f:
                conn.execute('UPDATE %s SET %s WHERE id=?' % (t, ', '.join('%s=?' % c for c in f)), list(f.values()) + [int(x['into'])])
    for ct, r in lost:
        if (ct, r['id']) in new:
            continue
        r, ok = dict(r), True
        for c, pt in FK.get(ct, {}).items():
            if r.get(c) is None:
                continue
            if (pt, r[c]) in new:
                r[c] = new[(pt, r[c])]
            elif gone(pt, r[c]):
                if (ct, c) not in SOFT:
                    ok = False
                r[c] = None
        two = [r[c] for c in FK.get(ct, {}) if (ct, c) not in SOFT]
        if not ok or len(two) > 1 and len(set(two)) < len(two) and len(set(FK[ct].values())) == 1:       # (a link of a patient with himself)
            continue
        old, r['id'] = r['id'], new_id() if ct in OWN else top[ct] + 1
        if conn.execute('INSERT OR IGNORE INTO %s(%s) VALUES(%s)' % (ct, ','.join(r), ','.join('?' * len(r))), list(r.values())).rowcount:
            new[(ct, old)] = top[ct] = r['id']                   # (the number it had goes with it: for the pages open on the other devices)
            conn.execute("UPDATE oplog SET new=json_set(new, '$._was', ?) WHERE lid=(SELECT MAX(lid) FROM oplog) AND tbl=? AND k=? AND op='i'", (old, ct, str(r['id'])))
    for ct, c, i, pt, o in x['soft']:                            # rows that are still here and pointed to them
        if (pt, o) in new:
            conn.execute('UPDATE %s SET %s=? WHERE id=? AND %s IS NULL' % (ct, c, c), (new[(pt, o)], i))
    now = int(time.time() * 1000)
    for lt, c, i, pt, o in x['refs']:
        if (pt, o) in new:
            conn.execute('UPDATE %s SET %s=?, updated_at=? WHERE id=? AND (%s IS NULL OR %s=?)' % (lt, c, c, c), (new[(pt, o)], now, i, o))
    if log:
        log('sync', '%s %d was deleted on another device while something was being written in it here: what was written is kept (%s)'
            % (t, k, ', '.join('%s %d' % (ct, new[(ct, r['id'])]) for ct, r in lost if (ct, r['id']) in new)[:200]))


def _tell_pages(conn, new):
    """{(table, old number): number}: the pages that are open go on with these rows"""
    n = max(conn.execute('SELECT COALESCE(MAX(n),0) FROM renumbered').fetchone()[0] + 1, int(time.time() * 1000))
    conn.executemany('INSERT OR REPLACE INTO renumbered(n, tbl, old, new) VALUES(?,?,?,?)', [(n, t, a, b) for (t, a), b in new.items() if a != b])


def apply(conn, o, log=None):
    t, k, op, data = o['tbl'], str(o['k']), o['op'], o.get('data')
    if t not in _tables(conn):
        return False
    if isinstance(data, str):
        data = json.loads(data) if data else None
    cols = set(_cols(conn, t))
    if t in ID_TABLES and t not in OWN and _own_insert(conn, t, k):
        # a new row of this device has the same number as the incoming one: ours moves aside (it gets its final number
        # from the script when it is sent)
        renumber(conn, t, {}, {int(k)})
    where, args = _where(t, k)
    ex = conn.execute('SELECT * FROM %s WHERE %s' % (t, where), args).fetchone()
    if op == 'd':
        if t in ID_TABLES:
            conn.execute('DELETE FROM orphans WHERE tbl=? AND k=?', (t, k))
            conn.execute('DELETE FROM softrefs WHERE tbl=? AND k=?', (t, k))
        if ex:
            into = (data or {}).get('_into')
            if into and _here(conn, t, into):                    # two files of a patient were made one: an open page goes on in it
                _tell_pages(conn, {(t, int(k)): int(into)})
                for lt, c in LOCAL_REFS.get(t, []):
                    if lt == 'appointments':
                        conn.execute('UPDATE appointments SET %s=?, updated_at=? WHERE %s=?' % (c, c), (int(into), int(time.time() * 1000), int(k)))
            if t in ID_TABLES:
                _take_out(conn, t, k)
            conn.execute('DELETE FROM %s WHERE %s' % (t, where), args)
            _void(conn, t, k)
            return True
        return False
    if not data:
        return False
    d = {c: v for c, v in data.items() if c in cols and not (t in SKIP_COLS and c in SKIP_COLS[t])}
    if op == 'i' and not ex:
        if t in ID_TABLES:
            d['id'] = int(k)
            if not _alive(conn, t, d):                           # its patient / visit was deleted here meanwhile
                _aside(conn, t, k, d)
                return False
        if t in ID_TABLES:
            if not _put(conn, t, k, d):
                return False
            if data.get('_was') and not _here(conn, t, data['_was']):        # written again after a deletion (_write_again)
                _tell_pages(conn, {(t, int(data['_was'])): int(k)})
        else:
            conn.execute('INSERT OR REPLACE INTO %s(%s) VALUES(%s)' % (t, ','.join(d), ','.join('?' * len(d))), list(d.values()))
        return True
    seq = int(o.get('seq') or 0)
    if not ex and t in ID_TABLES:
        r = conn.execute('SELECT data FROM orphans WHERE tbl=? AND k=?', (t, k)).fetchone()
        if not r:
            return False
        mine = _pending_cols(conn, t, k) | {r[0] for r in conn.execute('SELECT col FROM sync_mine WHERE tbl=? AND k=? AND seq>?', (t, k, seq))}
        d = dict(json.loads(r['data']), **{c: v for c, v in d.items() if c not in mine})     # kept aside: does it belong to a row that is here now?
        if not _alive(conn, t, d):
            _aside(conn, t, k, d)
            return False
        return _put(conn, t, k, d, True)
    if not ex:
        if t in KEY_TABLES:                                      # an update of a list item this device never had
            conn.execute('INSERT OR REPLACE INTO %s(%s) VALUES(%s)' % (t, ','.join(d), ','.join('?' * len(d))), list(d.values()))
            return True
        return False
    mine = _pending_cols(conn, t, k)
    if '*deleted*' in mine:
        return False
    mine |= {r[0] for r in conn.execute('SELECT col FROM sync_mine WHERE tbl=? AND k=? AND seq>?', (t, k, seq))}
    earlier = {r[0] for r in conn.execute('SELECT col FROM sync_mine WHERE tbl=? AND k=? AND seq<=?', (t, k, seq))}
    keep = {}
    for c in list(d):
        tell = log and c not in ('updated_at', 'uses', 'seen')
        if c in earlier and c not in mine and ex[c] != d[c] and tell:
            log('conflict', '%s %s: "%s" changed on two devices — the other device\'s "%s" replaced "%s" written here'
                % (t, k, c, _short(d[c]), _short(ex[c])))
        if c in mine and ex[c] != d[c]:
            keep[c] = d.pop(c)
            if tell:
                log('conflict', '%s %s: "%s" changed on two devices — kept "%s" (this device), the other device wrote "%s"'
                    % (t, k, c, _short(ex[c]), _short(keep[c])))
        elif ex[c] == d[c]:
            d.pop(c)
    if 'id' in d:
        d.pop('id')
    if t in ID_TABLES and set(d) & set(FK.get(t, ())):
        _soften(conn, t, k, d)
        if not _alive(conn, t, d):                               # moved to a patient who was deleted here: it goes too
            _take_out(conn, t, k)
            _aside(conn, t, k, dict(dict(ex), **d))
            conn.execute('DELETE FROM %s WHERE id=?' % t, (int(k),))
            return True
    if not d:
        return False
    conn.execute('UPDATE %s SET %s WHERE %s' % (t, ', '.join('%s=?' % c for c in d), where), list(d.values()) + args)
    return True


def _short(v):
    s = '' if v is None else str(v)
    return s if len(s) <= 80 else s[:77] + '…'


# ------------------------------------------------------------------ new numbers for this device's rows (theirs were taken)
def _top(conn, t):
    """the highest number in use here: by the rows, and by the waiting changes (of rows deleted since)"""
    return max(id_max(conn).get(t, 0), conn.execute('SELECT COALESCE(MAX(CAST(k AS INTEGER)),0) FROM oplog WHERE tbl=?', (t,)).fetchone()[0])


def renumber(conn, t, given, aside=(), above=0):
    """rows of this device get other numbers, all at the same moment. One after the other went wrong: with
    «97 → 98, 98 → 99» the first row was moved again as if it were the second, and from then on a number did not mean
    the same row on this device and on the others.
    given: {old: new}, the server's answer for rows just sent · aside: numbers whose new rows, not sent yet, must leave them
    (to numbers higher than any in use, and than `above`)"""
    given = {int(o): int(n) for o, n in dict(given).items() if int(o) != int(n)}
    # when each number was taken by a new row that waits to be sent. SQLite gives the number of a deleted last row again: an
    # earlier change waiting under the same number is about that older row, which keeps it
    born = {int(r[0]): r[1] for r in conn.execute("SELECT k, MIN(lid) FROM oplog WHERE tbl=? AND op='i' GROUP BY k", (t,))}
    aside = set(int(k) for k in aside) | {n for n in given.values() if n not in given and n in born}
    if not given and not aside:
        return
    top = max([_top(conn, t), above] + list(given) + list(given.values()) + list(aside))
    pairs = dict(given)
    for k in sorted(aside):
        top += 1
        pairs[k] = top
    conn.execute('CREATE TEMP TABLE IF NOT EXISTS mv (old INTEGER PRIMARY KEY, new INTEGER)')
    conn.execute('DELETE FROM temp.mv')
    conn.executemany('INSERT INTO temp.mv VALUES(?,?)', list(pairs.items()))
    now = int(time.time() * 1000)
    # through negative numbers: every number is free before another row takes it
    conn.execute('UPDATE %s SET id=-id WHERE id IN (SELECT old FROM temp.mv)' % t)
    conn.execute('UPDATE %s SET id=(SELECT new FROM temp.mv WHERE old=-id) WHERE id<0' % t)
    kids = {ct: [c for c, pt in m.items() if pt == t] for ct, m in FK.items()}
    for ct, cs in kids.items():
        for c in cs:                                       # (through negative numbers too: a table can refuse two equal rows)
            conn.execute('UPDATE %s SET %s=-(SELECT new FROM temp.mv WHERE old=%s) WHERE %s IN (SELECT old FROM temp.mv)' % (ct, c, c, c))
            conn.execute('UPDATE %s SET %s=-%s WHERE %s<0' % (ct, c, c, c))
    for lt, c in LOCAL_REFS.get(t, []):
        try:
            if lt == 'appointments':
                conn.execute('UPDATE appointments SET %s=(SELECT new FROM temp.mv WHERE old=%s), updated_at=? '
                             'WHERE %s IN (SELECT old FROM temp.mv)' % (c, c, c), (now,))
            elif lt in CACHES:
                conn.execute('DELETE FROM %s WHERE %s IN (SELECT old FROM temp.mv UNION SELECT new FROM temp.mv)' % (lt, c))
            else:
                conn.execute('UPDATE %s SET %s=(SELECT new FROM temp.mv WHERE old=%s) WHERE %s IN (SELECT old FROM temp.mv)' % (lt, c, c, c))
        except sqlite3.Error:
            pass
    # the changes that wait to be sent: of the rows themselves, and of what points to them
    tbls = [t] + [ct for ct, cs in kids.items() if cs]
    for r in conn.execute('SELECT lid, tbl, k, new, old FROM oplog WHERE tbl IN (%s)' % ','.join('?' * len(tbls)), tbls).fetchall():
        mine = lambda n: n in given or (n in aside and r['lid'] >= born.get(n, 0))
        k, js, ch = r['k'], [], False
        cols = (['id', '_into'] if r['tbl'] == t else []) + kids.get(r['tbl'], [])
        for x in (r['new'], r['old']):
            d = json.loads(x) if x else None
            for c in cols if d else ():
                if mine(d.get(c)):
                    d[c], ch = pairs[d[c]], True
            js.append(json.dumps(d, ensure_ascii=False) if d else x)
        if r['tbl'] == t and k.isdigit() and mine(int(k)):
            k, ch = str(pairs[int(k)]), True
        if ch:
            conn.execute('UPDATE oplog SET k=?, new=?, old=? WHERE lid=?', (k, js[0], js[1], r['lid']))
    for tb, k, c, v in conn.execute('SELECT tbl, k, col, val FROM softrefs').fetchall():      # (rows of this device that lost their visit)
        if tb == t and int(k) in pairs:
            conn.execute('DELETE FROM softrefs WHERE tbl=? AND k=? AND col=?', (tb, k, c))
            conn.execute('INSERT OR REPLACE INTO softrefs(tbl, k, col, val) VALUES(?,?,?,?)', (tb, str(-pairs[int(k)]), c, v))
    conn.execute("UPDATE OR REPLACE softrefs SET k=substr(k, 2) WHERE k LIKE '-%'")
    n = max(conn.execute('SELECT COALESCE(MAX(n),0) FROM renumbered').fetchone()[0] + 1, now)
    conn.executemany('INSERT INTO renumbered(n, tbl, old, new) VALUES(?,?,?,?)', [(n, t, a, b) for a, b in pairs.items()])


def last_renumbering(conn):
    """the mark of the newest change of numbers: a page is told it with its data and sends it back with the numbers it uses"""
    try:
        return conn.execute('SELECT COALESCE(MAX(n),0) FROM renumbered').fetchone()[0]
    except sqlite3.Error:
        return 0


def number_now(conn, t, i, since, born=None):
    """the number that the row called `i` has now. since: the mark the page had when it learned this number — a number can
    belong to another row (another device's) now, so only what happened after that is followed.
    born: when that row was made (created_at), as the page knows it. It is the surest sign: the answer is that row or none (-1)"""
    is_it = lambda x: (conn.execute('SELECT created_at FROM %s WHERE id=?' % t, (x,)).fetchone() or [None])[0] == born
    now, n = i, since
    try:
        for _ in range(50):
            r = conn.execute('SELECT n, new FROM renumbered WHERE tbl=? AND old=? AND n>? ORDER BY n LIMIT 1', (t, now, n)).fetchone()
            if not r:
                break
            n, now = r[0], r[1]
        if not born or is_it(now):
            return now
        todo, seen = [(since, i)], set()                         # every row that number has led to
        while todo:
            x = todo.pop(0)
            if x not in seen:
                seen.add(x)
                if is_it(x[1]):
                    return x[1]
                todo += [(r[0], r[1]) for r in conn.execute('SELECT n, new FROM renumbered WHERE tbl=? AND old=? AND n>? ORDER BY n', (t, x[1], x[0]))]
        return -1
    except sqlite3.Error:                                        # (one device: no numbers ever change)
        return now if not born or is_it(now) else -1


# ------------------------------------------------------------------ once: the numbers compared with the change list
def _put_late(conn, state, lists):
    """the rows of the tables that this device's program did not know when they came"""
    n, have = 0, _tables(conn)
    for t in LATE:
        if t not in have:
            continue
        cols = set(_cols(conn, t))
        if t in lists:
            for d in lists[t].values():
                d = {c: v for c, v in (d or {}).items() if c in cols}
                if d and all(c in d for c in KEY_TABLES[t]):
                    n += conn.execute('INSERT OR IGNORE INTO %s(%s) VALUES(%s)' % (t, ','.join(d), ','.join('?' * len(d))), list(d.values())).rowcount
            continue
        here = {r[0] for r in conn.execute('SELECT id FROM %s' % t)}
        for k, d in sorted(state[t].items()):
            if d and k not in here and _alive(conn, t, d):
                n += bool(_put(conn, t, k, d))
    return n


def compare(conn, call, write_lock, cursor, log=None):
    """Until 24/12/2026 rows could stay under another number here than on the other devices (see renumber): a line removed
    here then stayed there. Everything ever sent is in the server's list, so the rows nothing points to (LEAVES) are put
    back under the numbers they have there; the rows themselves are not touched, and the other tables are only counted.
    Returns {table: [put back, found only here, found only in the list]}, or None when this device is in the middle of
    something (asked again later)"""
    ops, since = [], 0
    while True:
        r = call('ops_pull', timeout=180, since=since)
        ops += r.get('ops') or []
        if not r.get('more') or not r.get('ops'):
            break
        since = int(r['last'])
    if not ops:
        return {}
    state, born = {t: {} for t in ID_TABLES}, {t: set() for t in ID_TABLES}         # the rows as every device should have them
    lists = {t: {} for t in LATE if t in KEY_TABLES}
    for o in ops:
        t = o['tbl']
        if t in lists:
            d = json.loads(o['data']) if isinstance(o.get('data'), str) and o['data'] else o.get('data')
            lists[t][o['k']] = None if o['op'] == 'd' else dict(lists[t].get(o['k']) or {}, **(d or {}))
        if t not in state:
            continue
        k, d = int(o['k']), o.get('data')
        d = json.loads(d) if isinstance(d, str) and d else d
        if o['op'] == 'i':
            state[t][k] = dict(d or {})
            born[t].add(k)
        elif o['op'] == 'd':
            state[t][k] = None
        elif state[t].get(k, 1) is not None:
            state[t][k] = dict(state[t].get(k) or {}, **(d or {}))
    for t in ID_TABLES:                                    # a row goes with the row it belongs to (those come first in ID_TABLES)
        for k, r in state[t].items():
            for c, pt in FK.get(t, {}).items() if r else ():
                if r.get(c) is not None and state[pt].get(int(r[c]), 1) is None:
                    if (t, c) not in SOFT:
                        state[t][k] = None
                        break
                    r[c] = None
        for u in [UNIQUE[t]] if t in UNIQUE else ():       # the same row written on two devices: the lower number stayed
            seen = set()
            for k in sorted(k for k, r in state[t].items() if r):
                q = tuple(state[t][k].get(c) for c in u)
                if q in seen:
                    state[t][k] = None
                seen.add(q)
    out, num = {}, lambda v: float(v) if isinstance(v, (int, float)) else (v or '')
    with write_lock:
        if pending(conn) or conn.execute('SELECT 1 FROM sync_batch').fetchone() or int(cursor()) != int(ops[-1].get('seq') or 0):
            return None
        conn.execute('UPDATE sync_ctl SET v=1')
        conn.execute('PRAGMA defer_foreign_keys=ON')
        try:
            put = _put_late(conn, state, lists)
            if put and log:
                log('sync', '%d rows of the newer tables fetched from the change list' % put)
            for t in ID_TABLES:
                if not born[t] or t in OWN:                # (their numbers never change)
                    continue
                cols = LEAVES.get(t) or ['created_at']     # (the time a row was made does not change)
                there = {k: tuple(num(r.get(c)) for c in cols) for k, r in state[t].items() if r is not None and k in born[t]}
                if cols == ['created_at'] and 'created_at' not in _cols(conn, t):
                    cols, there = [], {k: () for k in there}
                here = {r['id']: tuple(num(r[c]) for c in cols) for r in conn.execute('SELECT * FROM %s WHERE id>=?' % t, (min(born[t]),))}
                want, have, pairs = {}, {}, {}
                for k, q in there.items():
                    if here.get(k) != q:
                        want.setdefault(q, []).append(k)
                for k, q in here.items():
                    if there.get(k) != q:
                        have.setdefault(q, []).append(k)
                if t in LEAVES:
                    for q, ks in have.items():
                        pairs.update(zip(sorted(ks), sorted(want.get(q, []))))
                    while True:                            # its place is taken by a row that is not known: both stay as they are
                        bad = [k for k, n in pairs.items() if n in here and n not in pairs]
                        if not bad:
                            break
                        for k in bad:
                            del pairs[k]
                    renumber(conn, t, pairs)
                n = [len(pairs), sum(map(len, have.values())) - len(pairs), sum(map(len, want.values())) - len(pairs)]
                if any(n):
                    out[t] = n
            conn.execute('UPDATE sync_ctl SET v=0')
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    if out and log:
        log('numbers', 'compared with the change list (%d changes): %s' % (len(ops), ' · '.join(
            '%s: %d put back, %d only here, %d only in the list' % ((t,) + tuple(n)) for t, n in out.items())))
    return out
