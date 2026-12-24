# -*- coding: utf-8 -*-
"""Several devices of one clinic: the PC of the doctor, the PC of the secretary, a third one that comes later — with a
bad line, lost answers, power cuts, a renewed sync code. At the end every device must hold exactly the same data.
Needs PostgreSQL (PGHOST …) and psycopg.   python test_sync.py [test name …]"""
import base64, datetime, json, os, random, shutil, sqlite3, subprocess, sys, threading, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PORT = int(os.environ.get('TEST_PORT') or 8098)
os.environ['TEST_SB'] = 'http://127.0.0.1:%d/x/supabase.co/rest/v1/rpc/api2' % PORT
from prog import Client, Prog, run, wait_for, NOPROXY, SB

T = datetime.date.today().isoformat()
day = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
D, C = {}, {}                 # devices, their doctor's page
JPG = base64.b64encode(b'\xff\xd8\xff\xe0' + b'another test picture ' * 500).decode()
ID_TABLES = ['patients', 'visits', 'visit_meds', 'labs', 'files', 'links', 'rx_templates', 'users', 'trash', 'history', 'orders', 'vaccines', 'home']
FEATS = 'trash history waits orders vaccines homebp monthly bktest'.split()
LOCAL = {'drugs': {'id'}, 'diagnoses': {'id'}}


def cloud(path, body):
    op = urllib.request.build_opener(NOPROXY)
    with op.open(urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path), data=json.dumps(body).encode(), method='POST'), timeout=30) as r:
        return json.loads(r.read())


def fault(mode='', n=1 << 30, act=''):
    cloud('/fault', {'mode': mode, 'n': n, 'act': act})


def sql(q, *a):
    return cloud('/sql', {'q': q, 'a': list(a)})


def cfg(port, code='t1'):
    return {'port': port, 'update': {'repo': ''}, 'activation': False, 'sync_url': SB, 'sync_token': 'tok-' + code, 'clinic_code': code,
            'clinic_name': 'عيادة الاختبار', 'specialty': 'internal', 'clinic_profile': {'doctors': [{'name': 'د. تجربة', 'title': 'طب'}]}}


def ok(r, code=200):
    assert r[0] == code, r
    return r[1]


def rows(p, t):
    out = []
    for r in p.db('SELECT * FROM ' + t):
        out.append(json.dumps({k: v for k, v in r.items() if k not in LOCAL.get(t, ())}, ensure_ascii=False, sort_keys=True))
    return sorted(out)


APPT = 'uid, date, time, seq, patient_id, CASE WHEN patient_id IS NULL THEN name END name, note, status, COALESCE(deleted,0) deleted, weight, kind, call, COALESCE(hold,0) hold, bp_sys, bp_dia, rbs'


def differ(a, b):
    """what the two devices do not have in common"""
    out = []
    for t in ID_TABLES + ['drugs', 'diagnoses', 'vocab', 'lab_tests', 'appt_times']:
        x, y = rows(a, t), rows(b, t)
        if x != y:
            out.append('%s: only %s has %s · only %s has %s' % (t, a.name, [i for i in x if i not in y][:3], b.name, [i for i in y if i not in x][:3]))
    f = lambda p: {r['uid']: {k: (v if v not in (None,) else '') for k, v in r.items()} for r in p.db('SELECT %s FROM appointments' % APPT) if not r['deleted']}
    x, y = f(a), f(b)
    if x != y:
        out.append('appointments: ' + str([(x.get(u), y.get(u)) for u in set(x) | set(y) if x.get(u) != y.get(u)][:3]))
    return out


def waiting(p):
    return p.db('SELECT COUNT(*) n FROM oplog')[0]['n'] + p.db('SELECT COUNT(*) n FROM appointments WHERE uid IS NOT NULL AND updated_at > COALESCE(synced_at,0)')[0]['n']


def same(*names, t=90):
    last = {}

    def check():
        for n in names:
            w = waiting(D[n])
            if w:
                last['x'] = '%d changes of %s not sent' % (w, n)
                return False
        for n in names[1:]:
            d = differ(D[names[0]], D[n])
            if d:
                last['x'] = d
                return False
        return True
    try:
        wait_for(check, t, 0.7, 'the devices to be the same')
    except AssertionError as e:
        raise AssertionError('%s\n%s\n%s' % (e, last.get('x'), {n: D[n].errors()[-4:] for n in names}))


def device(name, port, code='t1'):
    D[name] = Prog(name, port, cfg(port, code))
    return D[name]


def new(c, name, **k):
    return ok(c.post('patient', dict({'name': name, 'gender': 'M', 'age': 50}, **k)))['id']


