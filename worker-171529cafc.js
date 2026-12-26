/* «فهو يشفين» in a browser — the worker the program (Python, through Pyodide) runs in.
   Python stands still while it asks something of the service worker (synchronous requests), exactly as a program that asks
   Windows or Android; between two pieces of work the worker is free and listens. */
const BASE = new URL('../', self.location).pathname, K = BASE + '__k/', RUN = BASE + 'run/';
const say = (t, more) => self.postMessage(Object.assign({ t }, more));
let E = 0, py = null, FS = null, web = null, over = false;

/* ------------------------------------------------------------------ the service worker, asked and waited for */
class Gone extends Error { }
function ask(method, path, body) {
  for (let n = 0; ; n++) {
    if (over) throw new Gone('another page');
    const x = new XMLHttpRequest();
    try {
      x.open(method, K + path + (path.includes('?') ? '&' : '?') + 'e=' + E, false); x.responseType = 'arraybuffer';
      x.send(body || null);
    } catch (e) { if (n > 8) throw e; const t = Date.now(); while (Date.now() - t < 60 * (n + 1)); continue; }          // it is being started again by the browser
    if (x.status === 410) { over = true; say('moved'); throw new Gone('another page'); }
    return x;
  }
}
const te = new TextEncoder(), td = new TextDecoder();
function packed(head, parts) {
  const h = te.encode(JSON.stringify(head)); let n = 4 + h.length; for (const p of parts || []) n += p.length;
  const o = new Uint8Array(n); new DataView(o.buffer).setUint32(0, h.length, true); o.set(h, 4); n = 4 + h.length;
  for (const p of parts || []) { o.set(p, n); n += p.length; }
  return o;
}

/* ------------------------------------------------------------------ the disk
   The program's folder /fy is in memory; what is written is remembered piece by piece (32 KB) and only those pieces go to
   the store. Pictures and backups are only in the store and are read when they are opened. */
