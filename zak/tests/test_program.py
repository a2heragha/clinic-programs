# -*- coding: utf-8 -*-
"""One computer without internet: everything a clinic does in a day, and what can go wrong with a computer
(power cut, damaged files, the icon clicked twice, another program on the port).   python test_program.py [test name …]"""
import base64, datetime, os, signal, socket, sqlite3, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prog import Client, Prog, run, wait_for

P = Prog('one', 8811)
C = {}
T = datetime.date.today().isoformat()
day = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
JPG = base64.b64encode(b'\xff\xd8\xff\xe0' + b'test picture ' * 300).decode()


def ok(r, code=200):
    assert r[0] == code, r
    return r[1]


def new(name='سلمى عبد الله الاختبار', **k):
    return ok(C['d'].post('patient', dict({'name': name, 'gender': 'F', 'age': 40}, **k)))['id']


def test_first_start():
    P.start()
    C['d'] = P.setup()
    C['s'] = Client(P.port, '3333')
    me = ok(C['d'].get('me'))
    assert me['user']['role'] == 'doctor' and not me['setup'], me
    assert Client(P.port).get('me')[0] == 401 or not Client(P.port).get('me')[1].get('user')
    assert Client(P.port).post('login', {'pin': '9999'})[0] == 401
    li = ok(C['d'].get('lists'))
    for k in ('ai_key', 'ai_key_openai', 'sync_token', 'moved_to'):
        assert k not in li['meta'], k


def test_localhost_both_addresses():
    """a browser on «localhost» asks ::1 first: it must be answered there too (Windows waits otherwise)"""
    try:
        s = socket.socket(socket.AF_INET6)
        s.bind(('::1', 0))
        s.close()
    except OSError:
        print('      (no IPv6 on this machine)')
        return
    assert ok(Client(P.port, host='[::1]').get('version')) is not None


def test_patient_and_numbers():
    pid = new(phone='٠٧٧٠١٢٣٤٥٦٧', address='الموصل')
    d = ok(C['d'].get('patient/%d' % pid))
    assert d['patient']['age'] == 40, d['patient']
    assert any(x['id'] == pid for x in ok(C['d'].get('search?q=07701234567')))
    from urllib.parse import quote
    assert any(x['id'] == pid for x in ok(C['d'].get('search?q=' + quote('سلمى عبدالله'.replace('عبدالله', 'عبد الله')))))
    p2 = new('علی کریم')                                  # typed on a Persian keyboard
    assert any(x['id'] == p2 for x in ok(C['d'].get('search?q=' + quote('علي كريم'))))
    v = ok(C['d'].post('visit', {'patient_id': pid}))['id']
    ok(C['d'].put('visit/%d' % v, {'temp': '٣٧٫٥', 'rbs': '5,6', 'weight': '70.5', 'price': '25,000'}))
    r = P.db('SELECT temp, rbs, weight, price FROM visits WHERE id=?', v)[0]
    assert r == {'temp': 37.5, 'rbs': 5.6, 'weight': 70.5, 'price': 25000}, r
    assert C['d'].put('visit/%d' % v, {'temp': 'abc'})[0] == 400


def test_visit_saves_only_changes():
    pid = new('محمد جاسم التجربة')
    v = ok(C['d'].post('visit', {'patient_id': pid}))['id']
    ok(C['d'].put('visit/%d' % v, {'complaint': 'Fever', 'meds': ['AMOXIL 500 MG 1X3', 'PARACET'], 'commit_meds': 0}))
    ids = [r['id'] for r in P.db('SELECT id FROM visit_meds WHERE visit_id=? ORDER BY seq', v)]
    ok(C['d'].put('visit/%d' % v, {'complaint': 'Fever', 'meds': ['AMOXIL 500 MG 1X3', 'PARACETAMOL 500 MG'], 'commit_meds': 0}))
    ok(C['d'].put('visit/%d' % v, {'complaint': 'Fever', 'meds': ['AMOXIL 500 MG 1X3', 'PARACETAMOL 500 MG'], 'commit_meds': 1}))
    r = P.db('SELECT id, line FROM visit_meds WHERE visit_id=? ORDER BY seq', v)
    assert [x['id'] for x in r] == ids and r[1]['line'] == 'PARACETAMOL 500 MG', r
    drugs = {x['line']: x['uses'] for x in P.db('SELECT line, uses FROM drugs')}
    assert 'PARACET' not in drugs and drugs.get('PARACETAMOL 500 MG') == 1, drugs
    ok(C['d'].put('visit/%d' % v, {'meds': ['PARACETAMOL 500 MG', 'AMOXIL 500 MG 1X3'], 'commit_meds': 1}))          # moved
    r2 = P.db('SELECT id, line FROM visit_meds WHERE visit_id=? ORDER BY seq', v)
    assert [x['id'] for x in r2] == ids[::-1], (r2, ids)
    assert {x['line']: x['uses'] for x in P.db('SELECT line, uses FROM drugs')}['AMOXIL 500 MG 1X3'] == 1
    ok(C['d'].put('visit/%d' % v, {'meds': [], 'commit_meds': 1}))
    assert not P.db('SELECT * FROM visit_meds WHERE visit_id=?', v)


