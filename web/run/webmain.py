# -*- coding: utf-8 -*-
"""«فهو يشفين» in a browser: the same program (zak/app) without an app, for phones that take no APK (HarmonyOS 5 and later,
iPhone …). Python runs inside the page (Pyodide); this file gives the program what a browser does not have:

  threads      there is only one. A background loop (while True … time.sleep(n)) is turned into a generator: it runs until its
               next sleep and gives the place back; a short piece of work started in the background waits for its turn
  waiting      while something waits (sleep, an answer of the internet) the pages' questions are answered meanwhile, on top of it
  internet     urllib → the browser's own fetch (the service worker, sw.js)
  the web server, the phone app's «Bridge», the updater

The program's own files are not changed for this. The order matters: the replacements are made before «server» is imported."""
import ast, contextlib, email.message, functools, inspect, io, itertools, json, os, socket, struct, sys, textwrap, threading, time, traceback, types, weakref
import http.server, urllib.error, urllib.request
import fyk
from pyodide.ffi import to_js

ROOT = '/fy'
LEVEL_NONE, LEVEL_READ, LEVEL_ALL = 0, 1, 2          # what may be answered on top of something unfinished (sw.js knows the rest: 3)
MAX_DEPTH = 7
clock = time.monotonic


def packet(head, body=b''):
    h = json.dumps(head, ensure_ascii=False).encode('utf-8')
    return to_js(struct.pack('<I', len(h)) + h + bytes(body or b''))


def unpacket(buf):
    b = buf.to_bytes() if hasattr(buf, 'to_bytes') else bytes(buf)
    n = struct.unpack_from('<I', b)[0]
    return json.loads(b[4:4 + n].decode('utf-8')), b[4 + n:]


# ------------------------------------------------------------------ pieces of work instead of threads
class LockBusy(BaseException):
    """a lock is held by something that is waiting underneath: this piece of work is done again later (not an Exception,
    so nothing in the program takes it for a mistake of its own)"""


class _Serving(BaseException):
    """the program has started and would now serve for ever"""


_ids = itertools.count(1)
STACK = [(0, 'main')]                                # who is at work: the last one; the others wait underneath
LOCALS = weakref.WeakSet()


@contextlib.contextmanager
def at_work(name):
    me = (next(_ids), name)
    STACK.append(me)
    try:
        yield
    finally:
        STACK.pop()
        for l in list(LOCALS):
            object.__getattribute__(l, '_d').pop(me[0], None)


class Lock:
    def __init__(self):
        self._o, self._n = None, 0
    _again = False

    def acquire(self, blocking=True, timeout=-1):
        me = STACK[-1][0]
        if self._o is None or (self._again and self._o == me):
            self._o, self._n = me, self._n + 1
            return True
        if not blocking or (timeout is not None and timeout >= 0):      # nobody can free it while we wait: the time-limit is over
            return False
        raise LockBusy()

    def release(self):
        if self._o is None:
            raise RuntimeError('release unlocked lock')
        self._n -= 1
        if self._n <= 0:
            self._o, self._n = None, 0

    def locked(self):
        return self._o is not None

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *a):
        self.release()


class RLock(Lock):
    _again = True


class Semaphore:
    def __init__(self, value=1):
        self._v = value

    def acquire(self, blocking=True, timeout=None):
        if self._v > 0:
            self._v -= 1
            return True
        if not blocking or timeout is not None:
            return False
        raise LockBusy()

    def release(self, n=1):
        self._v += n

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *a):
        self.release()


class Event:
    def __init__(self):
        self._f = False

    def set(self):
        self._f = True

    def clear(self):
        self._f = False

    def is_set(self):
        return self._f

    def wait(self, timeout=None):
        end = None if timeout is None else clock() + timeout
        while not self._f:
            if run_job():                            # the work that will set it is still waiting for its turn
                continue
            left = 5 if end is None else end - clock()
            if left <= 0:
                break
            pump(min(left, 5))
        return self._f