def test_new_clinic():
    a = device('A', 8821).start(90)
    C['A'] = a.setup()
    ok(C['A'].put('meta', {'f_' + f: '1' for f in FEATS}))               # the features of «What's new», switched on by the doctor
    p = new(C['A'], 'اول مريض', phone='07701234567')
    v = ok(C['A'].post('visit', {'patient_id': p, 'complaint': 'Cough', 'meds': ['AMOXIL 500 MG'], 'commit_meds': 1}))['id']
    ok(C['A'].post('lab', {'patient_id': p, 'code': 'HBA1C', 'value': 6.5}))
    ok(C['A'].put('visit/%d' % v, {'follow_up': day(20)}))
    wait_for(lambda: waiting(a) == 0, 40, what='the first changes to be sent')


def test_second_device():
    b = device('B', 8822).start(120)
    b.pin = '2222'
    C['B'] = Client(8822, '2222')
    C['Bs'] = Client(8822, '3333')
    same('A', 'B')
    assert not differ(D['A'], b)
    assert [f['id'] for f in ok(C['B'].get('news'))['features'] if f['on']] == [f['id'] for f in ok(C['A'].get('news'))['features'] if f['id'] in FEATS], 'the switches did not reach the second device'


def test_both_ways_and_fast():
    pid = D['A'].db('SELECT id FROM patients LIMIT 1')[0]['id']
    t0 = time.time()
    ok(C['A'].put('patient/%d' % pid, {'chronic': 'HTN'}))
    wait_for(lambda: D['B'].db('SELECT chronic FROM patients WHERE id=?', pid)[0]['chronic'] == 'HTN', 40)
    t1 = time.time()
    ok(C['B'].put('patient/%d' % pid, {'allergies': 'Penicillin'}))
    wait_for(lambda: D['A'].db('SELECT allergies FROM patients WHERE id=?', pid)[0]['allergies'] == 'Penicillin', 40)
    print('      A → B %.1f s, B → A %.1f s' % (t1 - t0, time.time() - t1))
    same('A', 'B')


def test_new_features_on_two_devices():
    p = new(C['A'], 'مريض الميزات', phone='07700000001')
    v = ok(C['A'].post('visit', {'patient_id': p, 'complaint': 'old complaint', 'meds': ['ASPIRIN 81 MG'], 'commit_meds': 1, 'follow_up': day(9)}))['id']
    ok(C['A'].post('lab', {'patient_id': p, 'visit_id': v, 'code': 'HB', 'value': 11}))
    ok(C['A'].post('vaccine', {'patient_id': p, 'name': 'Influenza'}))
    ok(C['A'].post('home', {'patient_id': p, 'rows': [{'date': T, 'kind': 'bp', 'slot': 'am', 'v1': 140, 'v2': 90}]}))
    ok(C['A'].post('orders', {'patient_id': p, 'visit_id': v, 'kind': 'lab', 'items': ['TSH', 'GUE']}))
    x = ok(C['A'].post('appt', {'patient_id': p, 'name': 'مريض الميزات', 'date': T}))['id']
    ok(C['A'].put('appt/%d' % x, {'status': 'waiting'}))
    same('A', 'B')
    find = lambda n: D[n].db("SELECT id FROM patients WHERE name='مريض الميزات' ORDER BY id DESC")[0]['id']
    q = find('B')
    ok(C['Bs'].put('appt/%d' % D['B'].db("SELECT id FROM appointments WHERE patient_id=? AND date=?", q, T)[0]['id'], {'status': 'in'}))
    w = ok(C['B'].get('patient/%d' % q))['visits'][0]['id']
    ok(C['B'].put('visit/%d' % w, {'complaint': 'another text by B'}))                        # another device: another sitting
    ok(C['B'].put('patient/%d' % q, {'phone': '07700000002'}))
    same('A', 'B')
    h = ok(C['A'].get('history/%d' % p))
    assert {(r['field'], r['old']) for r in h} == {('complaint', 'old complaint'), ('phone', '07700000001')}, h
    assert set(D['A'].db('SELECT st FROM appt_times ORDER BY st')[i]['st'] for i in range(2)) == {'waiting', 'in'}
    ok(C['A'].post('history/%d' % next(r['id'] for r in h if r['field'] == 'complaint')))
    same('A', 'B')
    assert ok(C['B'].get('patient/%d' % q))['visits'][0]['complaint'] == 'old complaint'
    # deleted on one device, brought back on the other
    ok(C['A'].delete('patient/%d' % p))
    same('A', 'B')
    assert not D['B'].db("SELECT 1 FROM patients WHERE name='مريض الميزات'")
    t = ok(C['B'].get('trash'))
    ok(C['B'].post('trash/%d' % next(r['id'] for r in t if r['title'] == 'مريض الميزات')))
    same('A', 'B')
    p = find('A')
    d = ok(C['A'].get('patient/%d' % p))
    assert d['visits'][0]['meds'] == ['ASPIRIN 81 MG'] and d['visits'][0]['complaint'] == 'old complaint' and d['labs'][0]['visit_id'] == d['visits'][0]['id'], d
    assert [o['item'] for o in d['orders']] == ['TSH', 'GUE'] and ok(C['A'].get('vaccines/%d' % p))[0]['name'] == 'Influenza' and ok(C['A'].get('home/%d' % p))[0]['v1'] == 140
    assert {a['date'] for a in d['appointments']} == {T, day(9)}, d['appointments']
    assert len(ok(C['A'].get('history/%d' % p))) == 3 and not ok(C['A'].get('trash'))