const CH = 32768, ROOT = '/fy', SKIP = new Set(['app', 'tmp']), LAZY = new Set(['files', 'backups']);
let saved = new Map(), fids = 0, touched = false, DISK = { error: null };
const mark = (n, a, b) => { const d = n.dirty || (n.dirty = new Set()); for (let i = Math.floor(a / CH), z = Math.floor((b - 1) / CH); i <= z; i++) d.add(i); touched = true; };
function bring(n) {                                       // a picture that is only in the store
  if (!n.lazy) return;
  const x = ask('GET', 'disk?f=' + n.fid), b = new Uint8Array(x.response || new ArrayBuffer(0));
  if (x.status !== 200 || b.length !== n.usedBytes) throw new FS.ErrnoError(29);        // EIO
  n.contents = b; n.lazy = false;
}
function hookDisk() {
  FS.mkdirTree(ROOT + '/tmp'); FS.writeFile(ROOT + '/tmp/x', 'x');
  const f = FS.lookupPath(ROOT + '/tmp/x').node, d = FS.lookupPath(ROOT + '/tmp').node, s = f.stream_ops, o = f.node_ops, p = d.node_ops;
  const write = s.write, read = s.read, mmap = s.mmap, setattr = o.setattr;
  s.write = function (st, buf, off, len, pos, own) {
    const n = st.node; if (n.lazy) bring(n);
    const before = n.usedBytes, r = write.call(this, st, buf, off, len, pos, own);
    if (len) mark(n, Math.min(pos, before), pos + len);
    return r;
  };
  s.read = function (st, buf, off, len, pos) { if (st.node.lazy) bring(st.node); return read.call(this, st, buf, off, len, pos); };
  s.mmap = function (st, ...a) { if (st.node.lazy) bring(st.node); return mmap.call(this, st, ...a); };
  o.setattr = function (n, a) {
    const was = n.usedBytes;
    if (a.size !== undefined) { if (n.lazy) { if (a.size) bring(n); else { n.lazy = false; n.contents = new Uint8Array(0); } } }
    const r = setattr.call(this, n, a);
    if (a.size !== undefined && a.size !== was) { mark(n, Math.min(was, a.size), Math.max(was, a.size)); }
    touched = true; return r;
  };
  for (const k of ['mknod', 'rename', 'unlink', 'rmdir']) { const g = p[k]; if (g) p[k] = function (...a) { touched = true; return g.apply(this, a); }; }
  FS.unlink(ROOT + '/tmp/x');
}
function save() {
  if (!touched) return;
  touched = false;
  const tree = [], now = new Map(), put = [], cut = [], fresh = [], nodes = []; let moved = false;
  const walk = (dir, path, lazy) => {
    for (const name of Object.keys(dir.contents)) {
      const n = dir.contents[name], p = path + '/' + name;
      if (path === '' && SKIP.has(name)) continue;
      if (FS.isDir(n.mode)) { tree.push([p, 0, 0, 0, 1]); walk(n, p, lazy || (path === '' ? LAZY.has(name) : false) || (path === '/data' && LAZY.has(name))); continue; }
      if (!FS.isFile(n.mode) || name.endsWith('-shm')) continue;
      if (!n.fid) n.fid = E * 1e6 + (++fids);
      const old = saved.get(n.fid), size = n.usedBytes, last = Math.ceil(size / CH);
      tree.push([p, n.fid, size, Math.round(+n.mtime)]); now.set(n.fid, { p, size }); n.keepOut = lazy;
      nodes.push(n);
      if (!old || old.p !== p || old.size !== size) moved = true;
      if (!old) { if (!n.lazy) for (let i = 0; i < last; i++) fresh.push([n, i]); continue; }
      if (size < old.size) cut.push([n.fid, last]);
      if (n.dirty) for (const i of n.dirty) if (i < last) put.push([n, i]);
    }
  };
  walk(FS.lookupPath(ROOT).node, '', false);
  const del = []; for (const f of saved.keys()) if (!now.has(f)) del.push(f);
  const send = (list, more) => {
    const P = [], parts = []; let off = 0;
    for (const [n, i] of list) { const a = i * CH, z = Math.min(n.usedBytes, a + CH), b = n.contents.subarray(a, z); P.push([n.fid, i, off, b.length]); parts.push(b); off += b.length; }
    const x = ask('POST', 'save', packed(Object.assign({ put: P, del: [], cut: [] }, more), parts));
    if (x.status !== 200) throw new Error(td.decode(x.response || new ArrayBuffer(0)) || 'HTTP ' + x.status);
  };
  try {
    // new files first, in parts, under a name nobody reads yet; then everything that changes something, all at once
    while (fresh.length > 256) send(fresh.splice(0, 256));
    if (fresh.length || put.length || cut.length || del.length || moved) send(fresh.concat(put), { del, cut, tree });
    for (const n of nodes) n.dirty = undefined;
    saved = now; if (DISK.error) { DISK.error = null; say('disk', { error: null }); }
  } catch (e) {
    if (e instanceof Gone) throw e;
    touched = true;                                       // tried again with the next save
    if (DISK.error !== e.message) { DISK.error = e.message; say('disk', { error: e.message }); }
    return;
  }
  const open = new Set(FS.streams.filter(Boolean).map(s => s.node));
  for (const n of nodes) if (n.keepOut && !n.lazy && n.usedBytes && !open.has(n)) { n.contents = null; n.lazy = true; }
}
async function loadDisk(tree) {
  for (const [p, f, size, mt, dir] of tree) {
    if (dir) { FS.mkdirTree(ROOT + p); continue; }
    const top = p.split('/'), lazy = LAZY.has(top[1]) || (top[1] === 'data' && LAZY.has(top[2]));
    let b = new Uint8Array(0);
    if (!lazy && size) {
      b = new Uint8Array(await (await fetch(K + 'disk?f=' + f + '&e=' + E)).arrayBuffer());
      if (b.length !== size) { console.warn('disk: ' + p + ' ' + b.length + '/' + size); if (/\.db(-wal)?$/.test(p)) continue; }
    }
    FS.writeFile(ROOT + p, b, { canOwn: true });
    const n = FS.lookupPath(ROOT + p).node;
    n.fid = f; n.dirty = undefined; n.mtime = n.ctime = mt;
    if (lazy && size) { n.contents = null; n.usedBytes = size; n.lazy = true; }
    saved.set(f, { p, size });
  }
  touched = false;
}

