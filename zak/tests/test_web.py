# -*- coding: utf-8 -*-
"""The browser version (web/), for phones that take no APK: the same program inside a page, beside a PC of the clinic.
First opening with the activation code, both directions of the exchange, pictures, a page killed in the middle, no internet,
two pages at once, a new version with the button, a version that does not start.
Needs PostgreSQL (PGHOST …), psycopg, Playwright and npm.   python test_web.py [test name …]   CHROME=path: another browser"""
import base64, json, os, shutil, subprocess, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_sync as S
import web
from prog import run, wait_for
from playwright.sync_api import sync_playwright

X = {}
PC, WEB_PORT = 8871, 8872
day, T = S.day, S.T


class Phone:
    """the page on a phone: its own profile folder, so it can be closed and opened again like a real one"""
    def __init__(self, name='phone'):
        self.dir = os.path.join(X['tmp'], name)
        self.errs, self.dialogs, self.log = [], [], []

    def open(self, wait=True):
        self.ctx = X['pw'].chromium.launch_persistent_context(self.dir, executable_path=os.environ.get('CHROME') or None, viewport={'width': 390, 'height': 800}, locale='en-GB',
                                                              args=['--no-proxy-server', '--no-sandbox', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'], is_mobile=True, has_touch=True, device_scale_factor=2,
                                                              user_agent='Mozilla/5.0 (Phone; OpenHarmony 5.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36 ArkWeb/5.0 Mobile HuaweiBrowser/5.1')
        self.p = self.page()
        if wait:
            self.ready()
        return self

    def page(self):
        p = self.ctx.new_page()
        p.on('pageerror', lambda e: self.errs.append('page: ' + str(e)[:300]))
        p.on('console', lambda m: self.log.append(m.text[:600]))
        p.on('dialog', lambda d: (self.dialogs.append(d.message), d.accept()))
        p.goto(X['site'].url)
        return p

    @property
    def f(self):
        try:
            self.p.evaluate('0')                               # (Playwright learns of new frames only while it is asked something)
        except Exception:                                      # the page is loading itself anew
            return None
        return next((x for x in self.p.frames if '/web/app/' in x.url), None)

    def ready(self, t=90, sel='#pin, #top:not(.hidden)'):
        try:
            wait_for(lambda: self.f, t, what='the program in the page')
            self.f.wait_for_selector(sel, timeout=t * 1000)
        except Exception as e:
            raise AssertionError('%s\n%s\n%s' % (e, self.p.inner_text('body')[:500], '\n'.join(self.log[-25:])))

    def activate(self, code):
        self.ready(sel='#c')
        self.f.fill('#c', code)
        self.f.click('#go')

    def pin(self, v='2222'):
        self.f.wait_for_selector('#pin', timeout=60000)
        self.f.type('#pin', v, delay=40)
        self.f.wait_for_selector('#top:not(.hidden)', timeout=30000)

    def api(self, method, path, body=None):
        r = self.f.evaluate('''async ([m, p, b]) => { const r = await fetch('/api/' + p, {method: m, headers: {'Content-Type': 'application/json'}, body: b === null ? undefined : JSON.stringify(b)});
            const t = await r.text(); let j; try { j = JSON.parse(t); } catch (e) { j = t.slice(0, 300); } return [r.status, j]; }''', [method, path, body])
        assert r[0] == 200, (method, path, r)
        return r[1]

    def go(self, h, sel='#view > *'):
        self.f.evaluate('h => { location.hash = h; }', h)
        self.p.wait_for_timeout(150)
        self.f.wait_for_selector(sel, timeout=20000)

    def table(self, q):
        """what is written in the store of this browser, read as after a start"""
        return self.api('GET', q)

    def kill(self):
        """swiped away: nothing is saved on the way out"""
        self.ctx.close()

    def clean(self):
        e, self.errs = self.errs, []
        assert not e, '\n'.join(e[:8])


def pc():
    return S.C['A']


def patients(names, who, t=60):
    def look():
        q = 'search?q=' + urllib.parse.quote(names)
        r = S.ok(who.get(q)) if hasattr(who, 'get') else who.api('GET', q)
        r = r if isinstance(r, list) else r.get('rows') or []
        return next((x for x in r if x['name'] == names), None)
    return wait_for(look, t, 0.7, 'the patient «%s» to arrive' % names)


def test_first_opening():
    # an oncology clinic of two doctors, as the one this was made for
    S.sql("""update clinics set specialty='oncology', profile = profile || '{"doctors":[{"name":"د. اول","title":"اختصاص الأورام"},{"name":"د. ثان","title":"اختصاص الأورام"}],"rx":"preprinted_a5"}'
             where code='t1' returning code""")
    a = S.device('A', PC).start(90)
    S.C['A'] = a.setup()
    X['p1'] = S.new(pc(), 'مريض من الحاسبة', phone='07701234567')
    v = S.ok(pc().post('visit', {'patient_id': X['p1'], 'complaint': 'Cough', 'meds': ['AMOXIL 500 MG'], 'commit_meds': 1}))['id']
    S.ok(pc().post('file', {'patient_id': X['p1'], 'visit_id': v, 'date': T, 'title': 'CBC', 'mime': 'image/jpeg', 'data': S.JPG}))
    wait_for(lambda: S.waiting(a) == 0, 60, what='the PC to send its data')
    S.sql("update clinics set profile = profile || jsonb_build_object('activation', _sha('AAAA-1111'), 'activation_tok', 'tok-t1') where code='t1' returning code")
    h = X['phone'] = Phone().open(wait=False)
    h.activate('0000-0000')
    wait_for(lambda: h.f.inner_text('#m') not in ('', '…'), 20, what='the answer to a wrong code')
    h.f.fill('#c', 'aaaa1111')
    h.f.click('#go')
    h.ready(120, '#pin')
    h.pin()
    p = patients('مريض من الحاسبة', h)
    h.go('#/p/%d' % p['id'], '#view .card')
    h.clean()


def test_both_ways():
    h = X['phone']
    n = h.api('POST', 'patient', {'name': 'مريض من الهاتف', 'gender': 'F', 'age': 44, 'phone': '07709998888'})['id']
    v = h.api('POST', 'visit', {'patient_id': n, 'complaint': 'Headache', 'diagnosis': 'Migraine', 'meds': ['PARACETAMOL 500 MG'], 'commit_meds': 1})['id']
    h.api('POST', 'appt', {'patient_id': n, 'name': 'مريض من الهاتف', 'date': day(3), 'time': '17:00'})
    p = patients('مريض من الهاتف', pc())
    full = S.ok(pc().get('patient/%d' % p['id']))
    assert 'Migraine' in json.dumps(full, ensure_ascii=False), 'the visit did not arrive'
    wait_for(lambda: [x for x in S.ok(pc().get('appts?date=' + day(3))) if x['name'] == 'مريض من الهاتف'], 60, what='the appointment on the PC')
    S.new(pc(), 'مريض ثان من الحاسبة')
    patients('مريض ثان من الحاسبة', h)
    X['v'] = v


def test_pictures():
    h = X['phone']
    p = patients('مريض من الحاسبة', h)
    f = h.api('GET', 'patient/%d' % p['id'])['files'][0]
    size = lambda i: h.f.evaluate('''async i => { const r = await fetch('/api/file/' + i); return [r.status, r.headers.get('content-type'), (await r.arrayBuffer()).byteLength]; }''', i)
    want = len(base64.b64decode(S.JPG))
    wait_for(lambda: size(f['id']) == [200, 'image/jpeg', want], 40, 1, 'the picture of the PC on the phone')
    mine = base64.b64encode(b'\xff\xd8\xff\xe0' + os.urandom(90000)).decode()
    g = h.api('POST', 'file', {'patient_id': p['id'], 'date': T, 'title': 'Skin', 'mime': 'image/jpeg', 'data': mine})
    assert size(g['id'])[2] == 90004
    X['mine'] = (g['id'], 90004)

    def there():
        l = [x for x in S.ok(pc().get('patient/%d' % p['id']))['files'] if x['title'] == 'Skin']
        r = pc().get('file/%d' % l[0]['id'], raw=True) if l else None
        return r and r[0] == 200 and r[1] == base64.b64decode(mine)
    wait_for(there, 60, 1, 'the phone\'s picture on the PC')
    # the pictures are not kept in the memory of the page: only in the store
    with h.ctx.expect_page() as np:
        h.f.evaluate("webGo('/api/file/%d')" % g['id'])
    np.value.wait_for_load_state()
    assert '/web/app/api/file/' in np.value.url, np.value.url
    np.value.close()


def test_killed_in_the_middle():
    h = X['phone']
    for i in range(12):
        h.api('PUT', 'visit/%d' % X['v'], {'plan': 'plan number %d' % i})
    h.f.evaluate("fetch('/api/patient', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: 'أثناء الإغلاق', gender: 'M', age: 30})}); 0")
    h.kill()                                                   # what was answered «saved» must be there; the last one: all of it, or nothing
    t0 = time.time()
    h.open()
    print('   opened again in %.1f s' % (time.time() - t0))
    assert h.f.query_selector('#top:not(.hidden)') or h.f.query_selector('#pin')
    if h.f.query_selector('#pin'):
        h.pin()
    p = patients('مريض من الهاتف', h)
    assert 'plan number 11' in json.dumps(h.api('GET', 'patient/%d' % p['id']), ensure_ascii=False), 'a saved change is lost'
    r = h.f.evaluate("async i => { const r = await fetch('/api/file/' + i); return (await r.arrayBuffer()).byteLength; }", X['mine'][0])
    assert r == X['mine'][1], 'the picture is not in the store: %s' % r
    h.clean()


def test_no_internet():
    h = X['phone']
    S.fault('off')
    web.H.down = True                                          # GitHub does not answer either
    try:
        h.kill()
        h.open()
        p = h.api('POST', 'patient', {'name': 'بلا إنترنت', 'gender': 'M', 'age': 61})['id']
        h.api('POST', 'visit', {'patient_id': p, 'complaint': 'Fever'})
        t0 = time.time()
        for _ in range(10):
            h.api('GET', 'search?q=%D8%A8')
        assert time.time() - t0 < 8, 'the pages wait for the internet'
        h.kill()
        h.open()
        patients('بلا إنترنت', h)
    finally:
        S.fault('')
        web.H.down = False
    patients('بلا إنترنت', pc(), 120)


def test_page_while_the_server_is_slow():
    """the exchange waits for the internet: the pages are answered meanwhile, saving too"""
    h = X['phone']
    S.fault('slow')
    try:
        slow = []
        for i in range(12):
            t0 = time.time()
            h.api('PUT', 'visit/%d' % X['v'], {'plan': 'while slow %d' % i}) if i % 2 else h.api('GET', 'search?q=%D8%A8')
            slow.append(time.time() - t0)
            h.p.wait_for_timeout(700)
        print('   the slowest answer %.2f s' % max(slow))
        assert max(slow) < 3, slow
    finally:
        S.fault('')


def test_browser_stops_the_service_worker():
    """a phone's browser stops it whenever it likes, also in the middle of an exchange: the program goes on"""
    h = X['phone']
    cdp = h.ctx.new_cdp_session(h.p)
    cdp.send('ServiceWorker.enable')
    S.fault('slow', 6)
    try:
        for i in range(8):
            cdp.send('ServiceWorker.stopAllWorkers')
            h.p.wait_for_timeout(400 if i % 2 else 1300)
            h.api('PUT', 'visit/%d' % X['v'], {'plan': 'stopped %d' % i})
    finally:
        S.fault('')
    p = patients('مريض من الهاتف', pc())
    wait_for(lambda: 'stopped 7' in json.dumps(S.ok(pc().get('patient/%d' % p['id']))), 60, 1, 'the last change on the PC')
    assert h.p.evaluate("document.querySelector('#boot').style.display") == 'none', h.p.inner_text('#boot')


def test_two_pages():
    h = X['phone']
    q = h.page()
    q.wait_for_selector('button', timeout=15000)
    assert 'صفحة أخرى' in q.inner_text('#s')
    q.click('button')
    old, h.p = h.p, q
    h.ready()
    assert 'صفحة أخرى' in old.inner_text('#s')
    patients('بلا إنترنت', h)
    old.close()


def test_new_version():
    h = X['phone']
    was = h.api('GET', 'version')
    run_ = os.path.join(web.REPO, 'web', 'run')
    main = os.path.join(run_, 'webmain.py')
    with open(main, encoding='utf-8') as f:
        text = f.read()
    try:
        with open(main, 'w', encoding='utf-8') as f:
            f.write(text + '\nNEWER = 1\n')
        i = X['site'].build()
        assert i['id'] != X['id']
        r = h.api('POST', 'update_check', {})
        assert r['ready'], r
        h.f.evaluate("typeof pcCheck === 'function' && pcCheck()")
        h.f.wait_for_selector('#updBtn', timeout=30000)
        h.p.wait_for_timeout(3000)
        rel = lambda: h.p.evaluate('FY.get("release")')
        assert rel()['cur']['id'] == X['id'], 'used without the button'
        h.f.click('#updBtn')
        h.f.click('#updOk')
        wait_for(lambda: rel()['cur']['id'] == i['id'] and not rel().get('fresh'), 60, what='the new version')
        h.ready()
        patients('بلا إنترنت', h)
        # a version that does not start: back to the one before by itself
        with open(main, 'w', encoding='utf-8') as f:
            f.write(text + '\nraise SystemError("broken")\n')
        j = X['site'].build()
        assert h.api('POST', 'update_check', {})['ready']
        h.f.evaluate("api('POST', '/api/update_now', {})")
        wait_for(lambda: rel()['cur']['id'] == i['id'] and rel().get('bad') == j['id'], 90, 1, 'the version before to come back')
        h.p.reload()
        h.ready()
        patients('بلا إنترنت', h)
        assert not h.api('POST', 'update_check', {})['ready'], 'the broken version is offered again'
    finally:
        with open(main, 'w', encoding='utf-8') as f:
            f.write(text)
        X['site'].build()
    assert was['version'] == h.api('GET', 'version')['version']


def test_new_loader():
    """the page itself and its service worker changed on GitHub: used at the next opening"""
    h = X['phone']
    d = os.path.join(web.REPO, 'web')
    keep = {n: open(os.path.join(d, n), encoding='utf-8').read() for n in ('sw.js', 'index.html')}
    name = keep['sw.js'].split("const LOADER = '")[1].split("'")[0]
    try:
        for n, a, b in (('sw.js', name, 'fy-loader-test'), ('index.html', '<title>', '<meta name="newer"><title>')):
            assert a in keep[n]
            with open(os.path.join(d, n), 'w', encoding='utf-8') as f:
                f.write(keep[n].replace(a, b, 1))
        h.kill()
        h.open()
        wait_for(lambda: h.p.evaluate("navigator.serviceWorker.getRegistration().then(r => { r.update(); return !!r.waiting; })"), 30, 1, 'the new one to be fetched')
        h.kill()
        h.open()
        assert h.p.evaluate("!!document.querySelector('meta[name=newer]')"), 'the old page'
        assert h.p.evaluate('caches.keys()') == ['fy-files', 'fy-loader-test'], h.p.evaluate('caches.keys()')
        patients('بلا إنترنت', h)
    finally:
        for n, t in keep.items():
            with open(os.path.join(d, n), 'w', encoding='utf-8') as f:
                f.write(t)


def test_every_page():
    """every page and every part of the settings, with the new features switched on: no error, nothing wider than the phone"""
    h = X['phone']
    a, v = patients('مريض من الهاتف', h)['id'], X['v']
    news = json.loads(open(os.path.join(web.REPO, 'zak', 'app', 'static', 'news.json'), encoding='utf-8').read())
    h.api('PUT', 'meta', {'f_' + f['id']: '1' for f in news['features']})
    h.api('PUT', 'patient/%d' % a, {'chronic': 'Hypertension', 'allergies': 'Penicillin'})
    for d in (0, -40):
        h.api('POST', 'lab', {'patient_id': a, 'date': day(d), 'items': [{'code': 'CREAT', 'value': 1.9}, {'code': 'HB', 'value': 9.1}, {'code': 'ANC', 'value': 1.2}]})
    h.api('POST', 'appt', {'patient_id': a, 'name': 'مريض من الهاتف', 'date': T, 'time': '18:00'})
    h.go('#/home')
    h.p.reload()
    h.p.wait_for_timeout(500)
    h.ready(sel='#top:not(.hidden)')
    h.go('#/home', '.kpis')
    assert not h.f.query_selector('#bkWarn') and not h.f.query_selector('#hUsb'), 'the backup of a computer is asked of a phone'

    def visit(x):
        h.go('#/' + x)
        h.p.wait_for_timeout(300)
        try:
            h.clean()
        except AssertionError as e:
            raise AssertionError('page #/%s: %s' % (x, e))
        w = h.f.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
        assert w <= 1, '#/%s is %d px wider than the phone' % (x, w)
    for x in ('home', 'today', 'new', 'log', 'calc', 'calc?p=%d&v=%d' % (a, v), 'reg?c=dm', 'stats', 'money', 'find?text=migraine', 'edit/%d' % a, 'p/%d' % a, 'p/%d?v=%d' % (a, v), 'settings'):
        visit(x)
    tabs = h.f.evaluate('[...document.querySelectorAll(".vtabs [data-tab]")].map(b => b.dataset.tab)')
    assert len(tabs) >= 18, tabs
    for t in tabs:
        visit('settings?tab=' + t)
    h.go('#/p/%d?v=%d' % (a, v), '#pRx')
    h.f.evaluate('window.PRINTED = 0; window.print = () => { PRINTED++; window.dispatchEvent(new Event("afterprint")); }')
    h.f.evaluate("document.querySelector('#pRx').click()")
    wait_for(lambda: h.f.evaluate('PRINTED'), 20, what='the prescription to be printed')
    h.p.wait_for_timeout(4000)                                 # (the program takes its hidden printing frame away after 3 s)
    # the microphone works inside the page, and a task without a key says so instead of failing
    assert h.f.evaluate("navigator.mediaDevices.getUserMedia({audio: true}).then(s => { s.getTracks().forEach(t => t.stop()); return s.getAudioTracks().length; })") == 1
    r = h.f.evaluate("fetch('/api/ai_test', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}).then(async r => [r.status, await r.text()])")
    assert r[0] in (200, 400), r
    h.clean()


def test_close_button():
    h = X['phone']
    h.api('POST', 'patient', {'name': 'قبل الإغلاق', 'gender': 'M', 'age': 20})
    h.f.wait_for_selector('#pcOff', timeout=30000, state='attached')
    h.f.evaluate("document.querySelector('#pcOff').click()")
    h.p.wait_for_function("document.querySelector('#s').textContent.includes('أُغلق')", timeout=60000)
    patients('قبل الإغلاق', pc(), 20)
    h.p.click('#b button')
    h.ready()


def test_same_data():
    """at the end the phone holds what the PC holds"""
    h = X['phone']
    a = S.D['A']
    count = lambda t: a.db('SELECT COUNT(*) n FROM ' + t)[0]['n']

    def same():
        r = h.api('GET', 'health')
        X['health'] = r
        return S.waiting(a) == 0 and not r.get('unsent')
    wait_for(same, 60, 1, 'nothing waiting')
    for name in ('مريض من الحاسبة', 'مريض من الهاتف', 'مريض ثان من الحاسبة', 'بلا إنترنت', 'قبل الإغلاق'):
        x, y = patients(name, h), patients(name, pc())
        p, q = h.api('GET', 'patient/%d' % x['id']), S.ok(pc().get('patient/%d' % y['id']))
        for k in ('visits', 'files', 'labs'):
            assert len(p.get(k) or []) == len(q.get(k) or []), (name, k)
        assert x['id'] == y['id'], name
    e = [r for r in h.api('GET', 'errors')['rows'] if r['src'] in ('server', 'thread', 'crash', 'browser', 'sync') and not r['msg'].startswith('No internet')]
    assert not e, e[:3]
    h.clean()


TESTS = [test_first_opening, test_both_ways, test_pictures, test_killed_in_the_middle, test_no_internet, test_page_while_the_server_is_slow, test_browser_stops_the_service_worker, test_two_pages,
         test_new_version, test_new_loader, test_every_page, test_close_button, test_same_data]

if __name__ == '__main__':
    import tempfile
    X['tmp'] = tempfile.mkdtemp(prefix='fy_web_')
    srv = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cloud.py'), str(S.PORT)], stdout=subprocess.PIPE)
    assert srv.stdout.readline().strip() == b'ready', 'PostgreSQL'
    X['site'] = web.Site(WEB_PORT, {'FY_SB_URL': S.SB, 'FY_BK_URL': 'http://127.0.0.1:9/none'})
    X['id'] = X['site'].info['id']
    code = 1
    try:
        with sync_playwright() as pw:
            X['pw'] = pw
            code = run(TESTS, set(sys.argv[1:]))
            if code and X.get('phone'):
                print('---- the page\n' + '\n'.join(X['phone'].log[-60:]))
    finally:
        for p in S.D.values():
            p.remove()
        srv.kill()
        X['site'].close()
        shutil.rmtree(X['tmp'], ignore_errors=True)
    sys.exit(code)
