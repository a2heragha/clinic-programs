# -*- coding: utf-8 -*-
"""One computer without internet: everything a clinic does in a day, and what can go wrong with a computer
(power cut, damaged files, the icon clicked twice, another program on the port).   python test_program.py [test name …]"""
import base64, datetime, os, shutil, signal, socket, sqlite3, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prog import APP, Client, Prog, run, wait_for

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
    assert C['s'].post('appt', {'patient_id': pid, 'name': 'محذوف اختبار', 'date': day(4)})[0] == 410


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


def switch(*names, v='1'):
    ok(C['d'].put('meta', {'f_' + n: v for n in names}))


def test_new_features_are_off():
    n = ok(C['d'].get('news'))
    assert len(n['features']) >= 17 and not any(f['on'] for f in n['features']), n['features']
    rel = [r['id'] for r in n['releases']]
    assert all(f['ar'] and f['text'] and f['en'] and f['rel'] in rel for f in n['features']) and rel == sorted(rel, reverse=True) and len(set(rel)) == len(rel), rel
    assert C['s'].get('news')[0] == 403
    p = new('ميزات مطفأة', phone='07701110000')
    v = ok(C['d'].post('visit', {'patient_id': p, 'complaint': 'first text', 'plan': 'x'}))['id']
    ok(C['d'].put('patient/%d' % p, {'phone': '07702220000'}))
    ok(C['d'].post('orders', {'patient_id': p, 'kind': 'lab', 'items': ['TSH']}))
    a = ok(C['d'].post('appt', {'patient_id': p, 'name': 'ميزات مطفأة', 'date': T}))['id']
    ok(C['d'].put('appt/%d' % a, {'status': 'waiting'}))
    ok(C['d'].delete('visit/%d' % v))
    for t in ('trash', 'history', 'orders', 'appt_times'):
        assert not P.db('SELECT 1 FROM ' + t), t
    d = ok(C['d'].get('dash'))
    assert d['orders'] is None and d['report'] is None
    ok(C['d'].delete('patient/%d' % p))
    assert not P.db('SELECT 1 FROM trash')


def test_recycle_bin():
    switch('trash')
    p, q = new('مريض السلة', phone='07701234999'), new('قريب السلة')
    ok(C['d'].post('link', {'a_id': q, 'b_id': p, 'relation': 'Son'}))
    v = ok(C['d'].post('visit', {'patient_id': p, 'date': day(-20), 'complaint': 'cough', 'diagnosis': 'Pneumonia', 'follow_up': day(5), 'meds': ['AMOXIL 500 MG', 'PANADOL'], 'commit_meds': 1}))['id']
    lab = ok(C['d'].post('lab', {'patient_id': p, 'visit_id': v, 'code': 'HBA1C', 'value': 8.1}))['ids'][0]
    f = ok(C['d'].post('file', {'patient_id': p, 'visit_id': v, 'mime': 'image/jpeg', 'data': JPG}))['id']
    ok(C['d'].post('appt', {'patient_id': p, 'name': 'مريض السلة', 'date': day(9)}))
    ok(C['d'].delete('visit/%d' % v))
    d = ok(C['d'].get('patient/%d' % p))
    assert not d['visits'] and d['labs'][0]['visit_id'] is None and [a['date'] for a in d['appointments']] == [day(9)], d
    t = ok(C['d'].get('trash'))
    assert len(t) == 1 and t[0]['kind'] == 'visit' and t[0]['text'] == 'Pneumonia' and t[0]['left'] == 30, t
    assert C['s'].get('trash')[0] == 403 and C['s'].post('trash/%d' % t[0]['id'])[0] == 403
    r = ok(C['d'].post('trash/%d' % t[0]['id']))
    d = ok(C['d'].get('patient/%d' % p))
    assert d['visits'][0]['id'] == r['visit_id'] and d['visits'][0]['meds'] == ['AMOXIL 500 MG', 'PANADOL'] and d['labs'][0]['visit_id'] == r['visit_id'] and d['files'][0]['visit_id'] == r['visit_id'], d
    assert sorted(a['date'] for a in d['appointments']) == [day(5), day(9)]
    ok(C['d'].delete('patient/%d' % p))
    assert not C['d'].get('patient/%d' % p)[1] or C['d'].get('patient/%d' % p)[0] != 200
    t = ok(C['d'].get('trash'))[0]
    n = ok(C['d'].post('trash/%d' % t['id']))['patient_id']
    d = ok(C['d'].get('patient/%d' % n))
    assert d['patient']['phone'] == '07701234999' and d['visits'][0]['complaint'] == 'cough' and d['labs'][0]['value'] == 8.1 and [x['name'] for x in d['family']] == ['قريب السلة'], d
    assert sorted(a['date'] for a in d['appointments']) == [day(5), day(9)], d['appointments']
    assert C['d'].get('file/%d' % d['files'][0]['id'], raw=True)[1] == base64.b64decode(JPG)          # his picture opens
    assert C['d'].post('trash/%d' % t['id'])[0] == 404
    # the visit of a patient who is gone; and what is older than a month
    v = d['visits'][0]['id']
    ok(C['d'].delete('visit/%d' % v))
    ok(C['d'].delete('patient/%d' % n))
    t = {x['kind']: x['id'] for x in ok(C['d'].get('trash'))}
    assert C['d'].post('trash/%d' % t['visit'])[0] == 409
    ok(C['d'].post('trash/%d' % t['patient']))
    ok(C['d'].post('trash/%d' % t['visit']))
    ok(C['d'].delete('trash'))
    assert not ok(C['d'].get('trash'))