class Local:
    def __init__(self):
        object.__setattr__(self, '_d', {})
        LOCALS.add(self)

    def __getattr__(self, k):
        try:
            return object.__getattribute__(self, '_d')[STACK[-1][0]][k]
        except KeyError:
            raise AttributeError(k) from None

    def __setattr__(self, k, v):
        object.__getattribute__(self, '_d').setdefault(STACK[-1][0], {})[k] = v

    def __delattr__(self, k):
        try:
            del object.__getattribute__(self, '_d')[STACK[-1][0]][k]
        except KeyError:
            raise AttributeError(k) from None


JOBS, LATER, LOOPS = [], [], []
# the program's own watchdog, the black window's writer … have nothing to do here; «move»: clinics of the time of Google
NOT_HERE = {'watchdog', 'console', 'localhost6', 'move', 'shortcut', 'address', 'shutdown-guard'}


class Thread:
    def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, *, daemon=None):
        self._t, self.name, self._a, self._k = target, name or getattr(target, '__name__', 'work'), tuple(args), dict(kwargs or {})
        self.daemon, self._state, self.ident = True, 'new', next(_ids)
    native_id = property(lambda self: self.ident)

    def run(self):
        if self._t:
            self._t(*self._a, **self._k)

    def start(self):
        self._state = 'alive'
        srv = getattr(self._t, '__self__', None)
        if self.name in NOT_HERE or (isinstance(srv, WebServer) and self._t.__name__ == 'serve_forever'):
            return
        gen = as_loop(self._t, self._a, self._k)
        if gen is not None:
            LOOPS.append(Loop(self, gen))
        else:
            JOBS.append(self)

    def join(self, timeout=None):
        end = None if timeout is None else clock() + timeout
        while self._state == 'alive' and self in JOBS:
            run_job(self)
        while self._state == 'alive' and (end is None or clock() < end) and self not in LATER:
            pump(0.3)

    def is_alive(self):
        return self._state == 'alive'


def _failed(t):
    e = sys.exc_info()
    try:
        threading.excepthook(types.SimpleNamespace(exc_type=e[0], exc_value=e[1], exc_traceback=e[2], thread=t))
    except Exception:
        traceback.print_exc()


def run_job(t=None):
    """one waiting piece of work (or this one); False: there is none"""
    if t is None:
        if not JOBS:
            return False
        t = JOBS[0]
    JOBS.remove(t)
    if len(STACK) > MAX_DEPTH + 3:
        LATER.append(t)
        return False
    try:
        with at_work(t.name):
            t.run()
        t._state = 'done'
    except LockBusy:
        LATER.append(t)                              # again when nothing waits underneath
    except _Serving:
        t._state = 'done'
    except Exception:
        t._state = 'done'
        _failed(t)
    return True


class Loop:
    def __init__(self, t, gen):
        self.t, self.gen, self.due, self.ev, self.first = t, gen, 0.0, None, True

    def ready(self, now):
        return now >= self.due or (self.ev is not None and self.ev.is_set())

    def step(self):
        v, self.ev = (None if self.first else self.ev is not None and self.ev.is_set()), None
        self.first = False
        try:
            with at_work(self.t.name):
                kind, a, b = self.gen.send(v)
        except LockBusy:                             # (cannot happen at the bottom)
            self.gen = None
        except StopIteration:
            self.gen = None
        except Exception:
            self.gen = None
            _failed(self.t)
        if self.gen is None:
            self.t._state = 'done'
            LOOPS.remove(self)
            return
        if kind == 'sleep':
            self.due = clock() + float(a or 0)
        else:
            self.ev, self.due = a, clock() + (float(b) if b is not None else 1e9)


