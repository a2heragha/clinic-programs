# -*- coding: utf-8 -*-
"""Dr. Zakaria's clinic (29/12/2026): a picture of the secretary on the doctor's screen at once (bell.py), and the results read by the
AI, looked at by the doctor and filed (sheets.py, static/sheet.js). Two devices, the test server, a stand-in for the AI, a browser.
Needs PostgreSQL, psycopg and Playwright.   python test_fast.py [test name …]"""
import base64, datetime, json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.update(TEST_PORT='8096', TEST_DB='clinic_tests_fast')
import test_sync as S                                                    # noqa: E402
from prog import Client, Prog, run, wait_for                             # noqa: E402
from test_ui import Page, png                                            # noqa: E402
from playwright.sync_api import sync_playwright                          # noqa: E402
ok, D, C, X = S.ok, S.D, {}, {}
T = datetime.date.today().isoformat()
SHOTS = os.environ.get('SHOTS')
AI = {'next': None, 'asked': [], 'fail': 0, 'slow': 0}


class Ai(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        AI['asked'].append(b)
        time.sleep(AI['slow'])
        if AI['fail']:
            AI['fail'] -= 1
            d, code = b'{"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}', 529
        else:
            d, code = json.dumps({'content': [{'type': 'tool_use', 'id': 'x', 'name': 'answer', 'input': AI['next']}], 'stop_reason': 'tool_use', 'usage': {'input_tokens': 1000, 'output_tokens': 100}}).encode(), 200
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(d)))
        self.end_headers()
        self.wfile.write(d)


LAB = {'type': 'lab', 'date': T, 'patient': 'مراجع النتائج السريعة', 'labs': [{'code': 'HBA1C', 'value': 8.2, 'as_written': 'HbA1c 8.2 %'}, {'code': 'CREAT', 'value': '0.9', 'as_written': '80 umol/L'},
       {'code': 'NOSUCH', 'value': 1}], 'other': [{'name': 'Anti-TPO', 'value': 34, 'unit': 'IU/mL', 'range': '0 - 35'}], 'unclear': ['ESR']}
REP = {'type': 'report', 'date': '2026-12-20', 'patient': 'شخص آخر تماما', 'labs': [], 'kind': 'US', 'title': 'Abdominal ultrasound', 'findings': 'Liver 16 cm, bright echotexture. GB: 12 mm stone.',
       'conclusion': 'Fatty liver grade II. Gallstone 12 mm.'}


def pic(name, seed=0):
    return {'name': name, 'mime': 'image/png', 'data': base64.b64encode(png(300 + seed, 420)).decode()}


def shot(n):
    if SHOTS:
        X['d'].p.screenshot(path=os.path.join(SHOTS, n + '.png'))


def test_two_devices_with_the_quick_line():
    env = {'FY_BELL': '1', 'CLINIC_AI_URL': 'http://127.0.0.1:8095/ai'}
    S.sql("update clinics set code='zak' where code='t1' returning code")     # (the program asks the server which clinic it is)
    for n, port in (('A', 8851), ('B', 8852)):
        c = dict(S.cfg(port), clinic_code='zak')
        d = D[n] = Prog(n, port, c, dict(env, CLINIC_PC_ID='pc-' + n))
        d.start(90)
        if n == 'A':
            C['A'] = d.setup()                                             # the doctor
            C['sA'] = Client(port, '3333')
            C['p'] = S.new(C['A'], 'مراجع النتائج السريعة', phone='07701112223')
            wait_for(lambda: S.waiting(d) == 0, 40, what='the first changes')
        else:
            C['B'], C['s'] = Client(port, '2222'), Client(port, '3333')     # the secretary works on this one
    wait_for(lambda: all(C[x].get('/api/pulse')[1]['line'] for x in 'AB'), 40, what='the line of both devices')