def test_same_numbers_without_internet():
    """both devices register patients while the internet is off: the numbers meet, nobody's file or appointment is mixed up"""
    fault('off')
    time.sleep(1)
    names = {}
    for n, c in (('A', C['A']), ('B', C['B'])):
        for i in range(4):
            nm = 'مريض بدون نت %s %d' % (n, i)
            p = new(c, nm)
            v = ok(c.post('visit', {'patient_id': p, 'complaint': nm, 'meds': [nm.upper()], 'commit_meds': 0}))['id']
            ok(c.post('appt', {'patient_id': p, 'name': nm, 'date': day(2), 'note': nm}))
            ok(c.post('lab', {'patient_id': p, 'visit_id': v, 'code': 'RBS', 'value': 100 + i}))
            names[nm] = 1
    time.sleep(3)
    fault('')
    same('A', 'B', t=150)
    for n in 'AB':
        r = D[n].db('SELECT p.name, v.complaint FROM visits v JOIN patients p ON p.id=v.patient_id WHERE v.complaint LIKE ?', 'مريض بدون نت%')
        assert len(r) == 8 and all(x['name'] == x['complaint'] for x in r), r
        r = D[n].db('SELECT p.name, a.note FROM appointments a JOIN patients p ON p.id=a.patient_id WHERE a.note LIKE ? AND a.deleted=0', 'مريض بدون نت%')
        assert len(r) == 8 and all(x['name'] == x['note'] for x in r), (n, r)


def test_numbers_that_change_hands():
    """one device writes fewer new rows than the other: the numbers given by the server are the ones of the next waiting rows
    (97 → 98, 98 → 99 …). A page opened before that goes on writing into its own patient, and a list loaded now opens the right one"""
    b = C['B']
    mark = lambda: b.get('patient/1', raw=True)[2]['X-Rn']
    old = {'X-Rn': mark()}
    fault('off')
    time.sleep(1)
    p = new(C['A'], 'سلسلة A')
    ok(C['A'].post('visit', {'patient_id': p, 'complaint': 'سلسلة A', 'plan': 'سلسلة A', 'meds': ['A 1'], 'commit_meds': 0}))
    ok(C['A'].put('patient/%d' % p, {'chronic': 'سلسلة A'}))
    page = {}
    for i in range(6):
        nm = 'سلسلة B %d' % i
        p = new(b, nm)
        v = ok(b.post('visit', {'patient_id': p, 'complaint': nm, 'meds': [nm + ' 1', nm + ' 2'], 'commit_meds': 0}))['id']
        for k in range(3):                                        # its lines written again and again
            ok(b.put('visit/%d' % v, {'meds': [], 'commit_meds': 0}))
            ok(b.put('visit/%d' % v, {'meds': [nm + ' %d' % j for j in range(k + 1)], 'commit_meds': 0}))
        ok(b.post('lab', {'patient_id': p, 'visit_id': v, 'items': [{'code': 'RBS', 'value': 100 + i}, {'code': 'HB', 'value': 10 + i}]}))
        page[nm] = (p, v)
    fault('')
    same('A', 'B', t=150)
    changed = sum(1 for nm, (p, v) in page.items() if b.get('patient/%d' % p, headers=old)[1]['patient']['id'] != p)
    assert changed >= 1, 'no number changed hands: nothing was tested'
    for i, (nm, (p, v)) in enumerate(page.items()):
        d = ok(b.get('patient/%d' % p, headers=old))
        assert d['patient']['name'] == nm and (d.get('moved') or {}).get(str(v), v) == d['visits'][0]['id'], (nm, d['patient']['name'], d.get('moved'))
        ok(b.put('visit/%d' % v, {'plan': nm}, headers=old))
        ok(b.put('patient/%d' % p, {'chronic': nm}, headers=old))
        ok(b.post('lab', {'patient_id': p, 'visit_id': v, 'code': 'TSH', 'value': 1 + i}, headers=old))
    now = {'X-Rn': mark()}
    for r in D['B'].db("SELECT id, name FROM patients WHERE name LIKE 'سلسلة%'"):
        assert ok(b.get('patient/%d' % r['id'], headers=now))['patient']['name'] == r['name']
    same('A', 'B', t=150)
    for n in 'AB':
        r = D[n].db("SELECT p.name, p.chronic, v.complaint, v.plan, v.id FROM visits v JOIN patients p ON p.id=v.patient_id WHERE p.name LIKE 'سلسلة%'")
        assert len(r) == 7 and all(x['name'] == x['chronic'] == x['complaint'] == x['plan'] for x in r), (n, r)
        r = D[n].db("SELECT p.name, l.code, l.value, v.patient_id = p.id ok FROM labs l JOIN patients p ON p.id=l.patient_id JOIN visits v ON v.id=l.visit_id WHERE p.name LIKE 'سلسلة B%'")
        assert len(r) == 18 and all(x['ok'] and x['value'] == {'RBS': 100, 'HB': 10, 'TSH': 1}[x['code']] + int(x['name'][-1]) for x in r), (n, r)


