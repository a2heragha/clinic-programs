# -*- coding: utf-8 -*-
"""A picture of the secretary on the doctor's screen within a second or two (Python standard library only).

The devices of a clinic asked the server every 10 seconds for news. Here each one keeps a line open to the server's «Realtime» part
and hears a bell: something is new — it asks at once. The bell carries no data at all, and its name is made from the clinic's
sync code, so nobody else can listen to it. When the line is not there everything goes on as before, every 10 seconds.
The picture itself is sent the moment it is attached, beside the exchange and without the list of the server's pictures first.

Only for the clinics in CLINICS (asked for by Dr. Zakaria, 29/12/2026)."""
import base64, hashlib, json, os, random, socket, ssl, struct, sys, threading, time, urllib.parse

import cloudsync, errlog

CLINICS = {'zak'}
STATE = {'on': False, 'line': False, 'n': 0, 'heard': 0, 'rung': 0}     # n: grows with everything new on this device (the pages ask for it)
SENDING = set()                                     # pictures on their way (the exchange leaves them alone)
_slots, _lock = threading.Semaphore(3), threading.Lock()
LINE = {'ws': None}
BEAT = 25


def ticked():
    """something new is on this device: the open pages see it within a second"""
    STATE['n'] += 1


# ------------------------------------------------------------------ a small WebSocket client
class Line:
    def __init__(self, url, timeout=10):
        u = urllib.parse.urlparse(url)
        tls = u.scheme in ('wss', 'https')
        port = u.port or (443 if tls else 80)
        s = socket.create_connection((u.hostname, port), timeout=timeout)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if tls:
            s = _tls().wrap_socket(s, server_hostname=u.hostname)
        key = base64.b64encode(os.urandom(16)).decode()
        s.sendall(('GET %s?%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n'
                   'Sec-WebSocket-Version: 13\r\n\r\n' % (u.path, u.query, u.netloc, key)).encode())
        self.s, self.buf, self.w = s, b'', threading.Lock()
        while b'\r\n\r\n' not in self.buf:
            d = s.recv(4096)
            if not d or len(self.buf) > 65536:
                raise ConnectionError('no answer')
            self.buf += d
        head, self.buf = self.buf.split(b'\r\n\r\n', 1)
        if b' 101' not in head.split(b'\r\n', 1)[0]:
            raise ConnectionError(head.split(b'\r\n', 1)[0].decode('latin-1')[:120])

    def _read(self, n):
        while len(self.buf) < n:
            d = self.s.recv(65536)
            if not d:
                raise ConnectionError('closed')
            self.buf += d
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, data, op=1):
        data = data.encode('utf-8') if isinstance(data, str) else data
        m, n = os.urandom(4), len(data)
        head = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else bytes([0xFE]) + struct.pack('>H', n) if n < 65536 else bytes([0xFF]) + struct.pack('>Q', n))
        with self.w:
            self.s.sendall(head + m + bytes(b ^ m[i & 3] for i, b in enumerate(data)))

    def get(self):
        """one message (text); the server's pings are answered here"""
        out = b''
        while True:
            a, b = self._read(2)
            n = b & 127
            n = struct.unpack('>H', self._read(2))[0] if n == 126 else struct.unpack('>Q', self._read(8))[0] if n == 127 else n
            if n > 1 << 20:
                raise ConnectionError('too long')
            d, op = self._read(n), a & 15
            if op == 8:
                raise ConnectionError('closed by the server')
            if op == 9:
                self.send(d, 10)
                continue
            if op == 10:
                continue
            out += d
            if a & 0x80:
                return out.decode('utf-8', 'replace')

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


def _tls():
    """the same certificates as every other call of the program"""
    f = getattr(cloudsync, 'ssl_context', None)
    if f:
        return f()
    c = ssl.create_default_context()
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cacert.pem')
    if os.path.exists(p):
        c.load_verify_locations(p)
    return c


# ------------------------------------------------------------------ the clinic's bell
def topic(token):
    return 'fy-' + hashlib.sha256(('bell:' + token).encode()).hexdigest()[:40]


def address(url):
    base = url.split('/rest/v1/')[0].replace('https://', 'wss://').replace('http://', 'ws://')
    return '%s/realtime/v1/websocket?apikey=%s&vsn=1.0.0' % (base, cloudsync.SB_KEY)


def _msg(t, event, payload, ref='1'):
    return json.dumps({'topic': t, 'event': event, 'payload': payload, 'ref': ref, 'join_ref': '1'})


