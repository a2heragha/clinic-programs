/* «فهو يشفين» in a browser — what the page and the service worker share: the small store (IndexedDB) and the releases.
   Nothing secret is here: this file is public. The clinic's link stays only in the store of the device's own browser. */
(function () {
  'use strict';
  const LOCAL = /^(localhost|127\.0\.0\.1)$/.test(self.location.hostname);          // the tests
  const PY = f => LOCAL ? ['/_py/' + f] : ['https://cdn.jsdelivr.net/npm/pyodide@' + f, 'https://unpkg.com/pyodide@' + f];
  const REL = f => LOCAL ? ['/_rel/' + f] : ['https://raw.githubusercontent.com/a2heragha/clinic-programs/dl-web/' + f,
    'https://cdn.jsdelivr.net/gh/a2heragha/clinic-programs@dl-web/' + f];
  const FILES = 'fy-files';                 // the program's files, each under its own SHA-256
  const at = sha => new URL('/__fy/' + sha, self.location.origin).href;

  /* ---------- the store */
  let dbp = null;
  function idb() {
    return dbp = dbp || new Promise((ok, no) => {
      const r = indexedDB.open('fy-web', 1);
      r.onupgradeneeded = () => { r.result.createObjectStore('kv'); r.result.createObjectStore('ch'); };
      r.onsuccess = () => { const d = r.result; d.onversionchange = () => { d.close(); dbp = null; }; d.onclose = () => { dbp = null; }; ok(d); };
      r.onerror = () => { dbp = null; no(r.error); };
    });
  }
  /* one transaction; f gets the two tables and returns the request whose result is wanted */
  async function tx(mode, f) {
    for (let n = 0; ; n++) {
      const db = await idb();
      let t;
      try { t = db.transaction(['kv', 'ch'], mode); } catch (e) { dbp = null; if (n) throw e; continue; }       // (closed by the browser meanwhile)
      return await new Promise((ok, no) => {
        let q; t.oncomplete = () => ok(q && q.result); t.onerror = () => no(t.error); t.onabort = () => no(t.error || new Error('not saved'));
        try { q = f(t.objectStore('kv'), t.objectStore('ch'), t); } catch (e) { try { t.abort(); } catch (x) { } no(e); }
      });
    }
  }
  const get = k => tx('readonly', kv => kv.get(k));
  const set = (k, v) => tx('readwrite', kv => kv.put(v, k));
  /* the count goes up with every start: a page left open from before can no longer write (see sw.js) */
  const nextEpoch = () => tx('readwrite', kv => { const out = { result: 0 }; kv.get('epoch').onsuccess = e => { out.result = (e.target.result || 0) + 1; kv.put(out.result, 'epoch'); }; return out; });

  /* ---------- releases */
  const hex = b => Array.from(new Uint8Array(b), x => x.toString(16).padStart(2, '0')).join('');
  async function pull(urls, sha, size, on) {
    let last;
    for (const u of urls) {
      try {
        const r = await fetch(u, { cache: 'no-cache', credentials: 'omit' });
        if (!r.ok) throw new Error(r.status + ' ' + u.split('/').pop());
        const parts = []; let n = 0; const rd = r.body.getReader();
        for (;;) { const { done, value } = await rd.read(); if (done) break; parts.push(value); n += value.length; if (on) on(value.length); }
        const b = await new Blob(parts).arrayBuffer();
        const h = hex(await crypto.subtle.digest('SHA-256', b));
        if (h !== sha) { if (on) on(-n); throw new Error('damaged on the way: ' + u.split('/').pop()); }
        return b;
      } catch (e) { last = e; }
    }
    throw last;
  }
  async function newest() {
    let last;
    for (const u of REL('app.json')) {
      try {
        const r = await fetch(u + '?t=' + Math.floor(Date.now() / 60000), { cache: 'no-store', credentials: 'omit' });
        if (!r.ok) throw new Error('GitHub ' + r.status);
        const j = await r.json(); if (!j.id || !j.files) throw new Error('not a release');
        return j;
      } catch (e) { last = e; }
    }
    throw last;
  }
  /* every file of a release into the browser's own store, checked; what is there already is not fetched again */
  async function fetchAll(rel, on) {
    const c = await caches.open(FILES); let got = 0, all = 0; const need = [];
    for (const [name, f] of Object.entries(rel.files)) { if (await c.match(at(f.sha))) continue; need.push([name, f]); all += f.size; }
    for (const [name, f] of need) {
      const b = await pull(f.py ? PY(f.py) : REL(f.at), f.sha, f.size, n => { got += n; if (on) on(got, all); });
      await c.put(at(f.sha), new Response(b, { headers: { 'Content-Type': f.type, 'Content-Length': String(b.byteLength) } }));
    }
  }
  async function complete(rel) {
    const c = await caches.open(FILES);
    for (const f of Object.values(rel.files)) if (!await c.match(at(f.sha))) return false;
    return true;
  }
  async function tidy(R) {
    const keep = new Set(); for (const r of [R.cur, R.prev, R.staged]) if (r) for (const f of Object.values(r.files)) keep.add(at(f.sha));
    const c = await caches.open(FILES);
    for (const q of await c.keys()) if (!keep.has(q.url)) await c.delete(q);
  }
  /* is there a newer one? it is downloaded and waits for the doctor's button */
  async function check() {
    const R = await get('release') || {}, n = await newest();
    if (R.cur && n.id === R.cur.id) { if (R.staged) { R.staged = null; await set('release', R); } return { staged: null, cur: R.cur }; }
    if (R.bad === n.id) return { staged: null, cur: R.cur };                 // it did not start on this device: the next one
    if (!R.staged || R.staged.id !== n.id) {
      await fetchAll(n);
      const S = await get('release') || {}; S.staged = n; await set('release', S); await tidy(S);
      return { staged: n, cur: S.cur };
    }
    return { staged: R.staged, cur: R.cur };
  }
  async function useStaged() {
    const R = await get('release') || {};
    if (!R.staged || !await complete(R.staged)) return false;
    await set('release', { cur: R.staged, prev: R.cur, staged: null, tries: 0, fresh: true });
    return true;
  }
  async function file(name) {
    const R = await get('release'); const f = R && R.cur && R.cur.files[name];
    if (!f) return null;
    return (await caches.open(FILES)).match(at(f.sha));
  }
  self.FY = { LOCAL, tx, get, set, nextEpoch, newest, fetchAll, complete, tidy, check, useStaged, file };
})();