def test_record_of_changes():
    switch('history')
    p = new('مريض التعديلات', phone='07701230001')
    v = ok(C['d'].post('visit', {'patient_id': p}))['id']
    for t in ('Fev', 'Fever', 'Fever for three days', 'Fever for three days, cough'):                  # typing is one sitting, not four changes
        ok(C['d'].put('visit/%d' % v, {'complaint': t}))
    assert not ok(C['d'].get('history/%d' % p))
    ok(C['d'].put('visit/%d' % v, {'complaint': 'x'}))                                                 # the text is wiped
    ok(C['d'].put('patient/%d' % p, {'phone': '07701230002'}))
    lab = ok(C['d'].post('lab', {'patient_id': p, 'visit_id': v, 'code': 'HB', 'value': 11}))['ids'][0]
    ok(C['d'].put('lab/%d' % lab, {'value': 12}))
    ok(C['d'].delete('lab/%d' % lab))
    h = ok(C['d'].get('history/%d' % p))
    assert [(r['field'], r['old']) for r in h] == [('value', '12'), ('value', '11'), ('phone', '07701230001'), ('complaint', 'Fever for three days, cough')], h
    assert h[0]['by'] and h[3]['visit'] == T
    ok(C['s'].put('patient/%d' % p, {'phone': '07701230003'}))
    assert ok(C['d'].get('history/%d' % p))[0]['by'] != h[0]['by']
    for r in h:
        ok(C['d'].post('history/%d' % r['id']))
    d = ok(C['d'].get('patient/%d' % p))
    assert d['visits'][0]['complaint'] == 'Fever for three days, cough' and d['patient']['phone'] == '07701230001' and d['labs'][0]['value'] == 11, d
    assert 'x' in [r['old'] for r in ok(C['d'].get('history/%d' % p))]                                 # what was there before the old text came back


