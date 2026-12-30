# -*- coding: utf-8 -*-
"""The windows of the dental program (azher/app/static/ui.js, 29/12/2026) on a phone and on a PC: every page opens without an error and
without sliding sideways, and what is typed in a card's window is saved like in the table.   python test_dental_ui.py [test name …]"""
import datetime, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from prog import Client, Prog, run, wait_for                             # noqa: E402
from playwright.sync_api import sync_playwright                          # noqa: E402
APP = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'azher', 'app')
T = datetime.date.today()
D = lambda n: (T + datetime.timedelta(days=n)).isoformat()
# the innermost elements without which the page would fit
BLAME = '''w => { const o = [], sw = () => document.documentElement.scrollWidth; document.querySelectorAll('body *').forEach(e => { const d = e.style.cssText;
  e.style.setProperty('display', 'none', 'important'); if (sw() <= w + 1) o.push(e); e.style.cssText = d; });
  return o.filter(e => !o.some(x => x !== e && e.contains(x))).map(e => e.tagName + '#' + e.id + '.' + e.className).join(' '); }'''
X, SHOTS = {}, os.environ.get('SHOTS')
PAGES = ['home', 'today', 'new', 'debts', 'expenses', 'labs', 'report', 'review', 'settings']


def ok(r):
    assert r[0] == 200, r
    return r[1]


def page(phone, w=390, h=844):
    x = X['b'].new_context(viewport={'width': w, 'height': h}, has_touch=phone, is_mobile=phone, device_scale_factor=1.5 if phone else 1)
    x.add_init_script("try{localStorage.setItem('welcomeOff','1')}catch(e){}")
    g = x.new_page()
    g.errs = []
    g.on('pageerror', lambda e: g.errs.append(str(e)[:400]))
    g.on('console', lambda m: m.type == 'error' and 'Failed to load' not in m.text and g.errs.append(m.text[:300]))
    g.on('dialog', lambda d: d.accept())
    g.goto('http://127.0.0.1:8871/')
    g.wait_for_selector('#appts tbody tr', state='attached')
    return g


def go(g, h, sel='#view > *'):
    g.evaluate('h => { location.hash = h; }', h)
    g.wait_for_timeout(350)
    g.wait_for_selector(sel, state='attached')


def shot(g, n):
    if SHOTS:
        g.wait_for_timeout(250)
        g.screenshot(path=os.path.join(SHOTS, n + '.png'))


def clean(g):
    e, g.errs[:] = list(g.errs), []
    assert not e, e


def saved(g):
    g.wait_for_function('() => !Q.items.length && !document.querySelector("tr.unsaved")', timeout=9000)


def test_start():
    d = X['d'] = Prog('DEN', 8871, {'port': 8871, 'handoff': False, 'update': {'repo': ''}}, app=APP)
    d.start(40)
    c = X['c'] = Client(8871)
    for t, names in (('doctors', ['Dhahi', 'Mazin']), ('work_types', ['CF', 'Endo', 'Crown'])):
        for n in names:
            d.db('INSERT INTO %s(name) VALUES(?)' % t, n)
    p = X['p'] = ok(c.post('patient', {'name': 'نور الهدى سعد الدين عبد الرحمن'}))['id']
    ok(c.put('patient/%d' % p, {'phone': '07701234504', 'dob': '1981', 'medical': 'حساسية البنسلين'}))
    ok(c.post('work', {'patient_id': p, 'date': T.isoformat(), 'tooth': 'UR6', 'work_type': 'Endo', 'doctor': 'Dhahi', 'price_orig': 75, 'paid': 40}))
    ok(c.post('work', {'patient_id': p, 'date': D(-30), 'tooth': 'LL4', 'work_type': 'CF', 'doctor': 'Mazin', 'price_orig': 25, 'paid': 25}))
    ok(c.post('appt', {'date': T.isoformat(), 'time': '16:30', 'patient_id': p, 'name': 'نور الهدى سعد الدين عبد الرحمن', 'work': 'Endo', 'doctor': 'Dhahi', 'phone': '07701234504'}))
    ok(c.post('appt', {'date': T.isoformat(), 'time': '17:00', 'name': 'مراجع بلا ملف', 'doctor': 'Mazin'}))
    ok(c.post('expense', {'date': T.isoformat(), 'item': 'مواد', 'amount': 85, 'paid': 50, 'doctor': 'Mazin'}))
    ok(c.post('labwork', {'date': T.isoformat(), 'lab': 'مختبر الأمل', 'patient': 'مراجع', 'amount': 60, 'doctor': 'Dhahi'}))


