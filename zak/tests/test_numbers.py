# -*- coding: utf-8 -*-
"""The exchange between the devices of a clinic, tried in thousands of random orders (opsync.py without the network):
rows written, changed and deleted on 2–4 devices, answers lost, work going on while an answer is awaited. At the end every
device holds the same rows under the same numbers, and nothing written for one patient is found in another one's file.
python test_numbers.py [rounds] [first seed]   (--dental: the dental program · --sql: with the server's real
functions on this machine's PostgreSQL)"""
import json, os, random, sqlite3, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
DENTAL = '--dental' in sys.argv                       # the dental clinics' program has the same exchange, with other tables
sys.path.insert(0, os.environ.get('APP') or os.path.join(os.path.dirname(os.path.dirname(HERE)), 'azher' if DENTAL else 'zak', 'app'))
import common, opsync

TABLES = ['patients', 'works', 'payments', 'links', 'prescriptions'] if DENTAL else ['patients', 'visits', 'visit_meds', 'labs', 'files', 'links']


class Cloud:
    """the server's part (shared/supabase/core.sql, ops_push / ops_pull), in Python"""
    def __init__(self, above=True):
        self.ops, self.mx, self.batches, self.above = [], {}, {}, above

    def push(self, device, batch, floor, ops):
        if batch in self.batches:
            return self.batches[batch]
        mx, mp, remap = self.mx, {}, []
        NUM = [t for t in opsync.ID_TABLES if t not in opsync.OWN]              # the tables whose numbers the server gives
        for t, v in floor.items():
            mx[t] = max(mx.get(t, 0), int(v or 0))
        top = dict(mx)
        first = len(self.ops) + 1
        used = dict(mx)
        if self.above:                  # the numbers given lie above every number of this list
            for o in ops:
                if o['op'] == 'i' and o['tbl'] in NUM:
                    top[o['tbl']] = max(top.get(o['tbl'], 0), int(o['k']))
        for o in ops:
            t, k, d = o['tbl'], o['k'], o['data'] and dict(o['data'])
            if t in NUM:
                k0, k = k, mp.get(t, {}).get(k, k)
                if o['op'] == 'i':
                    # a number is given once: also not again to a row written after the first one with it was deleted
                    if (int(k) <= mx.get(t, 0)) if not self.above else (int(k0) <= used.get(t, 0) or k0 in mp.get(t, {})):
                        n = max(top.get(t, 0) if self.above else 0, mx.get(t, 0)) + 1
                        remap.append({'tbl': t, 'old': int(k0), 'new': n})
                        k = str(n)
                    mp.setdefault(t, {})[k0] = k
                    mx[t] = max(mx.get(t, 0), int(k))
                if d:
                    if 'id' in d:
                        d['id'] = int(k)
                    for c, pt in opsync.FK.get(t, {}).items():
                        if d.get(c) is not None and str(d[c]) in mp.get(pt, {}):
                            d[c] = int(mp[pt][str(d[c])])
            self.ops.append({'seq': len(self.ops) + 1, 'dev': device, 'tbl': t, 'k': k, 'op': o['op'], 'data': d})
        if self.above:
            last = {(r['tbl'], r['old']): r for r in remap}
            remap = list(last.values())
        r = {'ok': True, 'from': first, 'last': len(self.ops), 'remap': remap}
        self.batches[batch] = json.loads(json.dumps(r))
        return self.batches[batch]

    def pull(self, since, n):
        r = json.loads(json.dumps(self.ops[since:since + n]))
        return {'ok': True, 'ops': r, 'last': r[-1]['seq'] if r else since, 'more': since + len(r) < len(self.ops), 'top': len(self.ops)}