def test_sugar_in_the_lab_chart_once():
    pid = new('سكر اختبار')
    v = ok(C['d'].post('visit', {'patient_id': pid}))['id']
    for x in ('1', '15', '150', '150', '155'):
        ok(C['d'].put('visit/%d' % v, {'rbs': x}))
    r = P.db("SELECT value FROM labs WHERE patient_id=? AND code='RBS'", pid)
    assert [x['value'] for x in r] == [155], r
    ok(C['d'].put('visit/%d' % v, {'rbs': ''}))
    assert not P.db("SELECT 1 FROM labs WHERE patient_id=? AND code='RBS'", pid)


def test_follow_up_and_delete():
    pid = new('مراجع اختبار')
    v = ok(C['d'].post('visit', {'patient_id': pid}))['id']
    ok(C['d'].put('visit/%d' % v, {'follow_up': '0002-12-25'}))                      # the year half typed
    assert not P.db('SELECT 1 FROM appointments WHERE patient_id=? AND deleted=0', pid)
    ok(C['d'].put('visit/%d' % v, {'follow_up': day(30)}))
    a = P.db('SELECT date, kind FROM appointments WHERE patient_id=? AND deleted=0', pid)
    assert a == [{'date': day(30), 'kind': 'auto'}], a
    ok(C['d'].put('visit/%d' % v, {'follow_up': day(31)}))
    assert [x['date'] for x in P.db('SELECT date FROM appointments WHERE patient_id=? AND deleted=0', pid)] == [day(31)]
    ok(C['d'].delete('visit/%d' % v))
    assert not P.db('SELECT 1 FROM appointments WHERE patient_id=? AND deleted=0', pid)
    assert C['d'].put('visit/%d' % v, {'complaint': 'x'})[0] == 410


def test_appointments():
    pid = new('موعد اختبار')
    a = ok(C['s'].post('appt', {'patient_id': pid, 'name': 'موعد اختبار', 'date': T, 'time': '17:00'}))['id']
    assert C['s'].post('appt', {'patient_id': pid, 'name': 'موعد اختبار', 'date': T})[0] == 400          # one a day
    ok(C['s'].put('appt/%d' % a, {'weight': '82', 'bp_sys': '150', 'bp_dia': 90, 'status': 'waiting'}))
    v = ok(C['d'].post('visit', {'patient_id': pid}))['id']
    r = P.db('SELECT weight, bp_sys, bp_dia FROM visits WHERE id=?', v)[0]
    assert r == {'weight': 82, 'bp_sys': 150, 'bp_dia': 90}, r
    ok(C['s'].post('weight', {'patient_id': pid, 'weight': 80}))
    assert P.db('SELECT weight FROM visits WHERE id=?', v)[0]['weight'] == 80
    assert any(x['id'] == a for x in ok(C['s'].get('appts?date=' + T)))
    assert C['s'].put('appt/999999', {'weight': 80})[0] == 410
    ok(C['s'].delete('appt/%d' % a))
    assert not any(x['id'] == a for x in ok(C['s'].get('appts?date=' + T)))


def test_deleted_patient():
    pid = new('محذوف اختبار')
    ok(C['s'].post('appt', {'patient_id': pid, 'name': 'محذوف اختبار', 'date': day(3)}))
    ok(C['d'].delete('patient/%d' % pid))
    assert not P.db('SELECT 1 FROM appointments WHERE patient_id=? AND deleted=0', pid)
    assert C['d'].put('patient/%d' % pid, {'name': 'x'})[0] == 410
    assert C['d'].post('visit', {'patient_id': pid})[0] == 410
    assert C['d'].post('lab', {'patient_id': pid, 'code': 'RBS', 'value': 120})[0] == 410
    assert C['s'].post('weight', {'patient_id': pid, 'weight': 80})[0] == 410


def test_merge():
    a, b = new('مكرر اختبار', phone='07701112223'), new('مكرر اختبار', address='بغداد')
    va, vb = ok(C['d'].post('visit', {'patient_id': a}))['id'], ok(C['d'].post('visit', {'patient_id': b, 'date': day(-9)}))['id']
    ok(C['d'].post('lab', {'patient_id': b, 'code': 'HBA1C', 'value': 7.1, 'date': day(-9)}))
    assert any({x['id'] for x in g} >= {a, b} for g in ok(C['d'].get('dups')))
    ok(C['d'].post('merge', {'keep': a, 'drop': b}))
    d = ok(C['d'].get('patient/%d' % a))
    assert {v['id'] for v in d['visits']} == {va, vb} and d['patient']['address'] == 'بغداد' and len(d['labs']) == 1
    assert C['d'].post('merge', {'keep': a, 'drop': b})[0] == 404