def test_secretary_permissions():
    import json
    p = new('مريض السكرتيرة', phone='07701239999', address='الزهور')
    v = ok(C['d'].post('visit', {'patient_id': p, 'diagnosis': 'Hidden diagnosis', 'price': 25}))['id']
    f = ok(C['d'].post('file', {'patient_id': p, 'mime': 'image/jpeg', 'data': JPG}))['id']
    a = ok(C['s'].post('appt', {'patient_id': p, 'name': 'مريض السكرتيرة', 'date': day(3)}))['id']
    d = ok(C['s'].get('patient/%d' % p))
    assert d['patient']['phone'] == '07701239999' and 'visit_list' not in d and C['s'].get('file/%d' % f)[0] == 403 and C['s'].get('sec_money')[0] == 403
    ok(C['d'].put('meta', {'sec_perm': json.dumps({'phone': 0, 'address': 0, 'family': 0, 'edit': 0, 'appt_del': 0, 'add': 0, 'upload': 0, 'visits': 1, 'files': 1, 'money': 1})}))
    assert ok(C['s'].get('patient/%d' % p))['patient']['phone'], 'not switched on: nothing may change'
    switch('secperm')
    d = ok(C['s'].get('patient/%d' % p))
    assert not d['patient']['phone'] and not d['patient']['address'] and d['visit_list'][0]['diagnosis'] == 'Hidden diagnosis' and d['files'][0]['id'] == f, d
    assert '07701239999' not in str([C['s'].get(x)[1] for x in ('appts?date=' + day(3), 'search?q=%D8%A7%D9%84%D8%B3%D9%83', 'mboot', 'mday?date=' + day(3), 'recall')])
    assert any(r['price'] == 25 for r in ok(C['s'].get('sec_money'))['rows']) and C['s'].get('file/%d' % f, raw=True)[0] == 200
    for r in (C['s'].delete('appt/%d' % a), C['s'].put('patient/%d' % p, {'name': 'y'}), C['s'].post('patient', {'name': 'y'}), C['s'].post('file', {'patient_id': p, 'mime': 'image/jpeg', 'data': JPG}), C['s'].get('family_suggest/%d' % p)):
        assert r[0] == 403, r
    ok(C['d'].put('meta', {'sec_perm': json.dumps({'phone': 0})}))
    ok(C['s'].put('patient/%d' % p, {'name': 'مريض السكرتيرة', 'phone': '', 'gender': 'F'}))         # her form had no phone to show
    assert ok(C['d'].get('patient/%d' % p))['patient']['phone'] == '07701239999'
    ok(C['s'].delete('appt/%d' % a))
    assert C['s'].put('meta', {'sec_perm': '{}'})[0] == 403 and ok(C['d'].get('patient/%d' % p))['patient']['phone']
    switch('secperm', v='0')
    assert ok(C['s'].get('patient/%d' % p))['patient']['phone']


def test_requests_without_a_result():
    switch('orders')
    p = new('مريض الطلبات')
    r = ok(C['d'].post('orders', {'patient_id': p, 'kind': 'lab', 'items': ['HbA1c', 'Lipid profile', 'GUE', 'TSH']}))
    assert len(r['ids']) == 4 and not ok(C['d'].post('orders', {'patient_id': p, 'kind': 'lab', 'items': ['TSH']}))['ids']          # printed twice
    ok(C['d'].post('orders', {'patient_id': p, 'kind': 'img', 'items': ['MRI — Brain (with contrast)', 'Ultrasound — Abdomen']}))
    left = lambda: [o['item'] for o in ok(C['d'].get('patient/%d' % p))['orders']]
    assert len(left()) == 6 and not ok(C['d'].get('orders_late'))
    P.db('UPDATE orders SET date=?', day(-15))
    late = ok(C['d'].get('orders_late'))
    assert late[0]['patient_id'] == p and late[0]['days'] == 15 and len(late[0]['items']) == 6, late
    ok(C['d'].post('lab', {'patient_id': p, 'date': day(-2), 'items': [{'code': 'HBA1C', 'value': 7}, {'code': 'LDL', 'value': 90}]}))
    assert left() == ['GUE', 'TSH', 'MRI — Brain (with contrast)', 'Ultrasound — Abdomen']
    f = ok(C['d'].post('file', {'patient_id': p, 'mime': 'image/jpeg', 'data': JPG, 'title': 'brain mri'}))['id']
    ok(C['d'].put('file/%d' % f, {'kind': 'MRI'}))
    assert left() == ['GUE', 'TSH', 'Ultrasound — Abdomen'], left()
    ok(C['d'].put('orders', {'ids': [o['id'] for o in ok(C['d'].get('patient/%d' % p))['orders']][:1]}))
    assert left() == ['TSH', 'Ultrasound — Abdomen']


