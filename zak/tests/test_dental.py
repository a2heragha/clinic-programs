# -*- coding: utf-8 -*-
"""Two devices of a dental clinic (azher/app), with a line that comes and goes: the same patients, works and payments on both,
and nothing of one patient in another's file. Needs PostgreSQL and psycopg, like test_sync.py.   python test_dental.py [test name …]"""
import datetime, json, os, shutil, sqlite3, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.update(TEST_PORT='8097', TEST_DB='clinic_tests_dental')
import test_sync as S                                                    # noqa: E402  (its helpers)
from prog import Client, Prog, run, wait_for                             # noqa: E402
APP = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'azher', 'app')
sys.path.insert(0, APP)
D, C, ok, fault = {}, {}, S.ok, S.fault
T = datetime.date.today().isoformat()
TABLES = ['patients', 'works', 'payments', 'links', 'expenses', 'prescriptions', 'lab_works', 'rx_templates']


def device(name, port, first=False):
    d = D[name] = Prog(name, port, {'port': port, 'sync_url': os.environ['TEST_SB'], 'sync_token': 'tok-d1'}, {'CLINIC_PC_ID': 'pc-' + name}, app=APP)
    if first:
        os.makedirs(d.path('data'))
        code = "import sys; sys.path.insert(0, 'app'); import common; c = common.connect('data/clinic.db'); common.init_schema(c); c.execute(\"INSERT INTO patients(name, name_norm) VALUES('اول مريض', 'اول مريض')\"); c.commit()"
        subprocess.run([sys.executable, '-c', code], cwd=d.root, check=True)
    d.start(60)
    C[name] = Client(port)
    return d


def rows(d, t):
    return sorted(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in d.db('SELECT * FROM ' + t))


def same(t=120):
    last = {}

    def check():
        for d in D.values():
            n = d.db('SELECT COUNT(*) n FROM oplog')[0]['n']
            if n:
                last['x'] = '%d changes of %s not sent' % (n, d.name)
                return False
        a, b = D['A'], D['B']
        for x in TABLES:
            p, q = rows(a, x), rows(b, x)
            if p != q:
                last['x'] = '%s: only A has %s · only B has %s' % (x, [i for i in p if i not in q][:3], [i for i in q if i not in p][:3])
                return False
        return True
    try:
        wait_for(check, t, 1, 'the two devices to be the same')
    except AssertionError as e:
        raise AssertionError('%s\n%s' % (e, last.get('x')))


def new(c, name):
    return ok(c.post('patient', {'name': name}))['id']


def test_two_devices():
    device('A', 8841, True)
    device('B', 8842)
    same()
    p = new(C['A'], 'مراجع اسنان')
    ok(C['A'].post('work', {'patient_id': p, 'date': T, 'work_type': 'حشوة', 'price_orig': 50, 'paid': 20}))
    same()


def test_numbers_that_change_hands():
    b = C['B']
    old = {'X-Rn': b.get('patient/1', raw=True)[2]['X-Rn']}
    fault('off')
    time.sleep(1)
    p = new(C['A'], 'سن A')
    ok(C['A'].post('work', {'patient_id': p, 'date': T, 'details': 'سن A', 'price_orig': 5, 'paid': 5}))
    page = {}
    for i in range(5):
        nm = 'سن B %d' % i
        p = new(b, nm)
        page[nm] = (p, ok(b.post('work', {'patient_id': p, 'date': T, 'details': nm, 'price_orig': 10 + i, 'paid': i + 1}))['id'])
        ok(b.post('prescription', {'patient_id': p, 'name': nm, 'drugs': [nm]}))
    fault('')
    same()
    for i, (nm, (p, w)) in enumerate(page.items()):
        d = ok(b.get('patient/%d' % p, headers=old))
        assert d['patient']['name'] == nm, (nm, d['patient']['name'])
        ok(b.put('work/%d' % w, {'tooth': 'UR%d' % (i + 1)}, headers=old))
        ok(b.put('patient/%d' % p, {'medical': nm}, headers=old))
    same()
    for d in D.values():
        r = d.db("SELECT p.name, p.medical, w.details, w.tooth, w.price_orig, (SELECT SUM(amount) FROM payments y WHERE y.work_id=w.id) paid FROM works w JOIN patients p ON p.id=w.patient_id WHERE p.name LIKE 'سن B%'")
        assert len(r) == 5 and all(x['name'] == x['medical'] == x['details'] and x['tooth'] == 'UR%d' % (int(x['name'][-1]) + 1) and x['price_orig'] == 10 + int(x['name'][-1])
                                   and x['paid'] == int(x['name'][-1]) + 1 for x in r), (d.name, r)
        r = d.db("SELECT p.name, x.drugs FROM prescriptions x JOIN patients p ON p.id=x.patient_id WHERE p.name LIKE 'سن B%'")
        assert len(r) == 5 and all(x['name'] == x['drugs'] for x in r), (d.name, r)


