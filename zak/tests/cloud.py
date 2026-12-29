# -*- coding: utf-8 -*-
"""A stand-in for the clinics' shared server, for the tests: the real SQL functions (shared/supabase/core.sql) on a
PostgreSQL of this machine, the «files» function with a folder instead of Storage — and faults on request.

  python cloud.py            PGHOST / PGPORT / PGUSER … as usual; listens on 8099
  POST /fault {"mode": …, "n": how many requests, "act": only this action}
     mode: off      nobody answers (no internet)
           lost     the server does the work, its answer is lost on the way
           page     a page of an overloaded server instead of data
           slow     the answer comes after 4 s
           ''       everything works
"""
import json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import psycopg

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.environ.get('TEST_DB') or 'clinic_tests'
FAULT = {'mode': '', 'n': 0, 'act': ''}
FILES, GONE, REQ, COUNT = {}, set(), set(), {}
_l = threading.Lock()
CLINICS = [('t1', 'عيادة الاختبار الاولى', 'tok-t1', 'AAAA-1111'), ('t2', 'عيادة الاختبار الثانية', 'tok-t2', 'BBBB-2222'),
           ('t3', 'عيادة الاختبار الثالثة', 'tok-t3', 'CCCC-3333')]


def make():
    with psycopg.connect(dbname='postgres', autocommit=True) as c:
        for r in ('anon', 'authenticated', 'service_role'):
            if not c.execute('select 1 from pg_roles where rolname=%s', (r,)).fetchone():
                c.execute('create role %s nologin' % r)
        c.execute('drop database if exists %s with (force)' % DB)
        c.execute('create database ' + DB)
    with open(os.environ.get('CORE') or os.path.join(ROOT, 'shared', 'supabase', 'core.sql'), encoding='utf-8') as f:
        sql = f.read()
    with psycopg.connect(dbname=DB, autocommit=True) as c:
        c.execute('grant usage on schema public to anon, authenticated')
        c.execute(sql)
        c.execute("alter role anon set statement_timeout='3s'")
        for code, name, tok, act in CLINICS:
            c.execute("insert into clinics(code, name, kind, specialty, schema_name, token_hash, profile) values(%s,%s,'med','internal',%s,_sha(%s),%s)",
                      (code, name, 'c_' + code, tok, json.dumps({'activation': None, 'doctors': [{'name': 'د. تجربة', 'title': 'طب'}]})))
            c.execute('select _mk_med(%s)', ('c_' + code,))
        c.execute("insert into clinics(code, name, kind, specialty, schema_name, token_hash, profile) values('d1','عيادة اسنان للاختبار','dental','dental','c_d1',_sha('tok-d1'),'{}')")
        c.execute("select _mk_dental('c_d1', 'tok-d1')")


POOL, ROOM = [], []


def api2(req):
    with _l:
        c = POOL.pop() if POOL else None
    if c is None or c.closed:
        c = psycopg.connect(dbname=DB, autocommit=True)
        c.execute('set role anon')
        c.execute("set statement_timeout='3s'")
    try:
        r = c.execute('select api2(%s::jsonb)', (json.dumps(req),)).fetchone()[0]
    except psycopg.Error as e:
        r = {'code': e.sqlstate, 'message': str(e)}
        if c.closed:
            return r
    with _l:
        POOL.append(c)
    return r