def test_waiting_time_and_home_readings():
    switch('waits', 'vaccines', 'homebp')
    p = new('مريض الانتظار')
    a = ok(C['d'].post('appt', {'patient_id': p, 'name': 'مريض الانتظار', 'date': T}))['id']
    ok(C['s'].put('appt/%d' % a, {'status': 'waiting'}))
    P.db('UPDATE appt_times SET at=at-1500000')
    ok(C['s'].put('appt/%d' % a, {'status': 'waiting'}))                                              # pressed twice: the first counts
    ok(C['d'].put('appt/%d' % a, {'status': 'in'}))
    w = ok(C['d'].get('waits'))
    assert w[0]['day'] == T and w[0]['n'] == 1 and w[0]['avg'] == 25, w
    assert ok(C['s'].get('appts?date=' + T)) and ok(C['s'].get('waits'))[0]['avg'] == 25
    ok(C['d'].put('appt/%d' % a, {'status': ''}))
    assert not ok(C['d'].get('waits'))
    ok(C['d'].post('home', {'patient_id': p, 'rows': [{'date': T, 'kind': 'bp', 'slot': 'am', 'v1': 140, 'v2': 90}, {'date': T, 'kind': 'bp', 'slot': 'pm', 'v1': 13, 'v2': 8}]}))
    ok(C['d'].post('home', {'patient_id': p, 'rows': [{'date': T, 'kind': 'bp', 'slot': 'am', 'v1': 150, 'v2': 95}]}))
    h = ok(C['d'].get('home/%d' % p))
    assert [(r['v1'], r['v2']) for r in h] == [(150, 95)], h
    x = ok(C['d'].post('vaccine', {'patient_id': p, 'name': 'Influenza', 'date': day(-3)}))['id']
    ok(C['d'].put('vaccine/%d' % x, {'patient_id': p, 'name': 'Influenza', 'date': day(-4)}))
    assert ok(C['d'].get('vaccines/%d' % p))[0]['date'] == day(-4)
    q = new('نفس المريض')
    ok(C['d'].post('merge', {'keep': q, 'drop': p}))
    assert ok(C['d'].get('vaccines/%d' % q)) and ok(C['d'].get('home/%d' % q))
    ok(C['d'].delete('vaccine/%d' % x))
    assert not ok(C['d'].get('vaccines/%d' % q))


def test_monthly_report_and_backup_test():
    switch('monthly', 'bktest')
    m = (datetime.date.today().replace(day=1) - datetime.timedelta(days=1)).isoformat()
    p = new('مريض الشهر الماضي')
    ok(C['d'].post('visit', {'patient_id': p, 'date': m, 'diagnosis': 'Migraine <b>\nAnaemia', 'price': 25}))
    d = ok(C['d'].get('dash'))
    assert d['report']['m'] == m[:7], d['report']
    h = ok(C['d'].get('month_html?m=' + m[:7]))['html']
    assert 'Migraine &lt;b&gt;' in h and 'مريض الشهر الماضي' not in h
    assert C['d'].get('month_html?m=2026-13')[0] == 400 and C['s'].get('months')[0] == 403
    ok(C['d'].post('report_seen'))
    assert ok(C['d'].get('dash'))['report'] is None
    ok(C['d'].post('backup'))
    wait_for(lambda: [f for f in os.listdir(P.path('backups')) if f.endswith('_manual.db')], 20)
    r = ok(C['d'].post('backup_test'))
    assert r['ok'] and r['patients'] == r['now_patients'] > 0, r
    assert ok(C['d'].get('health'))['bktest']['ok']
    many = [new('بعد النسخة %d' % i) for i in range(r['patients'] + 25)]             # an import after the copy: not «the copy is incomplete»
    r = ok(C['d'].post('backup_test'))
    assert r['ok'] and r['patients'] == r['now_patients'], r
    for i in many:
        ok(C['d'].delete('patient/%d' % i))
    f = max((os.path.join(P.path('backups'), f) for f in os.listdir(P.path('backups')) if f.endswith('.db')), key=os.path.getmtime)
    with open(f, 'r+b') as x:                                                     # a damaged copy is noticed
        x.seek(5000)
        x.write(b'\x55' * 60000)
    r = ok(C['d'].post('backup_test'))
    assert not r['ok'] and r['error'], r
    os.remove(f)