class _Turns(ast.NodeTransformer):
    """time.sleep(x) and event.wait(x) of the loop itself become the places where it stops"""
    n = 0

    def visit_Call(self, c):
        self.generic_visit(c)
        f = c.func
        if isinstance(f, ast.Attribute):
            if f.attr == 'sleep' and isinstance(f.value, ast.Name) and f.value.id == 'time':
                self.n += 1
                return ast.Yield(ast.Tuple([ast.Constant('sleep'), c.args[0], ast.Constant(None)], ast.Load()))
            if f.attr == 'wait':
                self.n += 1
                t = c.args[0] if c.args else next((k.value for k in c.keywords if k.arg == 'timeout'), ast.Constant(None))
                return ast.Yield(ast.Tuple([ast.Constant('wait'), f.value, t], ast.Load()))
        return c

    def _stay(self, n):
        return n
    visit_FunctionDef = visit_AsyncFunctionDef = visit_Lambda = visit_ClassDef = _stay


def as_loop(fn, args, kw):
    """the generator of a background loop; None: a piece of work that ends by itself"""
    if not isinstance(fn, types.FunctionType) or fn.__name__ == '<lambda>':
        return None
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    f = tree.body[0]
    if not isinstance(f, ast.FunctionDef) or not any(isinstance(x, ast.While) and isinstance(x.test, ast.Constant) and x.test.value for x in ast.walk(f)):
        return None
    t = _Turns()
    f.body = [t.visit(s) for s in f.body]
    if not t.n:
        return None
    f.decorator_list = []
    free = fn.__code__.co_freevars
    outer = ast.parse('def _outer(%s):\n    pass\n    return %s' % (', '.join(free), f.name)).body[0]
    outer.body[0] = f
    ast.increment_lineno(f, fn.__code__.co_firstlineno - 1)
    code = compile(ast.fix_missing_locations(ast.Module([outer], [])), fn.__code__.co_filename, 'exec')
    ns = {}
    exec(code, fn.__globals__, ns)
    inner = next(c for c in ns['_outer'].__code__.co_consts if isinstance(c, types.CodeType) and c.co_name == f.name)
    cells = dict(zip(free, fn.__closure__ or ()))
    g = types.FunctionType(inner, fn.__globals__, fn.__name__, fn.__defaults__, tuple(cells[n] for n in inner.co_freevars))
    g.__kwdefaults__ = fn.__kwdefaults__
    return g(*args, **kw)


# ------------------------------------------------------------------ waiting
GOT = {}


def level():
    if len(STACK) > MAX_DEPTH or not SERVERS:
        return LEVEL_NONE
    s = sys.modules.get('server')
    if s is not None and getattr(s, 'WRITE_LOCK', None) is not None and s.WRITE_LOCK.locked():
        return LEVEL_READ
    return LEVEL_ALL


def pump(sec, net=None):
    """wait up to sec; the pages' questions are answered meanwhile. net: come back when this answer is here"""
    buf = fyk.wait(max(int(min(sec, 20) * 1000), 0), '' if net is None else str(net), level())
    if not buf:
        return
    h, b = unpacket(buf)
    if h['kind'] == 'req':
        _serve(h, b)
    elif h['kind'] == 'net':
        GOT[h['id']] = (h, b)


def web_sleep(sec):
    end = clock() + max(float(sec), 0)
    while True:
        left = end - clock()
        if left <= 0:
            return
        pump(left)


# ------------------------------------------------------------------ the internet
_net = itertools.count(1)


class Answer(io.BytesIO):
    def __init__(self, url, code, headers, body):
        super().__init__(body)
        self.url, self.status, self.code, self.reason, self.msg = url, code, code, http.server.BaseHTTPRequestHandler.responses.get(code, ('',))[0], ''
        self.headers = email.message.Message()
        for k, v in headers:
            if k.lower() not in ('content-encoding', 'content-length', 'transfer-encoding'):        # (the browser has unpacked it)
                self.headers[k] = v
    getcode = lambda self: self.code
    geturl = lambda self: self.url
    info = lambda self: self.headers
    getheader = lambda self, k, d=None: self.headers.get(k, d)