def test_merge_keeps_everything():
    a = C['A']
    p, q = new(a, 'مكرر'), new(a, 'مكرر ثان')
    ok(a.post('prescription', {'patient_id': q, 'name': 'مكرر ثان', 'drugs': ['X']}))
    ok(a.post('labwork', {'date': T, 'patient': 'مكرر ثان', 'patient_id': q, 'amount': 30}))
    ok(a.post('work', {'patient_id': q, 'date': T, 'details': 'جسر', 'price_orig': 100}))
    c = sqlite3.connect(D['A'].path('data', 'clinic.db'), timeout=20)
    c.execute("INSERT INTO dup_candidates(a_id, b_id, reason) VALUES(?,?,'test')", (p, q))
    c.commit()
    i = c.execute('SELECT MAX(id) FROM dup_candidates').fetchone()[0]
    c.close()
    ok(a.post('dups/%d' % i, {'action': 'merge', 'keep': p}))
    r = D['A'].db('SELECT (SELECT COUNT(*) FROM prescriptions WHERE patient_id=?) x, (SELECT COUNT(*) FROM lab_works WHERE patient_id=?) l, (SELECT COUNT(*) FROM works WHERE patient_id=?) w', p, p, p)
    assert r == [{'x': 1, 'l': 1, 'w': 1}], r
    same()


def test_answers_lost():
    fault('lost', 3, 'ops_push')
    for i in range(3):
        p = new(C['A'], 'ضائع %d' % i)
        ok(C['A'].post('work', {'patient_id': p, 'date': T, 'details': 'ضائع %d' % i, 'price_orig': i, 'paid': i}))
        new(C['B'], 'عند B %d' % i)
    same(200)
    fault('')
    for d in D.values():
        assert d.db("SELECT COUNT(*) n FROM patients WHERE name LIKE 'ضائع%'")[0]['n'] == 3


def test_opened_without_internet():
    """the power went, and the program was opened while the line was down: it works, and shares its work when the line is back —
    without being closed and opened again. A work written while the other PC deletes the patient is kept"""
    a, b = D['A'], D['B']
    p = new(C['A'], 'يحذف هناك')
    ok(C['A'].post('work', {'patient_id': p, 'date': T, 'details': 'قديم', 'price_orig': 1, 'paid': 1}))
    same()
    b.stop()
    fault('off')
    b.start(90)
    C['B'] = Client(8842)
    ok(C['B'].post('work', {'patient_id': new(C['B'], 'بلا انترنت'), 'date': T, 'details': 'بلا انترنت', 'price_orig': 7, 'paid': 7}))
    ok(C['B'].post('work', {'patient_id': p, 'date': T, 'details': 'كتب اثناء الحذف', 'price_orig': 9, 'paid': 9}))
    ok(C['A'].delete('patient/%d' % p))
    fault('')
    same()
    for d in D.values():
        r = d.db("SELECT p.name, w.details, (SELECT SUM(amount) FROM payments y WHERE y.work_id=w.id) paid FROM works w JOIN patients p ON p.id=w.patient_id WHERE w.details IN ('بلا انترنت', 'كتب اثناء الحذف') ORDER BY paid")
        assert r == [{'name': 'بلا انترنت', 'details': 'بلا انترنت', 'paid': 7}, {'name': 'يحذف هناك', 'details': 'كتب اثناء الحذف', 'paid': 9}], (d.name, r)


def _end(d):
    """(the common program waits for the dental one it started)"""
    if d.proc and d.proc.poll() is None:
        subprocess.run(['pkill', '-9', '-P', str(d.proc.pid)])
    d.stop()


def _package(root):
    """the computers' package «فهو يشفين», unpacked over a folder"""
    med = os.path.join(os.path.dirname(HERE), 'app')
    skip = shutil.ignore_patterns('__pycache__', 'update_source.json')
    shutil.copytree(med, os.path.join(root, 'app'), dirs_exist_ok=True, ignore=skip)
    shutil.copytree(APP, os.path.join(root, 'dental'), dirs_exist_ok=True, ignore=skip)