def test_backup_of_an_older_version_put_back():
    ok(C['d'].post('backup'))
    wait_for(lambda: [f for f in os.listdir(P.path('backups')) if f.endswith('_manual.db')], 20)
    f = [f for f in os.listdir(P.path('backups')) if f.endswith('_manual.db')][-1]
    n = 'clinic_2026-01-01_0000_old.db'
    os.replace(P.path('backups', f), P.path('backups', n))
    c = sqlite3.connect(P.path('backups', n))
    for t in ('trash', 'history', 'orders', 'vaccines', 'home', 'appt_times'):
        c.execute('DROP TABLE ' + t)
    c.commit()
    c.close()
    ok(C['d'].post('restore', {'name': n}))
    C['d'], C['s'] = Client(P.port, '2222'), Client(P.port, '3333')
    switch('trash', 'orders', 'history')
    p = new('بعد الاسترجاع')
    ok(C['d'].post('orders', {'patient_id': p, 'kind': 'lab', 'items': ['TSH']}))
    assert ok(C['d'].get('patient/%d' % p))['orders']
    ok(C['d'].delete('patient/%d' % p))
    assert ok(C['d'].get('trash'))[0]['title'] == 'بعد الاسترجاع'
    os.remove(P.path('backups', n))


def test_prescription_code():
    import re, zlib
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    lines = ['METFORMIN 850 MG TAB 1*2 بعد الأكل', 'VITAMIN D 50000 IU كبسولة اسبوعيا']
    u = ok(C['d'].post('rx_link', {'clinic': 'عيادة', 'date': T, 'follow_up': day(30), 'lines': lines}))['url']
    with open(os.path.join(here, 'zak', 'app', 'newfeats.py'), encoding='utf-8') as f:
        s = f.read()
    d = eval(re.search(r"RX_DICT = (\(.*?'\))\n", s, re.S).group(1))
    data = u.split('#A')[1]
    z = zlib.decompressobj(-15, zdict=d.encode('utf-8'))
    assert z.decompress(base64.urlsafe_b64decode(data + '=' * (-len(data) % 4))).decode('utf-8').split('\n') == ['عيادة', T, day(30)] + lines
    import hashlib                                                                 # the codes already printed need the same dictionary for ever
    assert hashlib.md5(d.encode('utf-8')).hexdigest() == '7be21b961f7b8cb35649730372f6bd07'
    p = os.path.join(here, 'rx', 'index.html')
    if os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            import json
            assert json.loads(re.search(r'var DICT = (".*?");', f.read()).group(1)) == d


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
    new = [e for e in P.errors()[n:] if 'test of the backup' not in str(e)]      # (the damaged backup of an earlier test, said late on a slow Windows)
    assert P.up() and not new, new


def test_icon_clicked_twice():
    q = subprocess.run([sys.executable, os.path.join('app', 'server.py')], cwd=P.root, env=P.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    assert q.returncode == 0, q
    assert P.up() and P.proc.poll() is None, 'the first one must go on'


def test_what_is_asked_of_windows():
    """the desktop's icon and the program's own browser window, without PowerShell"""
    src = ''.join(open(os.path.join(APP, f), encoding='utf-8').read() for f in os.listdir(APP) if f.endswith('.py'))
    assert "'powershell'" not in src and 'EncodedCommand' not in src
    if os.name != 'nt':
        return
    sys.path.insert(0, APP)
    import winos
    d = os.path.join(P.root, 'مجلد العيادة')
    os.makedirs(d, exist_ok=True)
    bat, lnk = os.path.join(d, 'تشغيل فهو يشفين.bat'), os.path.join(d, 'فهو يشفين.lnk')
    open(bat, 'w').write('@echo off\r\necho started> "%~dp0started.txt"\r\n')
    winos.shortcut(lnk, bat, d, os.path.join(APP, 'static', 'icon.ico'))
    os.startfile(lnk)
    wait_for(lambda: os.path.exists(os.path.join(d, 'started.txt')), 20, what='the icon to start the program')
    assert os.path.isdir(winos.desktop()), winos.desktop()
    q = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)', os.path.join(d, 'Browser-Profile')])
    exe = os.path.basename(sys.executable).lower()
    me = wait_for(lambda: winos.processes((exe,), os.path.join(d, 'browser-profile')), 10, what='the command line to be read')
    assert q.pid in me or len(me) == 1, (q.pid, me)               # (a virtual environment starts the real Python as another process)
    assert not winos.processes(('chrome.exe',), os.path.join(d, 'browser-profile'))
    for pid in me:
        winos.end(pid)
    assert q.wait(10) is not None


