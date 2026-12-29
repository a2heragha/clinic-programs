"""فهو يشفين — the first start of a new clinic: the activation code gives the program its clinic.

A program with no online link opens a small page in the browser that asks for the activation code (from Dr. Azher).
The shared server answers with the clinic's sync code and its profile (name, doctors, address …); both are kept in
config.json, then the program starts normally. Nothing else changes for the clinics that already have a link."""
import json, os, sys, threading, webbrowser, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import cloudsync

BRAND = 'فهو يشفين'
PAGE = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>فهو يشفين — التفعيل</title><style>
body{margin:0;font:17px/1.6 Tahoma,"Segoe UI",Arial,sans-serif;background:linear-gradient(140deg,#0d5c63,#14808a 55%,#1aa3a0);min-height:100vh;display:flex;align-items:center;justify-content:center;color:#16303f}
.b{background:#fff;border-radius:22px;padding:26px 24px;width:min(420px,92vw);box-shadow:0 18px 50px rgba(0,0,0,.25);text-align:center}
h1{margin:0;font-size:34px;color:#0d5c63}.v{color:#5b6e7b;font-size:15px;margin-bottom:14px}
input{font:700 26px Consolas,monospace;letter-spacing:4px;text-align:center;width:100%;box-sizing:border-box;padding:12px;border:2px solid #cfe2e3;border-radius:14px;direction:ltr;text-transform:uppercase}
button{font:inherit;font-weight:700;width:100%;margin-top:12px;padding:12px;border:0;border-radius:14px;background:#0d5c63;color:#fff;cursor:pointer}
#m{min-height:24px;margin-top:10px;color:#b3541e;font-size:15px}.ok{color:#1e7a46!important}
small{display:block;color:#5b6e7b;margin-top:14px;font-size:13.5px}</style></head><body><div class="b">
<h1>فهو يشفين</h1><div class="v">﴿ وَإِذَا مَرِضْتُ فَهُوَ يَشْفِينِ ﴾</div>
<p>اكتب رمز التفعيل الذي أرسله لك د. أزهر</p>
<input id="c" placeholder="XXXX-XXXX" autocomplete="off" autocorrect="off" autocapitalize="characters" spellcheck="false" autofocus>
<button id="go">تفعيل</button><div id="m"></div>
<small>يُطلب مرة واحدة على هذا الجهاز. الإنترنت مطلوب الآن فقط.</small></div>
<script>
const c=document.getElementById('c'),m=document.getElementById('m');
// the code is 8 characters 0-9 A-F. Typed on an Arabic keyboard, A-F come out as ش لا ؤ ي ث ب and digits may be ٠-٩:
// turn them back. Tidy only after the keyboard has finished a character (phones compose text while typing).
const AR={'ش':'A','لا':'B','ؤ':'C','ي':'D','ث':'E','ب':'F'};
const norm=t=>{t=t.replace(/لا/g,'B').replace(/[شؤيثب]/g,x=>AR[x]).replace(/[٠-٩]/g,d=>'٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[۰-۹]/g,d=>'۰۱۲۳۴۵۶۷۸۹'.indexOf(d));
 const v=t.toUpperCase().replace(/[^0-9A-F]/g,'').slice(0,8);return v.length>4?v.slice(0,4)+'-'+v.slice(4):v;};
const tidy=()=>{const v=norm(c.value);if(v!==c.value){c.value=v;try{c.setSelectionRange(v.length,v.length);}catch(e){}}};
c.addEventListener('input',e=>{if(!e.isComposing)tidy();});c.addEventListener('compositionend',tidy);c.addEventListener('blur',tidy);
async function go(){m.className='';m.textContent='…';
 try{const r=await fetch('/activate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:norm(c.value)})}).then(r=>r.json());
  if(!r.ok){m.textContent=r.error||'خطأ';return;}
  m.className='ok';m.textContent='✓ '+r.name+' — جارٍ فتح البرنامج…';setTimeout(()=>location.href='/',4000);}
 catch(e){m.textContent='لا يوجد اتصال';}}
document.getElementById('go').onclick=go;c.onkeydown=e=>{if(e.key==='Enter')go();};
</script></body></html>"""


def needed(cfg, has_link):
    return not has_link and cfg.get('handoff') is not False and cfg.get('activation') is not False


def _activate(code):
    body = json.dumps({'req': {'action': 'activate', 'code': (code or '').strip().upper()}}, ensure_ascii=False).encode('utf-8')
    r = json.loads(cloudsync._post(cloudsync.SB_URL, body, 30))
    if not r.get('ok'):
        raise RuntimeError(r.get('error') or 'خطأ')
    if r.get('kind') != 'med' and 'ANDROID_ROOT' in os.environ:          # (a computer puts the dental program in place by itself: dental.py)
        raise RuntimeError('هذا الرمز لعيادة أسنان — لها برنامج آخر على الهاتف')
    return r


WAIT_PAGE = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>فهو يشفين</title><style>body{font-family:Tahoma,Arial,sans-serif;background:#f1f5f9;margin:0;display:flex;min-height:100vh;align-items:center;justify-content:center}
.c{background:#fff;border-radius:14px;padding:28px 22px;max-width:420px;text-align:center;box-shadow:0 4px 20px rgba(0,0,0,.08);line-height:1.8}
.s{width:42px;height:42px;border:5px solid #dbeafe;border-top-color:#1e40af;border-radius:50%;margin:0 auto 14px;animation:r 1s linear infinite}
@keyframes r{to{transform:rotate(360deg)}}</style></head><body><div class="c"><div class="s"></div>
<b>✓ تم التفعيل</b><br>جارٍ تنزيل بيانات العيادة وتجهيز البرنامج…<br><small>قد يستغرق ذلك دقيقة أو أكثر حسب الإنترنت. لا تغلق التطبيق — يُفتح البرنامج وحده.</small></div>
<div id="e" style="color:#b45309;font-size:13px;margin-top:8px"></div>
<script>setInterval(()=>{fetch('/api/version',{cache:'no-store'}).then(r=>r.ok&&r.headers.get('X-Activation')!=='1'?location.replace('/'):0).catch(()=>{});
fetch('/__state',{cache:'no-store'}).then(r=>r.json()).then(j=>{document.getElementById('e').textContent=j.error||'';}).catch(()=>{});},2500);</script></body></html>"""
ACT = {}


def stop():
    """the program itself is about to answer on the port: the activation / waiting page steps aside"""
    srv = ACT.pop('srv', None)
    if srv:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass


def run(config_path, port, open_browser, keep=False):
    """blocks until the code is accepted; returns the clinic's answer (kept in config.json).
    keep=True: the page stays up (\"downloading the clinic's data …\") until stop() — no «page not available» meanwhile"""
    done = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype):
            data = body.encode('utf-8') if isinstance(body, str) else body
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.startswith('/__state'):                 # what the program is busy with (or what stopped it)
                h = sys.modules.get('handoff')
                err = ((h.STATE.get('error') if h else '') or '')
                return self._send(200, json.dumps({'error': err}, ensure_ascii=False), 'application/json')
            if done and keep:                                     # activated: data being downloaded — wait here
                if self.path.startswith('/api/'):
                    self.send_response(503)
                    self.send_header('X-Activation', '1')
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                return self._send(200, WAIT_PAGE, 'text/html; charset=utf-8')
            if done and self.path in ('/', '/index.html'):        # activated: the browser reloads into the program
                self.send_response(302)
                self.send_header('Location', '/?t=%d' % time.time())
                self.end_headers()
                return
            self._send(200, PAGE, 'text/html; charset=utf-8')

        def do_POST(self):
            try:
                n = int(self.headers.get('Content-Length') or 0)
                b = json.loads(self.rfile.read(n) or b'{}')
                r = _activate(b.get('code'))
                if r.get('kind') != 'dental':
                    save(config_path, r)
                done.update(r)
                self._send(200, json.dumps({'ok': True, 'name': r.get('name')}, ensure_ascii=False), 'application/json')
            except Exception as e:
                msg = str(e)
                if 'urlopen' in msg or 'timed out' in msg or 'Errno' in msg:
                    msg = 'لا يوجد اتصال بالإنترنت'
                self._send(200, json.dumps({'ok': False, 'error': msg}, ensure_ascii=False), 'application/json')

    stop()                        # an activation page left from an earlier try in this same app (phone: «Restart»)
    srv = None
    for _ in range(20):           # the port can take a moment to be free again
        try:
            srv = ThreadingHTTPServer((os.environ.get('CLINIC_BIND') or '0.0.0.0', port), H)
            break
        except OSError:
            time.sleep(0.5)
    if srv is None:
        raise RuntimeError('المنفذ %d مشغول ببرنامج آخر أو بنسخة سابقة لم تُغلق — أغلق التطبيق إغلاقاً كاملاً '
                           '(الإعدادات ← التطبيقات ← فهو يشفين ← إيقاف إجباري) ثم افتحه' % port)
    ACT['srv'] = srv              # so a later try in this app can free the port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(' First start: waiting for the activation code (in the browser) ...')
    try:
        open_browser('http://localhost:%d' % port)
    except Exception:
        pass
    while not done:
        time.sleep(0.3)
    time.sleep(0.5)
    if keep:
        return done
    stop()
    return done


def save(config_path, r):
    from common import read_json, write_json
    c = read_json(config_path, {}) or {}
    c.update(sync_url=cloudsync.SB_URL, sync_token=r['token'], clinic_code=r.get('clinic'), clinic_name=r.get('name'),
             specialty=r.get('specialty'), clinic_profile=r.get('profile') or {})
    write_json(config_path, c, indent=2)


def wait_page(port, open_browser=None):
    """the program has no data here yet (they are being fetched): the page says so, instead of «site cannot be reached»"""
    if ACT.get('srv'):
        return

    class W(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            code, extra = 200, ()
            if self.path.startswith('/__state'):
                h = sys.modules.get('handoff')
                body, ct = json.dumps({'error': ((h.STATE.get('error') if h else '') or '')}, ensure_ascii=False).encode('utf-8'), 'application/json'
            elif self.path.startswith('/api/'):
                body, ct, code, extra = b'', 'text/plain', 503, (('X-Activation', '1'),)
            else:
                body, ct = WAIT_PAGE.replace('✓ تم التفعيل', 'فهو يشفين').encode('utf-8'), 'text/html; charset=utf-8'
            self.send_response(code)
            self.send_header('Content-Type', ct)
            self.send_header('Content-Length', str(len(body)))
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        do_POST = do_GET
    try:
        srv = ThreadingHTTPServer((os.environ.get('CLINIC_BIND') or '0.0.0.0', port), W)
    except OSError:
        return
    ACT['srv'] = srv
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if open_browser:
        try:
            open_browser('http://localhost:%d' % port)
        except Exception:
            pass


def apply_profile(conn, cfg):
    """the clinic's own name, doctors and address into the program (once, and again when the administrator changes them)"""
    p = cfg.get('clinic_profile') or {}
    if not cfg.get('clinic_name'):
        return
    from common import DEFAULT_META, OLD_DEFAULTS
    m = dict(conn.execute('SELECT k, v FROM meta').fetchall())
    try:
        prev = json.loads(m.get('profile_set') or '{}')     # what the profile set last time
    except ValueError:
        prev = {}
    before = dict(prev)
    docs = p.get('doctors') or []
    want = {'clinic_name': cfg['clinic_name'], 'brand': BRAND, 'specialty': cfg.get('specialty') or 'internal',
            'multi_doctor': '1' if (p.get('shared_doctors') or len(docs) > 1) else '0'}
    if docs:
        want.update(doctor_name=docs[0].get('name') or '', doctor_degree=docs[0].get('title') or '')
        want['doctors_list'] = json.dumps([d.get('name') or '' for d in docs if d.get('name')], ensure_ascii=False)
    if p.get('address'):
        want['clinic_address'] = p['address']
    if p.get('phone'):
        want['clinic_phone'] = p['phone']
    if docs:      # the header printed on plain paper
        d0 = docs[0]
        want.update(hdr_title='الدكتور', hdr_name=(d0.get('name') or '').replace('د. ', '').strip(), hdr_degree_en='',
                    hdr_lines='\n'.join(x for x in [d0.get('title') or ''] + [d.get('name', '') + ' — ' + d.get('title', '') for d in docs[1:]] if x),
                    hdr_reg='', hdr_phones=p.get('phone') or '', hdr_address=p.get('address') or '')
    if cfg.get('clinic_code') == 'zak':
        # Dr. Zakaria's sheet is the program's built-in one (his qualifications, registration number, phones): the short
        # title of the profile must not replace it — and what an earlier version put there is taken away again
        for k in [k for k in want if k.startswith('hdr_')]:
            want.pop(k)
            if prev.get(k) is not None:
                if m.get(k) == prev[k]:
                    conn.execute('DELETE FROM meta WHERE k=?', (k,))
                prev.pop(k)
        want.pop('doctor_degree', None)
        if prev.get('doctor_degree') is not None:
            if m.get('doctor_degree') == prev['doctor_degree']:
                conn.execute('INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)', ('doctor_degree', OLD_DEFAULTS['doctor_degree']))
            prev.pop('doctor_degree')
    if p.get('rx') == 'preprinted_a5':     # Al-Amal's pre-printed A5 sheet (measured from their sheet)
        want.update(rx_header='0', rx_line_mm='59', rx_top_mm='72', rx_bottom_mm='24', rx_side_mm='12')
    done = dict(prev)
    for k, v in want.items():
        cur = m.get(k)
        # a value the doctor changed himself in Settings stays: only empty, default or our own last value is replaced
        if cur != v and (cur is None or cur == '' or cur == DEFAULT_META.get(k) or cur == OLD_DEFAULTS.get(k) or cur == prev.get(k) or k in ('brand', 'multi_doctor', 'specialty', 'doctors_list')):
            conn.execute('INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)', (k, v))
            done[k] = v
    if done != before:
        conn.execute('INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)', ('profile_set', json.dumps(done, ensure_ascii=False)))
    conn.commit()


def apply_pins(conn, users):
    """the PINs the administrator chose: each person keeps his name; a changed PIN works at once"""
    from common import hash_pin, check_pin
    if not users:
        return 0
    n = 0
    for u in users:
        name, role, pin = (u.get('name') or '').strip(), u.get('role'), str(u.get('pin') or '').strip()
        if not name or role not in ('doctor', 'secretary') or len(pin) < 4:
            continue
        r = conn.execute('SELECT id, pin, role FROM users WHERE name=?', (name,)).fetchone()
        if r and r[2] == role and check_pin(r[1], pin):
            continue
        if r:
            conn.execute('UPDATE users SET pin=?, role=?, active=1 WHERE id=?', (hash_pin(pin), role, r[0]))
        else:
            conn.execute('INSERT INTO users(name, role, pin, active) VALUES(?,?,?,1)', (name, role, hash_pin(pin)))
        n += 1
    if n:
        conn.commit()
    return n


def ask_server(cfg):
    """the clinic's profile and PINs as the server has them now (None: this clinic has no shared server)"""
    url, tok = cfg.get('sync_url'), cfg.get('sync_token')
    if not (url and tok and cloudsync.is_sb(url)):
        return None
    return cloudsync.call(url, tok, 'ping', timeout=20)


def refresh(conn, cfg, config_path, r=None):
    """the clinic's profile and PINs (r: the server's answer, asked for before the database was locked)"""
    r = r or ask_server(cfg)
    if not r:
        return
    changed = False
    for k_cfg, k_r in (('clinic_name', 'clinic'), ('specialty', 'specialty'), ('clinic_profile', 'profile'), ('clinic_code', 'code')):
        if r.get(k_r) is not None and cfg.get(k_cfg) != r.get(k_r):
            cfg[k_cfg] = r.get(k_r)
            changed = True
    if changed:
        try:
            from common import read_json, write_json
            c = read_json(config_path)
            if c:                                # (never a file with only these, if it could not be read)
                c.update(clinic_name=cfg.get('clinic_name'), specialty=cfg.get('specialty'), clinic_profile=cfg.get('clinic_profile'),
                         clinic_code=cfg.get('clinic_code'))
                write_json(config_path, c, indent=2)
        except Exception:
            pass
    apply_profile(conn, cfg)
    apply_pins(conn, r.get('pins_admin') or [])
