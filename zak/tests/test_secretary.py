# -*- coding: utf-8 -*-
"""The dental secretary's appointments on the phone (azher/google/Index.html, 30/12/2026) with the server's real functions: what is
touched is seen at once even on a slow line, nothing is lost without internet, and what the doctor wrote meanwhile stays.
Needs PostgreSQL, psycopg and Playwright.   python test_secretary.py [test name …]"""
import datetime, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.update(TEST_PORT='8094', TEST_DB='clinic_tests_sec')
import test_sync as S                                                    # noqa: E402
from prog import run                                                     # noqa: E402
from playwright.sync_api import sync_playwright                          # noqa: E402
PAGE = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'azher', 'google', 'Index.html')
T = datetime.date.today()
D = lambda n: (T + datetime.timedelta(days=n)).isoformat()
SHOTS, X = os.environ.get('SHOTS'), {}
AZ = '''window.AZ = { conf: () => JSON.stringify({url: %s, key: 'k', clinic: 'd1', name: 'عيادة اسنان للاختبار'}), newPage: () => { window.ASKED = (window.ASKED || 0) + 1; return false; },
  full: t => { window.FULL = t; }, reload: () => {} };''' % json.dumps(os.environ['TEST_SB'])
fault = S.fault


def page(w=390, h=844, ctx=None, clock='16:40'):
    x = ctx or X['b'].new_context(viewport={'width': w, 'height': h}, is_mobile=w < 900, has_touch=True, device_scale_factor=1.5, timezone_id='UTC')
    g = x.new_page()
    g.errs = []
    g.on('pageerror', lambda e: g.errs.append(str(e)[:400]))
    if clock:
        g.clock.install(time=datetime.datetime.fromisoformat('%sT%s:00+00:00' % (D(0), clock)))
    g.add_init_script(AZ)
    g.route('https://azher.clinic/', lambda r: r.fulfill(path=PAGE, content_type='text/html; charset=utf-8'))
    g.route('https://raw.githubusercontent.com/**', lambda r: r.abort())
    g.goto('https://azher.clinic/')
    return g


def pin(g, p):
    g.wait_for_selector('#pin')
    for c in p:
        g.click('.pkeys [data-k="%s"]' % c)
    g.click('.pkeys [data-k="✓"]')


def shot(g, n):
    if SHOTS:
        g.screenshot(path=os.path.join(SHOTS, n + '.png'))


def db(name, day=None):
    r = S.sql("select date, time, doctor, name, phone, work, note, status, deleted from c_d1.appts where name=%s" + (" and date='%s'" % day if day else ''), name)
    return [dict(zip(('date', 'time', 'doctor', 'name', 'phone', 'work', 'note', 'status', 'deleted'), x)) for x in r]


def soon(f, what, t=15):
    end = time.time() + t
    while time.time() < end:
        r = f()
        if r:
            return r
        X['g'].wait_for_timeout(100)
        X['g'].clock.run_for(300)
    raise AssertionError('never: ' + what)


def appt(uid, day, tm, doc, name, **k):
    v = dict({'phone': '', 'work': '', 'note': '', 'status': '', 'age': '', 'area': ''}, **k)
    S.sql("insert into c_d1.appts(uid,date,time,doctor,name,phone,work,note,status,age,area,patient_id,updated_at) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'',1) returning uid",
          uid, day, tm, doc, name, v['phone'], v['work'], v['note'], v['status'], v['age'], v['area'])


card = lambda n: X['g'].locator('.card', has_text=n)