def test_written_while_deleted_elsewhere():
    """one PC deletes a visit, a whole file, or puts a patient's two files together, while the other one is writing there
    and has no internet: what was written is not lost, on either, and the page that was open goes on"""
    a, b = C['A'], C['B']
    p1, p2, k, x = (new(a, 'يكتب فيه %d' % i) for i in range(4))
    v1, v2 = (ok(a.post('visit', {'patient_id': p}))['id'] for p in (p1, p2))
    vx = ok(a.post('visit', {'patient_id': x, 'complaint': 'قبل الدمج'}))['id']
    same('A', 'B')
    at = {'X-Rn': b.get('patient/%d' % p1, raw=True)[2]['X-Rn']}
    born = {r['id']: r['created_at'] for r in D['B'].db('SELECT id, created_at FROM visits')}
    fault('off')
    time.sleep(1)
    ok(b.put('visit/%d' % v1, {'complaint': 'كتب اثناء الحذف', 'meds': ['KEPT 1'], 'commit_meds': 1}))
    ok(b.post('visit', {'patient_id': p2, 'date': day(-1), 'complaint': 'زيارة في ملف محذوف', 'meds': ['KEPT 2'], 'commit_meds': 1}))
    v3 = ok(b.post('visit', {'patient_id': x, 'date': day(-2), 'complaint': 'زيارة في ملف مدموج'}))['id']
    ok(b.post('lab', {'patient_id': x, 'visit_id': v3, 'code': 'HB', 'value': 12.5}))
    ok(a.delete('visit/%d' % v1))
    ok(a.delete('patient/%d' % p2))
    ok(a.post('merge', {'keep': k, 'drop': x}))
    fault('')
    same('A', 'B', t=150)
    for n in 'AB':
        q = lambda s, *z: [r['x'] for r in D[n].db(s, *z)]
        assert q("SELECT m.line x FROM visit_meds m JOIN visits v ON v.id=m.visit_id JOIN patients p ON p.id=v.patient_id WHERE p.name='يكتب فيه 0' AND v.complaint='كتب اثناء الحذف'") == ['KEPT 1'], n
        assert q("SELECT v.complaint x FROM visits v JOIN patients p ON p.id=v.patient_id WHERE p.name='يكتب فيه 1' AND v.complaint<>''") == ['زيارة في ملف محذوف'], n
        assert sorted(q('SELECT complaint x FROM visits WHERE patient_id=?', k)) == ['زيارة في ملف مدموج', 'قبل الدمج'], n
        assert q('SELECT l.value x FROM labs l JOIN visits v ON v.id=l.visit_id WHERE v.patient_id=?', k) == [12.5], n
        assert not q("SELECT id x FROM patients WHERE name='يكتب فيه 3'"), n
    # the pages that were open on PC B go on writing in the same visits, and the file that was put into the other one opens there
    ok(b.put('visit/%d' % v1, {'plan': 'بعد الحذف'}, headers=dict(at, **{'X-Born': 'visits ' + born[v1]})))
    assert D['B'].db("SELECT plan FROM visits WHERE complaint='كتب اثناء الحذف'")[0]['plan'] == 'بعد الحذف'
    assert ok(b.get('patient/%d' % x, headers=at))['patient']['id'] == k
    wait_for(lambda: any('what was written is kept' in x for x in D['B'].errors()), 60)        # (the log goes into the database in turns)
    same('A', 'B')


