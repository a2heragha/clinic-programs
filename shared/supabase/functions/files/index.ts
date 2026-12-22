// فهو يشفين — attached pictures and PDFs of every clinic, in Supabase Storage (bucket "clinic-files", private).
// The programs talk to this function with their clinic's sync code (checked by api2 'ping'); the function works with
// the service key, so the bucket itself stays closed to everyone else.
//   list   → names on the server (old ones are deleted here: 7 days; copies brought back on request: 1 day) + gone
//   put    → one file (base64)          temp: a copy brought back for a phone that asked (kept 1 day)
//   get    → one file (base64)          del → names taken off by hand (kept in "gone" so nobody uploads them again)
//   req    → a device asks for a file that is no longer on the server; reqs → the names asked for (for the PCs)
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2";

const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, { auth: { persistSession: false } });
// the sync code is checked the same way the programs call api2 (public key: api2 is granted to anon, not to the service role)
const pub = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_ANON_KEY")!, { auth: { persistSession: false } });
const BUCKET = "clinic-files", KEEP_DAYS = 7, TEMP_DAYS = 1;
const DAY = 86400000;
const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "POST, OPTIONS" };
const json = (o: unknown, status = 200) => new Response(JSON.stringify(o), { status, headers: { ...cors, "Content-Type": "application/json" } });

