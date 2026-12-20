/*******************************************************************
 *  فهو يشفين — النسخ الاحتياطية لكل العيادات على Google Drive (حساب a2her.agha)
 *  كل عيادة ترسل نسختها اليومية إلى هذا الرابط؛ السكربت يتأكد من رمز العيادة عند الخادم المشترك (Supabase)
 *  ثم يحفظها في مجلد العيادة، ويُبقي آخر 30 نسخة لكل عيادة.
 *  النشر: Deploy ← New deployment ← Web app ← Execute as: Me ← Who has access: Anyone
 *******************************************************************/
const SB_URL = 'https://vttqowlzzfvqjlhskwxo.supabase.co/rest/v1/rpc/api2';
const SB_KEY = 'sb_publishable_Sr6k_XhMFhS0pBJVt3kIDw_dLUJpuPq';
const ROOT_NAME = 'فهو يشفين — النسخ الاحتياطية';
const KEEP = 30;

function json_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }

// which clinic sent this: asked from the shared server with the clinic's own sync code (never stored here)
function clinicOf_(token) {
  const r = UrlFetchApp.fetch(SB_URL, { method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    headers: { apikey: SB_KEY, Authorization: 'Bearer ' + SB_KEY },
    payload: JSON.stringify({ req: { token: token, action: 'ping', v: 2 } }) });
  const j = JSON.parse(r.getContentText() || '{}');
  if (!j.ok || !j.code) throw new Error(j.error || 'Wrong sync token');
  return { code: j.code, name: j.clinic || j.code };
}
function folder_(parent, name) {
  const it = parent.getFoldersByName(name);
  return it.hasNext() ? it.next() : parent.createFolder(name);
}

function doPost(e) {
  let req;
  try { req = JSON.parse(e.postData.contents); } catch (err) { return json_({ ok: false, error: 'Invalid request' }); }
  try {
    const c = clinicOf_(String(req.token || ''));
    const root = folder_(DriveApp.getRootFolder(), ROOT_NAME);
    const dir = folder_(root, c.name + ' (' + c.code + ')');
    const name = String(req.name || 'clinic.db.gz').replace(/[\\/:*?"<>|]/g, '_').slice(0, 120);
    dir.createFile(Utilities.newBlob(Utilities.base64Decode(String(req.data || '')), 'application/octet-stream', name));
    const files = [], it = dir.getFiles();
    while (it.hasNext()) files.push(it.next());
    files.sort((x, y) => y.getDateCreated() - x.getDateCreated());
    files.slice(KEEP).forEach(f => f.setTrashed(true));
    return json_({ ok: true, name: name, clinic: c.code });
  } catch (err) {
    return json_({ ok: false, error: String(err && err.message || err) });
  }
}
function doGet() { return json_({ ok: true, service: 'fahu-yashfin backups' }); }
// run once from the editor: asks for the Drive and network permissions
function authorize() { DriveApp.getRootFolder(); UrlFetchApp.fetch('https://www.google.com'); }