def web_net(url, method='GET', headers=None, body=None, timeout=60, **more):
    n = next(_net)
    fyk.net(packet(dict({'id': n, 'url': url, 'method': method, 'headers': headers or {}, 'timeout': timeout}, **more), body))
    t0, limit = clock(), 1e9 if url == 'fy:ask' else timeout * 6 + 600
    while n not in GOT:
        if clock() - t0 > limit:
            return {'status': 0, 'error': 'timeout', 'text': '', 'headers': []}, b''
        pump(20, n)
    return GOT.pop(n)


def web_urlopen(url, data=None, timeout=60, *a, **kw):
    r = url if isinstance(url, urllib.request.Request) else urllib.request.Request(url)
    if data is None:
        data = r.data
    u = r.full_url
    if not isinstance(timeout, (int, float)):
        timeout = 60
    hs = {k: v for k, v in r.header_items() if k.lower() not in ('accept-encoding', 'user-agent', 'host', 'connection', 'content-length', 'cookie')}
    if 'supabase.co/' in u:                          # the public key is enough, and a browser asks for less permission
        hs = {k: v for k, v in hs.items() if k.lower() != 'authorization'}
    if 'api.anthropic.com' in u:
        hs['anthropic-dangerous-direct-browser-access'] = 'true'         # the doctor's own key, on the doctor's own device
    h, body = web_net(u, r.get_method() if data is None else (r.method or 'POST'), hs, data, timeout)
    if not h['status']:
        why = h.get('error')
        if why == 'timeout':
            raise urllib.error.URLError(TimeoutError('timed out'))
        if why == 'offline' or not u.startswith('https:'):
            raise urllib.error.URLError(OSError('No internet connection'))
        raise urllib.error.URLError(ConnectionResetError('The connection was cut (%s)' % h.get('text')))
    x = Answer(u, h['status'], h['headers'], body)
    if h['status'] >= 400:
        raise urllib.error.HTTPError(u, h['status'], x.reason, x.headers, x)
    return x


web_urlopen._fy = True                               # (the updater's own certificates are not needed)


class _Line:
    close = lambda self: None
    __enter__ = lambda self: self
    __exit__ = lambda self, *a: None


def web_connection(address, timeout=10, *a, **kw):
    """does this address answer at all"""
    host, port = address[0], int(address[1])
    h, _ = web_net('%s://%s%s/' % ('https' if port == 443 else 'http', host, '' if port in (80, 443) else ':%d' % port), 'HEAD', timeout=timeout or 10, mode='no-cors')
    if not h['status'] and h.get('error'):
        raise OSError('No internet connection')
    return _Line()


# ------------------------------------------------------------------ the web server
SERVERS = []


class WebServer:
    """ThreadingHTTPServer: the newest one that is not closed answers the pages"""
    def __init__(self, address, handler, *a, **kw):
        self.server_address, self.RequestHandlerClass = address, handler
        self.server_name, self.server_port = 'web', address[1]
        SERVERS.append(self)
        fyk.post('open', '')

    def serve_forever(self, *a):
        raise _Serving()

    def server_close(self):
        if self in SERVERS:
            SERVERS.remove(self)
    shutdown = server_close


COOKIE = {}
COOKIE_FILE = ROOT + '/data/web_session.json'


def _cookies(headers):
    for k, v in headers:
        if k.lower() == 'set-cookie':
            n, _, rest = v.partition('=')
            val = rest.split(';')[0]
            if val and 'Max-Age=0' not in v:
                COOKIE[n] = val
            else:
                COOKIE.pop(n, None)
            with open(COOKIE_FILE, 'w') as f:
                json.dump(COOKIE, f)


HEAD = b''