def test_pin_and_the_day():
    docs = [['Dhahi', 'د. علي', '#ece3fb', '#6b3fbf'], ['Mazin', 'د. أزهر', '#fde5cc', '#c2620f']]
    S.sql('update c_d1.kv set v=%s::jsonb where k=%s returning k', json.dumps({'doctors': docs, 'default': 'Dhahi', 'prayers': {D(0): [['العصر', '16:45', '17:00'], ['المغرب', '18:10', '18:30']]}}), 'config')
    S.sql("insert into c_d1.kv values('pins', jsonb_build_object('salt','s','doctor',_sha('s'||'4321'),'secretary',_sha('s'||'1111'))) returning k")
    S.sql("insert into c_d1.patients values('77','زينب محمد علي','34','07701112223','الزهور',_norm('زينب محمد علي')) returning id")
    appt('a1', D(0), '16:00', 'Dhahi', 'سارة علي حسن', phone='07701234502', work='CF', status='arrived')
    appt('a2', D(0), '16:20', 'Dhahi', 'عمر خالد يونس', phone='07701234503', work='Endo')
    appt('a3', D(0), '17:00', 'Dhahi', 'نور الهدى سعد الدين عبد الرحمن', phone='0770 123 4504 / 0751 999 8888', work='Crown', note='تحتاج أشعة', age='45', area='الوحدة')
    appt('a4', D(0), '19:00', 'Dhahi', 'يوسف طارق', phone='07701234506')
    appt('a5', D(0), '17:30', 'Mazin', 'مريم إبراهيم', phone='07701234505', work='Exo', age='29')
    appt('a6', D(0), '18:00', 'Mazin', 'هدى عبد الله', status='cancelled')
    appt('b1', D(1), '17:00', 'Mazin', 'ليث أحمد', phone='07701234509')
    g = X['g'] = page()
    shot(g, '1_pin')
    pin(g, '9999')
    g.wait_for_function('() => document.querySelector("#pinMsg").textContent.includes("غير صحيح")')
    pin(g, '1111')
    g.wait_for_selector('.card')
    assert g.locator('.card').count() == 6 and g.locator('.card.closed').count() == 2 and g.locator('.pr').count() >= 1
    assert 'التالي' in card('نور الهدى').inner_text() and 'تأخر' in card('عمر خالد').inner_text()
    g.clock.run_for(3000)
    soon(lambda: '1 موعد' in g.inner_text('#days [data-d="%s"]' % D(1)), 'the count of tomorrow')
    shot(g, '2_day')
    assert g.evaluate('!!document.querySelector(".out")')


def test_a_touch_is_seen_at_once_on_a_slow_line():
    g = X['g']
    fault('slow', 3)
    t = time.time()
    card('عمر خالد').locator('[data-s=arrived]').click()
    g.wait_for_selector('.card.closed.arrived:has-text("عمر خالد")', timeout=700)
    assert time.time() - t < 1
    shot(g, '3_status')
    fault()
    soon(lambda: db('عمر خالد يونس')[0]['status'] == 'arrived', 'the status on the server', 20)
    g.click('#toast button:has-text("تراجع")')
    soon(lambda: db('عمر خالد يونس')[0]['status'] == '', 'taken back')


def test_what_the_doctor_wrote_meanwhile_stays():
    g = X['g']
    S.sql("update c_d1.appts set note='كتبها الطبيب', updated_at=updated_at+1 where uid='a2' returning uid")
    g.clock.run_for(9000)
    card('عمر خالد').locator('.bd').click()
    g.fill('#fw', 'Endo 2')
    g.click('#fsave')
    r = soon(lambda: [x for x in db('عمر خالد يونس') if x['work'] == 'Endo 2'], 'the work')
    assert r[0]['note'] == 'كتبها الطبيب', r


def test_new_appointment():
    g = X['g']
    g.click('#add')
    g.type('#fn', 'زينب مح')
    g.clock.run_for(400)
    g.wait_for_selector('.sug [data-i]')
    g.click('.sug [data-i]')
    assert g.input_value('#fp') == '07701112223' and g.input_value('#fa') == str(T.year - 34) and 'مسجّل' in g.inner_text('#fl')
    assert 'نور الهدى' in g.inner_text('#slots [data-t="17:00"]') and 'عمر خالد' in g.inner_text('#slots [data-t="16:15"]') and '4:20' in g.inner_text('#slots [data-t="16:15"]')
    assert 'العصر' in g.inner_text('#slots [data-t="16:45"]') and g.locator('#tfree button').first.get_attribute('data-t') == '17:15'
    q = g.locator('#slots button')                                           # from the hour of the day's first one (4:00) to the hour of its last (7:00)
    assert q.first.get_attribute('data-t') == '16:00' and q.last.get_attribute('data-t') == '19:45' and q.count() == 16
    y = [g.locator(x).bounding_box()['y'] for x in ('#fn', '#fp', '#fr', '#fo', '#fd', '#fday', '#slots')]
    assert y == sorted(y), y                                               # the patient first, the hours under him
    g.evaluate("document.querySelector('.sheet:not(#menu) .box').scrollTop = 0")
    shot(g, '4_free')
    g.click('#tear')
    assert q.first.get_attribute('data-t') == '15:00'
    g.click('#fday [data-d="%s"]' % D(1))                                   # tomorrow: one appointment, at five
    assert (q.first.get_attribute('data-t'), q.last.get_attribute('data-t')) == ('17:00', '17:45')
    g.click('#fday [data-d="%s"]' % D(5))                                   # nobody yet: the hours of the other days
    assert (q.first.get_attribute('data-t'), q.last.get_attribute('data-t')) == ('16:00', '19:45')
    g.click('#fday [data-d="%s"]' % D(0))
    g.locator('#tbox').scroll_into_view_if_needed()
    g.evaluate("document.querySelector('#fday').scrollIntoView()")
    shot(g, '4_grid')
    g.click('#slots [data-t="17:00"]')
    assert 'تضارب مع: نور الهدى' in g.inner_text('#fc') and g.locator('#slots .on .cf').count() == 1                        # Dr. Ali has somebody at five
    shot(g, '4_new')
    g.click('#fd [data-d=Mazin]')
    assert 'مريم' in g.inner_text('#slots [data-t="17:30"]') and 'تضارب' not in g.inner_text('#fc')
    g.click('#fd [data-d=Dhahi]')
    g.click('#slots [data-t="17:30"]')
    assert 'تضارب' not in g.inner_text('#fc')
    g.fill('#fw', 'Scaling')
    g.click('#fsave')
    assert card('زينب محمد علي').is_visible()
    r = soon(lambda: db('زينب محمد علي'), 'the new one on the server')
    assert len(r) == 1 and r[0]['time'] == '17:30' and r[0]['doctor'] == 'Dhahi' and r[0]['date'] == D(0), r
    assert S.sql("select patient_id, age from c_d1.appts where name='زينب محمد علي'") == [['77', '34']]
    card('زينب محمد علي').locator('.bd').click()                              # the year of birth is written, the age is kept
    g.fill('#fa', '1899')
    g.click('#fsave')
    assert 'غير صحيحة' in g.inner_text('#toast')
    g.fill('#fa', str(T.year - 40))
    g.click('#fsave')
    soon(lambda: S.sql("select age from c_d1.appts where name='زينب محمد علي'") == [['40']], 'the age from the year')
    assert '40 سنة' in card('زينب محمد علي').inner_text()