def test_picture_on_the_doctors_screen_at_once():
    b = X['b'].new_context(viewport={'width': 1280, 'height': 820})
    X['d'] = g = Page(b)
    g.p.goto('http://127.0.0.1:8851/')
    g.pin()
    g.go('#/today')
    g.p.wait_for_timeout(2500)
    took = []
    for i in range(4):
        t = time.time()
        fid = ok(C['s'].post('file', dict(pic('p%d.png' % i, i), patient_id=C['p'])))['id']
        g.p.wait_for_function('n => { const c = document.querySelector(".shnew"); return c && +c.dataset.n >= n && [...document.querySelectorAll(".shnew img")].every(i => i.complete && i.naturalWidth > 0); }', arg=i + 1, timeout=9000)
        took.append(round(time.time() - t, 1))
        g.p.wait_for_timeout(700)
    print('      seconds from the secretary to the doctor\'s screen:', took)
    assert sorted(took)[2] <= 4, took
    shot('1_arrival')
    g.clean()


def test_without_the_line_as_before():
    """the bell's part of the server is away: the pictures still come, with the usual rounds"""
    n = len(ok(C['A'].get('patient/%d' % C['p']))['files'])
    S.fault('off', 3)
    ok(C['s'].post('file', dict(pic('q.png', 9), patient_id=C['p'])))
    wait_for(lambda: len(ok(C['A'].get('patient/%d' % C['p']))['files']) == n + 1, 60, what='the picture after a cut')
    f = ok(C['A'].get('patient/%d' % C['p']))['files'][0]['id']
    wait_for(lambda: C['A'].get('file/%d' % f, raw=True)[0] == 200, 40, what='the picture itself')
    S.fault()


def test_read_looked_at_and_filed():
    g, p = X['d'], C['p']
    ok(C['A'].put('meta', {'f_aisheet': '1', 'ai_key': 'sk-test'}))
    wait_for(lambda: D['B'].db("SELECT v FROM meta WHERE k='f_aisheet'"), 30, what='the switch on the other device')
    AI.update(next=LAB, asked=[])
    ok(C['s'].post('file', dict(pic('cbc.png', 20), patient_id=p)))
    wait_for(lambda: [x for x in ok(C['A'].get('sheets')) if x['st'] == 'ready'], 25, what='the reading at the doctor\'s')
    assert not ok(C['A'].get('patient/%d' % p))['labs'], 'nothing is written before the doctor\'s look'
    v = ok(C['A'].post('visit', {'patient_id': p}))['id']
    g.p.reload()
    g.go('#/p/%d?v=%d' % (p, v), '#filesCard', state='attached')
    g.p.click('#shPill')
    g.p.wait_for_selector('#shGo')
    assert 'مراجع النتائج السريعة' in g.p.inner_text('#mbox') and not g.p.query_selector('.shwarn >> text=name on the sheet')
    assert g.p.locator('[data-r]').count() == 2                             # the unknown code is not offered
    g.p.wait_for_timeout(400)
    shot('2_labs')
    g.p.fill('[data-r="0"] [data-v]', '8.3')
    g.p.click('summary >> text=not in your list')
    g.p.check('[data-o="0"] [data-ok]')
    g.p.click('#shGo')
    wait_for(lambda: len(ok(C['A'].get('patient/%d' % p))['labs']) == 3, 15, what='the values')
    l = {x['code']: x for x in ok(C['A'].get('patient/%d' % p))['labs']}
    assert l['HBA1C']['value'] == 8.3 and l['CREAT']['value'] == 0.9 and l['HBA1C']['visit_id'] == v and l['ANTITPO']['value'] == 34, l
    t = [x for x in ok(C['A'].get('lists'))['lab_tests'] if x['code'] == 'ANTITPO'][0]
    assert t['unit'] == 'IU/mL' and t['high'] == 35, t
    assert len(AI['asked']) == 1
    g.clean()


