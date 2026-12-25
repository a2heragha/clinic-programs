# -*- coding: utf-8 -*-
"""The pages as a doctor and a secretary use them (Chromium through Playwright): every page and dialog opens without an error,
and nothing typed is lost or written in another patient's file — also when the program stops, is slow, or signs the user out.
python test_ui.py [test name …]"""
import datetime, json, os, struct, sys, time, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prog import APP, Client, Prog, run, wait_for
sys.path.insert(0, APP)
import common, opsync                                                  # noqa: E402  (the program's own exchange, for one test)
from playwright.sync_api import sync_playwright

T = datetime.date.today().isoformat()
day = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
PORT = 8831
X = {}


def cfg(spec):
    return {'port': PORT, 'update': {'repo': ''}, 'handoff': False, 'activation': False, 'clinic_name': 'عيادة الاختبار', 'specialty': spec, 'clinic_code': 'test',
            'clinic_profile': {'doctors': [{'name': 'د. تجربة', 'title': 'طب'}]}}


def png(w=300, h=420):
    raw = b''.join(b'\x00' + bytes((x * 255 // w, y * 255 // h, 120)[k] for x in range(w) for k in range(3)) for y in range(h))
    ch = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw)) + ch(b'IEND', b'')


class Page:
    def __init__(self, ctx):
        self.errs, self.dialogs, self.answer = [], [], {}
        self.p = ctx.new_page()
        self.p.on('pageerror', lambda e: self.errs.append('page: ' + str(e)[:300]))
        self.p.on('console', lambda m: m.type == 'error' and 'Failed to load resource' not in m.text and self.errs.append('console: ' + m.text[:300]))
        self.p.on('dialog', self.dlg)

    def dlg(self, d):
        self.dialogs.append(d.message)
        no = any(k in d.message for k in self.answer.get('no', ()))
        d.dismiss() if no else d.accept(self.answer.get('text', '') if d.type == 'prompt' else None) if d.type == 'prompt' else d.accept()

    def go(self, h, sel='#view > *', t=15000, state='visible'):
        self.p.evaluate('h => { location.hash = h; }', h)
        self.p.wait_for_timeout(120)
        self.p.wait_for_function('() => !document.querySelector("#view").classList.contains("leaving")', timeout=t)
        self.p.wait_for_selector(sel, timeout=t, state=state)

    def pin(self, v='2222'):
        self.p.wait_for_selector('#pin', timeout=15000)
        self.p.type('#pin', v, delay=40)
        self.p.wait_for_selector('#top:not(.hidden)', timeout=15000)
        self.p.wait_for_timeout(300)

    def clean(self):
        e, self.errs = self.errs, []
        assert not e, '\n'.join(e[:8])


def start(spec='internal', wide=True):
    if 'pg' in X:
        X['ctx'].close()
        X['prog'].remove()
    P = X['prog'] = Prog('ui', PORT, cfg(spec)).start()
    X['c'] = P.setup()
    X['ctx'] = X['br'].new_context(viewport={'width': 1400, 'height': 900} if wide else {'width': 390, 'height': 800}, locale='en-GB')
    X['ctx'].add_init_script('window.OPENED = []; window.open = u => { OPENED.push(u); return null; }; window.print = () => { window.PRINTED = (window.PRINTED || 0) + 1; };')
    X['pg'] = g = Page(X['ctx'])
    g.p.goto('http://localhost:%d/' % PORT)
    g.pin()
    return P, g


def ok(r):
    assert r[0] == 200, r
    return r[1]


def new(name, **k):
    return ok(X['c'].post('patient', dict({'name': name, 'gender': 'F', 'age': 50, 'phone': '07701234567'}, **k)))['id']


def visit(pid, **k):
    return ok(X['c'].post('visit', dict({'patient_id': pid}, **k)))['id']


def val(q, *a):
    r = X['prog'].db(q, *a)
    return list(r[0].values())[0] if r else None


def saved():
    X['pg'].p.wait_for_function('() => !Q.items.length && !Q.running && !VIS.timer', timeout=20000)


def test_every_page():
    P, g = start()
    a = new('فحص الصفحات', chronic='Type 2 diabetes\nHypertension', allergies='Penicillin')
    v = visit(a, complaint='Cough', diagnosis='Pneumonia', bp_sys=150, bp_dia=95, weight=80, height=170, follow_up=day(3))
    X['c'].put('visit/%d' % v, {'meds': ['AMOXIL 500 MG 1X3', 'WARFARIN 5 MG', 'DICLOFENAC 50 MG'], 'commit_meds': 1})
    visit(a, date=day(-40), diagnosis='Diabetes', plan='CT chest', meds=['METFORMIN 500 MG'], weight=84)
    for d in (0, -40, -200):
        ok(X['c'].post('lab', {'patient_id': a, 'date': day(d), 'items': [{'code': 'CREAT', 'value': 1.9}, {'code': 'HBA1C', 'value': 8.1 + d / 100}, {'code': 'K', 'value': 5.8}]}))
    ok(X['c'].post('appt', {'patient_id': a, 'name': 'فحص الصفحات', 'date': T, 'time': '17:00'}))
    for h in ('home', 'today', 'today?date=' + day(1), 'new', 'log', 'log?from=%s&to=%s' % (day(-90), T), 'calc', 'calc?p=%d&v=%d' % (a, v), 'reg?c=dm', 'reg?c=htn&f=off', 'reg?c=dm&f=zzz',
              'stats', 'stats?per=all', 'money', 'find?text=pneumonia', 'find?lab=HBA1C&op=>&val=7', 'edit/%d' % a, 'p/%d' % a, 'p/%d?v=%d' % (a, v), 'p/999999', 'edit/999999'):
        g.go('#/' + h)
        g.p.wait_for_timeout(250)
        try:
            g.clean()
        except AssertionError as e:
            raise AssertionError('page #/%s: %s' % (h, e))
    g.go('#/settings')
    n = g.p.evaluate('[...document.querySelectorAll(".vtabs [data-tab]")].map(b => b.dataset.tab)')
    assert 'news' in n and 'trash' not in n and len(n) >= 18, n                    # (the new features are off)
    for k in n:
        g.p.evaluate('k => document.querySelector(`.vtabs [data-tab="${k}"]`).click()', k)
        g.p.wait_for_timeout(350)
        try:
            g.clean()
        except AssertionError as e:
            raise AssertionError('settings %s: %s' % (k, e))
    # the calculators
    g.go('#/calc?p=%d&v=%d' % (a, v))
    for k in g.p.evaluate('CALCS.map(c => c.id)'):
        g.p.evaluate('k => document.querySelector(`.calcnav [data-tab="${k}"]`).click()', k)
        g.p.wait_for_timeout(30)
    g.clean()


def test_dialogs_of_a_visit():
    g = X['pg']
    a = val("SELECT id FROM patients WHERE name='فحص الصفحات'")
    v = val('SELECT id FROM visits WHERE patient_id=? AND date=?', a, T)
    g.go('#/p/%d?v=%d' % (a, v), '#vedit .vcard')
    for b in ('pLab', 'pEcho', 'pImg', 'pFree', 'pRep', 'pRef', 'pSick', 'addLabs', 'mergeP', 'saveTpl', 'lAdd'):
        g.p.click('#' + b)
        g.p.wait_for_selector('#modal:not(.hidden)', timeout=5000)
        g.p.wait_for_timeout(150)
        g.p.keyboard.press('Escape')
        g.p.wait_for_timeout(50)
        if not g.p.evaluate("document.querySelector('#modal').classList.contains('hidden')"):
            g.p.keyboard.press('Escape')                       # (the first one closed the suggestions)
        g.p.wait_for_selector('#modal', state='hidden', timeout=3000)
        g.clean()
    for b in ('pRx', 'pSum', 'pCard', 'expP'):
        g.p.click('#' + b)
        g.p.wait_for_timeout(700)
        g.clean()
    for t in ('hist', 'files', 'wt', 'fam', 'visit'):
        g.p.click('[data-pt="%s"]' % t)
    g.p.click('#labsCard tr[data-c="HBA1C"]')
    g.p.wait_for_selector('#modal svg')
    g.p.select_option('#chSel', 'BP')
    g.p.wait_for_timeout(100)
    g.p.keyboard.press('Escape')
    g.p.click('#dspBtn')
    g.p.click('#mbox [data-dark="1"]')
    g.p.wait_for_timeout(100)
    g.p.evaluate('loadLists()')
    g.p.wait_for_timeout(300)
    assert g.p.evaluate("document.documentElement.classList.contains('dark') && getComputedStyle(document.documentElement).getPropertyValue('--card').trim()") == '#18202a', 'dark mode of the device stays'
    g.p.click('#mbox [data-dark="0"]')
    g.p.keyboard.press('Escape')
    g.clean()


def test_one_file_and_one_visit():
    """buttons pressed twice"""
    g = X['pg']
    g.go('#/new', '#f_name')
    g.p.fill('#f_name', 'ضغط مرتين')
    g.p.fill('#f_birth_year', '1980')
    g.p.evaluate("() => { const b = document.querySelector('#save'); b.click(); b.click(); b.click(); }")
    g.p.wait_for_selector('.phd')
    assert val("SELECT COUNT(*) FROM patients WHERE name='ضغط مرتين'") == 1
    g.p.evaluate("() => { const b = document.querySelector('#newV'); b.click(); b.click(); }")
    g.p.wait_for_selector('#vedit .vcard')
    pid = val("SELECT id FROM patients WHERE name='ضغط مرتين'")
    assert val('SELECT COUNT(*) FROM visits WHERE patient_id=?', pid) == 1
    g.clean()


def test_typing_is_saved_in_the_right_file():
    g = X['pg']
    a, b = new('المريض الاول'), new('المريض الثاني')
    va, vb = visit(a, complaint='old A'), visit(b, complaint='old B')
    g.go('#/p/%d?v=%d' % (a, va), '#vedit [data-k=complaint]')
    g.p.fill('#vedit [data-k=complaint]', 'fever for A')
    g.p.evaluate('h => { location.hash = h; }', '#/p/%d?v=%d' % (b, vb))       # at once, before the save's own pause
    g.p.wait_for_function("() => (document.querySelector('.pname') || {}).textContent === 'المريض الثاني'")
    g.p.wait_for_selector('#vedit [data-k=complaint]')
    assert g.p.input_value('#vedit [data-k=complaint]') == 'old B'
    g.p.fill('#vedit [data-k=plan]', 'plan for B')
    saved()
    assert val('SELECT complaint FROM visits WHERE id=?', va) == 'fever for A'
    assert val('SELECT complaint FROM visits WHERE id=?', vb) == 'old B' and val('SELECT plan FROM visits WHERE id=?', vb) == 'plan for B'
    # quickly from one file to another and back: the last one asked for is the one on the screen
    for h in (a, b, a, b, a):
        g.p.evaluate('h => { location.hash = h; }', '#/p/%d' % h)
        g.p.wait_for_timeout(15)
    g.p.wait_for_timeout(900)
    assert g.p.inner_text('.pname') == 'المريض الاول'
    g.clean()


def test_medicine_lines():
    g = X['pg']
    a = new('ادوية')
    v = visit(a)
    g.go('#/p/%d?v=%d' % (a, v), '#meds input')
    g.p.click('#meds input')
    g.p.keyboard.type('PARAC', delay=30)
    g.p.wait_for_timeout(1000)                                       # saved half typed …
    g.p.keyboard.type('ETAMOL 500 MG', delay=20)
    g.p.keyboard.press('Enter')
    g.p.keyboard.type('CELECOXIB 200 MG', delay=20)
    g.p.click('#vedit [data-k=plan]')
    saved()
    g.p.wait_for_timeout(300)
    assert [r['line'] for r in X['prog'].db('SELECT line FROM visit_meds WHERE visit_id=? ORDER BY seq', v)] == ['PARACETAMOL 500 MG', 'CELECOXIB 200 MG']
    d = {r['line']: r['uses'] for r in X['prog'].db("SELECT line, uses FROM drugs WHERE line LIKE 'PARAC%' OR line LIKE 'CELE%'")}
    assert d == {'PARACETAMOL 500 MG': 1, 'CELECOXIB 200 MG': 1}, d
    g.clean()


def test_program_stops_while_typing():
    g, P = X['pg'], X['prog']
    a = new('انقطاع البرنامج')
    v = visit(a)
    g.go('#/p/%d?v=%d' % (a, v), '#vedit [data-k=complaint]')
    P.stop()
    g.p.fill('#vedit [data-k=complaint]', 'typed while the program was off')
    g.p.wait_for_function("() => /Connection lost/.test(document.querySelector('#net').textContent)", timeout=15000)
    t0 = time.time()
    g.p.evaluate("location.hash = '#/today'")
    g.p.wait_for_selector('#again', timeout=12000)                    # says so, and tries again by itself
    assert time.time() - t0 < 10
    P.start()
    g.p.wait_for_selector('#tb', timeout=20000)                       # the page comes by itself
    saved()
    assert val('SELECT complaint FROM visits WHERE id=?', v) == 'typed while the program was off'
    g.errs = [e for e in g.errs if 'ERR_CONNECTION' not in e and 'Failed to fetch' not in e]
    g.clean()


def test_signed_out_while_typing():
    g, P = X['pg'], X['prog']
    a = new('انتهاء الجلسة')
    v = visit(a)
    g.go('#/p/%d?v=%d' % (a, v), '#vedit [data-k=complaint]')
    P.db('DELETE FROM sessions')
    g.p.fill('#vedit [data-k=complaint]', 'typed after the session ended')
    g.p.wait_for_selector('#pin', timeout=10000)
    for ch in '2222':                                                 # slowly: the page is not drawn again under the fingers
        g.p.type('#pin', ch)
        g.p.wait_for_timeout(700)
    g.p.wait_for_selector('#vedit [data-k=complaint]', timeout=15000)
    saved()
    assert val('SELECT complaint FROM visits WHERE id=?', v) == 'typed after the session ended'
    assert g.p.input_value('#vedit [data-k=complaint]') == 'typed after the session ended'
    X['c'] = Client(PORT, '2222')
    g.clean()


def test_lab_results():
    g = X['pg']
    a = new('نتائج المختبر')
    v = visit(a)
    g.go('#/p/%d?v=%d' % (a, v), '#addLabs')
    g.p.click('#addLabs')
    g.p.fill('#mbox [data-c="HBA1C"]', '7.4')
    g.p.keyboard.press('Tab')
    g.p.fill('#mbox [data-c="CREAT"]', '1.1')
    g.p.mouse.click(5, 450)                                           # a slip beside the box: it stays open, nothing is lost
    assert g.p.is_visible('#mbox [data-c="CREAT"]')
    g.p.keyboard.press('Escape')                                      # closed at once: the last one typed is saved too
    if g.p.is_visible('#mbox [data-c="CREAT"]'):
        g.p.keyboard.press('Escape')
    saved()
    g.p.wait_for_timeout(500)
    r = {x['code']: x['value'] for x in X['prog'].db('SELECT code, value FROM labs WHERE patient_id=?', a)}
    assert r == {'HBA1C': 7.4, 'CREAT': 1.1}, r
    assert 'HbA1c' in g.p.inner_text('#labsCard')
    g.clean()


def test_suggested_tests_are_an_option():
    """off unless switched on in Settings → Lab tests"""
    g = X['pg']
    a = new('فحوصات مقترحة')
    ok(X['c'].put('patient/%d' % a, {'chronic': 'Type 2 diabetes'}))
    v = visit(a)

    def shown():
        g.go('#/today')
        g.go('#/p/%d?v=%d' % (a, v), '#addLabs')
        due = g.p.is_visible('#dueCard') and 'HbA1c' in g.p.inner_text('#dueCard')
        g.p.click('#addLabs')
        g.p.wait_for_selector('#mbox [data-c="HBA1C"]')
        g.p.wait_for_timeout(200)
        r = g.p.is_visible('#lSug')
        assert due is r
        g.p.keyboard.press('Escape')
        g.p.wait_for_timeout(200)
        return r
    assert not shown()
    for on in (True, False):
        g.go('#/settings?tab=labs', '#ltSug')
        assert g.p.is_checked('#ltSug') is not on
        g.p.click('#ltSug')
        wait_for(lambda: val("SELECT v FROM meta WHERE k='lab_suggest'") == ('1' if on else '0'), 5)
        g.p.wait_for_timeout(300)
        assert shown() is on
    g.clean()


def bar_scrolls_away(g):
    """the bar with the patient's name goes up with the page and nothing takes its place"""
    g.p.evaluate("() => { document.querySelector('.pview').style.minHeight = '3000px'; scrollTo(0, 900); }")
    g.p.wait_for_timeout(300)
    y = g.p.evaluate("document.querySelector('.phd').getBoundingClientRect().bottom")
    assert y < 0, 'the name is still on the screen (%d)' % y
    assert not g.p.query_selector('#pmini')
    g.p.evaluate("() => { document.querySelector('.pview').style.minHeight = ''; scrollTo(0, 0); }")


def test_patient_bar_scrolls_away():
    g = X['pg']
    a = new('شريط الاسم')
    g.go('#/p/%d?v=%d' % (a, visit(a)), '.phd')
    bar_scrolls_away(g)
    g.clean()


def test_pictures():
    g = X['pg']
    a, b = new('صاحب الصورة'), new('غيره')
    va = visit(a)
    vb = visit(b)
    g.go('#/p/%d?v=%d' % (a, va), '#fUp', state='attached')
    pics = [{'name': 'sheet %d.png' % i, 'mimeType': 'image/png', 'buffer': png()} for i in range(3)]
    g.p.set_input_files('#fUp', pics)
    g.p.evaluate('h => { location.hash = h; }', '#/p/%d?v=%d' % (b, vb))      # another file is opened while they go up
    wait_for(lambda: val('SELECT COUNT(*) FROM files') == 3, 20)
    assert val('SELECT COUNT(*) FROM files WHERE patient_id=?', a) == 3 and val('SELECT COUNT(*) FROM files WHERE visit_id=?', va) == 3
    g.go('#/p/%d?v=%d' % (a, va), '#fDrop [data-f]', state='attached')
    g.p.click('[data-pt="files"]')
    g.p.click('#fDrop [data-f]')
    g.p.fill('#fF', 'Findings typed quickly')
    g.p.keyboard.press('Escape')                                      # before its own pause was over
    saved()
    assert val("SELECT COUNT(*) FROM files WHERE findings='Findings typed quickly'") == 1
    g.clean()


def test_number_changed_under_an_open_page():
    """another device used the same numbers first: this patient and his visit get others while their page is open"""
    g = X['pg']
    a = new('رقمه يتغير')
    va = visit(a, complaint='before')
    g.go('#/p/%d?v=%d' % (a, va), '#vedit [data-k=complaint]')
    c = common.connect(X['prog'].path('data', 'clinic.db'))
    opsync.install(c)
    c.execute('UPDATE sync_ctl SET v=1')
    c.execute('PRAGMA defer_foreign_keys=ON')
    opsync.renumber(c, 'patients', {a: a + 500})
    opsync.renumber(c, 'visits', {va: va + 500})
    c.execute("INSERT INTO patients(id, name, name_norm) VALUES(?, 'مريض الجهاز الآخر', 'مريض الجهاز الاخر')", (a,))
    c.execute("INSERT INTO visits(id, patient_id, date, complaint) VALUES(?,?,?, 'of the other one')", (va, a, T))
    c.commit()
    c.close()
    g.p.fill('#vedit [data-k=plan]', 'typed after the change')
    saved()
    assert val('SELECT plan FROM visits WHERE id=?', va + 500) == 'typed after the change' and val('SELECT plan FROM visits WHERE id=?', va) is None
    g.p.set_input_files('#fUp', [{'name': 'x.png', 'mimeType': 'image/png', 'buffer': png()}])        # the file is read again after it
    g.p.wait_for_function("h => location.hash === h", arg='#/p/%d?v=%d' % (a + 500, va + 500), timeout=15000)
    g.p.wait_for_function("() => (document.querySelector('#vedit [data-k=plan]') || {}).value === 'typed after the change'")
    assert g.p.inner_text('.pname') == 'رقمه يتغير' and val('SELECT patient_id FROM files ORDER BY id DESC LIMIT 1') == a + 500
    g.p.evaluate("api('GET', '/api/search?q=' + encodeURIComponent('الجهاز'))")            # found by name: the number means him now
    g.go('#/p/%d' % a, '.pname')
    g.p.wait_for_function("() => document.querySelector('.pname').textContent === 'مريض الجهاز الآخر'")
    g.p.fill('#vedit [data-k=plan]', 'for the other one')
    saved()
    assert val('SELECT plan FROM visits WHERE id=?', va) == 'for the other one' and val('SELECT plan FROM visits WHERE id=?', va + 500) == 'typed after the change'
    g.clean()


def test_today():
    g = X['pg']
    a = new('موعد اليوم')
    ok(X['c'].post('appt', {'patient_id': a, 'name': 'موعد اليوم', 'date': T}))
    b = new('للاتصال', phone='07709876543')
    visit(b, date=day(-10), follow_up=day(3))
    g.go('#/home')
    g.go('#/today', '#tb tr[data-id]')
    g.p.wait_for_selector('.rc-calls tr[data-u]')
    g.p.click('.rc-calls tr[data-u] [data-wa]')                       # (Home's own buttons used to answer here too)
    g.p.wait_for_timeout(200)
    assert g.p.evaluate('OPENED.length') == 1 and 'valid' not in g.p.inner_text('#toast')
    g.p.fill('#ap_note', 'كتابة لم تكتمل')
    g.p.click('#tb thead')
    g.p.evaluate('viewToday(document.querySelector("#view"), todayISO(), true)')
    g.p.wait_for_timeout(500)
    assert g.p.input_value('#ap_note') == 'كتابة لم تكتمل', 'what is typed stays when the page looks for news'
    g.p.fill('#ap_note', '')
    row = '#tb tr:has(a[href="#/p/%d"]) ' % a
    g.p.fill(row + '[data-vt=bp]', '140/90')
    g.p.keyboard.press('Enter')
    g.p.wait_for_timeout(300)
    g.p.evaluate('s => { const b = document.querySelector(s); b.click(); b.click(); }', row + '[data-st="waiting"]')
    g.p.wait_for_selector(row + '[data-st="in"]')
    g.p.evaluate('s => { const b = document.querySelector(s); b.click(); b.click(); }', row + '[data-st="in"]')
    g.p.wait_for_selector('#vedit .vcard')
    assert X['prog'].db('SELECT bp_sys, bp_dia FROM visits WHERE patient_id=?', a) == [{'bp_sys': 140, 'bp_dia': 90}]
    g.clean()


def test_sheet_of_the_clinic():
    """the printed sheet carries this clinic's own names, never another doctor's"""
    g = X['pg']
    h = g.p.evaluate("L.meta.rx_header = '1', P = P || {patient: {name: 'x'}, visits: [], labs: []}, printDoc(todayISO(), 'x', {rx: true, preview: true})")
    assert 'sh-name' in h and 'زكريا' not in h and 'ZAKARIA' not in h and '٤٦٤٥٠' not in h and '0776 942' not in h
    g.p.evaluate("Object.keys(L.meta).filter(k => /^hdr_/.test(k)).forEach(k => L.meta[k] = ''); L.meta.hdr_own = ''")
    h = g.p.evaluate("printDoc(todayISO(), 'x', {rx: true, preview: true})")
    assert 'زكريا' not in h and 'ZAKARIA' not in h and '٤٦٤٥٠' not in h and '0776 942' not in h
    g.p.evaluate("L.meta.hdr_own = '1'")
    h = g.p.evaluate("printDoc(todayISO(), 'x', {rx: true, preview: true})")
    assert 'زكريا' in h and 'ZAKARIA' in h
    g.p.evaluate('loadLists()')
    g.clean()


def test_timers_do_not_pile_up():
    g = X['pg']
    for _ in range(3):
        g.p.click('#who')
        g.pin()
    n = []
    g.p.on('request', lambda r: '/api/pc' in r.url and n.append(time.time()))
    g.p.wait_for_timeout(16500)
    assert len(n) <= 2, 'asked %d times in 16 s' % len(n)
    g.clean()


def test_secretary():
    g = X['pg']
    g.p.click('#who')
    g.pin('3333')
    assert g.p.evaluate('document.documentElement.dir') == 'rtl'
    a = val("SELECT id FROM patients WHERE name='موعد اليوم'")
    for h in ('today', 'new', 'p/%d' % a, 'edit/%d' % a, 'settings'):
        g.go('#/' + h)
        g.p.wait_for_timeout(200)
        g.clean()
    g.go('#/p/%d' % a, '#sUp', state='attached')
    g.p.set_input_files('#sUp', [{'name': 'r.png', 'mimeType': 'image/png', 'buffer': png()}])
    wait_for(lambda: val('SELECT seen FROM files WHERE patient_id=?', a) == 0, 15)
    g.p.wait_for_timeout(500)
    # the camera is open and the page is left (Back, a link): the picture still goes to that patient
    g.p.evaluate("() => { window.A4Cam = { open: done => { window.CAM_DONE = done; } }; }")
    g.p.click('#sCamB')
    g.go('#/today')
    g.p.evaluate("() => { const c = document.createElement('canvas'); c.width = c.height = 300; c.toBlob(b => CAM_DONE(new File([b], 'cam.jpg', { type: 'image/jpeg' })), 'image/jpeg'); }")
    wait_for(lambda: val('SELECT COUNT(*) FROM files WHERE patient_id=?', a) == 2, 15)
    g.p.wait_for_timeout(300)
    g.clean()
    g.p.click('#who')
    g.pin()


NEWF = 'trash history secperm bktest likelast shortcuts timeline waits orders medchart vaccines pair homebp rxqr waafter monthly'.split()


def features_used(g, wide):
    """every feature of «What's new», as a doctor finds and uses it"""
    p, c = g.p, X['c']
    a = new('مريض الميزات', phone='07701112222')
    ok(c.put('patient/%d' % a, {'chronic': 'Type 2 diabetes\nHypertension'}))
    for i, (m, hb) in enumerate(((['METFORMIN 500 MG 1*2'], 9.1), (['METFORMIN 1000 MG 1*2', 'AMLODIPINE 5 MG 1*1'], 8), (['METFORMIN 1000 MG 1*2 بعد الأكل', 'VALSARTAN 160 MG 1*1'], 7.2))):
        v = visit(a, date=day(-270 + 90 * i), diagnosis='Type 2 diabetes', plan='Old plan %d' % i, bp_sys=150 - i * 8, bp_dia=90)
        ok(c.put('visit/%d' % v, {'meds': m, 'commit_meds': 1}))
        ok(c.post('lab', {'patient_id': a, 'date': day(-268 + 90 * i), 'items': [{'code': 'HBA1C', 'value': hb}]}))
    import base64
    for i in range(2):
        ok(c.post('file', {'patient_id': a, 'date': day(-60 + 50 * i), 'title': 'Foot', 'mime': 'image/png', 'data': base64.b64encode(png()).decode()}))
    v = visit(a, complaint='Follow up', follow_up=day(30))
    g.go('#/p/%d?v=%d' % (a, v), '#pRx')
    assert not p.query_selector('#pLike, #pWaA, #nf_timeline, #fPair, #ordS'), 'something shows while it is off'
    g.go('#/home', '.kpis')
    assert p.query_selector('#nav .hasnews') and p.query_selector('.nwh')
    p.click('.nwh [data-go]')
    p.wait_for_selector('.nw')
    assert len(p.query_selector_all('.nw .swt')) >= 17 and not p.query_selector('.swt[aria-checked=true]') and not p.query_selector('#nav .hasnews')
    for f in NEWF:
        p.click('.swt[data-f=%s]' % f)
        p.wait_for_selector('.swt[data-f=%s][aria-checked=true]' % f, timeout=8000)
    assert len(p.query_selector_all('.nwact .nwm')) == len(NEWF) and all(p.query_selector('.nwr .swt[data-f=%s][aria-checked=true]' % f) for f in NEWF), 'what is on must stand in both places'
    assert len(p.query_selector_all('.nwr .nwrh')) >= 3
    assert val("SELECT COUNT(*) FROM meta WHERE k LIKE 'f\\_%' ESCAPE '\\' AND v='1'") == len(NEWF)
    g.clean()
    # shortcuts: written in the settings, used in the visit
    p.click('[data-open=shortcuts]')
    p.wait_for_selector('#scE')
    p.click('#scE')
    p.click('#scS')
    wait_for(lambda: 'dm1' in (val("SELECT v FROM meta WHERE k='shortcuts'") or ''), 8)
    g.go('#/p/%d?v=%d' % (a, v), '#pLike')
    p.click('[data-k=plan]')
    p.keyboard.type('now dm1 then')
    assert p.input_value('[data-k=plan]').startswith('now Diet: no sugar') and p.input_value('[data-k=plan]').endswith('Review after 3 months. then'), p.input_value('[data-k=plan]')
    p.keyboard.type(' xdm1 ')
    assert p.input_value('[data-k=plan]').endswith('then xdm1 ')
    saved()
    assert 'Diet: no sugar' in val('SELECT plan FROM visits WHERE id=?', v)
    # like the last visit: only what is empty is filled
    p.click('#pLike')
    saved()
    wait_for(lambda: len(X['prog'].db('SELECT 1 FROM visit_meds WHERE visit_id=?', v)) == 2, 8)
    assert val('SELECT diagnosis FROM visits WHERE id=?', v) == 'Type 2 diabetes' and 'Old plan' not in val('SELECT plan FROM visits WHERE id=?', v)
    # prescription with the code; lab request noted; WhatsApp
    p.evaluate("() => { window.CAP = []; const f = printDoc; window.printDoc = (d, b, o) => CAP.push(b); }")
    p.click('#pRx')
    p.wait_for_function('() => CAP.length === 1')
    assert 'rxqr' in p.evaluate('CAP[0]') and 'مريض الميزات' not in p.evaluate('CAP[0]')
    p.click('#pLab')
    p.fill('#lrList input', 'TSH')
    p.click('#lrPrint')
    wait_for(lambda: val('SELECT item FROM orders WHERE patient_id=?', a) == 'TSH', 8)
    p.click('#pWaA')
    p.wait_for_selector('#waX')
    t = p.input_value('#waX')
    assert 'METFORMIN 1000 MG' in t and '/rx/#A' in t and 'موعد المراجعة' in t, t
    p.click('#waG')
    assert 'wa.me/9647701112222' in p.evaluate('OPENED.pop()')
    # the patient's pages
    g.go('#/p/%d' % a, '#ordS')
    p.click('#nf_timeline')
    p.wait_for_selector('.tli')
    assert 'METFORMIN 500 MG 1*2 → 1000 MG 1*2' in p.inner_text('#tlB').replace('METFORMIN  ', 'METFORMIN ') and len(p.query_selector_all('.tli.k-v')) == 4, p.inner_text('#tlB')
    p.click('.tlf [data-k=v]')
    assert not p.query_selector('.tli.k-v')
    p.keyboard.press('Escape')
    p.click('#nf_medchart')
    p.wait_for_selector('svg.mdc')
    assert len(p.query_selector_all('.mdc .mn')) == 2 and p.query_selector('.mdc .l1'), 'the chart is not drawn'
    p.select_option('#mcS', 'BP')
    p.check('#mcA')
    p.wait_for_timeout(200)
    assert len(p.query_selector_all('.mdc .mn')) == 3 and p.query_selector('.mdc .l2')
    p.keyboard.press('Escape')
    p.click('#nf_vaccines')
    p.wait_for_selector('.vxd')
    p.click('.vxd [data-n=Influenza]')
    p.click('#vxA')
    wait_for(lambda: val('SELECT name FROM vaccines WHERE patient_id=?', a) == 'Influenza', 8)
    p.wait_for_function("() => document.querySelector('.vxd') && !document.querySelector('.vxd [data-n=Influenza]')")
    p.keyboard.press('Escape')
    p.click('#nf_homebp')
    p.click('#hmT')
    p.wait_for_selector('.hmt')
    p.fill('.hmt tr:first-child [data-c=am]', '١٤٥/٩٢')
    p.fill('.hmt tr:first-child [data-c=fast]', 'abc')
    p.click('#hmS')
    p.wait_for_selector('.hmt .abn')
    p.fill('.hmt tr:first-child [data-c=fast]', '126')
    p.click('#hmS')
    wait_for(lambda: val('SELECT COUNT(*) FROM home WHERE patient_id=?', a) == 2, 8)
    p.wait_for_selector('.kpi:has-text("145/92")')
    p.click('#hmP')
    p.wait_for_timeout(600)
    p.click('#mbox [data-close]')                                                       # (the keys belong to the printed frame for a moment)
    p.evaluate("ptShow('files')")
    p.click('#fPair')
    p.wait_for_selector('.pair img')
    p.click('#mbox [data-z="1"]')
    p.click('#prX')
    p.keyboard.press('Escape')
    g.clean()
    # a change, put back; a visit deleted, restored
    p.evaluate("ptShow('visit')")
    ok(c.put('patient/%d' % a, {'phone': '07709998888'}))
    p.click('#nf_history')
    p.click('.hsr:has-text("07701112222") [data-back]')
    wait_for(lambda: val('SELECT phone FROM patients WHERE id=?', a) == '07701112222', 8)
    g.go('#/p/%d?v=%d' % (a, v), '#delV')
    p.click('#delV')
    wait_for(lambda: not val('SELECT 1 FROM visits WHERE id=?', v) and val('SELECT 1 FROM trash') == 1, 8)
    p.wait_for_function("v => !location.hash.includes('v=' + v)", arg=v)                    # (the page itself goes back to the file)
    g.go('#/settings?tab=trash', '.trr')
    p.click('.trr [data-back]')
    wait_for(lambda: val('SELECT COUNT(*) FROM visits WHERE patient_id=?', a) == 4, 8)
    p.wait_for_selector('.pview')
    g.clean()
    # today: the waiting time; the reports; the health page
    ok(c.post('appt', {'patient_id': a, 'name': 'مريض الميزات', 'date': T}))
    g.go('#/today', '#wAvg')
    p.click('#tb tr[data-id] [data-st=waiting]')
    p.wait_for_selector('.wtm.live')
    p.click('#wAvg')
    p.wait_for_selector('#modal:not(.hidden)')
    p.keyboard.press('Escape')
    g.go('#/settings?tab=monthly', '#setPane [data-m]')
    p.click('#setPane [data-m]')
    p.wait_for_selector('#mrI')
    p.click('#mrP')
    p.wait_for_timeout(600)
    p.click('#mbox [data-close]')
    g.go('#/settings?tab=health', '#hlT')
    assert 'Test of the backup' in p.inner_text('#hlT')
    if not wide:                                                                        # nothing is wider than the phone
        for h in ('settings?tab=news', 'settings?tab=secperm', 'settings?tab=trash', 'p/%d' % a, 'home'):
            g.go('#/' + h)
            p.wait_for_timeout(250)
            assert p.evaluate('document.documentElement.scrollWidth - innerWidth') <= 1, h
    # switched off again: gone from the pages, the data stay
    for f in NEWF:
        ok(c.put('meta', {'f_' + f: '0'}))
    p.reload()
    p.wait_for_selector('#top:not(.hidden)')
    g.go('#/p/%d' % a, '.pview')
    assert not p.query_selector('#nf_timeline, #pLike') and val('SELECT COUNT(*) FROM vaccines') == 1
    g.go('#/settings?tab=trash', '.nw')
    g.clean()


def test_new_features():
    features_used(start()[1], True)


def test_new_features_on_a_phone():
    features_used(start(wide=False)[1], False)


def test_what_the_secretary_may():
    P, g = start()
    p, c = g.p, X['c']
    a = new('مريض مخفي الهاتف', phone='07705556666')
    visit(a, diagnosis='Seen by her', price=30)
    ok(c.post('appt', {'patient_id': a, 'name': 'مريض مخفي الهاتف', 'date': T}))
    ok(c.put('meta', {'f_secperm': '1', 'f_waits': '1', 'sec_perm': json.dumps({'phone': 0, 'appt_del': 0, 'add': 0, 'edit': 0, 'family': 0, 'upload': 0, 'visits': 1, 'money': 1})}))
    p.click('#who')
    g.pin('3333')
    g.go('#/today', '#secMoney')
    assert '30,000' in p.inner_text('#secMoney') and '07705556666' not in p.content()
    assert not p.is_visible('#tb [data-del]') and not p.is_visible('#nav [data-go="#/new"]')
    p.click('#tb tr[data-id] [data-st=waiting]')
    p.wait_for_selector('.wtm.live')
    assert 'دقيقة' in p.inner_text('.wtm.live') and 'معدل الانتظار' in p.inner_text('#wAvg')
    g.go('#/p/%d' % a, '#pWt')
    assert 'Seen by her' in p.content() and '07705556666' not in p.content() and not any(p.is_visible(s) for s in ('#ed', '#famLine', '#sCamB'))
    g.clean()


def test_oncology():
    P, g = start('oncology')
    a = new('ورم تجريبي', referred_by='د. محول')
    v = visit(a, weight=70, height=165, complaint='Breast lump')
    ok(X['c'].post('lab', {'patient_id': a, 'items': [{'code': 'CREAT', 'value': 0.9}, {'code': 'HB', 'value': 11}]}))
    g.go('#/p/%d?v=%d' % (a, v), '.oflow')
    g.p.wait_for_selector('[data-pt="onc"]')
    g.p.click('[data-pt="onc"]')
    g.p.click('#oDx')
    g.p.fill('#dSite', 'Breast')
    g.p.fill('#dSt', 'IIA')
    g.p.click('#dSave')
    g.p.wait_for_selector('.odx')
    g.p.click('#oReg')
    g.p.select_option('#rPick', 'AC')
    g.p.evaluate("() => { const b = document.querySelector('#rSave'); b.click(); b.click(); }")
    g.p.wait_for_selector('[data-cyc="0"]')
    assert len(json.loads(val('SELECT onc FROM patients WHERE id=?', a))['regimens']) == 1
    g.p.click('[data-pt="visit"]')
    g.p.fill('#vedit [data-k=plan]', 'Start chemotherapy')
    g.p.click('[data-pt="onc"]')
    g.p.click('[data-cyc="0"]')
    g.p.click('#cSave')
    g.p.wait_for_selector('[data-cv]')
    g.p.click('[data-pt="visit"]')
    pl = g.p.input_value('#vedit [data-k=plan]')
    assert 'Start chemotherapy' in pl and 'Cycle 1 AC' in pl, pl
    g.p.click('#vedit [data-k=plan]')
    g.p.keyboard.press('Control+End')
    g.p.keyboard.type(' and hydration')
    saved()
    pl = val('SELECT plan FROM visits WHERE id=?', v)
    assert 'Cycle 1 AC' in pl and 'and hydration' in pl, pl
    g.p.set_input_files('#oInvF', [{'name': 'path.png', 'mimeType': 'image/png', 'buffer': png()}])
    g.p.wait_for_selector('#oDocList [data-of]')                      # seen at once in the visit
    for b in ('oGuide', 'oAdm', 'oTx', 'oRt'):
        g.p.click('[data-pt="onc"]')
        g.p.click('#' + b)
        g.p.wait_for_selector('#modal:not(.hidden)')
        g.p.wait_for_timeout(150)
        g.p.keyboard.press('Escape')
        g.p.wait_for_timeout(100)
        g.clean()


def test_phone_page():
    P, g = start('internal', wide=False)
    a = new('مريض الهاتف')
    ok(X['c'].post('appt', {'patient_id': a, 'name': 'مريض الهاتف', 'date': T}))
    for h in ('today', 'p/%d' % a, 'new', 'home', 'settings'):
        g.go('#/' + h)
        g.p.wait_for_timeout(250)
        w = g.p.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
        assert w <= 1, '#/%s is %d px wider than the phone' % (h, w)
        if h[0] == 'p':
            bar_scrolls_away(g)
        g.clean()
    m = Page(X['br'].new_context(viewport={'width': 390, 'height': 800}))
    m.p.goto('http://localhost:%d/m' % PORT)
    m.p.wait_for_selector('#pin')
    m.p.type('#pin', '3333', delay=50)
    m.p.wait_for_selector('.appt')
    m.p.fill('#an', 'اسم لم يكتمل')
    m.p.evaluate('document.activeElement.blur(); day(todayISO(), true)')
    m.p.wait_for_timeout(500)
    assert m.p.input_value('#an') == 'اسم لم يكتمل'
    m.p.fill('#an', '')
    m.p.click('.appt [data-st="waiting"]')
    m.p.wait_for_selector('.appt .st-waiting')
    for t in ('calls', 'find', 'new', 'day'):
        m.p.click('[data-t="%s"]' % t)
        m.p.wait_for_timeout(300)
    m.clean()


def test_no_errors_in_the_log():
    e = [x for x in X['prog'].errors() if x.startswith(('browser', 'server', 'crash', 'thread'))]
    assert not e, '\n'.join(e[:6])


def logged(t):
    """the page's own error reports count as well"""
    def f():
        t()
        e = [x for x in X['prog'].errors() if x.startswith(('browser', 'crash', 'thread')) or (x.startswith('server') and 'FOREIGN' not in x)]
        assert not e, '\n'.join(e[:6])
    f.__name__ = t.__name__
    return f


TESTS = [logged(t) for t in (test_every_page, test_dialogs_of_a_visit, test_one_file_and_one_visit, test_typing_is_saved_in_the_right_file, test_medicine_lines,
         test_program_stops_while_typing, test_signed_out_while_typing, test_lab_results, test_suggested_tests_are_an_option, test_patient_bar_scrolls_away, test_pictures, test_number_changed_under_an_open_page, test_today, test_sheet_of_the_clinic,
         test_timers_do_not_pile_up, test_secretary, test_new_features, test_new_features_on_a_phone, test_what_the_secretary_may, test_oncology, test_phone_page)]
if __name__ == '__main__':
    bad = 1
    with sync_playwright() as pw:
        X['br'] = pw.chromium.launch(args=['--no-proxy-server'])
        try:
            only = set(sys.argv[1:])
            if only and 'test_every_page' not in only:
                start()
            bad = run(TESTS, only)
            if bad and os.environ.get('SHOT') and 'pg' in X:
                X['pg'].p.screenshot(path=os.environ['SHOT'])
        finally:
            if 'prog' in X:
                if bad:
                    print(X['prog'].out()[-1500:])
                X['prog'].remove()
            X['br'].close()
    sys.exit(1 if bad else 0)