def test_every_page_every_width():
    wide = []
    c = X['c']                                                              # 29/12/2026, the debts slid sideways: long names, two phones in one box
    for i, n in enumerate(('عبد الرحمن عبد القادر عبد الوهاب الطائي الموصلي', 'محمدعبدالرحمنعبدالقادرعبدالوهابالطائيالموصليالحسيني')):
        q = X['long'] = ok(c.post('patient', {'name': n}))['id']
        ok(c.put('patient/%d' % q, {'phone': '+964 770 123 4504 - 0770 123 4567 (الأب)', 'area': 'حي الزهور قرب جامع الصابرين'}))
        ok(c.post('work', {'patient_id': q, 'date': T.isoformat(), 'tooth': 'UR 12345  UL 12345', 'work_type': 'Endo', 'doctor': 'Dhahi', 'price_orig': 12750, 'paid': 1250, 'details': 'Obturation of three canals, back to back restorations'}))
        ok(c.post('appt', {'date': T.isoformat(), 'time': '19:00', 'patient_id': q, 'name': n, 'doctor': 'Dhahi', 'phone': '0770 123 4504 / 0751 999 8888', 'note': 'موعد طويل الملاحظة يحتاج أشعة قبل الحضور'}))
        ok(c.post('expense', {'date': D(-1), 'item': n, 'amount': 12500, 'paid': 100, 'doctor': 'Mazin'}))
        ok(c.post('labwork', {'date': D(-1), 'lab': 'مختبر الأمل الحديث للتعويضات', 'patient': n, 'amount': 12500, 'doctor': 'Dhahi'}))
    for phone, w, h in ((True, 390, 844), (True, 320, 640), (True, 820, 1180), (False, 1024, 768), (False, 1366, 768), (False, 1920, 1080)):
        g = page(phone, w, h)
        for n in PAGES + ['p/%d' % X['p'], 'rx/%d' % X['p'], 'p/%d' % X['long'], 'rx/%d' % X['long']]:
            go(g, '#/' + n)
            sw = g.evaluate('() => Math.max(document.documentElement.scrollWidth, innerWidth)')      # (a phone widens its window to what does not fit)
            if sw > w + 1:
                wide.append('%s is %d wide on a screen of %d: %s' % (n, sw, w, g.evaluate(BLAME, w)))
            assert g.evaluate('() => document.documentElement.classList.contains("m")') == (w <= 900)
        clean(g)
        g.context.close()
    assert not wide, '\n'.join(wide)