def test_medical_package_unpacked_over_a_dental_clinic():
    """it happened (29 Dec 2026): the older package opened the dental data, took their change tracking away and stopped"""
    a, b = D['A'], D['B']
    same()
    a.stop()
    med = os.path.join(os.path.dirname(HERE), 'app')
    code = """if 1:
        import sys, sqlite3; sys.path.insert(0, %r)
        import opsync
        c = sqlite3.connect('data/clinic.db')
        opsync.install(c, ('clinic_name',)); c.commit()
        try: c.executescript(open(%r, encoding='utf-8').read())
        except sqlite3.OperationalError as e: print(e)
        c.commit()""" % (med, os.path.join(med, 'schema.sql'))
    subprocess.run([sys.executable, '-c', code], cwd=a.root, check=True)
    trig = lambda: [r['name'] for r in a.db("SELECT name FROM sqlite_master WHERE type='trigger'")]
    assert 'ol_works_i' not in trig() and a.db('SELECT COUNT(*) n FROM visits')[0]['n'] == 0
    _package(a.root)
    a.config({'port': 8090})                                              # the older package replaced the clinic's settings too
    a.db("INSERT OR REPLACE INTO meta VALUES('sync_url', ?)", os.environ['TEST_SB'])
    a.db("INSERT OR REPLACE INTO meta VALUES('sync_token', 'tok-d1')")
    a.port = 8080                                                         # the dental program's usual address
    a.start(90)
    C['A'] = Client(8080)
    assert os.path.exists(a.path('app', 'server.py')) and not os.path.exists(a.path('app', 'activate.py')) and not os.path.exists(a.path('dental'))
    have = {r['name'] for r in a.db("SELECT name FROM sqlite_master WHERE type='table'")}
    assert not have & {'visits', 'visit_meds', 'lab_tests'}, have
    assert 'ol_works_i' in trig()
    assert [f for f in os.listdir(a.path('backups')) if f.endswith('_before-repair.db')]
    p = new(C['A'], 'بعد الإصلاح')
    ok(C['A'].post('work', {'patient_id': p, 'date': T, 'work_type': 'حشوة', 'price_orig': 40, 'paid': 10}))
    q = new(C['B'], 'من الجهاز الآخر بعد الإصلاح')
    ok(C['B'].post('work', {'patient_id': q, 'date': T, 'work_type': 'قلع', 'price_orig': 25, 'paid': 25}))
    same()
    _end(a)
    a.start(60)                                                           # the next day, with the same icon
    same()


def test_dental_code_in_the_package():
    """a new computer of a dental clinic: the same download, its own code, and the dental program opens with its data"""
    S.sql("update clinics set profile = coalesce(profile, '{}'::jsonb) || jsonb_build_object('activation', _sha('DDDD-1111'), 'activation_tok', 'tok-d1') where code='d1' returning code")
    c = D['C'] = Prog('C', 8843, {'port': 8843}, {'CLINIC_PC_ID': 'pc-C', 'FY_SB_URL': os.environ['TEST_SB']})
    shutil.rmtree(c.path('app'))
    _package(c.root)
    c.start(0)
    x = Client(8843)

    def asked():
        try:
            return b'id="c"' in x.op.open('http://127.0.0.1:8843/', timeout=3).read()
        except OSError:
            return False
    wait_for(asked, 40, what='the page that asks for the code')
    r = json.loads(x.op.open('http://127.0.0.1:8843/activate', data=json.dumps({'code': 'dddd-1111'}).encode(), timeout=30).read())
    assert r['ok'], r
    wait_for(lambda: c.up() and os.path.exists(c.path('data', 'clinic.db')) and not os.path.exists(c.path('app', 'activate.py')), 90, 0.5, 'the dental program')
    C['C'] = x
    wait_for(lambda: rows(c, 'patients') == rows(D['B'], 'patients') and rows(c, 'works') == rows(D['B'], 'works'), 60, 1, 'the clinic\'s data')
    p = new(x, 'من الحاسبة الجديدة')
    wait_for(lambda: [r for r in D['B'].db('SELECT name FROM patients') if r['name'] == 'من الحاسبة الجديدة'], 60, 1, 'its patient on the other device')


TESTS = [test_two_devices, test_numbers_that_change_hands, test_merge_keeps_everything, test_answers_lost, test_opened_without_internet,
         test_medical_package_unpacked_over_a_dental_clinic, test_dental_code_in_the_package]
if __name__ == '__main__':
    srv = subprocess.Popen([sys.executable, os.path.join(HERE, 'cloud.py'), str(S.PORT)], stdout=subprocess.PIPE)
    assert srv.stdout.readline().strip() == b'ready'
    bad = 1
    try:
        bad = run(TESTS, set(sys.argv[1:]))
        if bad:
            for n in D:
                print('---- %s\n%s' % (n, D[n].out()[-2500:]))
    finally:
        for n in D:
            _end(D[n])
            D[n].remove()
        srv.kill()
    sys.exit(1 if bad else 0)