def test_number_of_a_deleted_visit():
    """the last visit is deleted and its number goes to a new one: a page still open on the first does not write in the second"""
    a, b = new('رقم اول'), new('رقم ثان')
    v = ok(C['d'].post('visit', {'patient_id': a}))['id']
    ok(C['d'].put('visit/%d' % v, {'complaint': 'x'}, headers={'X-Born': 'visits ' + P.db('SELECT created_at c FROM visits WHERE id=?', v)[0]['c']}))
    old = P.db('SELECT created_at c FROM visits WHERE id=?', v)[0]['c']
    ok(C['d'].delete('visit/%d' % v))
    time.sleep(1.1)
    w = ok(C['d'].post('visit', {'patient_id': b}))['id']
    assert w == v, 'the number was not used again: nothing tested'
    assert C['d'].put('visit/%d' % v, {'complaint': 'خطأ'}, headers={'X-Born': 'visits ' + old})[0] == 410
    assert not P.db('SELECT complaint c FROM visits WHERE id=?', w)[0]['c']
    i = ok(C['d'].post('lab', {'patient_id': a, 'visit_id': w, 'code': 'HB', 'value': 11}))['ids'][0]        # (a visit of another patient)
    assert P.db('SELECT visit_id v FROM labs WHERE id=?', i)[0]['v'] is None


def test_files():
    pid = new('صورة اختبار')
    f = ok(C['d'].post('file', {'patient_id': pid, 'name': 'a.jpg', 'title': 'CBC', 'mime': 'image/jpeg', 'data': JPG}))['id']
    code, d, h = C['d'].get('file/%d' % f, raw=True)
    assert code == 200 and base64.b64encode(d).decode() == JPG and h['ETag']
    assert C['d'].get('file/%d' % f, raw=True, headers={'If-None-Match': h['ETag']})[0] == 304
    assert Client(P.port).get('file/%d' % f, raw=True)[0] == 401
    ok(C['d'].put('file/%d' % f, {'title': 'CBC 2'}))
    ok(C['d'].delete('file/%d' % f))
    assert C['d'].get('file/%d' % f, raw=True)[0] == 404


def test_lab_tests_stay_deleted():
    ok(C['d'].put('lab_test/ZTEST', {'name': 'Test Z', 'unit': 'x'}))
    ok(C['d'].delete('lab_test/ZTEST'))
    codes = [r['code'] for r in P.db('SELECT code FROM lab_tests ORDER BY seq DESC')]
    ok(C['d'].delete('lab_test/' + codes[0]))
    P.stop(); P.start()
    now = [r['code'] for r in P.db('SELECT code FROM lab_tests')]
    assert codes[0] not in now and 'ZTEST' not in now
    ok(C['d'].put('lab_test/' + codes[0], {'name': 'again'}))
    P.stop(); P.start()
    assert codes[0] in [r['code'] for r in P.db('SELECT code FROM lab_tests')]


def test_every_page_answers():
    pid = new('صفحات اختبار')
    v = ok(C['d'].post('visit', {'patient_id': pid, 'complaint': 'x', 'diagnosis': 'HTN'}))['id']
    for u in ('me', 'users', 'mboot', 'mday', 'daycounts?kind=appt&from=%s&to=%s' % (day(-5), day(5)), 'daycounts?kind=visit', 'recall', 'money',
              'mclin/%d' % pid, 'search', 'similar?name=x&phone=07701234567', 'patient/%d' % pid, 'lists', 'appts', 'family_suggest/%d' % pid, 'visits',
              'sync', 'registry?cond=dm', 'registry_counts', 'stats', 'backups', 'dups', 'dash', 'find?text=HTN', 'find?lab=HBA1C&op=>&val=5', 'health',
              'health?full=1', 'pc', 'status', 'errors', '/', '/m', '/app.js', '/app.css', '/ar.js', '/phone.js'):
        r = C['d'].get(u, raw=True)
        assert r[0] == 200, (u, r[:2])
    for u in ('me', 'mboot', 'mday', 'recall', 'patient/%d' % pid, 'lists', 'appts', 'search', 'pc'):
        assert C['s'].get(u)[0] == 200, u
    for u in ('money', 'daycounts?kind=visit', 'mclin/%d' % pid):
        assert C['s'].get(u)[0] == 403, u
    assert C['d'].get('nothing_here')[0] == 404
    assert C['d'].get('/../config.json', raw=True)[0] in (400, 403, 404)


