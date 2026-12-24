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
  * a deletion is copied (and wins over a later change of the deleted row).

Not copied this way: appointments (they have their own sync through the Google sheet, by uid), log-ins,
the error log, AI summary cache and the local sync bookkeeping.
"""
import json, sqlite3, time, uuid

# tables whose rows are identified by their number (id), and the columns that point to another of them
ID_TABLES = ['patients', 'visits', 'visit_meds', 'labs', 'files', 'links', 'rx_templates', 'users']
FK = {'visits': {'patient_id': 'patients'}, 'visit_meds': {'visit_id': 'visits'},
      'labs': {'patient_id': 'patients', 'visit_id': 'visits'}, 'files': {'patient_id': 'patients', 'visit_id': 'visits'},
      'links': {'a_id': 'patients', 'b_id': 'patients'}}
# rows referring to a renumbered row that are not copied by this module (kept consistent locally)
LOCAL_REFS = {'patients': [('appointments', 'patient_id'), ('ai_summaries', 'patient_id'), ('sync_clinical', 'patient_id')],
              'visits': [('appointments', 'visit_id')], 'users': [('sessions', 'user_id')]}
SOFT = {('labs', 'visit_id'), ('files', 'visit_id')}      # when that row is deleted, the row stays without it
CACHES = ('ai_summaries', 'sync_clinical')                # kept only to save work: made again when needed
UNIQUE = {'users': ['name']}                              # tables that refuse two equal rows
# tables whose rows nothing points to, and the columns by which one of their rows is known (compare)
LEAVES = {'visit_meds': ['visit_id', 'seq', 'line'], 'labs': ['patient_id', 'date', 'code', 'value', 'text', 'created_at']}
# tables identified by a natural key (the same on every device)
KEY_TABLES = {'lab_tests': ['code'], 'drugs': ['line'], 'diagnoses': ['name'], 'vocab': ['kind', 'name'], 'meta': ['k']}
SKIP_COLS = {'drugs': {'id'}, 'diagnoses': {'id'}}       # local numbers of suggestion lists are not copied
PUSH_MAX = 400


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
        conn.execute('CREATE TRIGGER ol_%s_d AFTER DELETE ON %s WHEN %s BEGIN INSERT INTO oplog(tbl,k,op,old,t) '
                     "VALUES('%s', %s, 'd', %s, %s); END" % (t, t, w_old, t, key('OLD'), js('OLD'), stamp))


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


def id_max(conn, synced_only=False):
    """highest row number per table. synced_only: leave out this device's new rows not sent yet (the floor for the script)"""
    have, out = _tables(conn), {}
    for t in ID_TABLES:
        if t not in have:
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
    out = []
    for r in conn.execute('SELECT * FROM oplog WHERE lid<=? ORDER BY lid LIMIT ?', (upto if upto is not None else 1 << 62, limit)).fetchall():
        new = json.loads(r['new']) if r['new'] else None
        old = json.loads(r['old']) if r['old'] else None
        t, op, k = r['tbl'], r['op'], r['k']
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
            out.append({'lid': r['lid'], 'tbl': t, 'k': k, 'op': 'd', 'data': None})
    return _merge(out) if merge else out