def test_empty_visit_left():
    """an empty visit that the other PC already has is not removed at once when its page is left: somebody may be writing in it there"""
    a, b = C['A'], C['B']
    p = new(a, 'زيارة فارغة')
    v = ok(a.post('visit', {'patient_id': p}))['id']
    ok(a.put('visit/%d' % v, {'price': 0}))
    same('A', 'B')
    ok(b.put('visit/%d' % v, {'complaint': 'يكتب هنا'}))
    assert not ok(a.post('visit_tidy', {'id': v}))['removed']
    same('A', 'B')
    assert D['A'].db('SELECT complaint FROM visits WHERE id=?', v)[0]['complaint'] == 'يكتب هنا'


def test_answers_lost_on_the_way():
    n = D['A'].db('SELECT COUNT(*) n FROM patients')[0]['n']
    fault('lost', 3, 'ops_push')
    p = [new(C['A'], 'جواب ضائع %d' % i) for i in range(3)]
    for x in p:
        ok(C['A'].post('visit', {'patient_id': x, 'meds': ['X 1', 'X 2'], 'commit_meds': 0}))
    same('A', 'B', t=150)
    fault('lost', 2, 'push')
    ok(C['B'].post('appt', {'patient_id': D['B'].db('SELECT MAX(id) i FROM patients')[0]['i'], 'name': 'x', 'date': day(5)}))
    same('A', 'B', t=150)
    assert D['B'].db('SELECT COUNT(*) n FROM patients')[0]['n'] == n + 3
    fault('page', 4)
    new(C['B'], 'خادم مشغول')
    same('A', 'B', t=150)


def test_follow_up_changed_elsewhere():
    p = new(C['A'], 'موعد تلقائي يتغير')
    v = ok(C['A'].post('visit', {'patient_id': p}))['id']
    ok(C['A'].put('visit/%d' % v, {'follow_up': day(10)}))
    same('A', 'B')
    v = D['B'].db("SELECT v.id FROM visits v JOIN patients p ON p.id=v.patient_id WHERE p.name='موعد تلقائي يتغير'")[0]['id']
    ok(C['B'].put('visit/%d' % v, {'follow_up': day(12)}))
    same('A', 'B')
    r = D['A'].db("SELECT a.date FROM appointments a JOIN patients p ON p.id=a.patient_id WHERE p.name='موعد تلقائي يتغير' AND a.deleted=0")
    assert r == [{'date': day(12)}], r
    ok(C['B'].delete('visit/%d' % v))
    same('A', 'B')
    assert not D['A'].db("SELECT 1 FROM appointments a JOIN patients p ON p.id=a.patient_id WHERE p.name='موعد تلقائي يتغير' AND a.deleted=0")


def test_two_bookings_same_day():
    p = new(C['A'], 'حجز مزدوج')
    same('A', 'B')
    pb = D['B'].db("SELECT id FROM patients WHERE name='حجز مزدوج'")[0]['id']
    fault('off')
    time.sleep(1)
    ok(C['A'].post('appt', {'patient_id': D['A'].db("SELECT id FROM patients WHERE name='حجز مزدوج'")[0]['id'], 'name': 'حجز مزدوج', 'date': day(4), 'time': '16:00'}))
    ok(C['Bs'].post('appt', {'patient_id': pb, 'name': 'حجز مزدوج', 'date': day(4), 'note': 'من السكرتيرة'}))
    fault('')
    same('A', 'B', t=120)
    time.sleep(3)
    for n in 'AB':
        r = D[n].db("SELECT time, note FROM appointments WHERE date=? AND patient_id=? AND deleted=0", day(4), pb)
        assert len(r) == 1 and r[0] == {'time': '16:00', 'note': 'من السكرتيرة'}, (n, r)


def test_secretary_measures():
    p = new(C['A'], 'قياسات السكرتيرة')
    v = ok(C['A'].post('visit', {'patient_id': p}))['id']
    same('A', 'B')
    pb = D['B'].db("SELECT id FROM patients WHERE name='قياسات السكرتيرة'")[0]['id']
    ok(C['Bs'].post('appt', {'patient_id': pb, 'name': 'x', 'date': T, 'status': 'waiting', 'weight': 77, 'bp_sys': 140, 'bp_dia': 85, 'rbs': 180}))
    same('A', 'B')
    v = D['A'].db("SELECT v.weight, v.bp_sys, v.bp_dia, v.rbs FROM visits v WHERE v.patient_id=?", pb)[0]
    assert v == {'weight': 77, 'bp_sys': 140, 'bp_dia': 85, 'rbs': 180}, v


