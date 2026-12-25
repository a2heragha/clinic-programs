/* «فهو يشفين» in a browser — the service worker: what Windows or Android is for the installed program.
   The program (Python) runs in a worker of the page web/. Here are
     · its line: what its pages ask for (/api/…, app.js …) is put in a queue and handed to the worker, one after the other
     · its internet: the worker waits for one thing only — «the next question, or the answer of the internet»
     · its disk: the files of the program's folder in IndexedDB, written in one transaction, so a phone switched off in the
       middle never leaves half of a change
   The worker asks with synchronous requests (/__k/…): no special headers are needed, so GitHub Pages can hold this page. */
importScripts('lib.js');
const LOADER = 'fy-loader-1';                                   // changed together with the files below
const OWN = ['./', 'lib.js', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png'];
const BASE = new URL('./', self.location).pathname, APP = BASE + 'app', K = BASE + '__k/';
const bc = new BroadcastChannel('fy-web');

self.addEventListener('install', e => e.waitUntil((async () => {
  const c = await caches.open(LOADER);
  await c.addAll(OWN.map(u => new Request(u, { cache: 'reload' })));
  if (!self.registration.active) await self.skipWaiting();
})()));
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith('fy-loader-') && k !== LOADER) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener('message', e => { if (e.data === 'now') self.skipWaiting(); });

/* ------------------------------------------------------------------ packets: 4 bytes, JSON, bytes */
const te = new TextEncoder(), td = new TextDecoder();
function pack(head, body) {
  const h = te.encode(JSON.stringify(head)), b = body ? new Uint8Array(body) : new Uint8Array(0);
  const o = new Uint8Array(4 + h.length + b.length);
  new DataView(o.buffer).setUint32(0, h.length, true); o.set(h, 4); o.set(b, 4 + h.length);
  return new Response(o, { headers: { 'Content-Type': 'application/octet-stream' } });
}
function unpack(buf) {
  const n = new DataView(buf).getUint32(0, true);
  return [JSON.parse(td.decode(new Uint8Array(buf, 4, n))), new Uint8Array(buf, 4 + n)];
}

/* ------------------------------------------------------------------ the line of questions */
const Q = [], OUT = new Map(); let QN = 0, WAIT = null;
const BOTTOM = /^\/api\/(shutdown|update_now|restore|move_server|relink)\b/;          // these need the exchange with the server to be over
function take(level) {
  const i = Q.findIndex(q => q.level <= level);
  if (i < 0) return null;
  const q = Q.splice(i, 1)[0]; OUT.set(q.id, q);
  return pack({ kind: 'req', id: q.id, method: q.method, path: q.path, headers: q.headers }, q.body);
}
function poke() {
  if (WAIT) { const r = take(WAIT.level); if (r) { WAIT.done(r); return; } }
  bc.postMessage({ t: 'work' });
}
async function pageOpen() {
  return (await self.clients.matchAll({ type: 'window', includeUncontrolled: true })).some(c => { const p = new URL(c.url).pathname; return p === BASE || p === BASE + 'index.html'; });
}
async function toProgram(e, path) {
  const r = e.request, nav = r.mode === 'navigate';
  if (!await pageOpen()) return nav ? Response.redirect(BASE) : new Response('', { status: 503 });
  const body = r.method === 'GET' || r.method === 'HEAD' ? null : await r.arrayBuffer();
  const headers = {}; for (const [k, v] of r.headers) if (!/^(accept-encoding|cookie|if-|range|sec-)/.test(k)) headers[k] = v;
  return new Promise(res => {
    Q.push({ id: ++QN, method: r.method, path, headers, body, res, level: BOTTOM.test(path) && r.method !== 'GET' ? 3 : r.method === 'GET' ? 1 : 2 });
    poke();
  });
}
function answer(buf) {
  const [h, b] = unpack(buf), q = OUT.get(h.id);
  if (!q) return;
  OUT.delete(h.id);
  const H = new Headers();
  for (const [k, v] of h.headers) if (!/^(set-cookie|connection|server|date|content-length)$/i.test(k)) H.append(k, v);
  if (h.status >= 300 && h.status < 400 && H.get('Location')) {
    const l = H.get('Location'); return q.res(Response.redirect(l.startsWith('/') ? APP + l : l, 302));
  }
  q.res(new Response(h.status === 204 || h.status === 304 ? null : b, { status: h.status, headers: H }));
}
function giveUp(why) {                                             // the program ended: nobody will answer these
  for (const q of [...OUT.values(), ...(why === 'all' ? Q.splice(0) : [])]) q.res(new Response('', { status: 503 }));
  OUT.clear();
}