def _merge(ops):
    """a row saved many times while somebody types in it is sent once: an update takes in the earlier update of the same
    row (at the later place, so whatever it points to comes before it), or goes into the row's own insert"""
    last = {}                                             # (table, key) → the row's latest change in the list
    gone = set()
    for i, o in enumerate(ops):
        key = (o['tbl'], o['k'])
        if o['op'] == 'n':
            continue
        j = last.get(key)
        if o['op'] == 'u' and j is not None:
            p = ops[j]
            if p['op'] == 'u':
                o['data'] = dict(p['data'], **o['data'])
                gone.add(j)
            elif p['op'] == 'i' and not (set(o['data']) & set(FK.get(o['tbl'], ()))):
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
    r = call('ops_push', timeout=180, batch=batch, device=device, floor=floor, idt=ID_TABLES, fk=FK,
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
                if seq and o['data']:
                    conn.executemany('INSERT OR REPLACE INTO sync_mine(tbl,k,col,seq) VALUES(?,?,?,?)',
                                     [(o['tbl'], k, c, seq) for c in o['data']])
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
    waiting = conn.execute('SELECT 1 FROM sync_batch').fetchone() is not None      # sent, the answer not received: not judged
    known = lambda o: o.get('dev') == device and (waiting or any(a <= int(o.get('seq') or 0) <= b for a, b in mine))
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
                n += _apply_all(conn, ops, last, set_cursor, log)
                conn.commit()
            except sqlite3.IntegrityError as e:
                # one change does not fit this device's data (it points to a row deleted here): the others must not
                # wait for it for ever — each one on its own, the odd one is left out and written to the error log
                conn.rollback()
                if log:
                    log('sync', 'a set of %d changes did not fit together (%s): applied one by one' % (len(ops), e))
                for i, o in enumerate(ops):
                    try:
                        n += _apply_all(conn, [o], int(o.get('seq') or 0) if i + 1 < len(ops) else last, set_cursor, log)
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


def _apply_all(conn, ops, last, set_cursor, log):
    n = 0
    conn.execute('UPDATE sync_ctl SET v=1')               # (begins the transaction; the triggers rest)
    conn.execute('PRAGMA defer_foreign_keys=ON')
    try:
        _make_room(conn, ops)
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
    return n


def _make_room(conn, ops):
    """numbers named in the coming changes that this device's own new rows (not sent yet) use too: ours move aside, all at
    once (they get their final numbers from the server when they are sent). Also the numbers the coming rows only point to:
    a result written elsewhere for patient 22, deleted here meanwhile, must not land in the file of the new patient who
    got the free number 22 on this device"""
    come = {}
    for o in ops:
        if o['tbl'] in ID_TABLES:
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


def apply(conn, o, log=None):
    t, k, op, data = o['tbl'], str(o['k']), o['op'], o.get('data')
    if t not in _tables(conn):
        return False
    if isinstance(data, str):
        data = json.loads(data) if data else None
    cols = set(_cols(conn, t))
    if t in ID_TABLES and _own_insert(conn, t, k):
        # a new row of this device has the same number as the incoming one: ours moves aside (it gets its final number
        # from the script when it is sent)
        renumber(conn, t, {}, {int(k)})
    where, args = _where(t, k)
    ex = conn.execute('SELECT * FROM %s WHERE %s' % (t, where), args).fetchone()
    if op == 'd':
        if ex:
            conn.execute('DELETE FROM %s WHERE %s' % (t, where), args)
            conn.execute('DELETE FROM oplog WHERE tbl=? AND k=?', (t, k))     # our changes of a deleted row are void
            return True
        return False
    if not data:
        return False
    d = {c: v for c, v in data.items() if c in cols and not (t in SKIP_COLS and c in SKIP_COLS[t])}
    if op == 'i' and not ex:
        if t in ID_TABLES:
            d['id'] = int(k)
        if t in FK:                                              # its patient / visit was deleted here meanwhile
            for c, pt in FK[t].items():
                if d.get(c) is not None and not conn.execute('SELECT 1 FROM %s WHERE id=?' % pt, (d[c],)).fetchone():
                    if (t, c) in SOFT:
                        d[c] = None
                    else:
                        return False
        if t in UNIQUE:                                          # the same row written on two devices: the lower number stays, everywhere
            u = UNIQUE[t]
            r = conn.execute('SELECT id FROM %s WHERE %s' % (t, ' AND '.join('%s IS ?' % c for c in u)), [d.get(c) for c in u]).fetchone()
            if r and r[0] < int(k):
                return False
            if r:
                conn.execute('DELETE FROM oplog WHERE tbl=? AND k=?', (t, str(r[0])))
                conn.execute('DELETE FROM %s WHERE id=?' % t, (r[0],))
        conn.execute('INSERT OR REPLACE INTO %s(%s) VALUES(%s)' % (t, ','.join(d), ','.join('?' * len(d))), list(d.values()))
        return True
    if not ex:
        if t in KEY_TABLES:                                      # an update of a list item this device never had
            conn.execute('INSERT OR REPLACE INTO %s(%s) VALUES(%s)' % (t, ','.join(d), ','.join('?' * len(d))), list(d.values()))
            return True
        return False
    mine = _pending_cols(conn, t, k)
    if '*deleted*' in mine:
        return False
    seq = int(o.get('seq') or 0)
    mine |= {r[0] for r in conn.execute('SELECT col FROM sync_mine WHERE tbl=? AND k=? AND seq>?', (t, k, seq))}
    earlier = {r[0] for r in conn.execute('SELECT col FROM sync_mine WHERE tbl=? AND k=? AND seq<=?', (t, k, seq))}
    keep = {}
    for c in list(d):
        if c in earlier and c not in mine and ex[c] != d[c] and log:
            log('conflict', '%s %s: "%s" changed on two devices — the other device\'s "%s" replaced "%s" written here'
                % (t, k, c, _short(d[c]), _short(ex[c])))
        if c in mine and ex[c] != d[c]:
            keep[c] = d.pop(c)
            if log:
                log('conflict', '%s %s: "%s" changed on two devices — kept "%s" (this device), the other device wrote "%s"'
                    % (t, k, c, _short(ex[c]), _short(keep[c])))
        elif ex[c] == d[c]:
            d.pop(c)
    if 'id' in d:
        d.pop('id')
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
        cols = (['id'] if r['tbl'] == t else []) + kids.get(r['tbl'], [])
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
    n = max(conn.execute('SELECT COALESCE(MAX(n),0) FROM renumbered').fetchone()[0] + 1, now)
    conn.executemany('INSERT INTO renumbered(n, tbl, old, new) VALUES(?,?,?,?)', [(n, t, a, b) for a, b in pairs.items()])


def last_renumbering(conn):
    """the mark of the newest change of numbers: a page is told it with its data and sends it back with the numbers it uses"""
    try:
        return conn.execute('SELECT COALESCE(MAX(n),0) FROM renumbered').fetchone()[0]
    except sqlite3.Error:
        return 0


def number_now(conn, t, i, since):
    """the number that the row called `i` has now. since: the mark the page had when it learned this number — a number can
    belong to another row (another device's) now, so only what happened after that is followed"""
    try:
        for _ in range(50):
            r = conn.execute('SELECT n, new FROM renumbered WHERE tbl=? AND old=? AND n>? ORDER BY n LIMIT 1', (t, i, since)).fetchone()
            if not r:
                break
            since, i = r[0], r[1]
    except sqlite3.Error:
        pass
    return i


# ------------------------------------------------------------------ once: the numbers compared with the change list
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
    for o in ops:
        t = o['tbl']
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
            for t in ID_TABLES:
                if not born[t]:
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
    if log:
        log('sync', 'numbers compared with the change list (%d changes): %s' % (len(ops), ' · '.join(
            '%s: %d put back, %d only here, %d only in the list' % ((t,) + tuple(n)) for t, n in out.items()) or 'the same'))
    return out
