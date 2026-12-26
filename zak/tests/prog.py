# -*- coding: utf-8 -*-
"""Helpers of the tests: a copy of the program in a temporary folder, started and asked like a clinic's PC.
Only invented patients are used here."""
import http.cookiejar, json, os, shutil, sqlite3, subprocess, sys, tempfile, time, traceback, urllib.error, urllib.request

APP = os.environ.get('APP') or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app')
SB = os.environ.get('TEST_SB') or 'http://127.0.0.1:8099/x/supabase.co/rest/v1/rpc/api2'
NOPROXY = urllib.request.ProxyHandler({})


class Client:
    """one signed-in page"""
    def __init__(self, port, pin=None, host='127.0.0.1'):
        self.base = 'http://%s:%d' % (host, port)
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), NOPROXY)
        if pin:
            r = self.post('login', {'pin': pin})
            assert r[0] == 200, r

    def ask(self, method, path, body=None, headers=None, raw=False, timeout=60):
        url = self.base + ('/api/' + path if not path.startswith('/') else path)
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers=dict({'Content-Type': 'application/json'}, **(headers or {})))
        try:
            with self.op.open(req, timeout=timeout) as r:
                code, d, h = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            code, d, h = e.code, e.read(), e.headers
        if raw:
            return code, d, h
        try:
            return code, json.loads(d.decode('utf-8') or 'null')
        except ValueError:
            return code, d

    def get(self, path, **k):
        return self.ask('GET', path, **k)

    def post(self, path, body=None, **k):
        return self.ask('POST', path, body or {}, **k)

    def put(self, path, body=None, **k):
        return self.ask('PUT', path, body or {}, **k)

    def delete(self, path, **k):
        return self.ask('DELETE', path, **k)


class Prog:
    """one computer of a clinic: its own folder, database and port"""
    def __init__(self, name, port, cfg=None, env=None, app=APP):
        self.name, self.port = name, port
        self.root = tempfile.mkdtemp(prefix='fy_%s_' % name)
        self.env = dict(os.environ, BROWSER='echo', PYTHONIOENCODING='utf-8', PYTHONUTF8='1', FY_SB_URL=SB, FY_BK_URL='http://127.0.0.1:9/none',
                        no_proxy='127.0.0.1,localhost', NO_PROXY='127.0.0.1,localhost', CLINIC_PC_NAME='PC-' + name)
        self.env.update(env or {})
        self.env = {k: v for k, v in self.env.items() if v is not None}
        self.proc = None
        shutil.copytree(app, os.path.join(self.root, 'app'), ignore=shutil.ignore_patterns('__pycache__', 'update_source.json'))
        self.config(dict({'port': port, 'update': {'repo': ''}}, **(cfg or {'handoff': False, 'activation': False})))

    def config(self, c):
        with open(os.path.join(self.root, 'config.json'), 'w', encoding='utf-8') as f:
            json.dump(c, f, ensure_ascii=False)

    def path(self, *a):
        return os.path.join(self.root, *a)

    def start(self, wait=40, args=('--no-browser',)):
        self.log = open(self.path('out.txt'), 'ab')
        self.proc = subprocess.Popen([sys.executable, '-u', os.path.join('app', 'server.py')] + list(args), cwd=self.root,
                                     env=self.env, stdout=self.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        t0 = time.time()
        while wait and time.time() - t0 < wait:
            if self.up():
                self.started = time.time() - t0
                return self
            if self.proc.poll() is not None:
                raise AssertionError('%s ended (%s)\n%s' % (self.name, self.proc.returncode, self.out()[-3000:]))
            time.sleep(0.1)
        if wait:
            raise AssertionError('%s did not answer in %d s\n%s' % (self.name, wait, self.out()[-3000:]))
        return self

    def up(self):
        try:
            return Client(self.port).get('version', timeout=2)[0] == 200
        except Exception:
            return False

    def stop(self):
        """like a power cut: nothing is saved on the way out"""
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(20)
        self.proc = None

    def close(self):
        """the Close button"""
        Client(self.port, self.pin).post('shutdown')
        self.proc.wait(60)

    def out(self):
        with open(self.path('out.txt'), encoding='utf-8', errors='replace') as f:
            return f.read()

    def db(self, q, *a):
        c = sqlite3.connect(self.path('data', 'clinic.db'), timeout=20)
        c.row_factory = sqlite3.Row
        try:
            r = [dict(x) for x in c.execute(q, a).fetchall()]
            c.commit()
            return r
        finally:
            c.close()

    def errors(self):
        try:
            return ['%s: %s %s' % (r['src'], r['msg'], (r['detail'] or '')[-700:]) for r in self.db('SELECT src, msg, detail FROM errlog ORDER BY id')]
        except sqlite3.Error:
            return []

    def setup(self, pin='2222', sec='3333'):
        r = Client(self.port).post('setup', {'doctor_name': 'Dr Test', 'doctor_pin': pin, 'secretary_name': 'Sec', 'secretary_pin': sec})
        assert r[0] == 200, r
        self.pin = pin
        return Client(self.port, pin)

    def remove(self):
        self.stop()
        for _ in range(10):
            shutil.rmtree(self.root, ignore_errors=True)
            if not os.path.exists(self.root):
                break
            time.sleep(0.3)


def wait_for(f, t=60, every=0.3, what=''):
    t0, r = time.time(), None
    while time.time() - t0 < t:
        try:
            r = f()
        except (OSError, sqlite3.Error, AssertionError):
            r = None
        if r:
            return r
        time.sleep(every)
    raise AssertionError('waited %d s for %s (last: %r)' % (t, what or getattr(f, '__name__', 'something'), r))


def run(tests, only=None):
    bad = 0
    for t in tests:
        if only and t.__name__ not in only:
            continue
        t0 = time.time()
        try:
            t()
            print('ok    %-42s %5.1f s' % (t.__name__, time.time() - t0), flush=True)
        except Exception:
            bad += 1
            print('FAIL  %-42s %5.1f s' % (t.__name__, time.time() - t0), flush=True)
            traceback.print_exc()
            sys.stderr.flush()
            if os.environ.get('GITHUB_ACTIONS'):               # readable on the run's page without opening the log
                print('::error title=%s::%s' % (t.__name__, traceback.format_exc()[-1500:].replace('%', '%25').replace('\r', '').replace('\n', '%0A')), flush=True)
    print('%d test(s) failed' % bad if bad else 'all passed', flush=True)
    return bad