def test_appointment_on_the_phone():
    g, c = X.setdefault('g', page(True)), X['c']
    g.wait_for_timeout(300)
    assert g.locator('#appts td.mcard:visible').count() >= 1
    g.click('.apnow .whom label:nth-child(2)')                              # both doctors shown
    g.wait_for_timeout(200)
    assert g.locator('#appts td.mcard:visible').count() == 2
    g.locator('#appts td.mcard', has_text='مراجع بلا ملف').locator('.mb').click()
    g.wait_for_selector('tr.sheet')
    shot(g, 'a_edit')
    g.fill('tr.sheet [data-a=note]', 'يحتاج أشعة')
    g.select_option('tr.sheet [data-th]', '18')
    g.fill('tr.sheet [data-a=age]', str(T.year - 53))
    shot(g, 'a_born')
    g.wait_for_timeout(11000)                                               # the list is refreshed meanwhile: the open window stays
    assert g.locator('tr.sheet').count() == 1
    g.click('tr.sheet .done')
    g.wait_for_selector('tr.sheet', state='detached')
    saved(g)
    a = [x for x in X['d'].db('SELECT * FROM appointments') if x['name'] == 'مراجع بلا ملف'][0]
    assert a['note'] == 'يحتاج أشعة' and a['time'] == '18:00' and a['age'] == '53', a
    assert '53 سنة' in g.locator('#appts td.mcard', has_text='مراجع بلا ملف').inner_text()
    g.locator('#appts td.mcard', has_text='مراجع بلا ملف').locator('[data-s=noshow]').click()
    saved(g)
    assert X['d'].db("SELECT status FROM appointments WHERE name='مراجع بلا ملف'")[0]['status'] == 'noshow'
    g.click('#fab')                                                         # a new one, with a patient of the files
    g.fill('tr.sheet [data-a=name]', '')
    g.type('tr.sheet [data-a=name]', 'نور')
    g.wait_for_selector('.dropdown.combo .it b')
    g.locator('.dropdown.combo .it b').first.dispatch_event('mousedown')
    g.wait_for_timeout(300)
    assert g.input_value('tr.sheet [data-a=phone]') == '07701234504'
    g.go_back()                                                             # the phone's Back closes the window, not the page
    g.wait_for_selector('tr.sheet', state='detached')
    assert '#/' in g.url or g.url.endswith('8871/')
    saved(g)
    assert len(X['d'].db('SELECT 1 FROM appointments WHERE patient_id=?', X['p'])) == 2
    clean(g)


def test_work_on_the_phone():
    g = X['g']
    go(g, '#/p/%d' % X['p'], '.hero')
    shot(g, 'b_file')
    assert 'حساسية البنسلين' in g.inner_text('.hero') and g.locator('.pcard').is_hidden()
    g.click('#fab')
    g.wait_for_selector('tr.sheet .tq')
    g.fill('tr.sheet [data-w=work_type]', 'Cro')
    g.wait_for_selector('#combo .it')
    g.locator('#combo .it', has_text='Crown').dispatch_event('mousedown')
    g.click('tr.sheet [data-t=LR7]')
    g.fill('tr.sheet [data-w=price_orig]', '120')
    g.fill('tr.sheet [data-w=paid]', '20')
    g.fill('tr.sheet [data-w=doctor]', 'Mazin')
    shot(g, 'c_work')
    g.click('tr.sheet .done')
    g.wait_for_selector('tr.sheet', state='detached')
    saved(g)
    w = X['d'].db("SELECT * FROM works WHERE work_type='Crown'")
    assert len(w) == 1 and w[0]['tooth'] == 'LR7' and w[0]['price_final'] == 120 and w[0]['doctor'] == 'Mazin' and w[0]['date'] == T.isoformat(), w
    g.wait_for_function('() => document.querySelector("#totals .bal b").textContent.trim() === "135"')
    old = g.locator('#works td.mcard', has_text='LL4').locator('.mb')
    old.click()
    assert g.locator('tr.sheet [data-w=price_orig]').is_disabled()          # another day's line: locked until asked for
    g.click('tr.sheet .unl')
    assert g.locator('tr.sheet [data-w=price_orig]').is_enabled()
    g.click('tr.sheet .done')
    g.click('.wtabs [data-t=teeth]')
    g.wait_for_timeout(200)
    shot(g, 'd_teeth')
    assert 'wt-pros' in g.get_attribute('.tmap [data-k=LR7]', 'class')
    g.click('.tmap [data-k=LR7]')
    assert g.locator('#works td.mcard:visible').count() == 1
    g.click('.wtabs [data-t=data]')
    g.fill('.pcard [data-f=area]', 'الزهور')
    g.press('.pcard [data-f=area]', 'Tab')
    saved(g)
    g.wait_for_function('() => document.querySelector(".hero .ms").textContent.includes("الزهور")')
    shot(g, 'e_data')
    g.click('#hAp')
    g.wait_for_selector('.win #bOk')
    g.click('.win .days button:nth-child(4)')
    g.select_option('#bH', '17')
    shot(g, 'f_book')
    g.click('#bOk')
    g.wait_for_selector('.win', state='detached')
    a = X['d'].db('SELECT * FROM appointments WHERE date=?', D(3))
    assert len(a) == 1 and a[0]['patient_id'] == X['p'] and a[0]['time'] == '17:00', a
    clean(g)