def test_folder_of_a_dental_clinic():
    """this program unpacked over a dental clinic's folder: the dental program is put back and opens the clinic's data"""
    azher = os.path.join(os.path.dirname(os.path.dirname(APP)), 'azher', 'app')
    port = 8879
    d = Prog('dental', port, {'port': port, 'handoff': False})
    try:
        shutil.copytree(azher, d.path('dental'), ignore=shutil.ignore_patterns('__pycache__', 'update_source.json'))
        os.makedirs(d.path('data'))
        code = "import sys; sys.path.insert(0, 'dental'); import common; c = common.connect('data/clinic.db'); common.init_schema(c); c.execute(\"INSERT INTO patients(name, name_norm) VALUES('مراجع اسنان', 'مراجع اسنان')\"); c.commit()"
        subprocess.run([sys.executable, '-X', 'utf8', '-c', code], cwd=d.root, check=True)
        for n in (1, 2):                                       # the second time: the dental program by itself
            d.start(90)
            r = Client(port).ask('GET', '/', raw=True)
            assert r[0] == 200 and b'app.js' in r[1], r[:2]
            assert not os.path.exists(d.path('app', 'activate.py')) and not os.path.exists(d.path('dental'))
            assert d.db('SELECT name FROM patients')[0]['name'] == 'مراجع اسنان'
            assert not d.db("SELECT 1 FROM sqlite_master WHERE name='visits'")
            if os.name == 'nt':
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(d.proc.pid)], stdout=subprocess.DEVNULL)
            else:
                subprocess.run(['pkill', '-9', '-P', str(d.proc.pid)])
            d.stop()
            time.sleep(1)
    finally:
        d.remove()


def test_the_window_says_why_it_stopped():
    """an error at the start used to close the window without a word"""
    d = Prog('broken', 8878, {'port': 'x', 'handoff': False, 'activation': False})
    try:
        r = subprocess.run([sys.executable, os.path.join('app', 'server.py'), '--no-browser'], cwd=d.root, env=d.env, capture_output=True, timeout=60)
        out = r.stdout.decode('utf-8', 'replace') + r.stderr.decode('utf-8', 'replace')
        assert r.returncode and 'The program stopped' in out and 'ValueError' in out, out[-800:]
    finally:
        d.remove()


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
    e = [x for x in P.errors() if not x.startswith(('lost:', 'server: POST /api/lab', 'server: POST /api/file'))
         and not (x.startswith('backup: The test of the backup failed') and ('malformed' in x or 'تالفة' in x))]          # (the copy this test damaged)
    assert not e, '\n'.join(e)


TESTS = [test_first_start, test_localhost_both_addresses, test_patient_and_numbers, test_visit_saves_only_changes, test_sugar_in_the_lab_chart_once,
         test_follow_up_and_delete, test_appointments, test_deleted_patient, test_merge, test_files, test_lab_tests_stay_deleted, test_new_features_are_off, test_recycle_bin, test_record_of_changes, test_secretary_permissions,
         test_requests_without_a_result, test_waiting_time_and_home_readings, test_monthly_report_and_backup_test, test_backup_of_an_older_version_put_back, test_prescription_code, test_every_page_answers,
         test_many_at_once, test_closed_page_is_not_an_error, test_icon_clicked_twice, test_what_is_asked_of_windows, test_folder_of_a_dental_clinic, test_the_window_says_why_it_stopped, test_restart_itself, test_damaged_settings_file, test_backup,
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