def files(b):
    r = api2({'action': 'ping', 'token': b.get('token')})
    if not r.get('ok') or not r.get('code'):
        return {'ok': False, 'error': 'رمز المزامنة غير صحيح'}
    k, a, n = r['code'], b.get('action'), b.get('fname') or b.get('name') or ''
    if a == 'files_list':
        return {'ok': True, 'names': [f for c, f in FILES if c == k], 'temp': [], 'gone': [f for c, f in GONE if c == k], 'peers': []}
    if a == 'file_put':
        FILES[(k, n)] = b['data']
        REQ.discard((k, n))
        return {'ok': True}
    if a == 'file_get':
        return {'ok': True, 'data': FILES[(k, n)]} if (k, n) in FILES else {'ok': False, 'error': 'missing file'}
    if a == 'file_req':
        REQ.add((k, n))
        return {'ok': True}
    if a == 'file_reqs':
        return {'ok': True, 'names': [f for c, f in REQ if c == k]}
    if a == 'file_del':
        for f in b.get('fnames') or []:
            FILES.pop((k, f), None)
            GONE.add((k, f))
        return {'ok': True}
    return {'ok': False, 'error': 'Unknown action'}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, d, ct='application/json', code=200):
        self.send_response(code)
        self.send_header('Content-Type', ct)
        self.send_header('Content-Length', str(len(d)))
        self.send_header('Access-Control-Allow-Origin', '*')            # as Supabase: the browser version asks from another address
        self.end_headers()
        try:
            self.wfile.write(d)
        except ConnectionError:                 # who asked is gone (a page closed, a browser that stopped its worker)
            self.close_connection = True

    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in (('Origin', '*'), ('Headers', 'content-type, apikey, authorization'), ('Methods', 'POST, OPTIONS')):
            self.send_header('Access-Control-Allow-' + k, v)
        self.end_headers()

    def do_GET(self):
        if (self.headers.get('Upgrade') or '').lower() == 'websocket':
            return self.realtime()
        self.answer(json.dumps(COUNT).encode())

    def realtime(self):
        """the «Realtime» part: what one device sends to a topic goes to the others that joined it"""
        import base64, hashlib, struct
        self.close_connection = True
        if FAULT['mode'] == 'off':
            return self.connection.close()
        acc = base64.b64encode(hashlib.sha1((self.headers['Sec-WebSocket-Key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        self.wfile.write(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n' % acc).encode())
        me = {'w': self.wfile, 'l': threading.Lock(), 't': set()}

        def put(o, m):
            d = json.dumps(m).encode()
            with o['l']:
                o['w'].write(bytes([0x81]) + (bytes([len(d)]) if len(d) < 126 else bytes([126]) + struct.pack('>H', len(d))) + d)
                o['w'].flush()
        ROOM.append(me)
        try:
            while True:
                a = self.rfile.read(2)
                if len(a) < 2 or a[0] & 15 == 8:
                    return
                n = a[1] & 127
                n = struct.unpack('>H', self.rfile.read(2))[0] if n == 126 else n
                k, d = self.rfile.read(4), self.rfile.read(n)
                m = json.loads(bytes(b ^ k[i & 3] for i, b in enumerate(d)))
                if m['event'] == 'broadcast':
                    COUNT['ring'] = COUNT.get('ring', 0) + 1
                    for o in list(ROOM):
                        if o is not me and m['topic'] in o['t']:
                            try:
                                put(o, dict(m, ref=None))
                            except (OSError, ValueError):
                                pass
                    continue
                if m['event'] == 'phx_join':
                    me['t'].add(m['topic'])
                put(me, {'topic': m['topic'], 'event': 'phx_reply', 'ref': m['ref'], 'payload': {'status': 'ok', 'response': {}}})
        except (OSError, ValueError):
            pass
        finally:
            ROOM.remove(me)

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
        if self.path == '/fault':
            FAULT.update({'mode': '', 'n': 1 << 30, 'act': ''}, **b)
            return self.answer(b'{}')
        if self.path == '/sql':
            with psycopg.connect(dbname=DB, autocommit=True) as c:
                cur = c.execute(b['q'], b.get('a') or None)
                return self.answer(json.dumps([list(r) for r in cur.fetchall()] if cur.description else [], default=str).encode())
        act = (b.get('req') or b).get('action')
        with _l:
            COUNT[act] = COUNT.get(act, 0) + 1
            f = FAULT['mode'] if FAULT['n'] > 0 and (not FAULT['act'] or FAULT['act'] == act) else ''
            if f:
                FAULT['n'] -= 1
        if f == 'off':
            self.close_connection = True
            return self.connection.close()
        if f == 'page':
            return self.answer(b'<html><title>522: Connection timed out</title></html>', 'text/html')
        out = files(b) if '/functions/v1/files' in self.path else api2(b['req'])
        if f == 'lost':
            self.close_connection = True
            return self.connection.close()
        if f == 'slow':
            time.sleep(4)
        self.answer(json.dumps(out).encode())


if __name__ == '__main__':
    make()
    ThreadingHTTPServer.request_queue_size = 64
    print('ready', flush=True)
    ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1]) if len(sys.argv) > 1 else 8098), H).serve_forever()