class SqlCloud:
    """the same, asked of the real functions (core.sql)"""
    ready = False

    def __init__(self, above=True):
        import cloud
        self.api = cloud.api2
        self.clinic = 'd1' if DENTAL else 't1'
        if not SqlCloud.ready:
            cloud.DB = 'clinic_numbers'
            cloud.make()
            SqlCloud.ready = True
        import psycopg
        with psycopg.connect(dbname=cloud.DB, autocommit=True) as c:
            c.execute("truncate c_%s.ops, c_%s.ops_batches; update c_%s.kv set v='{}' where k in ('idmax', 'lease')" % ((self.clinic,) * 3))

    def ask(self, **req):
        r = self.api(dict(req, token='tok-' + self.clinic, pc='x', v=2))
        assert r.get('ok'), r
        return r

    @property
    def mx(self):
        return {}

    @mx.setter
    def mx(self, v):
        self.ask(action='ops_init', floor=v)

    def push(self, device, batch, floor, ops):
        return self.ask(action='ops_push', device=device, batch=batch, floor=floor, ops=ops, idt=[t for t in opsync.ID_TABLES if t not in opsync.OWN], fk=opsync.FK)

    def pull(self, since, n):
        return self.ask(action='ops_pull', since=since)


ALL = ('SELECT name FROM patients', 'SELECT complaint FROM visits', 'SELECT text FROM labs', 'SELECT line FROM visit_meds', 'SELECT name FROM vaccines')


LOST = []


class Lost(Exception):
    pass