def test_a_planned_work_with_money_says_why():
    """29/12/2026, a photo: «دفع أكثر من أعماله — رصيد 35» because one line was still «مخطط»."""
    c, g = X['c'], X['g']
    p = ok(c.post('patient', {'name': 'عبيدة'}))['id']
    for i, (tooth, o, f, paid, st) in enumerate((('UL 12', 90, 70, 60, 'done'), ('LR 56', 100, 90, 90, 'done'), ('LL2', 35, 35, 45, 'plan'))):
        ok(c.post('work', {'patient_id': p, 'date': D(-60 + i), 'tooth': tooth, 'work_type': 'CF', 'doctor': 'Mazin', 'price_orig': o, 'price_final': f, 'paid': paid, 'status': st}))
    go(g, '#/p/%d' % p, '.hero')
    assert 'رصيد 35' in g.inner_text('#alerts') and '«مخطط»' in g.inner_text('#alerts .why')
    shot(g, 'm_why')
    g.click('#alerts [data-done]')
    saved(g)
    g.wait_for_function('() => !document.querySelector("#alerts .alert")')
    assert g.inner_text('#totals .bal b').strip() == '0'
    g.click('.wtabs [data-t=teeth]')                                        # "LR 56" is two teeth
    for k in ('LR5', 'LR6', 'UL1', 'UL2', 'LL2'):
        assert 'wt-fill' in g.get_attribute('.tmap [data-k=%s]' % k, 'class'), k
    g.click('.wtabs [data-t=works]')
    g.click('#fab')
    for k in ('LR6', 'LR5', 'UL1'):
        g.click('tr.sheet [data-t=%s]' % k)
    assert g.input_value('tr.sheet [data-w=tooth]') == 'UL 1  LR 56', g.input_value('tr.sheet [data-w=tooth]')
    g.click('tr.sheet [data-t=UL1]')
    g.click('tr.sheet [data-t=LR5]')
    assert g.input_value('tr.sheet [data-w=tooth]') == 'LR6'
    g.click('tr.sheet .done')
    saved(g)
    clean(g)


def test_money_on_the_phone():
    g = X['g']
    go(g, '#/expenses', '#exps')
    g.locator('#exps td.mcard', has_text='مواد').locator('[data-do=pay]').click()
    saved(g)
    e = X['d'].db('SELECT amount, paid FROM expenses')[0]
    assert e['paid'] in (None, 85), e
    g.click('#fab')
    g.fill('tr.sheet [data-e=item]', 'كهرباء')
    g.fill('tr.sheet [data-e=amount]', '60')
    shot(g, 'g_expense')
    g.click('tr.sheet .done')
    saved(g)
    assert X['d'].db("SELECT amount FROM expenses WHERE item='كهرباء'")[0]['amount'] == 60
    go(g, '#/labs', '#labs')
    assert g.locator('#labs td.mcard:visible').count() == 1
    go(g, '#/debts')
    g.click('.lc .cl')
    g.wait_for_selector('.ph-menu')
    shot(g, 'h_call')
    g.mouse.click(200, 90)
    g.click('#tMore')
    g.wait_for_selector('.moreg')
    shot(g, 'i_more')
    g.click('.moreg [data-g="#/settings"]')
    g.wait_for_selector('.stabs')
    g.click('.stabs button:has-text("الأطباء")')
    assert g.locator('.settings .card:visible').count() == 1
    shot(g, 'j_settings')
    clean(g)