/* ------------------------------------------------------------------ the internet */
const NET = new Map();
async function net(h, body) {
  if (h.url === 'fy:check') { const r = await FY.check(); return { status: 200, headers: [], body: te.encode(JSON.stringify(r)) }; }
  if (h.url === 'fy:ask') {
    const id = Math.random().toString(36).slice(2);
    const yes = await new Promise(ok => { const f = e => { if (e.data && e.data.t === 'said' && e.data.id === id) { bc.removeEventListener('message', f); ok(e.data.yes); } };
      bc.addEventListener('message', f); bc.postMessage({ t: 'ask', id, title: h.title, text: h.text }); });
    return { status: 200, headers: [], body: te.encode(yes ? '1' : '0') };
  }
  const ac = new AbortController(); let timer;
  const limit = (h.timeout || 60) * 1000, alive = extra => { clearTimeout(timer); timer = setTimeout(() => ac.abort(), limit + (extra || 0)); };
  alive(body && body.length ? body.length / 15 : 0);               // (what is being sent: at least 15 KB a second)
  try {
    const r = await fetch(h.url, { method: h.method, headers: h.headers, body: h.method === 'GET' || h.method === 'HEAD' ? undefined : body,
      signal: ac.signal, cache: 'no-store', credentials: 'omit', mode: h.mode || 'cors' });
    const parts = [];
    if (r.body) { const rd = r.body.getReader(); for (;;) { alive(); const { done, value } = await rd.read(); if (done) break; parts.push(value); } }
    return { status: r.status, headers: [...r.headers], body: new Uint8Array(await new Blob(parts).arrayBuffer()) };
  } catch (e) {
    return { status: 0, error: ac.signal.aborted ? 'timeout' : self.navigator.onLine === false ? 'offline' : 'cut', text: String(e && e.message || e), headers: [], body: null };
  } finally { clearTimeout(timer); }
}
function netStart(h, body) {
  const x = { done: null }; NET.set(h.id, x);
  return net(h, body).catch(e => ({ status: 0, error: 'cut', text: String(e && e.message || e), headers: [], body: null })).then(r => {
    x.done = r;
    if (WAIT && WAIT.nets.includes(h.id)) WAIT.done(netDone(h.id));
  });
}
function netDone(id) {
  const x = NET.get(id);
  if (!x) return pack({ kind: 'net', id, status: 0, error: 'cut', text: 'the browser stopped it' });       // (this worker was started anew meanwhile)
  if (!x.done) return null;
  NET.delete(id); const r = x.done;
  return pack({ kind: 'net', id, status: r.status, headers: r.headers, error: r.error, text: r.text }, r.body);
}

/* ------------------------------------------------------------------ the disk */
const LAST = Number.MAX_SAFE_INTEGER;
function save(epoch, buf) {
  const [h, b] = unpack(buf);
  return FY.tx('readwrite', (kv, ch, t) => {
    kv.get('epoch').onsuccess = ev => {
      if (ev.target.result !== epoch) { t.abort(); return; }        // a page opened later has the disk now
      for (const f of h.del) ch.delete(IDBKeyRange.bound([f, 0], [f, LAST]));
      for (const [f, from] of h.cut) ch.delete(IDBKeyRange.bound([f, from], [f, LAST]));
      for (const [f, i, off, len] of h.put) ch.put(b.slice(off, off + len), [f, i]);
      if (h.tree) kv.put(h.tree, 'tree');
    };
  });
}
async function disk(f) {
  const l = await FY.tx('readonly', (kv, ch) => ch.getAll(IDBKeyRange.bound([f, 0], [f, LAST])));
  return new Response(new Blob(l), { headers: { 'Content-Type': 'application/octet-stream' } });
}
async function sweep() {                                            // pieces of files that were never finished
  const tree = await FY.get('tree') || [], have = new Set(tree.map(x => x[1]));
  const keys = await FY.tx('readonly', (kv, ch) => ch.getAllKeys());
  const bad = [...new Set(keys.map(k => k[0]))].filter(f => !have.has(f));
  if (bad.length) await FY.tx('readwrite', (kv, ch) => { for (const f of bad) ch.delete(IDBKeyRange.bound([f, 0], [f, LAST])); });
}