def test_two_at_the_same_time_are_allowed_and_marked():
    g = X['g']
    g.click('#add')
    g.fill('#fn', 'حجز ثان')
    g.click('#fsave')                                                       # no time yet: it is said, and the hours are shown
    assert 'لم تختر وقتاً' in g.inner_text('#toast') and g.locator('#slots').is_visible() and not db('حجز ثان')
    shot(g, '4_notime')
    g.click('#slots [data-t="17:30"]')
    g.click('#fsave')
    r = soon(lambda: db('حجز ثان'), 'the second one')
    assert r[0]['time'] == '17:30'
    assert g.locator('.card .cf').count() == 2 and card('زينب').locator('.cf').count() == 1
    g.click('#add')
    assert '+1' in g.inner_text('#slots [data-t="17:30"]') and g.locator('#slots .cf').count() == 1
    shot(g, '4_two')
    g.click('.sheet:not(#menu) [data-x]')
    card('حجز ثان').scroll_into_view_if_needed()
    shot(g, '4_list')


def test_postponed_gets_a_new_day():
    g = X['g']
    card('يوسف طارق').locator('[data-s=noshow]').click()
    g.click('#toast button:has-text("موعد جديد")')
    assert g.input_value('#fn') == 'يوسف طارق'
    g.click('#fday [data-d="%s"]' % D(3))
    g.click('#fsave')
    soon(lambda: [x for x in db('يوسف طارق', D(3)) if x['time'] == '19:00' and x['status'] == ''], 'the new day')
    assert soon(lambda: [x for x in db('يوسف طارق', D(0)) if x['status'] == 'noshow'], 'the old one')
    soon(lambda: g.locator('#sync.wait').count() == 0, 'everything sent')
    g.click('#findB')
    g.fill('#q', 'يوسف')
    assert g.locator('.card').count() == 2 and dm(3) in g.inner_text('#list')
    shot(g, '5_find')
    g.click('#findB')


dm = lambda n: '%d/%d' % ((T + datetime.timedelta(days=n)).day, (T + datetime.timedelta(days=n)).month)


def test_moved_and_deleted():
    g = X['g']
    card('مريم إبراهيم').locator('.bd').click()
    g.click('#fday [data-d="%s"]' % D(1))
    g.click('#fsave')
    assert card('مريم إبراهيم').count() == 0
    soon(lambda: db('مريم إبراهيم')[0]['date'] == D(1), 'moved')
    g.click('#toast button')
    assert card('مريم إبراهيم').is_visible() and card('ليث أحمد').is_visible()
    card('ليث أحمد').locator('.bd').click()
    g.click('#fdel')
    g.click('#fdel')
    assert card('ليث أحمد').count() == 0
    soon(lambda: db('ليث أحمد')[0]['deleted'] == '1', 'deleted')
    g.click('#days [data-d="%s"]' % D(0))