def test_many_at_once():
    """several people save at the same moment: nothing is lost, nobody is turned away"""
    pid = new('ازدحام اختبار')
    vs = [ok(C['d'].post('visit', {'patient_id': pid, 'date': day(-i)}))['id'] for i in range(8)]
    bad = []

    def save(v, k):
        c = Client(P.port, '2222')
        for i in range(12):
            r = c.put('visit/%d' % v, {'plan': '%d-%d' % (k, i), 'meds': ['DRUG %d MG' % j for j in range(i % 4)], 'commit_meds': 0})
            r2 = c.get('patient/%d' % pid)
            if r[0] != 200 or r2[0] != 200:
                bad.append((r, r2[0]))
    ts = [threading.Thread(target=save, args=(v, k)) for k, v in enumerate(vs)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert not bad, bad[:3]
    assert {r['plan'] for r in P.db('SELECT plan FROM visits WHERE patient_id=?', pid)} == {'%d-11' % k for k in range(8)}


def test_closed_page_is_not_an_error():
    n = len(P.errors())
    for _ in range(5):
        s = socket.create_connection(('127.0.0.1', P.port))
        s.sendall(b'GET /app.js HTTP/1.1\r\nHost: x\r\n\r\n')
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b'\x01\x00\x00\x00\x00\x00\x00\x00' if os.name != 'nt' else b'\x01\x00\x00\x00')
        s.close()
    time.sleep(1)
    assert P.up() and len(P.errors()) == n, P.errors()[n:]


def test_icon_clicked_twice():
    q = subprocess.run([sys.executable, os.path.join('app', 'server.py')], cwd=P.root, env=P.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    assert q.returncode == 0, q
    assert P.up() and P.proc.poll() is None, 'the first one must go on'


def test_restart_itself():
    """the update button's restart: the new program takes over from the old one"""
    code = ("import sys, os; sys.argv=['app/server.py']; sys.path.insert(0,'app'); import subprocess, time\n"
            "p=subprocess.Popen([sys.executable,'app/server.py','--no-browser'],stdout=open('out2.txt','ab'),stderr=subprocess.STDOUT); time.sleep(1.5); print(p.poll(), 'pid', p.pid); sys.stdout.flush(); os._exit(0)")
    q = subprocess.run([sys.executable, '-c', code], cwd=P.root, env=P.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    assert b'None' in q.stdout, 'a program started for a restart waits for the old one: %r' % q.stdout
    P.stop()                                              # the old one ends …
    wait_for(P.up, 30, what='the new program')            # … and the waiting one answers
    assert ok(C['d'].get('me'))['user']
    EXTRA.append(int(q.stdout.split(b'pid')[1].split()[0]))
    kill_extra()
    P.start()


EXTRA = []                 # programs started by another one than this test


def kill_extra():
    while EXTRA:
        try:
            os.kill(EXTRA.pop(), signal.SIGTERM)
        except OSError:
            pass
    wait_for(lambda: not P.up(), 20, what='the program to end')


def test_damaged_settings_file():
    P.stop()
    with open(P.path('config.json'), encoding='utf-8') as f:
        good = f.read()
    with open(P.path('config.json.bak'), 'w', encoding='utf-8') as f:
        f.write(good)
    with open(P.path('config.json'), 'w') as f:
        f.write('\x00' * 200)                             # what a power cut leaves
    P.start()
    assert ok(C['d'].get('me'))['user']


def test_backup():
    ok(C['d'].post('backup'))
    f = wait_for(lambda: [x for x in os.listdir(P.path('backups')) if x.endswith('_manual.db')], 20, what='a backup')[0]
    c = sqlite3.connect(P.path('backups', f))
    assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok' and c.execute('SELECT COUNT(*) FROM patients').fetchone()[0] > 5
    c.close()
    r = ok(C['d'].post('backup2', {'path': P.root}))
    assert r['usb']['present'] and r['usb']['last'], r
    ok(C['d'].post('backup2', {'path': ''}))


def test_no_errors_were_logged():
    e = [x for x in P.errors() if not x.startswith(('lost:', 'server: POST /api/lab', 'server: POST /api/file'))]
    assert not e, '\n'.join(e)


TESTS = [test_first_start, test_localhost_both_addresses, test_patient_and_numbers, test_visit_saves_only_changes, test_sugar_in_the_lab_chart_once,
         test_follow_up_and_delete, test_appointments, test_deleted_patient, test_merge, test_files, test_lab_tests_stay_deleted, test_every_page_answers,
         test_many_at_once, test_closed_page_is_not_an_error, test_icon_clicked_twice, test_restart_itself, test_damaged_settings_file, test_backup,
         test_no_errors_were_logged]
if __name__ == '__main__':
    try:
        bad = run(TESTS)
        if bad:
            print(P.out()[-4000:])
    finally:
        kill_extra() if EXTRA else None
        P.remove()
    sys.exit(1 if bad else 0)