/* ------------------------------------------------------------------ what the program asks */
let EPOCH = null;
async function kernel(name, u, e) {
  const P = u.searchParams, body = e.request.method === 'POST' ? await e.request.arrayBuffer() : null;
  if (name === 'hello') {
    EPOCH = await FY.nextEpoch(); if (WAIT) WAIT.done(new Response('', { status: 410 })); giveUp(); await sweep();
    return new Response(JSON.stringify({ epoch: EPOCH, tree: await FY.get('tree') || [], release: await FY.get('release') }), { headers: { 'Content-Type': 'application/json' } });
  }
  if (name === 'gone') { giveUp('all'); return new Response(''); }
  if (EPOCH === null) EPOCH = await FY.get('epoch') || 0;
  const ep = +P.get('e');
  if (ep !== EPOCH) return new Response('', { status: 410 });
  if (name === 'next') return take(3) || new Response(null, { status: 204 });
  if (name === 'wait') {
    const nets = (P.get('n') || '').split(',').filter(Boolean).map(Number), level = +P.get('l') || 0;
    for (const n of nets) { const r = netDone(n); if (r) return r; }
    const r = take(level); if (r) return r;
    return new Promise(ok => {
      const me = WAIT = { level, nets, done: x => { clearTimeout(timer); if (WAIT === me) WAIT = null; ok(x); } };
      const timer = setTimeout(() => me.done(pack({ kind: 'time' })), Math.min(+P.get('t') || 0, 20000));
    });
  }
  if (name === 'answer') { answer(body); return new Response(''); }
  if (name === 'again') { const q = OUT.get(+P.get('id')); if (q) { OUT.delete(q.id); q.level = 3; Q.unshift(q); } return new Response(''); }
  if (name === 'net') { const [h, b] = unpack(body); e.waitUntil(netStart(h, b)); return new Response(''); }
  if (name === 'save') {
    try { await save(ep, body); return new Response(''); }
    catch (x) { return new Response(String(x && x.name || '') + ' ' + String(x && x.message || x), { status: 507 }); }
  }
  if (name === 'disk') return disk(+P.get('f'));
  return new Response('', { status: 404 });
}

/* ------------------------------------------------------------------ */
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url), p = u.pathname;
  if (u.origin !== self.location.origin || p.startsWith('/_py/') || p.startsWith('/_rel/')) return;
  if (p.startsWith(K)) return e.respondWith(kernel(p.slice(K.length), u, e));
  if (p.startsWith(BASE + 'run/')) return e.respondWith(FY.file(p.slice(BASE.length + 4)).then(r => r || new Response('', { status: 404 })));
  if (p === APP) return e.respondWith(Response.redirect(APP + '/'));
  if (p.startsWith(APP + '/')) return e.respondWith(toProgram(e, p.slice(APP.length) + u.search));
  if (p.startsWith(BASE)) return e.respondWith(caches.open(LOADER).then(c => c.match(e.request, { ignoreSearch: true })).then(r => r || fetch(e.request)));
  // «/api/…» asked by one of the program's pages
  e.respondWith((async () => {
    const c = e.clientId && await self.clients.get(e.clientId);
    return c && new URL(c.url).pathname.startsWith(APP + '/') ? toProgram(e, p + u.search) : fetch(e.request);
  })());
});