def test_the_week_shows_real_counts():
    g, c = page(False, 1366, 768), X['c']                                    # 30/12/2026, a photo: the month's 1 under every day was read as one patient
    n = lambda d: X['d'].db("SELECT COUNT(*) n FROM appointments WHERE date=? AND COALESCE(deleted,0)=0 AND COALESCE(status,'')<>'cancelled'", d)[0]['n']
    word = lambda k: '' if not k else 'موعد واحد' if k == 1 else 'موعدان' if k == 2 else '%d مواعيد' % k
    ok(c.post('appt', {'date': D(2), 'time': '16:00', 'name': 'ملغى', 'status': 'cancelled'}))
    go(g, '#/home')
    go(g, '#/today', '.days')
    g.wait_for_timeout(500)
    for i in range(6):
        b = g.locator('.days [data-d="%s"]' % D(i))
        assert b.locator('.cn').text_content() == word(n(D(i))), (i, b.inner_text(), n(D(i)))
        x = T + datetime.timedelta(days=i)
        assert b.locator('b').inner_text() == '%d/%d' % (x.day, x.month)
    assert n(D(0)) > 1 and n(D(1)) == 0 and n(D(3)) == 1
    before = n(D(0))
    g.locator('#appts tr:not(.newrow) [data-st=cancelled]').last.click()
    saved(g)
    assert g.locator('.days .on .cn').text_content() == word(n(D(0))) and n(D(0)) == before - 1
    shot(g, 'n_week')
    clean(g)
    g.context.close()


def test_on_the_computer():
    g = page(False, 1366, 768)
    go(g, '#/p/%d' % X['p'], '.hero')
    assert g.locator('td.mcard:visible').count() == 0 and g.locator('#tabs').is_hidden()
    n = len(X['d'].db('SELECT 1 FROM works'))
    g.fill('#works tr.newrow [data-w=work_type]', 'CF')
    g.press('#works tr.newrow [data-w=work_type]', 'Escape')
    g.press('#works tr.newrow [data-w=work_type]', 'Tab')
    saved(g)
    assert len(X['d'].db('SELECT 1 FROM works')) == n + 1
    g.evaluate("() => { window.CP = ''; copyText = t => { window.CP = t; }; }")
    g.click('#copyNA')
    assert g.evaluate('CP') == 'نور الهدى سعد الدين عبد الرحمن', g.evaluate('CP')     # the name alone, no age
    assert g.locator('.hero').bounding_box()['height'] < 165, g.locator('.hero').bounding_box()
    g.click('#hEd')
    for v, c in (('A', 'pf-a'), ('B', 'pf-b'), ('C', 'pf-c'), ('Nego', 'pf-r')):
        g.fill('.pcard [data-f=p_factor]', v)
        g.press('.pcard [data-f=p_factor]', 'Tab')
        g.wait_for_function('c => document.querySelector(".hero").classList.contains(c)', arg=c)
        shot(g, 'pf_' + c)
    assert g.locator('.pcard').is_visible()
    shot(g, 'k_pc')
    g.click('#pnBtn')
    g.wait_for_selector('.pn-pop')
    g.keyboard.press('Escape')
    go(g, '#/new', '.pcard')
    g.fill('.pcard [data-f=name]', 'مريض من الحاسبة')
    g.press('.pcard [data-f=name]', 'Tab')
    g.wait_for_selector('.hero')
    assert g.locator('.pcard').is_visible()                                 # his other boxes follow
    go(g, '#/home', '.tiles')
    shot(g, 'l_home')
    g.set_viewport_size({'width': 700, 'height': 900})                      # the window made narrow: the phone's look
    g.wait_for_timeout(200)
    assert g.locator('#tabs').is_visible()
    clean(g)


TESTS = [test_start, test_appointment_on_the_phone, test_work_on_the_phone, test_a_planned_work_with_money_says_why, test_money_on_the_phone, test_the_week_shows_real_counts, test_on_the_computer, test_every_page_every_width]
if __name__ == '__main__':
    bad = 1
    try:
        with sync_playwright() as pw:
            X['b'] = pw.chromium.launch()
            bad = run(TESTS, set(sys.argv[1:]))
            X['b'].close()
    finally:
        if 'd' in X:
            X['d'].stop()
            X['d'].remove()
    sys.exit(1 if bad else 0)