// storage keys: plain names as they are, anything else (Arabic …) as base64url
const enc = (n: string) => /^[A-Za-z0-9._\-]+$/.test(n) ? n : "b64_" + btoa(unescape(encodeURIComponent(n))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const dec = (k: string) => {
  if (!k.startsWith("b64_")) return k;
  const s = k.slice(4).replace(/-/g, "+").replace(/_/g, "/");
  return decodeURIComponent(escape(atob(s + "===".slice((s.length + 3) % 4))));
};
const b64 = (u: Uint8Array) => { let s = ""; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode(...u.subarray(i, i + 32768)); return btoa(s); };
const unb64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

const clinics = new Map<string, { code: string; t: number }>();
async function clinicOf(token: string): Promise<string> {
  const c = clinics.get(token);
  if (c && Date.now() - c.t < 600000) return c.code;
  const { data, error } = await pub.rpc("api2", { req: { action: "ping", token } });
  if (error) throw new Error("server check failed: " + error.message);          // not the clinic's fault: the program falls back
  if (!data || !(data as any).ok || !(data as any).code) throw new Error("رمز المزامنة غير صحيح");
  clinics.set(token, { code: (data as any).code, t: Date.now() });
  return (data as any).code;
}

let bucketReady = false;
async function bucket() {
  if (bucketReady) return;
  const { error } = await sb.storage.getBucket(BUCKET);
  if (error) await sb.storage.createBucket(BUCKET, { public: false, fileSizeLimit: 20 * 1024 * 1024 });
  bucketReady = true;
}

async function listAll(prefix: string) {
  const out: { name: string; created_at: string }[] = [];
  for (let off = 0; ; off += 1000) {
    const { data, error } = await sb.storage.from(BUCKET).list(prefix, { limit: 1000, offset: off, sortBy: { column: "name", order: "asc" } });
    if (error) throw error;
    const files = (data || []).filter((x) => x.id);           // folders have no id
    out.push(...files.map((x) => ({ name: x.name, created_at: x.created_at })));
    if ((data || []).length < 1000) return out;
  }
}
async function readJson(path: string, fallback: any) {
  const { data } = await sb.storage.from(BUCKET).download(path);
  if (!data) return fallback;
  try { return JSON.parse(await data.text()); } catch { return fallback; }
}
const writeJson = (path: string, v: unknown) =>
  sb.storage.from(BUCKET).upload(path, new Blob([JSON.stringify(v)], { type: "application/json" }), { upsert: true });

async function addGone(code: string, names: string[]) {
  if (!names.length) return;
  const gone: string[] = await readJson(`${code}/_meta/gone.json`, []);
  const s = new Set(gone); names.forEach((n) => s.add(n));
  await writeJson(`${code}/_meta/gone.json`, [...s]);
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  let b: any;
  try { b = await req.json(); } catch { return json({ ok: false, error: "Invalid request" }); }
  try {
    const code = await clinicOf(String(b.token || ""));
    await bucket();
    const S = sb.storage.from(BUCKET), now = Date.now();
    switch (b.action) {
      case "files_list": case "list": {
        const main = await listAll(code), tmp = await listAll(`${code}/_tmp`);
        const old = main.filter((f) => now - Date.parse(f.created_at) > KEEP_DAYS * DAY);
        const oldTmp = tmp.filter((f) => now - Date.parse(f.created_at) > TEMP_DAYS * DAY);
        if (old.length) { await S.remove(old.map((f) => `${code}/${f.name}`)); await addGone(code, old.map((f) => dec(f.name))); }
        if (oldTmp.length) await S.remove(oldTmp.map((f) => `${code}/_tmp/${f.name}`));
        const keep = new Set(old.map((f) => f.name)), keepT = new Set(oldTmp.map((f) => f.name));
        const names = main.filter((f) => !keep.has(f.name)).map((f) => dec(f.name));
        const temp = tmp.filter((f) => !keepT.has(f.name)).map((f) => dec(f.name));
        const gone: string[] = await readJson(`${code}/_meta/gone.json`, []);
        // the clinic's PCs and where they can be reached on the clinic's network (a file older than 7 days: from them)
        const peers: Record<string, { lan: string; t: number }> = await readJson(`${code}/_meta/peers.json`, {});
        if (b.pc && b.lan && (!peers[b.pc] || peers[b.pc].lan !== b.lan || now - peers[b.pc].t > DAY)) {
          peers[b.pc] = { lan: String(b.lan), t: now };
          await writeJson(`${code}/_meta/peers.json`, peers);
        }
        const lans = Object.entries(peers).filter(([pc, x]) => pc !== b.pc && now - x.t < 30 * DAY).map(([, x]) => x.lan);
        return json({ ok: true, names, temp, gone, peers: lans, keep_days: KEEP_DAYS });
      }
      case "file_put": case "put": {
        const name = String(b.fname || b.name || "");
        if (!name || !b.data) return json({ ok: false, error: "missing file" });
        const path = b.temp ? `${code}/_tmp/${enc(name)}` : `${code}/${enc(name)}`;
        if (!b.temp) {
          const gone: string[] = await readJson(`${code}/_meta/gone.json`, []);
          if (gone.includes(name)) return json({ ok: true, gone: true });
        }
        const { error } = await S.upload(path, unb64(String(b.data)), { upsert: !!b.temp, contentType: "application/octet-stream" });
        if (error && !/exists|Duplicate/i.test(error.message)) throw error;
        if (b.temp) await S.remove([`${code}/_req/${enc(name)}`]);
        return json({ ok: true });
      }
      case "file_get": case "get": {
        const name = String(b.fname || b.name || "");
        for (const p of [`${code}/${enc(name)}`, `${code}/_tmp/${enc(name)}`]) {
          const { data } = await S.download(p);
          if (data) return json({ ok: true, data: b64(new Uint8Array(await data.arrayBuffer())) });
        }
        return json({ ok: false, error: "missing file" });
      }
      case "file_del": case "del": {
        const names: string[] = (b.fnames || []).map(String);
        if (names.length) { await S.remove(names.map((n) => `${code}/${enc(n)}`)); await addGone(code, names); }
        return json({ ok: true });
      }
      case "file_req": case "req": {
        const name = String(b.fname || b.name || "");
        if (name) await S.upload(`${code}/_req/${enc(name)}`, new Blob([String(now)]), { upsert: true });
        return json({ ok: true });
      }
      case "file_reqs": case "reqs": {
        const r = await listAll(`${code}/_req`);
        const stale = r.filter((f) => now - Date.parse(f.created_at) > 3 * DAY);     // nobody had it for 3 days
        if (stale.length) await S.remove(stale.map((f) => `${code}/_req/${f.name}`));
        return json({ ok: true, names: r.filter((f) => !stale.includes(f)).map((f) => dec(f.name)) });
      }
      default:
        return json({ ok: false, error: "Unknown action" });
    }
  } catch (e) {
    return json({ ok: false, error: String((e as Error).message || e) });
  }
});