def test_report_with_another_name():
    g, p = X['d'], C['p']
    AI.update(next=REP, asked=[], fail=0)
    ok(C['s'].post('file', dict(pic('us.png', 30), patient_id=p)))
    g.p.wait_for_selector('#shPill', timeout=25000)
    g.p.click('#shPill')
    g.p.wait_for_selector('#shC')
    assert 'شخص آخر' in g.p.inner_text('.shwarn')
    shot('3_report')
    g.dialogs.clear()
    g.p.click('#shGo')
    wait_for(lambda: 'Fatty liver' in (ok(C['A'].get('patient/%d' % p))['visits'][0]['imaging'] or ''), 15, what='the conclusion in today\'s visit')
    assert g.dialogs and 'شخص آخر' in g.dialogs[0]
    f = [x for x in ok(C['A'].get('patient/%d' % p))['files'] if x['kind'] == 'US'][0]
    assert f['date'] == '2026-12-20' and f['title'] == 'Abdominal ultrasound' and 'Liver 16 cm' in f['findings'], f
    g.p.wait_for_function('() => !document.querySelector("#shPill")', timeout=8000)
    wait_for(lambda: S.waiting(D['A']) == 0 and S.waiting(D['B']) == 0, 40, what='the exchange')
    wait_for(lambda: len(ok(C['B'].get('patient/%d' % p))['labs']) == 3, 30, what='the values on the other device')
    assert C['s'].get('sheets')[0] == 403                                   # not for the secretary
    g.clean()


def test_weak_line_and_not_a_result():
    g, p = X['d'], C['p']
    AI.update(next={'type': 'other', 'labs': []}, asked=[], fail=1)
    ok(C['A'].post('file', dict(pic('id.png', 40), patient_id=p)))          # by the doctor himself
    wait_for(lambda: len(AI['asked']) >= 2, 40, what='a second try')
    wait_for(lambda: [r for r in D['A'].db('SELECT ai FROM files ORDER BY id DESC LIMIT 1') if r['ai'] and json.loads(r['ai'])['s'] == 'none'], 20, what='the answer')
    assert not [x for x in ok(C['A'].get('sheets')) if x['st'] == 'ready']
    g.p.set_viewport_size({'width': 390, 'height': 800})
    AI.update(next=LAB, fail=0)
    ok(C['s'].post('file', dict(pic('cbc2.png', 50), patient_id=p)))
    g.p.wait_for_selector('#shPill', timeout=25000)
    g.p.click('#shPill')
    g.p.wait_for_selector('#shGo')
    g.p.wait_for_timeout(400)
    assert 'in the file: 8.3' in g.p.inner_text('#mbox')                    # what is in the file already is said
    assert g.p.evaluate('() => document.documentElement.scrollWidth <= innerWidth + 1')
    shot('4_phone')
    g.p.click('#shNo')
    g.p.wait_for_function('() => !document.querySelector("#shPill")', timeout=8000)
    assert [x for x in ok(C['A'].get('patient/%d' % p))['labs'] if x['code'] == 'HBA1C'][0]['value'] == 8.3
    g.clean()


def test_other_clinics_do_not_see_it():
    a = D['Z'] = Prog('Z', 8853, dict({'port': 8853, 'handoff': False, 'activation': False}, clinic_code='razan'))
    a.start(60)
    c = a.setup()
    n = ok(c.get('news'))
    assert not [f for f in n['features'] if f['id'] == 'aisheet'] and not [r for r in n['releases'] if r.get('only')]
    ok(c.put('meta', {'f_aisheet': '1'}))
    assert c.get('/api/pulse')[1]['on'] is False


TESTS = [test_two_devices_with_the_quick_line, test_picture_on_the_doctors_screen_at_once, test_without_the_line_as_before, test_read_looked_at_and_filed,
         test_report_with_another_name, test_weak_line_and_not_a_result, test_other_clinics_do_not_see_it]
if __name__ == '__main__':
    threading.Thread(target=ThreadingHTTPServer(('127.0.0.1', 8095), Ai).serve_forever, daemon=True).start()
    srv = subprocess.Popen([sys.executable, os.path.join(HERE, 'cloud.py'), str(S.PORT)], stdout=subprocess.PIPE)
    assert srv.stdout.readline().strip() == b'ready'
    bad = 1
    try:
        with sync_playwright() as pw:
            X['b'] = pw.chromium.launch()
            bad = run(TESTS, set(sys.argv[1:]))
            if bad:
                for n in D:
                    print('---- %s\n%s\n%s' % (n, D[n].out()[-1500:], D[n].errors()[-6:]))
            X['b'].close()
    finally:
        for n in D:
            D[n].stop()
            D[n].remove()
        srv.kill()
    sys.exit(1 if bad else 0)