def test_clock_ahead():
    """the clock of A runs 2 hours ahead: what B changes afterwards still counts"""
    a = D['A'].db('SELECT id, uid FROM appointments WHERE deleted=0 AND date>=? LIMIT 1', T)[0]
    D['A'].db('UPDATE appointments SET note=?, updated_at=? WHERE id=?', 'ساعة متقدمة', int(time.time() * 1000) + 7200000, a['id'])
    wait_for(lambda: D['B'].db('SELECT note FROM appointments WHERE uid=?', a['uid'])[0]['note'] == 'ساعة متقدمة', 60)
    b = D['B'].db('SELECT id FROM appointments WHERE uid=?', a['uid'])[0]['id']
    ok(C['Bs'].put('appt/%d' % b, {'note': 'بعدها'}))
    wait_for(lambda: D['A'].db('SELECT note FROM appointments WHERE uid=?', a['uid'])[0]['note'] == 'بعدها', 60)
    same('A', 'B')


def test_power_cut_and_start_without_internet():
    p = new(C['A'], 'انقطاع كهرباء')
    v = ok(C['A'].post('visit', {'patient_id': p, 'complaint': 'قبل الانقطاع'}))['id']
    D['A'].stop()                                   # the power went; the change was perhaps not sent
    fault('off')
    a = D['A'].start(25)
    print('      opened without internet in %.1f s' % a.started)
    assert a.started < 12
    C['A'] = Client(8821, '2222')
    r = a.db("SELECT complaint FROM visits v JOIN patients p ON p.id=v.patient_id WHERE p.name='انقطاع كهرباء'")
    assert r == [{'complaint': 'قبل الانقطاع'}], r
    v = a.db("SELECT v.id FROM visits v JOIN patients p ON p.id=v.patient_id WHERE p.name='انقطاع كهرباء'")[0]['id']
    ok(C['A'].put('visit/%d' % v, {'plan': 'بدون نت'}))
    fault('')
    same('A', 'B', t=200)
    assert D['B'].db("SELECT plan FROM visits v JOIN patients p ON p.id=v.patient_id WHERE p.name='انقطاع كهرباء'") == [{'plan': 'بدون نت'}]


def test_damaged_database():
    D['B'].stop()
    for x in ('clinic.db-wal', 'clinic.db-shm'):
        if os.path.exists(D['B'].path('data', x)):
            os.remove(D['B'].path('data', x))
    with open(D['B'].path('data', 'clinic.db'), 'r+b') as f:
        f.write(b'\x00' * 60000)
    D['B'].start(120)
    C['B'], C['Bs'] = Client(8822, '2222'), Client(8822, '3333')
    same('A', 'B', t=120)


def test_older_backup_put_back():
    """an older backup is copied over the database of a PC: what was done since then — on this PC too — comes back"""
    b = D['B']
    s, d = sqlite3.connect(b.path('data', 'clinic.db')), sqlite3.connect(b.path('old.db'))
    s.backup(d)
    d.execute('PRAGMA journal_mode=DELETE')
    d.close()
    s.close()
    p = new(C['B'], 'بعد النسخة القديمة')
    ok(C['B'].post('visit', {'patient_id': p, 'complaint': 'x', 'meds': ['ASPIRIN 100 MG'], 'commit_meds': 1}))
    ok(C['B'].post('appt', {'patient_id': p, 'name': 'بعد النسخة القديمة', 'date': day(2)}))
    same('A', 'B')
    b.stop()
    for x in ('clinic.db-wal', 'clinic.db-shm'):
        if os.path.exists(b.path('data', x)):
            os.remove(b.path('data', x))
    os.replace(b.path('old.db'), b.path('data', 'clinic.db'))
    b.start(60)
    C['B'], C['Bs'] = Client(8822, '2222'), Client(8822, '3333')
    same('A', 'B', t=120)
    assert b.db("SELECT 1 FROM appointments a JOIN patients p ON p.id=a.patient_id WHERE p.name='بعد النسخة القديمة' AND a.date=?", day(2))