/* ------------------------------------------------------------------ what Python sees as the module «fyk» */
const fyk = {
  wait(ms, nets, level) { const x = ask('GET', 'wait?t=' + ms + '&n=' + nets + '&l=' + level); return x.status === 200 ? new Uint8Array(x.response) : null; },
  net(buf) { ask('POST', 'net', buf.slice()); },
  answer(buf) { ask('POST', 'answer', buf.slice()); },
  again(id) { ask('POST', 'again?id=' + id); },
  save, disk_error: () => DISK.error,
  post(t, text) { say(t, { text }); },
  log(s) { console.log(s); },
};

/* ------------------------------------------------------------------ between two pieces of work */
let busy = false, more = false, timer = null;
async function work() {
  if (busy) { more = true; return; }
  busy = true; clearTimeout(timer);
  try {
    for (;;) {
      more = false;
      const r = await fetch(K + 'next?e=' + E);
      if (r.status === 410) { over = true; say('moved'); return; }
      if (r.status === 200) { web.serve(new Uint8Array(await r.arrayBuffer())); continue; }
      const ms = web.turn();                             // one piece of background work; 0: there may be more
      if (ms > 0 && !more) { timer = setTimeout(work, Math.min(ms, 60000)); return; }
    }
  } catch (e) { dead(e); } finally { busy = false; if (more && !over) setTimeout(work, 0); }
}
function dead(e) {
  if (over || e instanceof Gone || /another page/.test(String(e))) return;
  over = true; say('dead', { text: String(e && e.message || e).slice(-1500) });
}
new BroadcastChannel('fy-web').onmessage = e => { if (e.data && e.data.t === 'work' && web && !over) work(); };
self.onmessage = e => {
  if (e.data.t === 'start') start(e.data).catch(dead);
  else if (web && !over) { try { web.page(e.data.t); } catch (x) { dead(x); } work(); }
};

async function start(o) {
  const h = await (await fetch(K + 'hello', { method: 'POST' })).json(); E = h.epoch;
  say('step', { text: 'python' });
  const { loadPyodide } = await import(RUN + 'pyodide.mjs');
  py = await loadPyodide({ indexURL: RUN, stdout: s => console.log(s), stderr: s => console.log(s),
    env: { HOME: ROOT, ANDROID_ROOT: 'web', CLINIC_BIND: '127.0.0.1', CLINIC_WEB: '1', PYTHONPYCACHEPREFIX: ROOT + '/cache', TMPDIR: ROOT + '/tmp', ...(o.env || {}) } });
  FS = py.FS; hookDisk();
  say('step', { text: 'data' });
  await loadDisk(h.tree);
  const zip = new Uint8Array(await (await fetch(RUN + 'app.zip')).arrayBuffer());
  py.registerJsModule('fyk', fyk);
  FS.writeFile(ROOT + '/tmp/app.zip', zip, { canOwn: true });
  py.runPython(`
import sys, zipfile, os
z = zipfile.ZipFile('/fy/tmp/app.zip')
os.makedirs('/fy/app', exist_ok=True)
for i in z.infolist():
    p = z.extract(i, '/fy/app')
    if not i.is_dir(): os.utime(p, (1700000000, 1700000000))
z.close(); os.remove('/fy/tmp/app.zip')
sys.pycache_prefix = '/fy/cache'
sys.path.insert(0, '/fy/app')
`);
  touched = true;
  web = py.pyimport('webmain');
  say('step', { text: 'program' });
  web.boot(JSON.stringify({ release: h.release.cur, device: o.device }));
  say('ready');
  work();
}
