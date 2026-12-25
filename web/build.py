# -*- coding: utf-8 -*-
"""The release of the browser version: the program (zak/app) with what runs it in a page (web/run), in the folder given.
   python web/build.py OUT PYODIDE      → OUT/app.json, app-….zip, worker-….js, std-….zip
   (published on the branch dl-web by .github/workflows/web.yml — not kept in main: every clinic's computer downloads main)
   PYODIDE: the folder of the npm package «pyodide» of the version below"""
import hashlib, io, json, os, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
APP = os.path.join(REPO, 'zak', 'app')
LEAVE = ('cacert.pem', 'update_source.json', 'icon.ico')
# Python for browsers, from npm (pyodide): the exact files, by their SHA-256
PY = '314.0.8'
with open(os.path.join(HERE, 'pyodide.json'), encoding='utf-8') as _f:
    PY_FILES = json.load(_f)

# the few places that speak of the program's address: every one must be there, or this script stops
CHANGE = {
    'activate.py': [("location.href='/'", "location.href='./'", 1), ("location.replace('/')", "location.replace('./')", 1),
                    ('width:min(420px,92vw);box-shadow', 'box-sizing:border-box;width:min(420px,92vw);box-shadow', 1)],
    'static/more.js': [("local = /^(localhost|127\\.0\\.0\\.1|\\[::1\\])$/.test(location.hostname)", 'local = true', 1)],
    'static/app.js': [('location.href = url;', 'webGo(url);', 1)],
}


def library(py):
    """Python's library, compiled once for this folder"""
    out = os.path.join(py, 'std_compiled.zip')
    src = os.path.join(py, 'python_stdlib.zip')
    with open(src, 'rb') as f:
        assert hashlib.sha256(f.read()).hexdigest() == PY_FILES['python_stdlib.zip']['sha'], 'another version of pyodide'
    if not os.path.exists(out):
        subprocess.run(['node', os.path.join(HERE, 'std.mjs'), py, out + '.part'], check=True)
        os.replace(out + '.part', out)
    with open(out, 'rb') as f:
        return f.read()


def build(out, py):
    os.makedirs(out, exist_ok=True)
    buf = io.BytesIO()
    z = zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=9)

    def add(name, data):
        i = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))         # the same files give the same package
        i.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(i, data)
    for dp, dns, fns in os.walk(APP):
        dns[:] = sorted(d for d in dns if d not in ('__pycache__', 'incoming', 'data', 'backups'))
        for fn in sorted(fns):
            rel = os.path.relpath(os.path.join(dp, fn), APP).replace('\\', '/')
            if fn in LEAVE or fn.startswith('.') or fn.endswith(('.db', '.pyc')):
                continue
            with open(os.path.join(dp, fn), 'rb') as f:
                data = f.read()
            for a, b, n in CHANGE.get(rel, ()):
                t = data.decode('utf-8')
                assert t.count(a) == n, '%s: «%s» is there %d times, not %d' % (rel, a, t.count(a), n)
                data = t.replace(a, b).encode('utf-8')
            add(rel, data)
    for fn in ('webmain.py', 'shim.js'):
        with open(os.path.join(HERE, 'run', fn), 'rb') as f:
            add(fn, f.read())
    z.close()
    files = {}

    def put(name, at, data, mime):
        sha = hashlib.sha256(data).hexdigest()
        at = at % sha[:10]
        with open(os.path.join(out, at), 'wb') as f:
            f.write(data)
        files[name] = {'at': at, 'sha': sha, 'size': len(data), 'type': mime}
    put('app.zip', 'app-%s.zip', buf.getvalue(), 'application/zip')
    with open(os.path.join(HERE, 'run', 'worker.js'), 'rb') as f:
        put('worker.js', 'worker-%s.js', f.read(), 'text/javascript')
    put('python_stdlib.zip', 'std-%s.zip', library(py), 'application/zip')
    for fn, d in PY_FILES.items():
        if fn in files:
            continue
        files[fn] = {'py': '%s/%s' % (PY, fn), 'sha': d['sha'], 'size': d['size'],
                     'type': 'application/wasm' if fn.endswith('.wasm') else 'text/javascript' if fn.endswith('.mjs') else 'application/json'}
    try:                                                          # the version people see: the same as on the computers
        sha, when = subprocess.check_output(['git', '-C', REPO, 'log', '-1', '--format=%H %cI', '--', 'zak/app'], text=True).split()
        import datetime
        when = datetime.datetime.fromisoformat(when).astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except Exception:
        sha, when = '', ''
    rel = {'id': hashlib.sha256(json.dumps({k: v['sha'] for k, v in files.items()}, sort_keys=True).encode()).hexdigest()[:16], 'sha': sha, 'when': when, 'files': files}
    with open(os.path.join(out, 'app.json'), 'w', encoding='utf-8') as f:
        json.dump(rel, f, indent=1)
    return rel


if __name__ == '__main__':
    r = build(sys.argv[1], sys.argv[2])
    print(r['id'], r['when'], {k: v['size'] for k, v in r['files'].items()})