def test_folder_copied():
    """the program's folder copied to another place with everything in it: two devices, each sees the other's work"""
    a = D['A']
    a.stop()
    e = D['E'] = Prog('E', 8824, cfg(8824))
    for x in ('data',):
        shutil.copytree(a.path(x), e.path(x), dirs_exist_ok=True)
    a.start(40)
    e.start(40)
    C['A'], C['E'] = Client(8821, '2222'), Client(8824, '2222')
    assert json.load(open(a.path('data', 'device.json')))['id'] != json.load(open(e.path('data', 'device.json')))['id']
    x, y = new(C['A'], 'من الاصل'), new(C['E'], 'من النسخة')
    ok(C['A'].post('appt', {'patient_id': x, 'name': 'من الاصل', 'date': day(3)}))
    ok(C['E'].post('appt', {'patient_id': y, 'name': 'من النسخة', 'date': day(3)}))
    same('A', 'E', t=120)
    assert len(a.db('SELECT 1 FROM appointments WHERE date=? AND deleted=0', day(3))) >= 2
    e.stop()


def test_pictures():
    p = D['A'].db('SELECT id FROM patients ORDER BY id LIMIT 1')[0]['id']
    f = ok(C['A'].post('file', {'patient_id': p, 'name': 'x.jpg', 'title': 'صورة', 'mime': 'image/jpeg', 'data': JPG}))['id']
    t0 = time.time()
    wait_for(lambda: D['B'].db('SELECT 1 FROM files WHERE title=?', 'صورة'), 40)
    fb = D['B'].db('SELECT id FROM files WHERE title=?', 'صورة')[0]['id']

    def there():
        c, d, h = C['B'].get('file/%d' % fb, raw=True)
        return c == 200 and base64.b64encode(d).decode() == JPG
    wait_for(there, 60, what='the picture on the other device')
    print('      picture on the other device after %.1f s' % (time.time() - t0))
    same('A', 'B')


def test_sync_code_renewed():
    """the administrator renewed the sync code: the red bar, then the new activation code — nothing typed meanwhile is lost"""
    sql("update clinics set token_hash=_sha('tok-new'), profile = profile || jsonb_build_object('activation', _sha('DDDD-4444'), 'activation_tok', 'tok-new') where code='t1'")
    p = new(C['A'], 'رمز جديد')
    wait_for(lambda: ok(C['A'].get('pc'))['token_bad'], 60, what='the red bar')
    D['A'].stop(); D['A'].start(40)                                # also after a restart it opens and says so
    C['A'] = Client(8821, '2222')
    assert C['A'].post('relink', {'code': 'ZZZZ-0000'})[0] == 400
    for n in 'AB':
        ok(C[n].post('relink', {'code': 'dddd-4444 '}))
    same('A', 'B', t=120)
    wait_for(lambda: not ok(C['A'].get('pc'))['token_bad'], 30)
    assert D['B'].db("SELECT 1 FROM patients WHERE name='رمز جديد'")
    assert json.load(open(D['A'].path('config.json'), encoding='utf-8'))['sync_token'] == 'tok-new'


def test_third_device_later():
    wait_for(lambda: sql("select count(*) from c_t1.live_parts")[0][0] > 0, 60, what='a full copy on the server')
    c = cfg(8823)
    c['sync_token'] = 'tok-new'
    D['C'] = Prog('C', 8823, c).start(120)
    C['C'] = Client(8823, '2222')
    same('A', 'B', 'C', t=150)