def handle(method, path, headers, body):
    srv = SERVERS[-1]
    hs = ''.join('%s: %s\r\n' % (k, str(v).replace('\r', '').replace('\n', '')) for k, v in headers.items())
    if COOKIE:
        hs += 'Cookie: %s\r\n' % '; '.join('%s=%s' % x for x in COOKIE.items())
    raw = '%s %s HTTP/1.0\r\n%sContent-Length: %d\r\n\r\n' % (method, path, hs, len(body))
    H = srv.RequestHandlerClass
    h = H.__new__(H)
    h.rfile, h.wfile, h.client_address, h.server = io.BytesIO(raw.encode('latin-1', 'replace') + body), io.BytesIO(), ('127.0.0.1', 0), srv
    h.connection = h.request = None
    h.close_connection = True
    try:
        h.handle_one_request()
    except Exception:
        err = getattr(srv, 'handle_error', None)
        if err:
            err(None, h.client_address)
        return 500, [], b''
    out = h.wfile.getvalue()
    head, _, data = out.partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    try:
        code = int(lines[0].split(' ')[1])
    except (IndexError, ValueError):
        return 500, [], b''
    hd = [tuple(l.split(': ', 1)) for l in lines[1:] if ': ' in l]
    _cookies(hd)
    if code == 200 and data[:300].lstrip().lower().startswith(b'<!doctype html') and b'<head>' in data[:400]:
        data = data.replace(b'<head>', b'<head>' + HEAD, 1)
    return code, hd, data


def _serve(h, body):
    try:
        with at_work('page ' + h['path'][:60]):
            code, hd, data = handle(h['method'], h['path'], h['headers'], body)
    except LockBusy:
        fyk.again(h['id'])
        return
    except _Serving:
        code, hd, data = 500, [], b''
    fyk.save()                                       # on the disk first, then «saved» on the page
    fyk.answer(packet({'id': h['id'], 'status': code, 'headers': hd}, data))


# ------------------------------------------------------------------ the phone app's side
class Bridge:
    @staticmethod
    def ask(title, text):
        return web_net('fy:ask', title=title, text=text)[1] == b'1'

    @staticmethod
    def tell(title, text):
        fyk.post('tell', text)

    @staticmethod
    def restart():
        fyk.save()
        fyk.post('restart', '')

    @staticmethod
    def quit():
        fyk.save()
        fyk.post('quit', '')


def patch():
    threading.Lock, threading.RLock, threading.Event, threading.Thread, threading.local = Lock, RLock, Event, Thread, Local
    threading.Semaphore = threading.BoundedSemaphore = Semaphore
    threading.current_thread = lambda: types.SimpleNamespace(name=STACK[-1][1], ident=STACK[-1][0], daemon=True)
    threading.enumerate = lambda: [types.SimpleNamespace(name=n, ident=i) for i, n in STACK]
    time.sleep = web_sleep
    urllib.request.urlopen = web_urlopen
    urllib.request.OpenerDirector.open = lambda self, url, data=None, timeout=60: web_urlopen(url, data, timeout)
    socket.create_connection = web_connection
    http.server.ThreadingHTTPServer = http.server.HTTPServer = WebServer
    java = types.ModuleType('java')
    java.jclass, java.cast = (lambda name: Bridge), (lambda c, x: x)
    sys.modules['java'] = java


# ------------------------------------------------------------------ new versions: only with the doctor's button
def web_updater(rel):
    import updater
    S = updater.STATE

    def check():
        h, b = web_net('fy:check', timeout=600)
        if not h['status']:
            raise RuntimeError(h.get('text') or 'No internet connection')
        S['last_check'] = time.time()
        s = json.loads(b).get('staged')
        S['staged'] = updater.label(s) if s else None
        return bool(s)

    def loop():
        time.sleep(8)
        while True:
            try:
                check()
                S['error'] = None
            except Exception as e:
                S['error'] = str(e)
            time.sleep(updater.CHECK_EVERY)

    updater.CTX.update(app=ROOT + '/app', cfg={}, config=ROOT + '/config.json', booted=True)
    S['version'] = (rel.get('id') or '')[:7]
    updater.boot = lambda *a, **k: False
    updater.check = check
    updater.healthy = lambda: None
    updater.loop = lambda: threading.Thread(target=loop, name='updater', daemon=True).start()