def test_without_internet_nothing_is_lost():
    g = X['g']
    soon(lambda: g.locator('#sync.wait').count() == 0, 'everything sent')
    fault('off')
    card('نور الهدى').locator('[data-s=arrived]').click()
    g.click('#add')
    g.fill('#fn', 'مراجع بلا إنترنت')
    g.click('#tlat')
    g.click('#slots [data-t="20:00"]')
    g.click('#fsave')
    assert card('مراجع بلا إنترنت').is_visible()
    soon(lambda: g.locator('#sync.bad').count() == 1, 'the red dot')
    assert 'تغييران' in g.inner_text('#note') or '2 تغيير' in g.inner_text('#note'), g.inner_text('#note')
    shot(g, '6_offline')
    ctx = g.context
    g.close()                                                               # the phone closes the app …
    g = X['g'] = page(ctx=ctx)
    g.wait_for_selector('.card:has-text("مراجع بلا إنترنت")', timeout=3000)  # … and opens it, still without internet: all there
    assert g.locator('.card.closed:has-text("نور الهدى")').count() == 1
    fault('lost', 1, 'save')                                                # the line returns, and one answer is lost on the way
    soon(lambda: db('مراجع بلا إنترنت') and db('نور الهدى سعد الدين عبد الرحمن')[0]['status'] == 'arrived', 'both on the server', 60)
    soon(lambda: g.locator('#sync.wait, #sync.bad').count() == 0, 'the green dot', 60)
    assert len(db('مراجع بلا إنترنت')) == 1


def test_unfinished_one_comes_back():
    g = X['g']
    g.click('#add')
    g.fill('#fn', 'لم يكتمل')
    g.click('#tlat')
    g.click('#slots [data-t="21:00"]')
    ctx = g.context
    g.close()
    g = X['g'] = page(ctx=ctx)
    g.wait_for_selector('.card')
    g.click('#add')
    assert g.input_value('#fn') == 'لم يكتمل' and g.locator('#slots .on').get_attribute('data-t') == '21:00'
    g.click('#toast button')
    assert g.input_value('#fn') == ''
    g.click('.sheet:not(#menu) [data-x]')


def test_the_list_is_not_drawn_again_for_nothing():
    g = X['g']
    g.evaluate("() => { window.N = 0; new MutationObserver(() => N++).observe(document.querySelector('#list'), {childList: true, subtree: true}); }")
    g.clock.run_for(50000)
    g.wait_for_timeout(1500)
    assert g.evaluate('N') <= 2, g.evaluate('N')                            # (a late one may get another minute)


def test_windows_and_the_reminder():
    g = X['g']
    card('زينب محمد علي').locator('[data-w]').click()
    h = g.get_attribute('.sheet:not(#menu) .act.wa', 'href')
    assert h.startswith('https://wa.me/9647701112223?text=') and '5%3A30' in h, h
    shot(g, '7_wa')
    assert g.evaluate('goBack()') and g.locator('.sheet:not(#menu)').count() == 0
    g.click('#menuB')
    assert g.evaluate('goBack()') and g.locator('#menu').is_hidden() and not g.evaluate('goBack()')
    g.click('#menuB')
    g.click('#fsz [data-f=xl]')
    shot(g, '8_menu')
    g.click('#menu [data-x]')
    for w in (320, 390, 768, 1366):
        g.set_viewport_size({'width': w, 'height': 800})
        assert g.evaluate('() => Math.max(document.documentElement.scrollWidth, innerWidth)') <= w + 1, w
        shot(g, '9_w%d' % w)
    g.set_viewport_size({'width': 390, 'height': 844})
    g.click('#menuB')
    g.click('#fsz [data-f=""]')
    g.evaluate("document.querySelector('.out').click()")
    pin(g, '4321')
    g.wait_for_function('() => window.FULL === "tok-d1"')
    assert not g.evaluate("localStorage.getItem('az_c_d1')")                 # the names are not left behind
    assert not g.errs, g.errs


TESTS = [f for n, f in list(globals().items()) if n.startswith('test_') and callable(f)]
if __name__ == '__main__':
    srv = subprocess.Popen([sys.executable, os.path.join(HERE, 'cloud.py'), str(S.PORT)], stdout=subprocess.PIPE)
    assert srv.stdout.readline().strip() == b'ready'
    bad = 1
    try:
        with sync_playwright() as pw:
            X['b'] = pw.chromium.launch(args=['--disable-web-security'])
            bad = run(TESTS, set(sys.argv[1:]))
            X['b'].close()
    finally:
        srv.kill()
    sys.exit(1 if bad else 0)