def test_everything_at_once():
    """an hour of a busy clinic in a minute, on three devices, with a line that comes and goes"""
    rnd = random.Random(7)
    stop = []
    bad = []

    def work(n):
        c, d, r = C[n], D[n], random.Random(n)
        k = 0
        while not stop:
            k += 1
            try:
                ps = [x['id'] for x in d.db('SELECT id FROM patients ORDER BY id DESC LIMIT 12')]
                vs = [x['id'] for x in d.db('SELECT id FROM visits ORDER BY id DESC LIMIT 12')]
                z = r.random()
                if z < .15:
                    new(c, 'زحمة %s %d' % (n, k), phone='0770%07d' % r.randrange(10 ** 7))
                elif z < .3:
                    c.post('visit', {'patient_id': r.choice(ps), 'complaint': 'c%d' % k})
                elif z < .6:
                    c.put('visit/%d' % r.choice(vs), {r.choice(['plan', 'exam', 'diagnosis', 'notes']): '%s%d' % (n, k), 'meds': ['M%d' % r.randrange(5) for _ in range(r.randrange(4))], 'commit_meds': 1})
                elif z < .7:
                    c.post('lab', {'patient_id': r.choice(ps), 'code': r.choice(['HB', 'TSH', 'CRP']), 'value': r.randrange(100)})
                elif z < .85:
                    c.post('appt', {'patient_id': r.choice(ps), 'name': 'x', 'date': day(r.randrange(5)), 'note': '%s%d' % (n, k)})
                elif z < .92:
                    a = d.db('SELECT id FROM appointments WHERE deleted=0 ORDER BY RANDOM() LIMIT 1')
                    a and c.put('appt/%d' % a[0]['id'], {'status': r.choice(['waiting', 'in', 'done', '']), 'weight': r.randrange(40, 120)})
                elif z < .925:
                    c.post('vaccine', {'patient_id': r.choice(ps), 'name': 'V%d' % k})
                    c.post('orders', {'patient_id': r.choice(ps), 'visit_id': r.choice(vs), 'kind': 'lab', 'items': ['T%d' % k]})
                elif z < .932:
                    c.post('home', {'patient_id': r.choice(ps), 'rows': [{'date': day(-r.randrange(9)), 'kind': 'glu', 'slot': 'fast', 'v1': 90 + r.randrange(90)}]})
                elif z < .937:
                    t = d.db('SELECT id FROM trash ORDER BY RANDOM() LIMIT 1')
                    t and c.post('trash/%d' % t[0]['id'])
                elif z < .95:
                    c.delete('visit/%d' % r.choice(vs))
                elif z < .96 and len(ps) > 8:
                    c.delete('patient/%d' % r.choice(ps))
                elif z < .975 and len(ps) > 8:
                    c.post('merge', {'keep': ps[0], 'drop': ps[1]})
                else:
                    c.put('patient/%d' % r.choice(ps), {'chronic': '%s%d' % (n, k)})
                time.sleep(r.random() * .15)
            except Exception as e:
                bad.append('%s: %r' % (n, e))
    ts = [threading.Thread(target=work, args=(n,)) for n in 'ABC']
    [t.start() for t in ts]
    t0 = time.time()
    while time.time() - t0 < 45:
        time.sleep(rnd.random() * 4)
        fault(*rnd.choice([('off', 1 << 30), ('lost', 2), ('page', 2), ('', 0), ('', 0), ('slow', 2)]))
    stop.append(1)
    [t.join() for t in ts]
    fault('')
    assert not bad, bad[:3]
    same('A', 'B', 'C', t=240)
    for n in 'ABC':
        left = D[n].db('PRAGMA foreign_key_check')
        assert not left, (n, left[:5])
        assert D[n].db('PRAGMA integrity_check') == [{'integrity_check': 'ok'}]


def test_close_button():
    new(C['C'], 'قبل الاغلاق')
    D['C'].pin = '2222'
    t0 = time.time()
    D['C'].close()
    print('      closed in %.1f s' % (time.time() - t0))
    wait_for(lambda: D['A'].db("SELECT 1 FROM patients WHERE name='قبل الاغلاق'"), 60)
    assert time.time() - t0 < 60


EXPECTED = ('conflict:', 'lost:', 'numbers:', 'sync: No internet', 'net:', 'handoff:', 'sync: change', 'sync: a set of', 'files:', 'slow:', 'crash: database not readable')


def test_errors_logged():
    for n in 'ABC':
        e = [x for x in D[n].errors() if not x.startswith(EXPECTED)]
        e = [x for x in e if 'Wrong sync token' not in x and 'server busy' not in x and 'sent a page' not in x and '→ This ' not in x and 'what was written is kept' not in x and 'were missing in its data' not in x and 'FOREIGN' not in x]
        assert not e, '%s:\n%s' % (n, '\n'.join(e[:6]))


def clean(t):
    def f():
        fault('')                                  # nothing left over from the test before
        t()
    f.__name__ = t.__name__
    return f


TESTS = [clean(t) for t in (test_new_clinic, test_second_device, test_both_ways_and_fast, test_new_features_on_two_devices, test_same_numbers_without_internet, test_numbers_that_change_hands,
         test_written_while_deleted_elsewhere, test_empty_visit_left, test_answers_lost_on_the_way,
         test_follow_up_changed_elsewhere, test_two_bookings_same_day, test_secretary_measures, test_clock_ahead,
         test_power_cut_and_start_without_internet, test_damaged_database, test_older_backup_put_back, test_folder_copied, test_pictures, test_sync_code_renewed, test_third_device_later,
         test_everything_at_once, test_close_button, test_errors_logged)]
if __name__ == '__main__':
    srv = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cloud.py'), str(PORT)], stdout=subprocess.PIPE)
    assert srv.stdout.readline().strip() == b'ready'
    bad = 1
    try:
        bad = run(TESTS, set(sys.argv[1:]))
        if bad:
            for n in D:
                print('---- %s\n%s\n%s' % (n, D[n].out()[-2500:], '\n'.join(D[n].errors()[-15:])))
    finally:
        keep = os.environ.get('KEEP')
        for n in D:
            D[n].stop() if keep else D[n].remove()
        srv.kill()
    sys.exit(1 if bad else 0)