# ------------------------------------------------------------------ start
def boot(info):
    global HEAD
    info = json.loads(info)
    rel = info.get('release') or {}
    os.chdir(ROOT)
    for d in ('data', 'backups', 'tmp'):
        os.makedirs(os.path.join(ROOT, d), exist_ok=True)
    with open(ROOT + '/app/.version', 'w') as f:
        json.dump({'sha': rel.get('id') or 'web', 'when': rel.get('when') or ''}, f)        # (the page waits for another «sha» after an update)
    dev = ROOT + '/device.json'
    try:
        with open(dev, encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        import uuid
        d = {'id': uuid.uuid4().hex[:16]}
        d['name'] = '%s-%s' % (info.get('device') or 'Web', d['id'][:4])
        with open(dev, 'w', encoding='utf-8') as f:
            json.dump(d, f)
    os.environ['CLINIC_PC_ID'], os.environ['CLINIC_PC_NAME'] = d['id'], d['name']
    try:
        with open(COOKIE_FILE) as f:
            COOKIE.update(json.load(f))
    except (OSError, ValueError):
        pass
    patch()
    from common import read_json, write_json
    cfg = read_json(ROOT + '/config.json') or {}
    want = dict(cfg, port=8080, db='data/clinic.db', backup_dir='backups', backup_dir2='', backup_keep=3)
    if want != cfg:
        write_json(ROOT + '/config.json', want, indent=2)
    with open(ROOT + '/app/shim.js', encoding='utf-8') as f:
        HEAD = ('<script>' + f.read() + '</script>').encode('utf-8')
    web_updater(rel)
    import handoff
    handoff.ask = lambda text, title=None: Bridge.ask(title or handoff.TITLE, text)
    handoff.tell = lambda text, title=None: Bridge.tell(title or handoff.TITLE, text)
    sys.argv = [ROOT + '/app/server.py', '--no-browser']
    import server

    def close_app(delay=0.5):
        time.sleep(min(float(delay or 0.5), 5))
        Bridge.quit()
    server.shutdown_now = close_app
    server.local_ips = lambda: []
    plain, day = server.do_backup, 20 * 3600

    def do_backup(tag='auto'):                       # the same copy once a day, not at every start of the page
        if tag in ('start', 'auto'):
            last = server.last_backup()
            if last and time.time() - time.mktime(time.strptime(last, '%Y-%m-%d %H:%M')) < day:
                return []
        return plain(tag)
    server.do_backup = do_backup
    now = lambda: time.strftime('%Y-%m-%d %H:%M')
    server.BACKUP_STATE['last'] = server.last_backup() or now()        # (just fetched from the server: no red «Backup» before the first copy)
    server.usb_state = lambda: {'path': 'web', 'present': True, 'last': now()}         # a phone has no USB drive to remind of
    try:
        server.main()
    except _Serving:
        pass
    fyk.save()


def serve(buf):
    h, b = unpacket(buf)
    _serve(h, b)


def turn():
    """one piece of background work. Returns how long nothing has to be done (ms); 0: there may be more"""
    if LATER:
        JOBS[:0], LATER[:] = LATER[:], []
    if JOBS:
        run_job()
        fyk.save()
        return 0
    now = clock()
    due = [l for l in LOOPS if l.ready(now)]
    if due:
        min(due, key=lambda l: l.due).step()
        fyk.save()
        return 0
    return int(max(min((l.due for l in LOOPS), default=now + 60) - now, 0.05) * 1000)


def page(what):
    """the page was put aside («hide») or came back («show»): what waits is sent now"""
    h = sys.modules.get('handoff')
    if not h or 'server' not in sys.modules:
        return
    if what == 'show':
        h.ui_used()
    h.wake()