def listen(url, token, heard, line=None):
    """stays until the line breaks; heard(event) for every ring"""
    line = LINE if line is None else line
    t = 'realtime:' + topic(token)
    ws = Line(address(url))
    stop = threading.Event()
    try:
        ws.send(_msg(t, 'phx_join', {'config': {'broadcast': {'ack': False, 'self': False}, 'presence': {'key': ''}, 'postgres_changes': [], 'private': False}}))
        ws.s.settimeout(BEAT * 2 + 5)                       # (the answers to our own beats keep it alive)

        def beat():
            n = 1
            while not stop.wait(BEAT):
                n += 1
                try:
                    ws.send(json.dumps({'topic': 'phoenix', 'event': 'heartbeat', 'payload': {}, 'ref': str(n)}))
                except OSError:
                    return
        threading.Thread(target=beat, name='bell-beat', daemon=True).start()
        while True:
            m = json.loads(ws.get())
            ev, p = m.get('event'), m.get('payload') or {}
            if ev == 'phx_reply' and m.get('topic') == t and m.get('ref') == '1':
                if p.get('status') != 'ok':
                    raise ConnectionError('not let in: %s' % json.dumps(p)[:200])
                line['ws'], line['t'] = ws, t
                heard('open')
            elif ev == 'broadcast' and m.get('topic') == t:
                heard(p.get('event') or 'n')
            elif ev in ('phx_error', 'phx_close') and m.get('topic') == t:
                raise ConnectionError(ev)
    finally:
        stop.set()
        line['ws'] = None
        ws.close()


def ring(kind='n', line=None):
    """to the other devices: something is new ('n' changes, 'f' a picture arrived on the server)"""
    line = LINE if line is None else line
    ws = line.get('ws')
    if not ws:
        return False
    try:
        ws.send(_msg(line['t'], 'broadcast', {'type': 'broadcast', 'event': kind, 'payload': {}}, '2'))
        STATE['rung'] += 1
        return True
    except OSError:
        return False


def _heard(kind):
    import handoff
    STATE['line'] = True
    if kind != 'open':
        STATE['heard'] += 1
        if handoff.PHONE and time.time() - handoff.UI['t'] > 1800:
            return                                          # a phone in the pocket: at its own slow pace (battery)
    if kind == 'f':                                         # the picture that was not there yet is there now
        handoff.CTX['miss'], handoff.CTX['miss_n'], handoff.CTX['files_t'] = {}, {}, 0
        handoff.LOOKED.clear()
    handoff.wake(now=True)


def _loop():
    import handoff
    fails, said = 0, 0
    while True:
        link = handoff.CTX.get('link')
        if link and cloudsync.is_sb(link[0]) and handoff.STATE.get('multi') and not (handoff.NET['fails'] and handoff.NET.get('line') is False):
            t0 = time.time()
            try:
                listen(link[0], link[1], _heard)
            except (OSError, ValueError, ConnectionError) as e:
                STATE['error'] = str(e)[:200]
                if time.time() - t0 < 60:
                    fails += 1
                else:
                    fails = 0
                if fails == 6 and time.time() - said > 86400:
                    said = time.time()
                    errlog.log('net', 'The quick line to the server is not there; news come every 10 s as before (%s)' % e)
            STATE['line'] = False
        time.sleep(min(2 * 2 ** min(fails, 6), 120) * (0.7 + random.random() * 0.6))


def start(cfg):
    if not ((cfg.get('clinic_code') or '') in CLINICS or os.environ.get('FY_BELL')) or sys.platform == 'emscripten':
        return False
    STATE['on'] = True
    threading.Thread(target=_loop, name='bell', daemon=True).start()
    return True


# ------------------------------------------------------------------ the picture, at once
def send_picture(rel):
    """just attached on this device: up now, in a thread of its own. What fails here is sent by the exchange, as before"""
    import handoff
    if not STATE['on'] or not handoff.STATE.get('multi') or not cloudsync.is_sb((handoff.CTX.get('link') or ('',))[0]):
        return False
    name = handoff._remote_name(rel)
    with _lock:
        SENDING.add(name)

    def work():
        try:
            with _slots:
                with open(os.path.join(handoff.CTX['files'], rel), 'rb') as f:
                    data = base64.b64encode(f.read()).decode('ascii')
                handoff._call('file_put', timeout=120, fname=name, data=data)
            if 'remote' in handoff.CTX:
                handoff.CTX['remote'].add(name)
            handoff.STATE['files_up'] += 1
            ring('f')
        except Exception as e:
            handoff._log('files', 'quick sending of a picture: %s (it goes with the exchange)' % e)
            handoff.CTX['up_t'] = 0
        finally:
            with _lock:
                SENDING.discard(name)
            handoff.wake()
    threading.Thread(target=work, name='picture-up', daemon=True).start()
    return True
