# -*- coding: utf-8 -*-
"""The browser version (web/) as GitHub Pages gives it, on this machine:  python web.py [port]
/clinic-programs/web/   the page · /_rel/  its release (built now) · /_py/  Python for browsers (PYODIDE=folder, or fetched with npm)"""
import functools, http.server, json, os, shutil, subprocess, sys, tempfile, threading

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, 'web'))
import build                                                   # noqa: E402

ENV = {}


def pyodide():
    d = os.environ.get('PYODIDE')
    if not d:
        d = tempfile.mkdtemp(prefix='pyodide_')
        subprocess.run(['npm', 'pack', 'pyodide@' + build.PY], cwd=d, check=True, stdout=subprocess.DEVNULL, shell=os.name == 'nt')
        subprocess.run(['tar', 'xzf', 'pyodide-%s.tgz' % build.PY], cwd=d, check=True)
        d = os.path.join(d, 'package')
    return d


class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map, **{'.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm', '.webmanifest': 'application/manifest+json'})
    down = False
    asked = []

    def log_message(self, *a):
        pass

    def translate_path(self, path):
        p = path.split('?')[0].split('#')[0]
        for a, d in (('/clinic-programs/web/', os.path.join(REPO, 'web')), ('/_rel/', self.server.rel), ('/_py/%s/' % build.PY, self.server.py)):
            if p.startswith(a):
                return os.path.join(d, *[x for x in p[len(a):].split('/') if x and x != '..']) if p != a else d + '/'
        return os.path.join(self.server.rel, 'nothing-here')

    def do_GET(self):
        H.asked.append(self.path)
        if H.down:
            self.close_connection = True
            return self.connection.close()
        if self.path.startswith('/_env.json'):
            d = json.dumps(ENV).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(d)))
            self.end_headers()
            return self.wfile.write(d)
        super().do_GET()

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()


class Site:
    def __init__(self, port, env=None):
        ENV.update(env or {})
        self.rel, self.py = tempfile.mkdtemp(prefix='fy_rel_'), pyodide()
        self.build()
        http.server.ThreadingHTTPServer.request_queue_size = 64
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), H)
        self.srv.rel, self.srv.py = self.rel, self.py
        self.url = 'http://localhost:%d/clinic-programs/web/' % port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def build(self):
        self.info = build.build(self.rel, self.py)
        return self.info

    def close(self):
        self.srv.shutdown()
        shutil.rmtree(self.rel, ignore_errors=True)


if __name__ == '__main__':
    s = Site(int(sys.argv[1]) if len(sys.argv) > 1 else 8870, {'FY_SB_URL': os.environ.get('FY_SB_URL', '')} if os.environ.get('FY_SB_URL') else {})
    print(s.url, flush=True)
    threading.Event().wait()