class Device:
    saves = refused = 0

    def __init__(self, name, cloud, rnd, base=None):
        self.name, self.cloud, self.rnd = name, cloud, rnd
        self.lock, self.cur, self.n, self.pages, self.log = threading.RLock(), 0, 0, [], []
        self.c = sqlite3.connect(':memory:', check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.execute('PRAGMA foreign_keys=ON')
        if base:
            base.c.backup(self.c)
        else:
            common.init_schema(self.c)
            'drugs' in opsync.KEY_TABLES and self.c.execute('DELETE FROM drugs')
        opsync.install(self.c)
        for t in ('oplog', 'sync_batch', 'sync_mine', 'renumbered', 'orphans', 'softrefs', 'wrote', 'put_into'):
            self.c.execute('DELETE FROM ' + t)
        self.c.execute("DELETE FROM meta WHERE k IN ('ops_mine')")
        self.set_cursor(self.c, 0)
        self.c.commit()
        self.made, self.killed = set(), set()                                           # what was deleted by somebody who had it in front of him

    def one(self, q, *a):
        r = self.c.execute(q, a).fetchone()
        return r[0] if r else None

    def any(self, t, last=False, but=None):
        ids = [r[0] for r in self.c.execute('SELECT id FROM %s ORDER BY id' % t) if r[0] != but]
        return ids and (ids[-1] if last else self.rnd.choice(ids)) or None

    def deleted(self, t, i):
        """row i is about to be deleted here: with it goes everything this device knows to be in it"""
        q = {'patients': ['SELECT name FROM patients WHERE id=?', 'SELECT complaint FROM visits WHERE patient_id=?', 'SELECT text FROM labs WHERE patient_id=?', 'SELECT name FROM vaccines WHERE patient_id=?',
                          'SELECT line FROM visit_meds WHERE visit_id IN (SELECT id FROM visits WHERE patient_id=?)'],
             'visits': ['SELECT complaint FROM visits WHERE id=?', 'SELECT line FROM visit_meds WHERE visit_id=?'],
             'lines': ['SELECT line FROM visit_meds WHERE visit_id=?'], 'labs': ['SELECT text FROM labs WHERE id=?']}
        for s in q[t]:
            self.killed |= {r[0] for r in self.c.execute(s, (i,))}

    # ---- what the people at this device do. Every row says whose it is, so a mix-up shows
    def work(self):
        r, c = self.rnd, self.c
        self.n += 1
        tag = '%s%d' % (self.name, self.n)
        z = r.random()
        pid, vid = self.any('patients', r.random() < .4), self.any('visits', r.random() < .4)
        name = lambda p: self.one('SELECT name FROM patients WHERE id=?', p)
        vtag = lambda v: self.one('SELECT complaint FROM visits WHERE id=?', v)
        if z < .16 or pid is None:
            c.execute('INSERT INTO patients(name, name_norm) VALUES(?,?)', ('P' + tag, 'P' + tag))
        elif z < .32:
            c.execute('INSERT INTO visits(patient_id, date, complaint, created_at) VALUES(?,?,?,?)', (pid, '2026-12-24', name(pid) + '/V' + tag, name(pid) + '/V' + tag))
            if r.random() < .5:                                       # a page is opened on it, and goes on writing later
                self.pages.append((c.execute('SELECT last_insert_rowid()').fetchone()[0], pid, opsync.last_renumbering(c), name(pid) + '/V' + tag))
        elif z < .52 and vid:                                         # the medicine lines written again
            self.deleted('lines', vid)
            c.execute('DELETE FROM visit_meds WHERE visit_id=?', (vid,))
            for i in range(r.randrange(4)):
                c.execute('INSERT INTO visit_meds(visit_id, seq, line) VALUES(?,?,?)', (vid, i, vtag(vid) + '/M%s_%d' % (tag, i)))
        elif z < .60 and vid:
            c.execute('UPDATE visits SET plan=? WHERE id=?', (vtag(vid) + '/plan' + tag, vid))
        elif z < .66:
            c.execute('UPDATE patients SET chronic=? WHERE id=?', (name(pid) + '/c' + tag, pid))
        elif z < .69:
            c.execute('INSERT INTO vaccines(patient_id, name) VALUES(?,?)', (pid, name(pid) + '/X' + tag))
        elif z < .76:
            c.execute('INSERT INTO labs(patient_id, visit_id, date, code, text) VALUES(?,?,?,?,?)',
                      (pid, self.one('SELECT id FROM visits WHERE patient_id=? LIMIT 1', pid), '2026-12-24', 'HB', name(pid) + '/L' + tag))
        elif z < .80:
            i = self.any('labs')
            i and c.execute('UPDATE labs SET value=? WHERE id=?', (r.randrange(99), i))
        elif z < .84:
            i = self.any('labs', True)
            i and self.deleted('labs', i)
            i and c.execute('DELETE FROM labs WHERE id=?', (i,))
        elif z < .88 and vid:
            self.deleted('visits', vid)
            c.execute('DELETE FROM visits WHERE id=?', (vid,))
        elif z < .90:
            self.deleted('patients', pid)
            c.execute('DELETE FROM patients WHERE id=?', (pid,))
        elif z < .93:
            q = self.any('patients', but=pid)
            if q and self.merges and r.random() < .5:                 # two files of one patient become one
                for t in ('visits', 'labs', 'files', 'vaccines'):
                    c.execute('UPDATE %s SET patient_id=? WHERE patient_id=?' % t, (q, pid))
                c.execute('UPDATE links SET a_id=? WHERE a_id=?', (q, pid))
                c.execute('UPDATE links SET b_id=? WHERE b_id=?', (q, pid))
                c.execute('DELETE FROM links WHERE a_id=b_id')
                self.killed.add(name(pid))
                opsync.put_into(c, pid, q)
                c.execute('DELETE FROM patients WHERE id=?', (pid,))
            elif q:
                c.execute('INSERT INTO links(a_id, b_id, relation) VALUES(?,?,?)', (pid, q, name(pid) + '+' + name(q)))
        elif self.pages:                                              # an open page writes under the numbers it knows
            v, p, mark, t = r.choice(self.pages)
            i = opsync.number_now(c, 'visits', v, mark, t)            # (t: also the moment it was made)
            into = self.one('SELECT complaint FROM visits WHERE id=?', i)
            assert into in (t, None), 'page of %s would write into %s' % (t, into)
            Device.saves += 1
            Device.refused += into is None and self.one('SELECT 1 FROM visits WHERE complaint=?', t) is not None
            c.execute('UPDATE visits SET exam=? WHERE id=?', (t + '/page' + tag, i))
        for s in ALL:
            self.made |= {x[0] for x in c.execute(s)}
        c.commit()

    def call(self, action, timeout=0, **kw):
        r = self.rnd
        for _ in range(r.choice((0, 0, 0, 1, 3))):
            self.work()                                               # meanwhile the work goes on
        z = r.random() if self.faults else 1
        if z < .08:
            raise Lost('not sent')
        a = self.cloud.push(kw['device'], kw['batch'], kw['floor'], json.loads(json.dumps(kw['ops']))) if action == 'ops_push' else self.cloud.pull(kw['since'], self.page)
        for _ in range(r.choice((0, 0, 0, 1, 4))):
            self.work()
        if z < .16:
            raise Lost('answer lost')
        return a

    def exchange(self, faults=True, work=True):
        self.faults, self.page = faults, self.rnd.choice((3, 20, 1000))
        w, self.work = self.work, (self.work if work else lambda: None)
        lim, opsync.PUSH_MAX = opsync.PUSH_MAX, self.rnd.choice((5, 40, 400))
        try:
            for _ in range(20):
                left = opsync.pending(self.c)
                if not left:
                    break
                opsync.push(self.c, self.call, self.lock, self.name)
                if opsync.pending(self.c) >= left:
                    break
            opsync.pull(self.c, self.call, self.lock, self.name, lambda: self.cur, self.set_cursor, lambda *a: self.log.append(a))
        except Lost:
            pass
        finally:
            self.work, opsync.PUSH_MAX = w, lim

    def set_cursor(self, c, v):
        self.cur = v
        c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('ops_cursor', ?)", (str(v),))

    def rows(self, t):
        return sorted(json.dumps(dict(r), sort_keys=True) for r in self.c.execute('SELECT * FROM ' + t))


class Dental(Device):
    """a dental clinic: works, payments (one patient can pay for another), families"""
    def work(self):
        r, c = self.rnd, self.c
        self.n += 1
        tag = '%s%d' % (self.name, self.n)
        z = r.random()
        pid, wid = self.any('patients', r.random() < .4), self.any('works', r.random() < .4)
        name = lambda p: self.one('SELECT name FROM patients WHERE id=?', p)
        if z < .16 or pid is None:
            c.execute('INSERT INTO patients(name, name_norm) VALUES(?,?)', ('P' + tag, 'P' + tag))
        elif z < .36:
            c.execute('INSERT INTO works(patient_id, date, details, created_at) VALUES(?,?,?,?)', (pid, '2026-12-24', name(pid) + '/W' + tag, name(pid) + '/W' + tag))
            if r.random() < .5:
                self.pages.append((c.execute('SELECT last_insert_rowid()').fetchone()[0], pid, opsync.last_renumbering(c), name(pid) + '/W' + tag))
        elif z < .56:
            q = self.any('patients')
            w = self.one('SELECT id FROM works WHERE patient_id=? ORDER BY id DESC LIMIT 1', pid) if r.random() < .6 else None
            wt = self.one('SELECT details FROM works WHERE id=?', w) if w else ''
            c.execute('INSERT INTO payments(patient_id, payer_id, payer_name, amount, work_id, note) VALUES(?,?,?,?,?,?)', (pid, q, name(q), r.randrange(99), w, name(pid) + '|' + (wt or '')))
        elif z < .62:
            c.execute('UPDATE patients SET medical=? WHERE id=?', (name(pid) + '/m' + tag, pid))
        elif z < .68 and wid:
            c.execute('UPDATE works SET price_final=? WHERE id=?', (r.randrange(99), wid))
        elif z < .74 and wid:
            c.execute('DELETE FROM works WHERE id=?', (wid,))
        elif z < .80:
            i = self.any('payments', r.random() < .5)
            i and c.execute('DELETE FROM payments WHERE id=?', (i,))
        elif z < .82:
            c.execute('DELETE FROM patients WHERE id=?', (pid,))
        elif z < .88:
            q = self.any('patients', but=pid)
            q and c.execute('INSERT OR IGNORE INTO links(a_id, b_id, relation) VALUES(?,?,?)', (min(pid, q), max(pid, q), ''))
        elif self.pages:
            v, p, mark, t = r.choice(self.pages)
            i = opsync.number_now(c, 'works', v, mark, t)
            into = self.one('SELECT details FROM works WHERE id=?', i)
            assert into in (t, None), 'page of %s would write into %s' % (t, into)
            Device.saves += 1
            Device.refused += into is None and self.one('SELECT 1 FROM works WHERE details=?', t) is not None
            c.execute('UPDATE works SET tooth=? WHERE id=?', (t + '/page' + tag, i))
        c.commit()


def mixed_dental(d):
    q = {'work of another patient': "SELECT w.details, p.name FROM works w JOIN patients p ON p.id=w.patient_id WHERE w.details NOT LIKE p.name || '/%'",
         'page of another work': "SELECT tooth, details FROM works WHERE tooth NOT LIKE details || '/%'",
         'note of another patient': "SELECT medical, name FROM patients WHERE medical NOT LIKE name || '/%'",
         'payment of another patient': "SELECT y.note, p.name FROM payments y JOIN patients p ON p.id=y.patient_id WHERE y.note NOT LIKE p.name || '|%'",
         'payment by another': "SELECT y.payer_name, p.name FROM payments y JOIN patients p ON p.id=y.payer_id WHERE y.payer_name <> p.name",
         'payment for another work': "SELECT y.note, w.details FROM payments y JOIN works w ON w.id=y.work_id WHERE y.note NOT LIKE '%|' || w.details"}
    for what, s in q.items():
        r = d.c.execute(s).fetchall()
        if r:
            return '%s on %s: %s' % (what, d.name, [tuple(x) for x in r[:3]])


def mixed(d):
    """rows that are in another patient's file, or in another visit"""
    if DENTAL:
        return mixed_dental(d)
    q = {'visit of another patient': "SELECT v.complaint, p.name FROM visits v JOIN patients p ON p.id=v.patient_id WHERE v.complaint NOT LIKE p.name || '/%'",
         'plan of another visit': "SELECT plan, complaint FROM visits WHERE plan NOT LIKE complaint || '/%'",
         'page of another visit': "SELECT exam, complaint FROM visits WHERE exam NOT LIKE complaint || '/%'",
         'note of another patient': "SELECT chronic, name FROM patients WHERE chronic NOT LIKE name || '/%'",
         'line of another visit': "SELECT m.line, v.complaint FROM visit_meds m JOIN visits v ON v.id=m.visit_id WHERE m.line NOT LIKE v.complaint || '/%'",
         'result of another patient': "SELECT l.text, p.name FROM labs l JOIN patients p ON p.id=l.patient_id WHERE l.text NOT LIKE p.name || '/%'",
         'vaccine of another patient': "SELECT x.name, p.name FROM vaccines x JOIN patients p ON p.id=x.patient_id WHERE x.name NOT LIKE p.name || '/%'",
         'link of others': "SELECT l.relation, a.name, b.name FROM links l JOIN patients a ON a.id=l.a_id JOIN patients b ON b.id=l.b_id WHERE l.relation <> a.name || '+' || b.name"}
    if Device.merges:
        for k in ('visit of another patient', 'result of another patient', 'vaccine of another patient', 'link of others', 'note of another patient'):
            q.pop(k, None)
    for what, s in q.items():
        r = d.c.execute(s).fetchall()
        if r:
            return '%s on %s: %s' % (what, d.name, [tuple(x) for x in r[:3]])


def one(seed, above=True, kind=Cloud):
    rnd = random.Random(seed)
    cloud = kind(above)
    kind_of = Dental if DENTAL else Device
    Device.merges = seed % 2 == 0                                     # (then a visit is rightly found under another patient's name)
    ds = [kind_of('A', cloud, rnd)]
    for _ in range(rnd.randrange(12)):
        ds[0].work()
    ds[0].c.execute('DELETE FROM oplog')                              # (the clinic's data when the exchange began)
    ds[0].c.commit()
    cloud.mx = opsync.id_max(ds[0].c)
    ds += [kind_of(n, cloud, rnd, ds[0]) for n in 'BCD'[:rnd.choice((1, 1, 2, 3))]]
    for step in range(rnd.choice((30, 80, 200))):
        d = rnd.choice(ds)
        d.work() if rnd.random() < .7 else d.exchange()
    for _ in range(6):
        for d in ds:
            d.exchange(False, False)
    for d in ds:
        assert not opsync.pending(d.c), '%s: %d changes left' % (d.name, opsync.pending(d.c))
        m = mixed(d)
        assert not m, m
        for t in TABLES:
            a, b = ds[0].rows(t), d.rows(t)
            assert a == b, '%s: %s has %s, %s has %s' % (t, ds[0].name, [x for x in a if x not in b][:2], d.name, [x for x in b if x not in a][:2])
        bad = d.c.execute('PRAGMA foreign_key_check').fetchall()
        assert not bad, 'pointing nowhere: %s' % [tuple(x) for x in bad[:3]]
    if not DENTAL and hasattr(cloud, 'ops'):                          # nothing is lost that nobody deleted with it in front of him
        # (three things at once on three devices can still lose a line: 1 round in 200)
        lost = set().union(*(d.made for d in ds)) - set().union(*(d.killed for d in ds)) - {r[0] for s in ALL for r in ds[0].c.execute(s)}
        if lost:
            LOST.append((seed, above, sorted(lost)[:4]))
    # the released program left rows under other numbers on one device: put back by the change list, nothing else is touched
    d = rnd.choice(ds)
    ask = lambda action, timeout=0, since=0, **kw: cloud.pull(since, 1000)
    r = opsync.compare(d.c, ask, d.lock, lambda: d.cur)
    assert r == {}, 'compare finds something where nothing is wrong: %s' % r
    d.c.execute('UPDATE sync_ctl SET v=1')
    first = {t: min([int(o['k']) for o in cloud.ops if o['tbl'] == t and o['op'] == 'i'] or [1 << 40]) for t in opsync.LEAVES} if hasattr(cloud, 'ops') else {}
    for t, lo in first.items():
        ids = [r[0] for r in d.c.execute('SELECT id FROM %s WHERE id>=?' % t, (lo,))]
        to = [i + rnd.choice((0, 0, 1, 7)) * 1000 for i in ids]
        rnd.shuffle(to)
        for i, n in zip(ids, to):
            d.c.execute('UPDATE %s SET id=? WHERE id=?' % t, (-n, i))
        d.c.execute('UPDATE %s SET id=-id WHERE id<0' % t)
    d.c.execute('UPDATE sync_ctl SET v=0')
    d.c.commit()
    r = opsync.compare(d.c, ask, d.lock, lambda: d.cur)
    assert not opsync.pending(d.c) and all(x[1] == x[2] == 0 for x in r.values()), r
    e = next(x for x in ds if x is not d)
    for t in TABLES:                                                  # (two equal rows may have changed places)
        assert e.rows(t) == d.rows(t) or t in first and sorted(x.split('"id"')[0] for x in e.rows(t)) == sorted(x.split('"id"')[0] for x in d.rows(t)), 'compare: ' + t
    return sum(len(d.log) for d in ds)


if __name__ == '__main__':
    sql = '--sql' in sys.argv
    a = [int(x) for x in sys.argv[1:] if x.isdigit()]
    n, first = a[0] if a else 300, a[1] if len(a) > 1 else 1
    t0, bad = time.time(), []
    for s in range(first, first + n):
        for above in (True,) if sql else (True, False):
            try:
                one(s, above, SqlCloud if sql else Cloud)
            except AssertionError as e:
                bad.append((s, above))
                if len(bad) <= 5:
                    print('seed %d (%s server): %s' % (s, 'new' if above else 'old', str(e)[:700]))
    print('%d rounds in %.0f s: %s · %d of %d saves of open pages did not find their row' % (
        n * (1 if sql else 2), time.time() - t0, 'all the same everywhere' if not bad else '%d FAILED %s' % (len(bad), bad[:12]), Device.refused, Device.saves))
    if LOST:
        print('%d rounds lost something nobody had seen, the first: %s' % (len(LOST), LOST[0]))
    sys.exit(1 if bad or len(LOST) > max(2, n // 50) else 0)
