# -*- coding: utf-8 -*-
"""The published browser version, as a phone gets it: GitHub Pages, jsDelivr, the clinics' real server. Nothing is written
there: only a wrong activation code is sent, and the server must refuse it."""
import sys, time
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else 'https://a2heragha.github.io/clinic-programs/web/'


def once(pw):
    b = pw.chromium.launch()
    try:
        p = b.new_context(viewport={'width': 390, 'height': 800}, is_mobile=True, has_touch=True).new_page()
        log = []
        p.on('console', lambda m: log.append(m.text[:300]))
        t0 = time.time()
        r = p.goto(URL)
        assert r.status == 200, 'the page: %s' % r.status
        f = None
        while time.time() - t0 < 150:
            p.wait_for_timeout(500)
            f = next((x for x in p.frames if '/web/app/' in x.url), None)
            if f and f.query_selector('#c'):
                break
        else:
            raise AssertionError('did not open: %s\n%s' % (p.inner_text('body')[:300], '\n'.join(log[-15:])))
        print('opened in %.1f s · release %s' % (time.time() - t0, p.evaluate("FY.get('release').then(r => r.cur.id + ' ' + r.cur.when)")))
        f.fill('#c', '00000000')
        f.click('#go')
        while time.time() - t0 < 200 and f.inner_text('#m') in ('', '…'):
            p.wait_for_timeout(300)
        m = f.inner_text('#m')
        print('the server:', m)
        assert 'رمز التفعيل غير صحيح' in m, m
        # the pictures' part of the server and the AI services answer a page of this address too (a made-up code and keys: refused)
        ask = '''async ([u, h, b]) => { try { const r = await fetch(u, {method: 'POST', headers: Object.assign({'Content-Type': 'application/json'}, h), body: JSON.stringify(b)});
            return [r.status, (await r.text()).slice(0, 160)]; } catch (e) { return [0, String(e)]; } }'''
        for u, h, body in (('https://vttqowlzzfvqjlhskwxo.supabase.co/functions/v1/files', {'apikey': 'sb_publishable_Sr6k_XhMFhS0pBJVt3kIDw_dLUJpuPq'}, {'action': 'files_list', 'token': 'made-up'}),
                           ('https://api.openai.com/v1/chat/completions', {'Authorization': 'Bearer made-up'}, {}),
                           ('https://api.openai.com/v1/audio/transcriptions', {'Authorization': 'Bearer made-up'}, {}),
                           ('https://api.anthropic.com/v1/messages', {'x-api-key': 'made-up', 'anthropic-version': '2023-06-01', 'anthropic-dangerous-direct-browser-access': 'true'}, {})):
            r = p.evaluate(ask, [u, h, body])
            print(u.split('/')[2], u.split('/')[-1], r)
            assert r[0], '%s does not answer a page: %s' % (u, r[1])
    finally:
        b.close()


with sync_playwright() as pw:
    for n in range(8):                                          # GitHub Pages needs a minute or two after a change
        try:
            once(pw)
            break
        except Exception as e:
            print('try %d: %s' % (n + 1, e))
            if n == 7:
                sys.exit(1)
            time.sleep(45)
