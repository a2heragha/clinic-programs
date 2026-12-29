# -*- coding: utf-8 -*-
"""
Internal-medicine clinic server — Python standard library only (3.8+).
Runs on the clinic PC; other devices open it in the browser over the local network.
"""
import base64, hashlib, os, sys, json, re, threading, time, datetime, socket, sqlite3, traceback, secrets, shutil
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import errlog         # error log in data/logs and in the database
errlog.setup(ROOT)
import single          # one running program per folder: a second start only opens the browser
if __name__ == '__main__':
    single.take(ROOT)
    if 'ANDROID_ROOT' not in os.environ:
        import dental                                  # a dental clinic's folder: its own program is put back, this one never opens its data
        if dental.here(ROOT):
            single.leave()
            sys.exit(dental.become(ROOT))
import updater          # silent update from GitHub before the program's own modules load
if updater.boot(HERE, os.path.join(ROOT, 'config.json')) and __name__ == '__main__' and not os.environ.get('CLINIC_PHONE'):
    import subprocess
    single.leave()
    sys.exit(subprocess.call([sys.executable] + sys.argv))      # run the updated program
import relink
from common import norm_name, norm_phone, connect, init_schema, hash_pin, check_pin, drug_caps, read_json, write_json
import cloudsync
import features
import handoff
import sheets
import bell            # the quick line between the devices
import opsync
import newfeats         # the features of Settings → «What's new»

CONFIG_PATH = os.path.join(ROOT, 'config.json')
DEFAULT_CONFIG = {'port': 8080, 'db': 'data/clinic.db', 'backup_dir': 'backups', 'backup_dir2': '', 'backup_keep': 30}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    have = read_json(CONFIG_PATH)              # (a file damaged by a power cut: its spare copy, not a program that stops)
    if have:
        cfg.update(have)
    else:
        if (read_json(os.path.join(HERE, '.version'), {}) or {}).get('at') == 'pc-zip':      # the package for computers: beside a program of another clinic
            cfg['port'] = 8090
        write_json(CONFIG_PATH, cfg, indent=2)
    return cfg


CFG = load_config()
DB_PATH = CFG['db'] if os.path.isabs(CFG['db']) else os.path.join(ROOT, CFG['db'])
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def db():
    return connect(DB_PATH)


def today():
    return datetime.date.today().isoformat()


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


# ------------------------------------------------------------------ backups
BACKUP_STATE = {'last': None, 'error': None}


def usb_state():
    """the second backup folder (meant for a USB flash drive): plugged in? newest copy there?"""
    d = CFG.get('backup_dir2') or ''
    if not d:
        return {'path': '', 'present': False, 'last': None}
    d2 = d if os.path.isabs(d) else os.path.join(ROOT, d)
    if not os.path.isdir(d2):
        return {'path': d, 'present': False, 'last': None}
    fs = sorted(f for f in os.listdir(d2) if f.startswith('clinic_') and f.endswith('.db'))
    last = None
    if fs:
        last = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(d2, fs[-1]))).strftime('%Y-%m-%d %H:%M')
    return {'path': d, 'present': True, 'last': last}


PHONE = 'ANDROID_ROOT' in os.environ
_backup_lock = threading.Lock()


def backup_files(d):
    """attached files not yet in the backup folder. One that cannot be copied is passed over (and tried next time): it
    must not stop the others, nor the tidying of old backups. The phone keeps no second copy of its pictures: they are
    on the clinic's PCs, and its room is limited."""
    bad = []
    if PHONE:                              # (second copies made by older versions: taken away where the picture itself is here)
        for dp, _, fns in os.walk(os.path.join(d, 'files')):
            for fn in fns:
                rel = os.path.relpath(os.path.join(dp, fn), os.path.join(d, 'files'))
                if os.path.isfile(os.path.join(FILES_DIR, rel)):
                    try:
                        os.remove(os.path.join(dp, fn))
                    except OSError:
                        pass
        return bad
    if not os.path.isdir(FILES_DIR):
        return bad
    for dp, _, fns in os.walk(FILES_DIR):
        for fn in fns:
            if fn.endswith('.part'):
                continue
            src_f = os.path.join(dp, fn)
            dst_f = os.path.join(d, 'files', os.path.relpath(src_f, FILES_DIR))
            try:
                if not os.path.exists(dst_f):
                    os.makedirs(os.path.dirname(dst_f), exist_ok=True)
                    shutil.copyfile(src_f, dst_f + '.part')      # the content only: some disks refuse the file's marks
                    os.replace(dst_f + '.part', dst_f)
            except Exception as e:
                bad.append('%s: %s' % (fn, e))
    return bad


def do_backup(tag='auto'):
    stamp = datetime.datetime.now().strftime('%Y-%m-%d_%H%M')
    made, errs = [], []
    with _backup_lock:                                  # (the button pressed while the automatic one runs)
        for d in (CFG['backup_dir'], CFG.get('backup_dir2') or ''):
            if not d:
                continue
            d = d if os.path.isabs(d) else os.path.join(ROOT, d)
            try:
                if d != (CFG['backup_dir'] if os.path.isabs(CFG['backup_dir']) else os.path.join(ROOT, CFG['backup_dir'])) \
                        and not PHONE and not os.path.isdir(os.path.dirname(d) if os.path.dirname(d) else d):
                    continue                            # the flash drive is not plugged in: not an error (usb_state says so)
                os.makedirs(d, exist_ok=True)
                path = os.path.join(d, 'clinic_%s_%s.db' % (stamp, tag))
                part = path + '.part'                   # written under a temporary name: a power cut never leaves a broken backup
                if os.path.exists(part):
                    os.remove(part)
                src, dst = db(), sqlite3.connect(part)
                try:
                    src.backup(dst)
                    dst.execute('PRAGMA journal_mode=DELETE')   # one self-contained file
                finally:
                    dst.close()
                    src.close()
                os.replace(part, path)
                made.append(path)
                bad = backup_files(d)
                if bad:
                    errs.append('%d attached file(s) not copied (%s)' % (len(bad), bad[0]))
            except Exception as e:
                errs.append('%s: %s' % (d, e))
            try:                                        # old copies go, also when something above failed (the disk may be full)
                files = sorted(f for f in os.listdir(d) if f.startswith('clinic_') and f.endswith('.db'))
                for old in files[:-max(3, int(CFG.get('backup_keep', 30) if not PHONE else 5))]:
                    os.remove(os.path.join(d, old))
                for f in os.listdir(d):
                    if f.endswith('.part') and time.time() - os.path.getmtime(os.path.join(d, f)) > 3600:
                        os.remove(os.path.join(d, f))
            except OSError:
                pass
        BACKUP_STATE['error'] = ' · '.join(errs) or None
        if made:
            BACKUP_STATE['last'] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    return made


def last_backup():
    """the newest backup already in the folder — so the page does not warn «no backup» in the first moments of a start"""
    try:
        d = CFG['backup_dir'] if os.path.isabs(CFG['backup_dir']) else os.path.join(ROOT, CFG['backup_dir'])
        t = max(os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d) if f.startswith('clinic_') and f.endswith('.db'))
        return datetime.datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M')
    except (OSError, ValueError):
        return None


def backup_loop():
    BACKUP_STATE['last'] = BACKUP_STATE.get('last') or last_backup()
    time.sleep(20)                      # after the page has opened: the start itself stays quick
    tag = 'start'
    while True:
        do_backup(tag)
        tag = 'auto'
        time.sleep(6 * 3600)


def desktop_shortcut():
    """the «فهو يشفين» package (its own Python beside the program): a shortcut on the desktop, made once"""
    if os.name != 'nt' or not os.path.isdir(os.path.join(ROOT, 'python')):
        return
    mark = os.path.join(ROOT, 'data', '.shortcut')
    bat = os.path.join(ROOT, 'تشغيل فهو يشفين.bat')
    if os.path.exists(mark) or not os.path.exists(bat):
        return
    try:
        import winos
        winos.shortcut(os.path.join(winos.desktop(), 'فهو يشفين.lnk'), bat, ROOT, os.path.join(HERE, 'static', 'icon.ico'))
        os.makedirs(os.path.dirname(mark), exist_ok=True)
        open(mark, 'w').write('1')
    except Exception as e:
        print(' Desktop shortcut:', e)


def profile_loop():
    """the clinic's name, doctors and PINs as the administrator set them (shared server only), every 10 minutes"""
    import activate
    from common import move_referrals
    while True:
        try:
            r = activate.ask_server(CFG)         # the question to the server first: nobody waits for the internet to save
            c = connect(DB_PATH)
            try:
                with WRITE_LOCK:
                    if move_referrals(c):        # rows imported on another PC before the «Referred by» field
                        c.commit()
                    if r:
                        activate.refresh(c, CFG, CONFIG_PATH, r)
            finally:
                c.close()
        except (OSError, RuntimeError):          # no internet, or the server said no (the red bar tells): the next time
            pass
        except Exception as e:
            print(' Clinic profile / PINs:', e)
        time.sleep(600 if not PHONE else 1800)


def cleanup_loop():
    time.sleep(300)                     # after the start-up sync
    while True:
        try:
            phone_cache()
        except Exception as e:
            errlog.log('files', 'Phone picture cache: %s' % e)
        try:
            if not PHONE:
                mirror_files()
        except Exception as e:
            errlog.log('files', 'Copying images under the patient names: %s' % e)
        try:
            n = cloud_cleanup()
            if n:
                print(' %d image(s) read by AI kept in «صور المرضى» and taken off Google' % n)
        except Exception as e:
            errlog.log('files', 'Taking old images off Google: %s' % e)
        try:
            tidy_later()
        except Exception as e:
            errlog.log('server', 'Removing empty visits: %s' % e)
        time.sleep(600)


# ------------------------------------------------------------------ helpers
NUM_AR = str.maketrans({**{c: str(i) for i, c in enumerate('٠١٢٣٤٥٦٧٨٩')}, **{c: str(i) for i, c in enumerate('۰۱۲۳۴۵۶۷۸۹')},
                        '٫': '.', '٬': ',', '،': ',', '\u200f': '', '\u200e': '', '\u202b': '', '\u202c': ''})


def meta(conn):
    return dict(conn.execute('SELECT k, v FROM meta').fetchall())


def num(v, kind=float):
    if v is None or v == '':
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        x = float(v)
    else:
        t = re.sub(r'\s+', '', str(v).translate(NUM_AR))
        if t.count(',') == 1 and '.' not in t and not re.fullmatch(r'[-+]?[1-9]\d{0,2},\d{3}', t):
            t = t.replace(',', '.')            # 5,6 is five point six (typed on an Arabic or European keyboard); 1,250 stays a thousand
        t = t.replace(',', '')
        try:
            x = float(t)
        except ValueError:
            raise ApiError('Invalid number: %s' % v)
    if x != x or x in (float('inf'), float('-inf')):
        raise ApiError('Invalid number: %s' % v)
    return int(round(x)) if kind is int else x


def s(v):
    return (str(v).strip() if v is not None else '') or None


def gone(what='patient'):
    return ApiError('This %s no longer exists (deleted or merged on another device) — search for the patient and open him again.' % what, 410)


def iso(v):
    v = str(v or '').strip()
    if v and not re.match(r'^\d{4}-\d{2}-\d{2}$', v):
        raise ApiError('Invalid date: ' + v)
    return v or None


# ------------------------------------------------------------------ patients
PAT_BASIC = ['name', 'gender', 'birth_year', 'dob', 'phone', 'address', 'occupation', 'marital', 'doctor', 'referred_by']
PAT_CLINICAL = ['smoking', 'alcohol', 'chronic', 'allergies', 'long_meds', 'past_history', 'personal_note', 'height', 'onc']


def age_of(p):
    if p.get('dob'):
        try:
            d = datetime.date.fromisoformat(p['dob'])
            t = datetime.date.today()
            return t.year - d.year - ((t.month, t.day) < (d.month, d.day))
        except ValueError:
            pass
    if p.get('birth_year'):
        return datetime.date.today().year - int(p['birth_year'])
    return None


def search(conn, q, limit=40):
    q = (q or '').strip()
    cols = 'id,name,gender,birth_year,dob,phone,address'
    if not q:
        rows = conn.execute('SELECT %s FROM patients ORDER BY updated_at DESC, id DESC LIMIT ?' % cols, (limit,)).fetchall()
    else:
        qn = norm_name(q)
        digits = re.sub(r'\D', '', q.translate(NUM_AR))
        where, args = [], []
        words = [w for w in qn.split(' ') if w and not w.isdigit()]
        if words:
            where.append('(' + ' AND '.join(['name_norm LIKE ?'] * len(words)) + ')')
            args += ['%' + w + '%' for w in words]
        if len(digits) >= 3:
            where.append('phone_norm LIKE ?')          # (kept without the first 0: 0770… typed in full used to find nobody)
            args.append('%' + (norm_phone(digits) or digits.lstrip('0') or digits) + '%')
        if digits and len(digits) < 6:
            where.append('id = ?')
            args.append(int(digits))
        if not where:
            return []
        rows = conn.execute('SELECT %s, CASE WHEN name_norm LIKE ? THEN 0 ELSE 1 END rk FROM patients WHERE %s ORDER BY rk, name_norm LIMIT ?'
                            % (cols, ' OR '.join(where)), [qn + '%'] + args + [limit]).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d['age'] = age_of(d)
        lv = conn.execute('SELECT MAX(date) FROM visits WHERE patient_id=?', (d['id'],)).fetchone()[0]
        d['last_visit'] = lv
        out.append(d)
    return out


def similar(conn, name, phone, exclude=None):
    out = {}
    words = [w for w in norm_name(name).split(' ') if w]
    if len(words) >= 2:
        sql = 'SELECT id,name,birth_year,dob,phone,address FROM patients WHERE ' + ' AND '.join(['name_norm LIKE ?'] * len(words)) + ' LIMIT 10'
        for r in conn.execute(sql, ['%' + w + '%' for w in words]):
            out[r['id']] = dict(r, why='similar name')
    pn = norm_phone(phone)
    if pn:
        for r in conn.execute('SELECT id,name,birth_year,dob,phone,address FROM patients WHERE phone_norm=? LIMIT 10', (pn,)):
            out[r['id']] = dict(r, why='same phone')
    out.pop(exclude, None)
    res = list(out.values())
    for d in res:
        d['age'] = age_of(d)
    return res


def save_patient(conn, pid, b, user):
    if pid is not None and not conn.execute('SELECT 1 FROM patients WHERE id=?', (pid,)).fetchone():
        errlog.log('lost', 'a change of patient %s was not saved: the file no longer exists' % pid, json.dumps(b, ensure_ascii=False)[:20000])
        raise gone()
    allowed = PAT_BASIC + (PAT_CLINICAL if user['role'] == 'doctor' else [])
    f = {}
    for k in allowed:
        if k not in b:
            continue
        v = b[k]
        if k == 'birth_year':
            v = num(v, int)
        elif k == 'height':
            v = num(v)
        elif k == 'dob':
            v = iso(v)
        elif k == 'long_meds':
            v = drug_caps(v)
        elif k == 'gender':
            v = v if v in ('M', 'F') else None
        else:
            v = s(v)
        f[k] = v
    if 'age' in b and b.get('age') not in (None, '') and not f.get('dob'):
        f['birth_year'] = datetime.date.today().year - num(b['age'], int)
    if f.get('dob'):
        f['birth_year'] = int(f['dob'][:4])
    if f.get('birth_year') is not None:
        if not 1900 < f['birth_year'] <= datetime.date.today().year:
            raise ApiError('Birth year must be 4 digits, e.g. 1975')
        if pid and 'dob' not in f:
            conn.execute('UPDATE patients SET dob=NULL WHERE id=? AND substr(COALESCE(dob,\'\'),1,4)<>?', (pid, str(f['birth_year'])))
    if pid is None:
        if not f.get('name'):
            raise ApiError('Patient name is required')
        pid = conn.execute('INSERT INTO patients(name,name_norm,created_by,doctor) VALUES(?,?,?,?)',     # a doctor's new patient is his
                           (f['name'], norm_name(f['name']), user['name'], user['name'] if user.get('role') == 'doctor' else None)).lastrowid
    elif 'name' in f and not f['name']:
        raise ApiError('Patient name is required')
    if 'name' in f:
        f['name_norm'] = norm_name(f['name'])
    if 'phone' in f:
        f['phone_norm'] = norm_phone(f['phone'])
    if f:
        newfeats.note_row(conn, pid, None, 'patients', conn.execute('SELECT * FROM patients WHERE id=?', (pid,)).fetchone(), f)
        conn.execute("UPDATE patients SET %s, updated_at=datetime('now','localtime') WHERE id=?" % ', '.join('%s=?' % k for k in f),
                     list(f.values()) + [pid])
    if f.get('occupation'):
        remember_vocab(conn, 'occupation', f['occupation'])
    if f.get('address'):
        remember_vocab(conn, 'area', f['address'])
    return pid


def remember_vocab(conn, kind, name):
    name = re.sub(r'\s+', ' ', (name or '')).strip()
    if name:
        conn.execute('INSERT OR IGNORE INTO vocab(kind,name) VALUES(?,?)', (kind, name))
        conn.execute('UPDATE vocab SET uses=uses+1 WHERE kind=? AND name=?', (kind, name))


def vocab(conn, kind):
    return [r[0] for r in conn.execute('SELECT name FROM vocab WHERE kind=? ORDER BY uses DESC, name', (kind,))]


# ------------------------------------------------------------------ attached files
FILES_DIR = os.path.join(os.path.dirname(DB_PATH), 'files')
# images read by AI are taken off Google after 2 days; the PC keeps them here: «صور المرضى/<name> (<file no.>)/<date> <title>.jpg»
ARCHIVE_DIR = os.path.join(os.path.dirname(DB_PATH), 'صور المرضى')
CLOUD_KEEP_DAYS = 2


def file_full(conn, r):
    """where an attached file is on this PC: the files folder, or the patients' images folder once it left Google"""
    full = os.path.normpath(os.path.join(FILES_DIR, r['path']))
    if full.startswith(FILES_DIR) and os.path.isfile(full):
        return full
    a = conn.execute('SELECT local FROM file_archive WHERE path=?', (r['path'],)).fetchone()
    if a:
        loc = os.path.normpath(os.path.join(ARCHIVE_DIR, a[0]))
        if loc.startswith(ARCHIVE_DIR) and os.path.isfile(loc):
            return loc
    return full


def keep_local(rel, conn=None):
    """move one attached file into the patients' images folder (under the patient's name, with the date it was taken)"""
    own = conn is None
    c = conn or connect(DB_PATH)
    try:
        src = os.path.normpath(os.path.join(FILES_DIR, rel))
        if not src.startswith(FILES_DIR) or not os.path.isfile(src):
            return None
        mi = c.execute('SELECT local FROM file_mirror WHERE path=?', (rel,)).fetchone()
        if mi and os.path.isfile(os.path.join(ARCHIVE_DIR, mi[0])):      # already under the patient's name: that copy stays
            os.remove(src)
            with WRITE_LOCK:
                c.execute("INSERT OR REPLACE INTO file_archive(path, local, at) VALUES(?,?,datetime('now','localtime'))", (rel, mi[0]))
                c.commit()
            return mi[0]
        r = c.execute('SELECT f.id, f.date, f.title, f.name, p.id pid, p.name pname FROM files f LEFT JOIN patients p ON p.id=f.patient_id WHERE f.path=?', (rel,)).fetchone()
        clean = lambda t: re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', str(t or '')).strip()[:60]
        folder = '%s (%s)' % (clean(r['pname']) or 'patient', r['pid']) if r else 'unknown'
        ext = os.path.splitext(rel)[1] or '.jpg'
        base = '%s %s' % ((r['date'] if r else '') or '', clean(r['title'] if r else '') or 'result')
        dst_rel = os.path.join(folder, base.strip() + ext)
        k = 1
        while os.path.exists(os.path.join(ARCHIVE_DIR, dst_rel)):
            k += 1
            dst_rel = os.path.join(folder, '%s (%d)%s' % (base.strip(), k, ext))
        os.makedirs(os.path.join(ARCHIVE_DIR, folder), exist_ok=True)
        shutil.move(src, os.path.join(ARCHIVE_DIR, dst_rel))
        with WRITE_LOCK:
            c.execute('INSERT OR REPLACE INTO file_archive(path, local, at) VALUES(?,?,datetime(\'now\',\'localtime\'))', (rel, dst_rel.replace(os.sep, '/')))
            c.commit()
        return dst_rel
    finally:
        if own:
            c.close()


def mirror_files():
    """every attached file also in «صور المرضى/<patient name> (<number>)/<date> <title>.<ext>» on this PC
    (a hard link where the disk allows it, so no extra space; the program keeps its own copy for syncing)"""
    c = connect(DB_PATH)
    n = 0
    try:
        done = {r[0] for r in c.execute('SELECT path FROM file_mirror')} | {r[0] for r in c.execute('SELECT path FROM file_archive')}
        rows = c.execute('SELECT f.path, f.date, f.title, f.kind, p.id pid, p.name pname FROM files f JOIN patients p ON p.id=f.patient_id ORDER BY f.id').fetchall()
        clean = lambda t: re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', str(t or '')).strip()[:60]
        for r in rows:
            src = os.path.normpath(os.path.join(FILES_DIR, r['path'] or ''))
            if r['path'] in done or not src.startswith(FILES_DIR) or not os.path.isfile(src):
                continue
            folder = '%s (%s)' % (clean(r['pname']) or 'patient', r['pid'])
            ext = os.path.splitext(r['path'])[1] or '.jpg'
            base = ('%s %s' % (r['date'] or '', clean(r['title']) or clean(r['kind']) or 'result')).strip()
            rel = os.path.join(folder, base + ext)
            k = 1
            while os.path.exists(os.path.join(ARCHIVE_DIR, rel)):
                k += 1
                rel = os.path.join(folder, '%s (%d)%s' % (base, k, ext))
            os.makedirs(os.path.join(ARCHIVE_DIR, folder), exist_ok=True)
            dst = os.path.join(ARCHIVE_DIR, rel)
            try:
                os.link(src, dst)
            except Exception:
                shutil.copy2(src, dst)
            with WRITE_LOCK:
                c.execute("INSERT OR REPLACE INTO file_mirror(path, local, at) VALUES(?,?,datetime('now','localtime'))", (r['path'], rel.replace(os.sep, '/')))
                c.commit()
            n += 1
    finally:
        c.close()
    return n


def move_local(conn, r):
    """this device leaves Google for the shared server (r: the clinic's answer to its activation code)"""
    import activate
    try:
        do_backup('before-move')
    except Exception:
        pass
    old_url = cloudsync.meta_get(conn, 'sync_url', '') or CFG.get('sync_url') or ''
    names = sorted(handoff.local_files(FILES_DIR))      # attached files already here stay here (and on Google)
    with open(os.path.join(os.path.dirname(DB_PATH), 'files_moved.json'), 'w', encoding='utf-8') as f:
        json.dump(names, f)
    try:
        os.remove(os.path.join(os.path.dirname(DB_PATH), 'handoff.json'))
    except OSError:
        pass
    cloudsync.meta_set(conn, 'sync_url', cloudsync.SB_URL)
    cloudsync.meta_set(conn, 'sync_token', r['token'])
    cloudsync.meta_set(conn, 'old_sync_url', old_url)
    cloudsync.meta_set(conn, 'sync_cursor', 0)
    conn.execute("DELETE FROM meta WHERE k='ops_cursor'")      # a new change list on the new server
    conn.execute('UPDATE appointments SET synced_at=NULL')
    conn.execute('DELETE FROM sync_clinical')
    for k in ('sync_patients_hash', 'sync_config_hash', 'sync_clinical_t'):
        cloudsync.meta_set(conn, k, '')
    conn.commit()
    activate.save(CONFIG_PATH, r)
    try:
        handoff.remember_link(CONFIG_PATH, cloudsync.SB_URL, r['token'])
    except Exception:
        pass
    handoff.STATE['readonly'] = True               # nothing more goes to Google from this run
    handoff.STATE['enabled'] = False
    open(os.path.join(os.path.dirname(DB_PATH), '.moved'), 'w').close()      # the next start begins the new change list
    return len(names)


def restart_after_move():
    if 'ANDROID_ROOT' in os.environ:                # the phone: the app is opened again by hand
        handoff.STATE['error'] = 'This clinic moved to the new server — close the app and open it again'
        return
    threading.Thread(target=lambda: (time.sleep(4), self_restart('moved to the shared server')), daemon=True).start()


def move_watch():
    """another device of this clinic moved it to the shared server (its note came through Google): follow it"""
    time.sleep(60)
    while True:
        try:
            c = connect(DB_PATH)
            try:
                url = (handoff.CTX.get('link') or ('', ''))[0] or cloudsync.meta_get(c, 'sync_url', '') or CFG.get('sync_url') or ''
                note = cloudsync.meta_get(c, 'moved_to', '') or ''
                if note and url and not cloudsync.is_sb(url) and not handoff.STATE.get('readonly'):
                    r = json.loads(note)
                    print(' This clinic moved to the shared server — this device follows it ...')
                    with WRITE_LOCK:
                        move_local(c, r)
                    # this device may have worked while the clinic moved (no internet then): what it has that the
                    # server's copy lacks is added on top of it after the download (recover.py, other device wins on conflicts)
                    open(os.path.join(os.path.dirname(DB_PATH), '.moved_follow'), 'w').close()
                    restart_after_move()
                    return
            finally:
                c.close()
        except Exception as e:
            errlog.log('net', 'Following the move to the shared server: %s' % e)
        time.sleep(30)


def locate_file(rel):
    """the file of this path on this PC: the program's own copy, or the one under the patient's name"""
    full = os.path.normpath(os.path.join(FILES_DIR, rel))
    if full.startswith(FILES_DIR) and os.path.isfile(full):
        return full
    c = connect(DB_PATH)
    try:
        for t in ('file_archive', 'file_mirror'):
            r = c.execute('SELECT local FROM %s WHERE path=?' % t, (rel.replace('\\', '/'),)).fetchone()
            if r:
                loc = os.path.normpath(os.path.join(ARCHIVE_DIR, r[0]))
                if loc.startswith(ARCHIVE_DIR) and os.path.isfile(loc):
                    return loc
    finally:
        c.close()
    return None


PHONE_CACHE_MB = 500


def phone_cache():
    """the phone keeps the pictures it opened up to 500 MB; beyond that the least recently opened go
    (only ones the server or the clinic's PCs still have — a picture taken on the phone and not uploaded yet stays)"""
    if 'ANDROID_ROOT' not in os.environ or not os.path.isdir(FILES_DIR):
        return 0
    known = handoff.CTX.get('remote') or set()
    files = []
    for dp, _, fns in os.walk(FILES_DIR):
        for fn in fns:
            full = os.path.join(dp, fn)
            try:
                st = os.stat(full)
            except OSError:
                continue
            files.append((max(st.st_atime, st.st_mtime), st.st_size, full))
    total, limit = sum(f[1] for f in files), PHONE_CACHE_MB * 1024 * 1024
    n = 0
    for t, size, full in sorted(files):
        if total <= limit:
            break
        if handoff._remote_name(os.path.relpath(full, FILES_DIR)) not in known:
            continue
        try:
            os.remove(full)
            total -= size
            n += 1
        except OSError:
            pass
    return n


def cloud_cleanup():
    """images already read by AI and older than 2 days: kept on this PC, taken off Google (less space there)"""
    if not handoff.STATE.get('multi') or handoff.STATE.get('readonly') or PHONE:
        return 0
    if cloudsync.is_sb((handoff.CTX.get('link') or ('',))[0]):
        return 0                            # the shared server lets every picture go by itself after 7 days
    c = connect(DB_PATH)
    try:
        rows = c.execute("SELECT path FROM files WHERE ocr IS NOT NULL AND ocr != '' AND (mime LIKE 'image/%' OR mime='application/pdf') "
                         "AND created_at <= datetime('now','localtime',?) AND path NOT IN (SELECT path FROM file_archive)",
                         ('-%d days' % CLOUD_KEEP_DAYS,)).fetchall()
        mine = [rel for (rel,) in rows if os.path.isfile(os.path.join(FILES_DIR, rel))][:40]   # only the ones this PC has
        if not mine:
            return 0
        handoff.drop_remote(mine)           # first off Google (an old Google script refuses: nothing is moved then)
        return sum(1 for rel in mine if keep_local(rel, c))
    finally:
        c.close()

MAX_FILE = 25 * 1024 * 1024


def save_file(conn, b, user):
    import base64
    pid = int(b['patient_id'])
    if not conn.execute('SELECT 1 FROM patients WHERE id=?', (pid,)).fetchone():
        raise ApiError('Patient not found')
    data = base64.b64decode(b.get('data') or '')
    if not data:
        raise ApiError('Empty file')
    if len(data) > MAX_FILE:
        raise ApiError('File is larger than 25 MB')
    mime = (b.get('mime') or '').lower()
    if not (mime.startswith('image/') or mime == 'application/pdf'):
        raise ApiError('Only images or PDF files')
    ext = {'application/pdf': '.pdf', 'image/png': '.png', 'image/webp': '.webp', 'image/heic': '.heic'}.get(mime, '.jpg')
    rel = os.path.join(str(pid), '%s_%s%s' % (datetime.datetime.now().strftime('%Y%m%d_%H%M%S'), secrets.token_hex(3), ext))
    full = os.path.join(FILES_DIR, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full + '.part', 'wb') as fh:
        fh.write(data)
    os.replace(full + '.part', full)
    handoff.files_changed(rel)
    return conn.execute('INSERT INTO files(patient_id,visit_id,date,name,title,mime,path,size,created_by,seen) VALUES(?,?,?,?,?,?,?,?,?,?)',
                        (pid, b.get('visit_id') or None, iso(b.get('date')) or today(), s(b.get('name')), s(b.get('title')) or
                         ('Result from the secretary' if user['role'] != 'doctor' else None), mime,
                         rel.replace('\\', '/'), len(data), user['name'], 1 if user['role'] == 'doctor' else 0)).lastrowid


def ai_usage_note(task, model, tin, tout, secs):
    """every AI use counted per day, task and model (this computer) — the estimates in Settings → AI"""
    try:
        c = connect(DB_PATH)
        try:
            with WRITE_LOCK:
                c.execute('''INSERT INTO ai_usage(day, task, model, calls, tin, tout, secs) VALUES(date('now','localtime'),?,?,1,?,?,?)
                             ON CONFLICT(day, task, model) DO UPDATE SET calls=calls+1, tin=tin+excluded.tin, tout=tout+excluded.tout,
                             secs=secs+excluded.secs''', (task, model, tin, tout, secs))
                c.commit()
        finally:
            c.close()
    except Exception:
        pass


def ai_usage_report(conn):
    rows = conn.execute('''SELECT task, model, SUM(calls) n, SUM(tin) i, SUM(tout) o, SUM(secs) s FROM ai_usage
                           WHERE day >= date('now','localtime','-30 days') GROUP BY task, model''').fetchall()
    out = {}
    for r in rows:
        p = features.PRICES.get(r['model'])
        cost = (r['s'] / 60.0 * p) if isinstance(p, (int, float)) else ((r['i'] * p[0] + r['o'] * p[1]) / 1e6 if p else None)
        t = out.setdefault(r['task'], {'calls': 0, 'minutes': 0.0, 'cost': 0.0, 'models': []})
        t['calls'] += r['n']
        t['minutes'] += round((r['s'] or 0) / 60.0, 1)
        t['cost'] += cost or 0
        t['models'].append(r['model'])
    return {'tasks': out, 'prices': features.PRICES}


def scribe_vocab(conn):
    """the clinic's own words for the speech model: its commonest diagnoses and medicines"""
    try:
        dx = [r[0] for r in conn.execute("SELECT name FROM diagnoses ORDER BY COALESCE(uses,0) DESC LIMIT 40")]
    except Exception:
        dx = []
    try:
        md = sorted({(r[0] or '').split(' ')[0] for r in conn.execute("SELECT line FROM drugs ORDER BY COALESCE(uses,0) DESC LIMIT 80")} - {''})
    except Exception:
        md = []
    return ', '.join(dx + md)[:700]


def auto_read(fid):
    """a result sheet brought by the secretary: its values go into the file at once (AI reading), without the doctor.
    Runs in the background; values already saved for that date are not added again. Marked 'ocr' (please verify)."""
    def work():
        try:
            c = connect(DB_PATH)
            try:
                m = {r['k']: r['v'] for r in c.execute('SELECT k, v FROM meta')}
                if not features.has_key(m, m.get('ai_model_ocr') or m.get('ai_model') or features.DEFAULT_MODEL) or m.get('auto_ocr') == '0':
                    return
                features.set_keys(m)
                features.CTX.task = 'ocr'
                r = c.execute('SELECT * FROM files WHERE id=?', (fid,)).fetchone()
                if not r or r['ocr'] or not ((r['mime'] or '').startswith('image/') or r['mime'] == 'application/pdf'):
                    return
                full = file_full(c, r)
                if not os.path.isfile(full):
                    return
                with open(full, 'rb') as fh:
                    data = fh.read()
                tests = [dict(t) for t in c.execute("SELECT code, name, unit FROM lab_tests WHERE code != 'EGFR'")]
            finally:
                c.close()
            out = features.ai_read_labs(m.get('ai_key'), m.get('ai_model_ocr') or m.get('ai_model'), data, r['mime'], tests, m.get('ai_prompt_ocr'))
            d = str(out.get('date') or '')
            d = d if re.match(r'^\d{4}-\d\d-\d\d$', d) else r['date']
            n = 0
            with WRITE_LOCK:
                c = connect(DB_PATH)
                try:
                    r = c.execute('SELECT * FROM files WHERE path=?', (r['path'],)).fetchone()      # whose it is now (the reading took a while)
                    if not r:
                        return
                    for it in out.get('items') or []:
                        code = str(it.get('code') or '').upper()
                        if str(it.get('value') or '').strip() == '' or c.execute(
                                'SELECT 1 FROM labs WHERE patient_id=? AND date=? AND code=?', (r['patient_id'], d, code)).fetchone():
                            continue
                        try:
                            save_lab(c, None, {'patient_id': r['patient_id'], 'visit_id': r['visit_id'], 'date': d, 'code': code,
                                               'value': it.get('value'), 'source': 'ocr'})
                            n += 1
                        except ApiError:
                            pass
                    c.execute('UPDATE files SET ocr=? WHERE id=?', ('%s · %d' % (datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), n), r['id']))
                    c.commit()
                finally:
                    c.close()
        except Exception as e:
            errlog.log('api', 'Automatic reading of a result sheet failed (file %s): %s' % (fid, e))
    threading.Thread(target=work, daemon=True).start()


class Raw:
    def __init__(self, data, mime, tag=None):
        self.data, self.mime, self.tag = data, mime, tag


def visit_dict(conn, r):
    v = dict(r)
    v['meds'] = [m['line'] for m in conn.execute('SELECT line FROM visit_meds WHERE visit_id=? ORDER BY seq, id', (v['id'],))]
    return v


def patient_full(conn, pid, user):
    p = conn.execute('SELECT * FROM patients WHERE id=?', (pid,)).fetchone()
    if not p:
        return None
    p = dict(p)
    ph = p.get('past_history') or ''
    if not p.get('referred_by') and (ph.startswith('Referred by: ') or ph.startswith('Came by himself / herself')):
        first, _, rest = ph.partition('\n')      # shown in its place now; saved there by the next tidy-up (move_referrals)
        p['referred_by'] = first[len('Referred by: '):].strip() if first.startswith('Referred by: ') else 'جاء بنفسه'
        p['past_history'] = rest.strip() or None
    p['age'] = age_of(p)
    appts = [dict(r) for r in conn.execute("SELECT * FROM appointments WHERE patient_id=? AND date>=? AND COALESCE(deleted,0)=0 ORDER BY date, time", (pid, today()))]
    if user['role'] != 'doctor':
        basic = {k: p.get(k) for k in ['id', 'name', 'gender', 'birth_year', 'dob', 'phone', 'address', 'occupation', 'marital', 'age', 'doctor', 'referred_by']}
        n = conn.execute('SELECT COUNT(*), MAX(date) FROM visits WHERE patient_id=?', (pid,)).fetchone()
        nf = conn.execute('SELECT COUNT(*) FROM files WHERE patient_id=?', (pid,)).fetchone()[0]
        fam = [{k: f[k] for k in ('id', 'name', 'relation', 'direct', 'link_id', 'phone')} for f in family(conn, pid)]
        wts = [list(r) for r in conn.execute('SELECT date, weight FROM visits WHERE patient_id=? AND weight IS NOT NULL ORDER BY date DESC LIMIT 8', (pid,))]
        tw = conn.execute('SELECT weight FROM appointments WHERE patient_id=? AND date=? AND weight IS NOT NULL AND COALESCE(deleted,0)=0 ORDER BY id DESC', (pid, today())).fetchone()
        return newfeats.sec_patient(conn, pid, {'patient': basic, 'visit_count': n[0], 'last_visit': n[1], 'appointments': appts, 'file_count': nf, 'family': fam,
                                                'weights': wts, 'today_weight': tw[0] if tw else None})
    visits = [visit_dict(conn, r) for r in conn.execute('SELECT * FROM visits WHERE patient_id=? ORDER BY date DESC, id DESC', (pid,))]
    labs = [dict(r) for r in conn.execute('SELECT * FROM labs WHERE patient_id=? ORDER BY date, id', (pid,))]
    files = [dict(r) for r in conn.execute('SELECT id,visit_id,date,name,title,mime,size,created_by,COALESCE(seen,1) seen,kind,findings,conclusion FROM files WHERE patient_id=? ORDER BY date DESC, id DESC', (pid,))]
    return {'patient': p, 'visits': visits, 'labs': labs, 'files': files, 'appointments': appts, 'family': family(conn, pid), 'orders': newfeats.open_orders(conn, pid)}


# ------------------------------------------------------------------ visits
VISIT_TEXT = ['complaint', 'exam', 'diagnosis', 'plan', 'imaging', 'notes', 'onc', 'referral']
VISIT_INT = ['bp_sys', 'bp_dia', 'hr', 'rr', 'spo2']
VISIT_REAL = ['temp', 'weight', 'height', 'rbs', 'price', 'waist']


COUNTED = {}        # visit → its lines / diagnoses already counted in the suggestions (this run of the program)


def remember_once(conn, vid, table, col, value):
    """a medicine or a diagnosis is counted once per visit, however often the visit is saved"""
    value = re.sub(r'\s+', ' ', (value or '')).strip()
    if not value:
        return
    seen = COUNTED.setdefault(vid, set())
    if (table, value) in seen:
        return
    seen.add((table, value))
    while len(COUNTED) > 500:
        COUNTED.pop(next(iter(COUNTED)))
    remember(conn, table, col, value)


def save_meds(conn, vid, lines, final):
    """the medicines of a visit: only what changed is written (every save used to delete all the lines and write them
    again — hundreds of needless changes for the other devices, and the source of repeated lines).
    final: the line is finished (its box was left, or the prescription printed): it joins the suggestions"""
    want = [x for x in (drug_caps(l).strip() for l in (lines or [])) if x]
    have = conn.execute('SELECT id, seq, line FROM visit_meds WHERE visit_id=? ORDER BY seq, id', (vid,)).fetchall()
    before = {r['line'] for r in have}
    newfeats.note_meds(conn, vid, [r['line'] for r in have], want)
    free = list(have)
    slots = [None] * len(want)
    for i, line in enumerate(want):                      # the same text keeps its row
        for r in free:
            if r['line'] == line:
                slots[i] = r
                free.remove(r)
                break
    for i, line in enumerate(want):
        r = slots[i]
        if r is None and free:                           # a line being typed / corrected: its row takes the new text
            r = next((x for x in free if x['seq'] == i), None)
            if r is not None:
                free.remove(r)
        if r is None:
            conn.execute('INSERT INTO visit_meds(visit_id,seq,line) VALUES(?,?,?)', (vid, i, line))
        elif r['line'] != line or r['seq'] != i:
            conn.execute('UPDATE visit_meds SET seq=?, line=? WHERE id=?', (i, line, r['id']))
    for r in free:
        conn.execute('DELETE FROM visit_meds WHERE id=?', (r['id'],))
    if final:
        for line in want:
            remember_once(conn, vid, 'drugs', 'line', line)
    elif final is None:                                  # an older page (it does not say): as before
        for line in want:
            if line not in before:
                remember(conn, 'drugs', 'line', line)


def save_rbs(conn, v, val):
    """random sugar typed in the vitals is also kept in the lab chart — one row, changed in place"""
    rows = conn.execute("SELECT id, value, date FROM labs WHERE visit_id=? AND code='RBS' AND source='vitals' ORDER BY id", (v['id'],)).fetchall()
    twin = val and conn.execute("SELECT 1 FROM labs WHERE patient_id=? AND date=? AND code='RBS' AND value=? AND NOT (COALESCE(visit_id,0)=? AND source='vitals')",
                                (v['patient_id'], v['date'], val, v['id'])).fetchone()      # the same result is in the chart already
    if not val or twin:
        for r in rows:
            conn.execute('DELETE FROM labs WHERE id=?', (r['id'],))
        return
    if not rows:
        conn.execute("INSERT INTO labs(patient_id,visit_id,date,code,value,source) VALUES(?,?,?,?,?,'vitals')",
                     (v['patient_id'], v['id'], v['date'], 'RBS', val))
        return
    if rows[0]['value'] != val or rows[0]['date'] != v['date']:
        conn.execute('UPDATE labs SET value=?, date=? WHERE id=?', (val, v['date'], rows[0]['id']))
    for r in rows[1:]:
        conn.execute('DELETE FROM labs WHERE id=?', (r['id'],))


def touch_patient(conn, pid):
    """the file was used now (the order of the search list): written once in ten minutes, not at every key pressed"""
    conn.execute("UPDATE patients SET updated_at=datetime('now','localtime') WHERE id=? AND "
                 "COALESCE(updated_at,'') < datetime('now','localtime','-10 minutes')", (pid,))


def remember(conn, table, col, value):
    value = (value or '').strip()
    if value:
        conn.execute('INSERT OR IGNORE INTO %s(%s) VALUES(?)' % (table, col), (value,))
        conn.execute('UPDATE %s SET uses=uses+1 WHERE %s=?' % (table, col), (value,))


REQ = threading.local()               # .rn: the mark sent by the page with its numbers (None: a page that knows no marks)
#                                       .born: (table, when it was made) of the row the request is about, as the page knows it


def follow(conn, t, i):
    """the number a row has now, if the sync gave it a new one since the page learned it (opsync.renumber). A page that
    sends no mark: its numbers are at most two minutes old"""
    rn, born = getattr(REQ, 'rn', None), getattr(REQ, 'born', None)
    if born and born[0] == t:
        REQ.born = None                                          # (the first number asked for is the one meant)
    else:
        born = (t, None)
    return opsync.number_now(conn, t, i, rn if rn is not None else int(time.time() * 1000) - 120000, born[1])


def its_visit(conn, b):
    """a request about a patient and a visit: the visit must be his"""
    if b.get('patient_id') and b.get('visit_id'):
        r = conn.execute('SELECT patient_id FROM visits WHERE id=?', (b['visit_id'],)).fetchone()
        if not r or r[0] != b['patient_id']:
            b['visit_id'] = None


def moved(conn, t, ids):
    """{old: new} of these rows, for a page that opened them before their numbers changed"""
    rn = getattr(REQ, 'rn', None)
    if rn is None:
        return {}
    try:
        olds = [r[0] for r in conn.execute('SELECT DISTINCT old FROM renumbered WHERE tbl=? AND n>?', (t, rn))]
    except sqlite3.Error:
        return {}
    ids = set(ids)
    return {o: n for o, n in ((o, opsync.number_now(conn, t, o, rn)) for o in olds) if n in ids and n != o}


def visit_empty(conn, vid):
    """nothing written in the visit: no text, vitals, follow-up, medicines, labs or files"""
    v = conn.execute('SELECT * FROM visits WHERE id=?', (vid,)).fetchone()
    if not v:
        return None
    if any(str(v[k] or '').strip() not in ('', 'null', '[]', '{}') for k in VISIT_TEXT + ['ai_chat', 'ai_plan']) or any(v[k] not in (None, '') for k in VISIT_INT + ['temp', 'weight', 'rbs', 'waist']):
        return False
    if (v['follow_up'] or '').strip():
        return False
    for t in ('visit_meds', 'labs', 'files'):
        if conn.execute('SELECT 1 FROM %s WHERE visit_id=? LIMIT 1' % t, (vid,)).fetchone():
            return False
    return v


def tidy_visit(conn, vid, later=False):
    """leaving an empty visit: it is removed when the patient has another visit that day (opened twice by mistake)
    or when it has no fee — an empty visit with its fee is a real consultation and stays"""
    v = visit_empty(conn, vid)
    if not v or (v['created_at'] or '')[:10] != v['date'] or v['date'] < (today() if not later else (datetime.date.today() - datetime.timedelta(1)).isoformat()):     # only a visit made today
        return False
    twin = conn.execute('SELECT 1 FROM visits WHERE patient_id=? AND date=? AND id<>?', (v['patient_id'], v['date'], vid)).fetchone()
    if not (twin or not (v['price'] or 0)):
        return False
    if handoff.STATE.get('multi') and not later and not conn.execute("SELECT 1 FROM oplog WHERE tbl='visits' AND k=? AND op='i'", (str(vid),)).fetchone():
        # the other devices have it, and somebody may have opened it there to write in it: removed in an hour, if it is still empty
        conn.execute('DELETE FROM to_tidy WHERE visit_id=?', (vid,))
        conn.execute('INSERT INTO to_tidy(visit_id, t) VALUES(?,?)', (vid, int(time.time())))
        return False
    drop_auto_appt(conn, vid)
    conn.execute('DELETE FROM visits WHERE id=?', (vid,))
    return True


def tidy_later():
    """the empty visits left more than an hour ago (tidy_visit)"""
    conn = db()
    try:
        old = int(time.time()) - 3600
        if not handoff.STATE['readonly'] and conn.execute('SELECT 1 FROM to_tidy WHERE t<?', (old,)).fetchone():
            with WRITE_LOCK:
                for r in conn.execute('SELECT visit_id FROM to_tidy WHERE t<?', (old,)).fetchall():
                    tidy_visit(conn, r[0], True)
                conn.execute('DELETE FROM to_tidy WHERE t<?', (old,))
                conn.commit()
    finally:
        conn.close()


def dashboard(conn):
    """the doctor's start page: today's list, new result sheets, overdue follow-ups"""
    t = today()
    st = {}
    for k, n in conn.execute("SELECT COALESCE(status,''), COUNT(*) FROM appointments WHERE date=? AND COALESCE(deleted,0)=0 AND COALESCE(hold,0)=0 GROUP BY 1", (t,)):
        st[k] = n
    newf = [dict(r) for r in conn.execute(
        "SELECT f.patient_id, p.name, COUNT(*) n, MAX(f.date) t FROM files f JOIN patients p ON p.id=f.patient_id "
        "WHERE COALESCE(f.seen,1)=0 GROUP BY f.patient_id ORDER BY t DESC LIMIT 30")]
    # follow-up date passed, no visit since, no appointment from that date on
    over = [dict(r) for r in conn.execute("""
        SELECT v.patient_id, p.name, p.phone, v.follow_up, v.date last_visit, v.diagnosis
        FROM visits v JOIN patients p ON p.id=v.patient_id
        WHERE v.follow_up IS NOT NULL AND v.follow_up<>'' AND v.follow_up < ? AND v.follow_up >= date(?, '-120 days')
          AND v.date = (SELECT MAX(date) FROM visits WHERE patient_id=v.patient_id)
          AND NOT EXISTS (SELECT 1 FROM appointments a WHERE a.patient_id=v.patient_id AND a.date>=v.follow_up AND COALESCE(a.deleted,0)=0 AND COALESCE(a.status,'')<>'noshow')
        ORDER BY v.follow_up DESC LIMIT 100""", (t, t))]
    month = t[:7]
    m = conn.execute("SELECT COUNT(*), COUNT(DISTINCT patient_id), COALESCE(SUM(price),0) FROM visits WHERE substr(date,1,7)=?", (month,)).fetchone()
    return {'orders': newfeats.late_patients(conn) if newfeats.on(conn, 'orders') else None, 'report': newfeats.month_notice(conn),
            'today': st, 'new_files': newf, 'overdue': over, 'month': {'visits': m[0], 'patients': m[1], 'income': m[2]}}


def find_patients(conn, qs):
    """search across all files: text in the visit (diagnosis, complaint, plan…), a medicine, a lab value"""
    txt, drug, lab = (qs.get('text') or '').strip(), (qs.get('drug') or '').strip(), (qs.get('lab') or '').strip()
    op, val = qs.get('op') or '>', num(qs.get('val'))
    d1, d2 = iso(qs.get('from')) or '1900-01-01', iso(qs.get('to')) or '2999-12-31'
    sets, detail = [], {}
    if txt:
        like = '%' + txt + '%'
        ids = {}
        for pid, d, dx in conn.execute("SELECT patient_id, date, COALESCE(diagnosis,'') FROM visits WHERE date BETWEEN ? AND ? AND "
                                       "(diagnosis LIKE ? OR complaint LIKE ? OR plan LIKE ? OR exam LIKE ? OR notes LIKE ?) ORDER BY date",
                                       (d1, d2, like, like, like, like, like)):
            ids[pid] = (d, dx[:80])
        for pid, ch in conn.execute("SELECT id, COALESCE(chronic,'') FROM patients WHERE chronic LIKE ?", (like,)):
            ids.setdefault(pid, ('', 'chronic: ' + ch.replace('\n', ', ')[:80]))
        sets.append(set(ids)); [detail.setdefault(k, []).append(v[1] + (' (' + v[0] + ')' if v[0] else '')) for k, v in ids.items()]
    if drug:
        like = '%' + drug + '%'
        ids = {}
        for pid, d, line in conn.execute("SELECT v.patient_id, v.date, m.line FROM visit_meds m JOIN visits v ON v.id=m.visit_id "
                                         "WHERE m.line LIKE ? AND v.date BETWEEN ? AND ? ORDER BY v.date", (like, d1, d2)):
            ids[pid] = (d, line[:60])
        for pid, lm in conn.execute("SELECT id, COALESCE(long_meds,'') FROM patients WHERE long_meds LIKE ?", (like,)):
            ids.setdefault(pid, ('', 'regular: ' + lm.replace('\n', ', ')[:60]))
        sets.append(set(ids)); [detail.setdefault(k, []).append(v[1] + (' (' + v[0] + ')' if v[0] else '')) for k, v in ids.items()]
    if lab and val is not None and op in ('>', '<', '>=', '<=', '='):
        ids = {}
        for pid, d, v in conn.execute("SELECT patient_id, date, value FROM labs l WHERE code=? AND value IS NOT NULL AND date BETWEEN ? AND ? "
                                      "AND date=(SELECT MAX(date) FROM labs WHERE patient_id=l.patient_id AND code=l.code AND value IS NOT NULL) "
                                      "AND value %s ?" % op, (lab, d1, d2, val)):
            ids[pid] = (d, '%s %s' % (lab, ('%g' % v)))
        sets.append(set(ids)); [detail.setdefault(k, []).append(v[1] + ' (' + v[0] + ')') for k, v in ids.items()]
    if not sets:
        return []
    found = set.intersection(*sets)
    out = []
    for pid in found:
        r = conn.execute('SELECT id, name, phone, birth_year, dob FROM patients WHERE id=?', (pid,)).fetchone()
        if not r:
            continue
        lv = conn.execute('SELECT MAX(date) FROM visits WHERE patient_id=?', (pid,)).fetchone()[0]
        d = dict(r); d['age'] = age_of(d); d['last_visit'] = lv; d['why'] = detail.get(pid, [])[:3]
        out.append(d)
    out.sort(key=lambda x: x['last_visit'] or '', reverse=True)
    return out[:500]


def dup_groups(conn, limit=100):
    """files that look like the same patient: the same name, or the same phone and the same first name"""
    try:
        ign = set(json.loads(meta(conn).get('dup_ignore') or '[]'))
    except ValueError:
        ign = set()
    pairs = {}
    q1 = 'SELECT a.id, b.id FROM patients a JOIN patients b ON b.name_norm=a.name_norm AND b.id>a.id'
    q2 = ("SELECT a.id, b.id FROM patients a JOIN patients b ON b.phone_norm=a.phone_norm AND b.id>a.id "
          "WHERE COALESCE(a.phone_norm,'')<>'' AND substr(a.name_norm,1,instr(a.name_norm||' ',' ')-1)=substr(b.name_norm,1,instr(b.name_norm||' ',' ')-1)")
    for q in (q1, q2):
        for a, b in conn.execute(q):
            if '%d-%d' % (a, b) not in ign:
                pairs[(a, b)] = 1
    # pairs → groups
    parent = {}
    def root(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x
    for a, b in pairs:
        parent[root(b)] = root(a)
    groups = {}
    for a, b in pairs:
        for x in (a, b):
            groups.setdefault(root(x), set()).add(x)
    out = []
    for ids in sorted(groups.values(), key=lambda g: -max(g))[:limit]:
        rows = []
        for i in sorted(ids):
            r = conn.execute('SELECT id,name,birth_year,dob,phone,address,created_at FROM patients WHERE id=?', (i,)).fetchone()
            if not r:
                continue
            d = dict(r)
            d['age'] = age_of(d)
            d['visits'] = conn.execute('SELECT COUNT(*) FROM visits WHERE patient_id=?', (i,)).fetchone()[0]
            d['last_visit'] = conn.execute('SELECT MAX(date) FROM visits WHERE patient_id=?', (i,)).fetchone()[0]
            rows.append(d)
        if len(rows) > 1:
            out.append(rows)
    return out


def save_visit(conn, vid, b):
    if vid is None and b.get('patient_id'):
        a = conn.execute('SELECT weight, bp_sys, bp_dia, rbs FROM appointments WHERE patient_id=? AND date=? AND COALESCE(deleted,0)=0 '
                         'ORDER BY id DESC', (int(b['patient_id']), iso(b.get('date')) or today())).fetchone()
        if a:                                   # what the secretary measured before the visit
            b = dict(b)
            for k in ('weight', 'bp_sys', 'bp_dia', 'rbs'):
                if a[k] is not None and not b.get(k):
                    b[k] = a[k]
    f = {}
    for k in VISIT_TEXT:
        if k in b:
            f[k] = s(b[k])
    for k in VISIT_INT:
        if k in b:
            f[k] = num(b[k], int)
    for k in VISIT_REAL:
        if k in b:
            f[k] = num(b[k])
    for k in ('date', 'follow_up'):
        if k in b:
            f[k] = iso(b[k])
    for k in ('date', 'follow_up'):            # a year half typed (0002-12-25), or the date box emptied while a new date is typed
        if (f.get(k) and f[k] < '1900') or (k == 'date' and vid is not None and k in f and not f[k]):
            f.pop(k)
    if 'fee_type' in b:
        f['fee_type'] = b['fee_type'] if b['fee_type'] in ('review', 'free') else ''
        if f['fee_type'] == 'free':
            f['price'] = 0
    if vid is None:
        pid = int(b['patient_id'])
        price = num(meta(conn).get('visit_price'))
        last_h = conn.execute('SELECT height FROM patients WHERE id=?', (pid,)).fetchone()
        if not last_h:
            raise gone()
        m = meta(conn)
        fee = ''
        rd = num(m.get('review_days'), int) if str(m.get('review_days') or '').strip() else 0
        if rd:      # a visit soon after the last one counts as a review (مراجعة)
            prev = conn.execute('SELECT MAX(date) FROM visits WHERE patient_id=? AND COALESCE(fee_type,\'\')<>\'review\'', (pid,)).fetchone()[0]
            d0 = f.get('date') or today()
            if prev and (datetime.date.fromisoformat(d0) - datetime.date.fromisoformat(prev)).days <= rd:
                fee = 'review'
                price = num(m.get('review_price')) if str(m.get('review_price') or '').strip() else 0
        vid = conn.execute('INSERT INTO visits(patient_id,date,price,height,fee_type,doctor) VALUES(?,?,?,?,?,?)',
                           (pid, f.get('date') or today(), price, last_h[0] if last_h else None, fee, b.get('_doctor') or None)).lastrowid
        if b.get('_doctor'):     # a patient the secretary registered becomes the patient of the first doctor who sees him
            conn.execute("UPDATE patients SET doctor=? WHERE id=? AND COALESCE(doctor,'')=''", (b['_doctor'], pid))
        f.pop('date', None) if not f.get('date') else None
    was = None
    if f:
        cur = conn.execute('SELECT * FROM visits WHERE id=?', (vid,)).fetchone()
        if not cur:
            raise ApiError('This visit no longer exists — reopen the patient', 410)
        was = cur['follow_up']
        ch = {k: x for k, x in f.items() if cur[k] != x}        # the same value saved again changes nothing
        if ch:
            newfeats.note_row(conn, cur['patient_id'], vid, 'visits', cur, ch)
            conn.execute("UPDATE visits SET %s, updated_at=datetime('now','localtime') WHERE id=?" % ', '.join('%s=?' % k for k in ch),
                         list(ch.values()) + [vid])
    v = conn.execute('SELECT * FROM visits WHERE id=?', (vid,)).fetchone()
    if not v:
        raise ApiError('This visit no longer exists — reopen the patient', 410)
    if 'meds' in b:
        save_meds(conn, vid, b.get('meds'), bool(b['commit_meds']) if 'commit_meds' in b else None)
    if b.get('diagnosis') is not None and b.get('commit_dx'):
        for d in (b.get('diagnosis') or '').split('\n'):
            remember_once(conn, vid, 'diagnoses', 'name', d)
    if 'height' in f and f['height']:
        conn.execute('UPDATE patients SET height=? WHERE id=? AND height IS NOT ?', (f['height'], v['patient_id'], f['height']))
    if 'rbs' in f or 'date' in f:
        save_rbs(conn, v, v['rbs'])
    touch_patient(conn, v['patient_id'])
    if 'follow_up' in f:
        auto_appt(conn, vid, was)
    return vid


def auto_of(conn, vid, pid, day):
    """the appointment made from this visit's follow-up date. Made on another device it knows its visit there only: here it
    is found by the patient and the day"""
    ex = conn.execute("SELECT * FROM appointments WHERE visit_id=? AND kind='auto' AND COALESCE(deleted,0)=0", (vid,)).fetchone()
    if not ex and day:
        ex = conn.execute("SELECT * FROM appointments WHERE patient_id=? AND date=? AND kind='auto' AND visit_id IS NULL AND COALESCE(deleted,0)=0",
                          (pid, day)).fetchone()
    return ex


def auto_appt(conn, vid, was=None):
    """The follow-up date of a visit becomes an appointment marked 'auto' for the secretary to confirm by phone."""
    v = conn.execute('SELECT v.id, v.patient_id, v.follow_up, p.name, p.phone FROM visits v JOIN patients p ON p.id=v.patient_id WHERE v.id=?', (vid,)).fetchone()
    if not v:
        return
    ex = auto_of(conn, vid, v['patient_id'], was)
    fu = v['follow_up']
    now = cloudsync.now_ms()
    if not fu or fu < today():
        if ex and not ex['call'] and not ex['status']:
            conn.execute('UPDATE appointments SET deleted=1, updated_at=? WHERE id=?', (now, ex['id']))
        return
    if ex:
        if ex['date'] != fu and not ex['status']:
            conn.execute("UPDATE appointments SET date=?, call='', hold=0, updated_at=? WHERE id=?", (fu, now, ex['id']))
        return
    if conn.execute("SELECT 1 FROM appointments WHERE patient_id=? AND date=? AND COALESCE(deleted,0)=0", (v['patient_id'], fu)).fetchone():
        return          # already booked that day
    seq = conn.execute('SELECT COALESCE(MAX(seq),0)+1 FROM appointments WHERE date=?', (fu,)).fetchone()[0]
    conn.execute('''INSERT INTO appointments(date,seq,patient_id,name,phone,note,status,kind,call,hold,visit_id,created_by,uid,deleted,updated_at)
                    VALUES(?,?,?,?,?,?,'','auto','',0,?,'auto',?,0,?)''', (fu, seq, v['patient_id'], v['name'], v['phone'], 'موعد تلقائي', vid, cloudsync.new_uid(), now))


def drop_auto_appt(conn, vid):
    """the visit is deleted: the appointment made from its follow-up date goes with it (unless the patient was already
    phoned, or it was booked by hand)"""
    v = conn.execute('SELECT patient_id, follow_up FROM visits WHERE id=?', (vid,)).fetchone()
    a = v and auto_of(conn, vid, v['patient_id'], v['follow_up'])
    if a and not a['call'] and not a['status'] and a['date'] >= today():
        conn.execute('UPDATE appointments SET deleted=1, updated_at=? WHERE id=?', (cloudsync.now_ms(), a['id']))


def recall(conn):
    """Waiting list (no date yet) + automatic appointments of the coming week still to be phoned."""
    q = '''SELECT a.*, p.name pname, p.phone pphone, p.birth_year, p.dob FROM appointments a LEFT JOIN patients p ON p.id=a.patient_id
           WHERE COALESCE(a.deleted,0)=0 AND %s ORDER BY a.date, a.id'''
    out = {}
    d7 = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
    for key, where, args in (('hold', 'COALESCE(a.hold,0)=1', ()),
                             ('calls', "a.kind='auto' AND COALESCE(a.hold,0)=0 AND COALESCE(a.call,'') IN ('','noans') AND COALESCE(a.status,'')='' AND a.date BETWEEN ? AND ?", (today(), d7))):
        out[key] = [mrow(dict(r)) for r in conn.execute(q % where, args)]
    return out


def mrow(r):
    """one appointment in the shape used by the phone / online page"""
    if r.get('birth_year') or r.get('dob'):
        r['age'] = age_of(r)
    return {'uid': str(r['id']), 'date': r['date'], 'time': r.get('time') or '', 'seq': r.get('seq'), 'patient_id': r.get('patient_id') or '',
            'name': r.get('pname') or r.get('name') or '', 'phone': r.get('pphone') or r.get('phone') or '', 'note': r.get('note') or '',
            'status': r.get('status') or '', 'age': r['age'] if r.get('age') not in (None, '') else '', 'bp_sys': r.get('bp_sys'), 'bp_dia': r.get('bp_dia'), 'rbs': r.get('rbs'), 'weight': r['weight'] if r.get('weight') is not None else '',
            'kind': r.get('kind') or '', 'call': r.get('call') or '', 'hold': str(r.get('hold') or 0), 'reminded': r.get('reminded') or ''}


def money(conn, d1, d2):
    rows = [dict(r) for r in conn.execute('''SELECT date, COUNT(*) n, SUM(CASE WHEN COALESCE(fee_type,'')='' AND COALESCE(price,0)>0 THEN 1 ELSE 0 END) paid,
            SUM(CASE WHEN fee_type='review' THEN 1 ELSE 0 END) review, SUM(CASE WHEN fee_type='free' OR (COALESCE(fee_type,'')='' AND COALESCE(price,0)=0) THEN 1 ELSE 0 END) free,
            SUM(COALESCE(price,0)) total FROM visits WHERE COALESCE(legacy,0)=0 AND date BETWEEN ? AND ? GROUP BY date ORDER BY date''', (d1, d2))]
    months = [dict(r) for r in conn.execute('''SELECT substr(date,1,7) m, COUNT(*) n, SUM(COALESCE(price,0)) total,
            SUM(CASE WHEN fee_type='review' THEN 1 ELSE 0 END) review FROM visits WHERE COALESCE(legacy,0)=0 AND date >= ? GROUP BY m ORDER BY m''',
            ((datetime.date.today().replace(day=1) - datetime.timedelta(days=330)).replace(day=1).isoformat(),))]
    return {'days': rows, 'months': months}


# ------------------------------------------------------------------ labs
def save_lab(conn, lid, b):
    f = {}
    if 'date' in b:
        f['date'] = iso(b['date']) or today()
    if 'code' in b:
        f['code'] = (b['code'] or '').strip().upper()
        if not conn.execute('SELECT 1 FROM lab_tests WHERE code=?', (f['code'],)).fetchone():
            raise ApiError('Unknown test: ' + f['code'])
    if 'value' in b:
        raw = str(b['value'] or '').strip()
        try:
            f['value'], f['text'] = num(raw), None
        except ApiError:
            f['value'], f['text'] = None, raw
    if lid is not None and not conn.execute('SELECT 1 FROM labs WHERE id=?', (lid,)).fetchone():
        raise gone('result')
    if lid is None:
        pid = int(b['patient_id'])
        lid = conn.execute("INSERT INTO labs(patient_id,visit_id,date,code,source) VALUES(?,?,?,?,?)",
                           (pid, b.get('visit_id') or None, f.get('date') or today(), f.get('code'), b.get('source') or 'manual')).lastrowid
    elif 'value' in b:
        newfeats.note_lab(conn, lid, f['value'] if f['value'] is not None else f['text'])
    if f:
        conn.execute('UPDATE labs SET %s WHERE id=?' % ', '.join('%s=?' % k for k in f), list(f.values()) + [lid])
    return lid


# ------------------------------------------------------------------ appointments
APPT_FIELDS = ['date', 'time', 'patient_id', 'name', 'phone', 'age', 'note', 'status', 'seq', 'weight', 'kind', 'call', 'hold', 'reminded', 'bp_sys', 'bp_dia', 'rbs']


def appts(conn, date):
    rows = conn.execute('''SELECT a.*, p.name pname, p.phone pphone, p.birth_year, p.dob,
                             (SELECT COUNT(*) FROM visits v WHERE v.patient_id=a.patient_id) nvisits,
                             (SELECT COUNT(*) FROM files f WHERE f.patient_id=a.patient_id AND COALESCE(f.seen,1)=0) new_files
                           FROM appointments a LEFT JOIN patients p ON p.id=a.patient_id
                           WHERE a.date=? AND COALESCE(a.deleted,0)=0 AND COALESCE(a.hold,0)=0 ORDER BY COALESCE(a.seq, 9999), COALESCE(NULLIF(a.time,''),'99:99'), a.id''', (date,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d['patient_id']:
            d['age'] = age_of(d) if (d.get('dob') or d.get('birth_year')) else d['age']
        out.append(d)
    times = newfeats.times_of(conn, date)
    for d in out:
        if d['uid'] in times:
            d['times'] = times[d['uid']]
    return out


def save_appt(conn, aid, b, user):
    f = {}
    for k in APPT_FIELDS:
        if k in b:
            v = b[k]
            if k in ('patient_id', 'seq', 'reminded'):
                v = int(v) if v not in (None, '', 0, '0') else None
            elif k == 'hold':
                v = 1 if str(v) in ('1', 'true', 'True') else 0
            elif k == 'call':
                v = v if v in ('yes', 'no', 'noans') else ''
            elif k == 'kind':
                v = 'auto' if v == 'auto' else ''
            elif k == 'date':
                v = iso(v)
            elif k == 'weight':
                v = num(v)
                if v is not None and not 2 <= v <= 300:
                    raise ApiError('Weight must be between 2 and 300 kg')
            elif k in ('bp_sys', 'bp_dia'):
                v = num(v)
                if v is not None and not 30 <= v <= 300:
                    raise ApiError('Blood pressure must be between 30 and 300')
                v = int(v) if v is not None else None
            elif k == 'rbs':
                v = num(v)
                if v is not None and not 10 <= v <= 1000:
                    raise ApiError('Blood sugar must be between 10 and 1000 mg/dL')
            else:
                v = s(v)
            f[k] = v
    cur = conn.execute('SELECT * FROM appointments WHERE id=?', (aid,)).fetchone() if aid is not None else None
    if aid is not None and not cur:
        raise gone('appointment')
    old_w = cur['weight'] if cur and 'weight' in f else None
    d0 = f.get('date') or (cur['date'] if cur else today())
    pid0 = f['patient_id'] if 'patient_id' in f else (cur['patient_id'] if cur else None)
    nm0 = f['name'] if 'name' in f else (cur['name'] if cur else '')
    hold0 = f['hold'] if 'hold' in f else (cur['hold'] if cur else 0)
    if not hold0 and not f.get('deleted') and (aid is None or {'date', 'patient_id', 'name', 'hold'} & set(f)):
        dup = cloudsync.dup_of(conn, d0, pid0, nm0, exclude=aid)
        if dup:
            raise ApiError('This patient already has an appointment on %s (%s). One appointment per patient per day.'
                           % (d0, (dup['time'] or 'no time')))
    if f.get('patient_id') and not conn.execute('SELECT 1 FROM patients WHERE id=?', (f['patient_id'],)).fetchone():
        raise gone('patient')
    if aid is None:
        d = f.get('date') or today()
        seq = conn.execute('SELECT COALESCE(MAX(seq),0)+1 FROM appointments WHERE date=?', (d,)).fetchone()[0]
        aid = conn.execute('INSERT INTO appointments(date,seq,created_by,uid,deleted) VALUES(?,?,?,?,0)', (d, seq, user['name'], cloudsync.new_uid())).lastrowid
        f.pop('date', None)
        f.pop('seq', None)
    if 'patient_id' in f:
        f['wait_pid'] = None
    f['updated_at'] = cloudsync.now_ms()        # every change is stamped for the online sync
    if f:
        conn.execute('UPDATE appointments SET %s WHERE id=?' % ', '.join('%s=?' % k for k in f), list(f.values()) + [aid])
    if 'status' in f:
        a = conn.execute('SELECT uid, date FROM appointments WHERE id=?', (aid,)).fetchone()
        newfeats.note_status(conn, a['uid'], a['date'], (cur['status'] or '') if cur else '', f['status'] or '')
    if f.get('weight') or 'patient_id' in f:
        weight_to_visit(conn, aid, old_w)
    if {'bp_sys', 'bp_dia', 'rbs', 'patient_id'} & set(f):
        vitals_to_visit(conn, aid)
    return aid


def vitals_to_visit(conn, aid):
    """blood pressure and sugar taken by the secretary go into that day's visit, where the doctor has not typed them"""
    a = conn.execute('SELECT patient_id, date, bp_sys, bp_dia, rbs FROM appointments WHERE id=?', (aid,)).fetchone()
    if not a or not a['patient_id']:
        return
    for k in ('bp_sys', 'bp_dia', 'rbs'):
        if a[k] is not None:
            conn.execute('UPDATE visits SET %s=? WHERE patient_id=? AND date=? AND %s IS NULL' % (k, k), (a[k], a['patient_id'], a['date']))


def weight_to_visit(conn, aid, old_w=None):
    """Weight taken by the secretary goes into that day's visit — unless the doctor typed a different one there."""
    a = conn.execute('SELECT patient_id, date, weight FROM appointments WHERE id=?', (aid,)).fetchone()
    if a and a['patient_id'] and a['weight']:
        conn.execute('UPDATE visits SET weight=? WHERE patient_id=? AND date=? AND (weight IS NULL OR weight=?)',
                     (a['weight'], a['patient_id'], a['date'], old_w if old_w is not None else a['weight']))


# ------------------------------------------------------------------ family links (same idea as the dental program)
FAM_INV = {'Father': ('Son', 'Daughter'), 'Mother': ('Son', 'Daughter'), 'Son': ('Father', 'Mother'), 'Daughter': ('Father', 'Mother'),
           'Husband': ('Wife', 'Wife'), 'Wife': ('Husband', 'Husband'), 'Brother': ('Brother', 'Sister'), 'Sister': ('Brother', 'Sister'),
           'Grandfather': ('Grandson', 'Granddaughter'), 'Grandmother': ('Grandson', 'Granddaughter'), 'Grandson': ('Grandfather', 'Grandmother'),
           'Granddaughter': ('Grandfather', 'Grandmother'), 'Uncle': ('Nephew', 'Niece'), 'Aunt': ('Nephew', 'Niece'), 'Nephew': ('Uncle', 'Aunt'),
           'Niece': ('Uncle', 'Aunt'), 'Cousin': ('Cousin', 'Cousin')}


def family(conn, pid):
    """Everyone linked to the patient, directly or through another member, with the relation as seen from this patient."""
    seen, queue = {pid}, [pid]
    while queue:
        cur = queue.pop()
        for l in conn.execute('SELECT a_id, b_id FROM links WHERE a_id=? OR b_id=?', (cur, cur)):
            o = l['b_id'] if l['a_id'] == cur else l['a_id']
            if o not in seen:
                seen.add(o)
                queue.append(o)
    seen.discard(pid)
    out = []
    for o in seen:
        p = conn.execute('SELECT id, name, gender, birth_year, phone, chronic FROM patients WHERE id=?', (o,)).fetchone()
        if not p:
            continue
        d = dict(p)
        rel = conn.execute('SELECT id, relation, a_id FROM links WHERE (a_id=? AND b_id=?) OR (a_id=? AND b_id=?)', (o, pid, pid, o)).fetchone()
        d['link_id'] = rel['id'] if rel else None
        d['direct'] = bool(rel)
        if not rel:
            d['relation'] = 'Family'
        elif rel['a_id'] == o:        # stored as "o is <relation> of pid"
            d['relation'] = rel['relation'] or 'Linked'
        else:                         # stored from the other side: turn it round, using the gender of o
            inv = FAM_INV.get(rel['relation'] or '')
            d['relation'] = (inv[1] if p['gender'] == 'F' else inv[0]) if inv else ('↔ ' + rel['relation'] if rel['relation'] else 'Linked')
        out.append(d)
    out.sort(key=lambda x: (not x['direct'], x['name']))
    return out


def family_suggest(conn, pid):
    """Unlinked patients sharing the phone number."""
    p = conn.execute('SELECT phone FROM patients WHERE id=?', (pid,)).fetchone()
    ph = re.sub(r'\D', '', (p['phone'] or '') if p else '')[-10:]
    if len(ph) < 9:
        return []
    linked = {f['id'] for f in family(conn, pid)} | {pid}
    out = []
    for r in conn.execute('SELECT id, name, phone FROM patients WHERE phone LIKE ?', ('%' + ph[-7:] + '%',)):
        if r['id'] not in linked and re.sub(r'\D', '', r['phone'] or '')[-10:] == ph:
            out.append({'id': r['id'], 'name': r['name'], 'why': 'same phone'})
    return out[:5]


def day_list(conn, date_from, date_to):
    rows = [dict(r) for r in conn.execute('''SELECT v.id, v.date, v.diagnosis, v.price, p.id patient_id, p.name
        FROM visits v JOIN patients p ON p.id=v.patient_id WHERE v.date BETWEEN ? AND ? ORDER BY v.date DESC, v.id DESC''', (date_from, date_to))]
    return {'rows': rows, 'count': len(rows)}


# ------------------------------------------------------------------ lists / settings
def lists(conn, user):
    out = {'meta': meta(conn), 'user': user}
    out['meta']['ai_has_claude'] = '1' if out['meta'].get('ai_key') else ''
    out['meta']['ai_has_openai'] = '1' if out['meta'].get('ai_key_openai') else ''
    out['meta']['ai_has_key'] = '1' if (out['meta']['ai_has_claude'] or out['meta']['ai_has_openai']) else ''
    for k in SECRET_META:
        out['meta'].pop(k, None)
    # Dr. Zakaria's own sheet (qualifications, registration number, name in the logo) is the built-in one for his clinic only
    out['meta']['hdr_own'] = '1' if (CFG.get('clinic_code') or ('zak' if not cloudsync.is_sb(CFG.get('sync_url') or '') else '')) == 'zak' else ''
    out['occupations'] = vocab(conn, 'occupation')
    out['referrers'] = [r[0] for r in conn.execute("SELECT referred_by FROM patients WHERE COALESCE(referred_by,'')<>'' GROUP BY referred_by ORDER BY COUNT(*) DESC LIMIT 300")]
    out['areas'] = vocab(conn, 'area')
    if user['role'] == 'doctor':
        out['lab_tests'] = [dict(r) for r in conn.execute('SELECT * FROM lab_tests ORDER BY seq, code')]
        out['drugs'] = [r[0] for r in conn.execute('SELECT line FROM drugs ORDER BY uses DESC, line')]
        out['diagnoses'] = [r[0] for r in conn.execute('SELECT name FROM diagnoses ORDER BY uses DESC, name')]
        out['templates'] = [dict(r, lines=json.loads(r['lines'] or '[]')) for r in conn.execute('SELECT * FROM rx_templates ORDER BY name')]
        out['labreq'] = vocab(conn, 'labreq')
        out['news'] = max([x.get('rel') or '' for x in newfeats.FEATS.values() if newfeats.here(x)] or [''])
        out['users'] = [dict(id=r['id'], name=r['name'], role=r['role'], active=r['active']) for r in conn.execute('SELECT * FROM users ORDER BY role, name')]
    return out


META_KEYS = ['clinic_name', 'doctor_name', 'doctor_degree', 'clinic_address', 'clinic_phone', 'visit_price',
             'work_from', 'work_to', 'review_days', 'review_price', 'labreq_seeded', 'rx_layout_pre', 'rx_layout_plain', 'ai_key', 'ai_model', 'ai_model_ocr', 'ai_model_sum', 'ai_model_plan', 'ai_model_ref', 'ai_model_rep', 'ai_model_echo', 'ai_model_lab', 'ai_prompt_ocr', 'ai_prompt_sum', 'ai_prompt_plan', 'ai_prompt_ref', 'ai_prompt_rep', 'ai_prompt_echo', 'ai_prompt_lab', 'ai_model_chat', 'ai_prompt_chat', 'ai_key_openai', 'ai_model_stt', 'ai_model_scribe', 'ai_prompt_scribe', 'scribe_mode', 'scribe_vocab', 'theme', 'wa_template', 'hdr_title', 'hdr_name', 'hdr_degree_en', 'hdr_lines', 'hdr_reg', 'hdr_phones', 'hdr_address',
             'rx_header', 'rx_line_mm', 'rx_top_mm', 'rx_bottom_mm', 'rx_side_mm', 'rx_off_x', 'rx_off_y', 'rx_font_pt', 'moved_to', 'img_max_kb', 'img_max_px',
             'hdr_logo', 'lab_suggest', 'labs_removed', 'dup_ignore']
META_KEYS += [k for k in newfeats.META if k not in META_KEYS]                 # the switches of «What's new» and what belongs to them
SECRET_META = ('ai_key', 'ai_key_openai', 'sync_token', 'moved_to')          # never sent to a page
PUT_META = [k for k in META_KEYS if k not in ('moved_to', 'labs_removed', 'dup_ignore')]       # what the settings page may write


# ------------------------------------------------------------------ auth
SESS_DAYS = 30


def user_from_token(conn, token):
    if not token:
        return None
    r = conn.execute('''SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND u.active=1''', (token,)).fetchone()
    return dict(id=r['id'], name=r['name'], role=r['role']) if r else None


# ------------------------------------------------------------------ HTTP
STATIC = os.path.join(HERE, 'static')
STATIC_CACHE = {}
MIME = {'.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8',
        '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.png': 'image/png', '.woff2': 'font/woff2', '.jpg': 'image/jpeg'}
class TimedLock:
    """the write lock, remembering since when and by which thread it is held (to find what makes the program freeze)"""
    def __init__(self):
        self._l, self.since, self.owner = threading.Lock(), 0.0, ''

    def acquire(self, blocking=True, timeout=-1):
        ok = self._l.acquire(blocking, timeout)
        if ok:
            self.since, self.owner = time.time(), threading.current_thread().name
        return ok

    def release(self):
        self.since, self.owner = 0.0, ''
        self._l.release()

    def locked(self):
        return self._l.locked()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *a):
        self.release()


WRITE_LOCK = TimedLock()


def thread_stacks():
    import traceback as tb
    names = {t.ident: t.name for t in threading.enumerate()}
    return '\n'.join('--- %s\n%s' % (names.get(i, i), ''.join(tb.format_stack(f))) for i, f in sys._current_frames().items())


def phone_restart():
    """the phone app: the program runs inside it — start the app again (Android opens it after a moment)"""
    from java import jclass, cast
    Bridge = jclass('iq.zak.clinic.Bridge')
    try:
        Bridge.restart()                        # the app knows how to open itself again (apps built since 24/12/2026)
        return
    except Exception:
        pass
    act = Bridge.INSTANCE.getActivity().get()
    Intent, PI, Sys = jclass('android.content.Intent'), jclass('android.app.PendingIntent'), jclass('java.lang.System')
    i = act.getPackageManager().getLaunchIntentForPackage(act.getPackageName())
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK)
    pi = PI.getActivity(act, 7, i, PI.FLAG_IMMUTABLE | PI.FLAG_CANCEL_CURRENT)
    am = cast(jclass('android.app.AlarmManager'), act.getSystemService('alarm'))
    am.set(1, Sys.currentTimeMillis() + 900, pi)       # RTC
    Bridge.quit()


PERF = {}


def perf_note(method, path, dt):
    """slow answers (over 0.3 s) counted per address in data/logs/slow.json: count, average, worst"""
    import re as _re
    key = method + ' ' + _re.sub(r'/\d+', '/N', path)
    p = PERF.setdefault(key, [0, 0.0, 0.0])
    p[0] += 1
    p[1] += dt
    p[2] = max(p[2], dt)
    if time.time() - PERF.get('_t', [0])[0] > 300:      # written every 5 minutes at most
        PERF['_t'] = [time.time()]
        try:
            rows = sorted(((k, v[0], round(v[1] / v[0], 2), round(v[2], 2)) for k, v in PERF.items() if k != '_t'), key=lambda r: -r[1] * r[2])
            with open(os.path.join(ROOT, 'data', 'logs', 'slow.json'), 'w', encoding='utf-8') as f:
                json.dump([{'url': r[0], 'times': r[1], 'avg_s': r[2], 'worst_s': r[3]} for r in rows], f, ensure_ascii=False, indent=1)
        except Exception:
            pass


def self_restart(why):
    """start the program again (a new window on Windows) and end this one — the browser page reconnects by itself"""
    errlog.log('freeze', 'Restarting by itself: ' + why)
    args = [a for a in sys.argv if a != '--no-browser'] + ['--no-browser']
    try:
        sys.stdout.flush()
        if os.name == 'nt':
            import subprocess
            subprocess.Popen([sys.executable] + args, cwd=os.getcwd(), creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))
            os._exit(0)
        os.execv(sys.executable, [sys.executable] + args)
    except Exception as e:
        errlog.log('freeze', 'Restart failed: %s' % e)


def watchdog(port):
    """every 15 s: does the program still answer, and is the write lock free? A freeze is written to the error log with
    what every part of the program was doing; a long freeze restarts the program (at most once in 30 minutes)."""
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    fails, logged = 0, 0.0
    mark = os.path.join(os.path.dirname(DB_PATH), 'last_freeze_restart')
    time.sleep(60)
    while True:
        time.sleep(15)
        try:
            opener.open('http://127.0.0.1:%d/api/version' % port, timeout=20).read()
            fails = 0
        except Exception:
            fails += 1
        held = time.time() - WRITE_LOCK.since if WRITE_LOCK.since else 0
        if held < 90 and fails < 2:
            continue
        why = 'no answer %d times, write lock held %d s by %s' % (fails, held, WRITE_LOCK.owner or '-')
        if time.time() - logged > 600:
            logged = time.time()
            errlog.log('freeze', 'The program stopped answering (%s)' % why, thread_stacks())
        if (held > 180 or fails >= 4) and not os.environ.get('ANDROID_DATA'):
            try:
                last = os.path.getmtime(mark)
            except OSError:
                last = 0
            if time.time() - last > 1800:
                try:
                    open(mark, 'w').close()
                except OSError:
                    pass
                self_restart(why)
LOGIN_FAILS = {}


def pin_taken(conn, pin, except_id=None):
    for row in conn.execute('SELECT id, pin FROM users WHERE pin IS NOT NULL'):
        if row['id'] != except_id and check_pin(row['pin'], str(pin)):
            return True
    return False


PUBLIC = {('POST', 'clienterror'), ('GET', 'me'), ('GET', 'users'), ('POST', 'login'), ('POST', 'setup'), ('POST', 'logout'), ('GET', 'hello'), ('GET', 'peer_file')}
SECRETARY = {('POST', 'weight'), ('GET', 'daycounts'), ('GET', 'recall'), ('GET', 'mboot'), ('GET', 'mday'), ('GET', 'search'), ('GET', 'patient'), ('GET', 'similar'), ('GET', 'appts'), ('GET', 'lists'),
             ('POST', 'patient'), ('PUT', 'patient'), ('GET', 'family_suggest'), ('POST', 'link'), ('DELETE', 'link'), ('POST', 'appt'), ('PUT', 'appt'), ('DELETE', 'appt'), ('PUT', 'my_pin'), ('POST', 'file'), ('GET', 'pc'), ('POST', 'update_now'), ('POST', 'update_check'), ('POST', 'shutdown')}


class Handler(BaseHTTPRequestHandler):
    server_version = 'Clinic/1.0'

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8', cookie=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, default=str).encode('utf-8')
        enc = None
        if len(body) > 4096 and ctype.startswith('application/json') and self._gzip_ok():
            import gzip as _gz
            body, enc = _gz.compress(body, 5), 'gzip'
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if getattr(self, '_rn', None) is not None:         # with the data: the mark of the newest change of numbers (follow)
            self.send_header('X-Rn', str(self._rn))
        if enc:
            self.send_header('Content-Encoding', enc)
        if cookie is not None:
            self.send_header('Set-Cookie', 'zk=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d' % (cookie, SESS_DAYS * 86400 if cookie else 0))
        self.end_headers()
        self.wfile.write(body)

    def _token(self):
        if self.headers.get('X-ZK-Token'):                 # the clinic's phone app (no cookies)
            return self.headers.get('X-ZK-Token')
        for part in (self.headers.get('Cookie') or '').split(';'):
            k, _, v = part.strip().partition('=')
            if k == 'zk':
                return v
        return None

    def _body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return json.loads(self.rfile.read(n).decode('utf-8')) if n else {}

    def do_GET(self):
        self._route('GET')

    def do_POST(self):
        self._route('POST')

    def do_PUT(self):
        self._route('PUT')

    def do_DELETE(self):
        self._route('DELETE')

    def _route(self, method):
        t0 = time.time()
        if self.path.startswith('/api/') and not self.path.startswith(('/api/version', '/api/peer_file', '/api/hello', '/api/pulse')):
            handoff.ui_used()
        try:
            return self._route2(method)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True        # the page was closed or moved on before its answer: nothing is wrong
        finally:
            dt = time.time() - t0
            if dt > 0.3 and '/api/ai_' not in self.path:        # every slow answer, for finding what to speed up next
                perf_note(method, self.path.split('?')[0], dt)
            if dt > 4 and '/api/ai_' not in self.path and '/api/restore' not in self.path:     # slow answers: what makes the program "freeze"
                errlog.log('slow', '%s %s took %.1f s' % (method, self.path.split('?')[0], dt), 'write lock held by: %s' % (WRITE_LOCK.owner or 'nobody'))

    def _route2(self, method):
        u = urlparse(self.path)
        qs = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == '/api/version':        # program version for the top bar (no sign-in needed)
            return self._send(200, updater.version_info(HERE))
        if u.path == '/api/pulse':          # a number that grows with everything new here: the open pages look at it every second
            return self._send(200, {'n': bell.STATE['n'], 'line': bell.STATE['line'], 'on': bell.STATE['on']})
        if not u.path.startswith('/api/'):
            return self._static(u.path)
        parts = [p for p in u.path[5:].split('/') if p]
        p0 = parts[0] if parts else ''
        self._cookie = self._rn = None
        try:
            body = self._body() if method != 'GET' else {}
            conn = db()
            try:
                rn = self.headers.get('X-Rn') or qs.get('rn') or ''
                REQ.rn = int(rn) if rn.isdigit() else None
                born = (self.headers.get('X-Born') or '').split(' ', 1)
                REQ.born = tuple(born) if len(born) == 2 and born[1] else None
                self._rn = opsync.last_renumbering(conn)           # (read before the data)
                user = REQ.user = user_from_token(conn, self._token())
                if (method, p0) not in PUBLIC:
                    if not user:
                        raise ApiError('Please sign in', 401)
                    if user['role'] != 'doctor':
                        if not newfeats.sec_may(conn, method, p0, (method, p0) in SECRETARY):
                            raise ApiError('Doctor only', 403)
                        newfeats.sec_body(conn, method, p0, body)
                if p0 == 'hello' and method == 'GET':             # the phone app looking for the clinic PC on the Wi-Fi
                    r0 = conn.execute("SELECT v FROM meta WHERE k='clinic_name'").fetchone()
                    return self._send(200, {'app': 'zakclinic', 'clinic': (r0[0] if r0 else '') or '', 'pc': socket.gethostname()})
                if p0 == 'clienterror' and method == 'POST':      # an error in the browser
                    errlog.log('browser', str(body.get('msg') or '')[:300], '%s\n%s\n%s' % (body.get('where') or '', body.get('stack') or '', (user or {}).get('name') or ''))
                    return self._send(200, {'ok': True})
                if p0 == 'errors' and method == 'GET':
                    return self._send(200, {'pc': errlog.PC, 'ver': errlog.VER, 'rows': errlog.recent(int(qs.get('n') or 300)),
                                            'state': {k: (v or {}).get('error') for k, v in (('sync', cloudsync.STATE), ('handoff', handoff.STATE), ('update', updater.STATE), ('backup', BACKUP_STATE))}})
                if handoff.STATE['readonly'] and method != 'GET' and p0 not in ('login', 'logout', 'shutdown') and p0 not in ('ai_ocr', 'ai_sheet', 'ai_report', 'ai_summary', 'ai_test', 'ai_plan', 'ai_doc', 'ai_chat', 'ai_chat_apply', 'ai_stt', 'ai_scribe', 'ai_usage', 'relink'):
                    raise ApiError('البرنامج انتقل إلى الحاسبة %s — هذه الحاسبة للقراءة فقط. أعد تشغيل البرنامج هنا لاستلامه. '
                                   '(The program moved to another PC — read-only here.)' % (handoff.STATE.get('other') or 'الأخرى'), 423)
                if p0 == 'shutdown' and method == 'POST':
                    # Close button: the program closes only after the last data is on Google Drive
                    # (or when the user chooses "close anyway" after a failed upload)
                    ok, err = handoff.final_push() if handoff.STATE['enabled'] else (True, None)
                    if not ok and not body.get('force'):
                        errlog.log('handoff', 'Close: last upload failed — ' + str(err))
                        res = {'ok': False, 'uploaded': False, 'error': err}
                    else:
                        threading.Thread(target=_close_later, args=(0.3 if ok else 10,), daemon=True).start()   # uploaded: closes at once
                        res = {'ok': True, 'uploaded': ok, 'handoff': handoff.STATE['enabled']}
                elif p0 == 'update_check' and method == 'POST':    # click on the version (top left): look on GitHub now
                    try:
                        updater.check()
                        updater.STATE['error'] = None
                    except Exception as e:
                        updater.STATE['error'] = str(e)
                    res = {'ok': True, 'ready': bool(updater.STATE.get('staged')), 'error': updater.STATE.get('error')}
                elif p0 == 'update_now' and method == 'POST':      # the blinking «update» button: use the new version now
                    if not updater.STATE.get('staged'):
                        raise ApiError('No update is waiting')
                    phone = 'ANDROID_ROOT' in os.environ
                    if phone:
                        try:
                            from java import jclass  # noqa: F401  (only inside the phone app)
                        except Exception:
                            raise ApiError('أغلق التطبيق وافتحه لاستعمال النسخة الجديدة')

                    def _upd():
                        if handoff.STATE.get('multi') and not handoff.NET['fails']:
                            # the last changes to the server first — ten seconds at most: they are kept on this device anyway
                            def last():
                                try:
                                    handoff.sync_round(wait=5)
                                except Exception as e:
                                    errlog.log('update', 'before update: %s' % e)
                            t = threading.Thread(target=last, daemon=True)
                            t.start()
                            t.join(10)
                        time.sleep(0.5)
                        errlog.log('update', 'Update button: restarting')
                        got = WRITE_LOCK.acquire(timeout=10)          # not in the middle of a save
                        try:
                            if phone:
                                phone_restart()
                                time.sleep(20)                        # (the app ends during this)
                            else:
                                self_restart('update button')
                        except Exception as e:
                            errlog.log('update', 'restart: %s' % e)
                        if got:                                       # still here: the program goes on as it is
                            WRITE_LOCK.release()
                    threading.Thread(target=_upd, daemon=True).start()
                    res = {'ok': True}
                elif p0 == 'diag_now' and method == 'POST':
                    import diag
                    try:
                        res = {'ok': True, 'rows': diag.send_once(connect, DB_PATH, WRITE_LOCK)}
                    except Exception as e:
                        raise ApiError('Not sent: %s' % e)
                elif p0 in ('restore', 'move_server', 'ai_ocr', 'ai_sheet', 'ai_report', 'ai_summary', 'ai_test', 'ai_plan', 'ai_doc', 'ai_chat', 'ai_chat_apply', 'ai_stt', 'ai_scribe', 'ai_usage', 'relink', 'backup2', 'ai_home', 'backup_test') and method == 'POST':
                    res = self._special(conn, p0, body, user)
                elif method == 'GET':
                    res = self._get(conn, parts, qs, user)
                    if user and user['role'] != 'doctor' and p0 not in ('me', 'lists', 'file'):
                        res = newfeats.sec_hide(conn, res)
                else:
                    if not WRITE_LOCK.acquire(timeout=20):       # the page keeps what was typed and sends it again
                        errlog.log('slow', '%s /api/%s waited 20 s to save' % (method, p0), 'held for %d s by %s\n%s' % (
                            time.time() - (WRITE_LOCK.since or time.time()), WRITE_LOCK.owner or '-', thread_stacks()))
                        raise ApiError('The program is busy for a moment — it is saved as soon as it is free', 503)
                    try:
                        conn.execute('BEGIN IMMEDIATE')
                        try:
                            res = self._write(conn, method, parts, body, user)
                            conn.commit()
                        except Exception:
                            conn.rollback()
                            raise
                    finally:
                        WRITE_LOCK.release()
                    if p0 not in ('login', 'logout'):
                        handoff.wake()             # to the other devices now, not at the next round
                        if p0 in ('appt', 'appt_order', 'weight', 'visit', 'patient', 'merge', 'sync_now'):
                            cloudsync.wake()
            finally:
                conn.close()
            if res is None:
                return self._send(404, {'error': 'Not found'})
            if isinstance(res, Raw):
                return self._raw(res)
            self._send(200, res, cookie=self._cookie)
        except ApiError as e:
            if (e.code >= 500 and e.code != 503) or p0.startswith('ai_'):
                errlog.log('api', '%s /api/%s → %s' % (method, '/'.join(parts), e))
            self._send(e.code, {'error': str(e)})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            raise
        except sqlite3.IntegrityError as e:                  # the patient or visit it belongs to is not here any more
            errlog.log('server', '%s /api/%s → %s' % (method, '/'.join(parts), e), traceback.format_exc())
            self._send(410, {'error': str(gone('file') if 'FOREIGN' in str(e) else ApiError('Not saved: %s' % e))})
        except sqlite3.OperationalError as e:
            if 'locked' not in str(e) and 'busy' not in str(e):
                errlog.log('server', '%s /api/%s → %s' % (method, '/'.join(parts), e), traceback.format_exc())
                return self._send(500, {'error': 'Server error: %s' % e})
            self._send(503, {'error': 'The program is busy for a moment — it is saved as soon as it is free'})
        except Exception as e:
            traceback.print_exc()
            errlog.log('server', '%s /api/%s → %s: %s' % (method, '/'.join(parts), type(e).__name__, e), traceback.format_exc())
            self._send(500, {'error': 'Server error: %s' % e})

    def _raw(self, res):
        """a picture / PDF. The browser keeps it and asks «changed?» the next time (the mark is the file's own name, not its
        number: a number can pass to another file)"""
        tag = '"%s"' % res.tag if res.tag else None
        if tag and self.headers.get('If-None-Match') == tag:
            self.send_response(304)
            self.send_header('ETag', tag)
            self.send_header('Cache-Control', 'private, no-cache')
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', res.mime)
        self.send_header('Content-Length', str(len(res.data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        if tag:
            self.send_header('ETag', tag)
        self.send_header('Cache-Control', 'private, no-cache' if tag else 'no-store')
        self.end_headers()
        self.wfile.write(res.data)

    # ---------------------------------------------------------------- long jobs (no write lock held)
    def _special(self, conn, p0, b, user):
        for k, t in (('patient_id', 'patients'), ('visit_id', 'visits'), ('file_id', 'files')):
            if str(b.get(k) or '').isdigit():              # a page opened before the sync gave the row its number
                b[k] = follow(conn, t, int(b[k]))
        its_visit(conn, b)
        if p0 == 'backup2':       # the second backup folder (a USB flash drive): set it and copy now
            path = (b.get('path') or '').strip()
            if path and not os.path.isdir(path):
                raise ApiError('Folder not found: %s — plug the flash drive in, or check the letter (e.g. E:\\)' % path)
            CFG['backup_dir2'] = path
            c = read_json(CONFIG_PATH, {}) or {}
            c['backup_dir2'] = path
            write_json(CONFIG_PATH, c, indent=2)
            if path:
                do_backup('usb')
            return {'ok': True, 'usb': usb_state()}
        if p0 == 'backup_test':   # the rehearsal of a restore, now
            return newfeats.backup_test()
        m = meta(conn)
        features.set_keys(m)                     # Claude and / or OpenAI: each task goes to the key of its model
        features.CTX.task = {'ai_ocr': 'ocr', 'ai_home': 'ocr', 'ai_report': 'ocr', 'ai_sheet': 'ocr', 'ai_summary': 'sum', 'ai_plan': 'plan', 'ai_chat': 'chat',
                             'ai_chat_apply': 'chat', 'ai_stt': 'stt', 'ai_scribe': 'scribe', 'ai_test': 'test'}.get(p0) or \
            ((b or {}).get('kind') if p0 == 'ai_doc' else p0)
        if p0 == 'restore':
            conn.close()
            with WRITE_LOCK:
                try:
                    features.restore_backup(CFG, ROOT, b.get('name'), DB_PATH, connect, do_backup)
                except ValueError as e:
                    raise ApiError(str(e))
                c = db()                      # a copy made by an older version lacks what came since: added at once, not at the next start
                try:
                    init_schema(c)
                    if handoff.STATE.get('multi'):
                        opsync.install(c, handoff.META_KEYS)
                    c.commit()
                finally:
                    c.close()
            return {'ok': True}
        try:
            if p0 == 'ai_ocr':
                r = conn.execute('SELECT * FROM files WHERE id=?', (int(b.get('file_id') or 0),)).fetchone()
                if not r:
                    raise ApiError('File not found', 404)
                full = file_full(conn, r)
                if not os.path.isfile(full):
                    raise ApiError('File is missing on disk', 404)
                if not (r['mime'] or '').startswith('image/') and r['mime'] != 'application/pdf':
                    raise ApiError('Only images or PDF can be read')
                with open(full, 'rb') as fh:
                    data = fh.read()
                tests = [dict(t) for t in conn.execute("SELECT code, name, unit FROM lab_tests WHERE code != 'EGFR'")]
                out = features.ai_read_labs(m.get('ai_key'), m.get('ai_model_ocr') or m.get('ai_model'), data, r['mime'], tests, m.get('ai_prompt_ocr'))
                out['file_date'] = r['date']
                return out
            if p0 == 'relink':             # «Wrong sync token»: the sync code was renewed — the new activation code fixes it
                import activate
                try:
                    r = activate._activate(b.get('code'))
                except Exception as e:
                    msg = str(e)
                    raise ApiError('لا يوجد اتصال بالإنترنت' if ('urlopen' in msg or 'timed out' in msg or 'Errno' in msg) else msg)
                mine = CFG.get('clinic_code') or ''
                if mine and r.get('clinic') and r['clinic'] != mine:
                    raise ApiError('هذا الرمز لعيادة أخرى (%s)' % r.get('name'))
                with WRITE_LOCK:
                    cloudsync.meta_set(conn, 'sync_url', cloudsync.SB_URL)
                    cloudsync.meta_set(conn, 'sync_token', r['token'])
                    conn.commit()
                activate.save(CONFIG_PATH, r)
                CFG.update(sync_url=cloudsync.SB_URL, sync_token=r['token'], clinic_code=r.get('clinic'))
                handoff.CTX['link'] = (cloudsync.SB_URL, r['token'])
                handoff.STATE['enabled'] = True
                if not handoff.STATE.get('multi'):              # started with the old code: it joins the exchange now
                    handoff.open_here(DB_PATH)
                for st in (handoff.STATE, cloudsync.STATE):
                    if 'Wrong sync token' in str(st.get('error') or ''):
                        st['error'] = None
                handoff.wake()
                return {'ok': True, 'name': r.get('name')}
            if p0 == 'move_server':        # with the clinic's activation code, from Settings > Online
                import activate
                if user['role'] != 'doctor':
                    raise ApiError('Doctor only', 403)
                if cloudsync.is_sb(cloudsync.meta_get(conn, 'sync_url', '') or CFG.get('sync_url') or ''):
                    raise ApiError('هذه الحاسبة على الخادم الجديد أصلاً')
                try:
                    r = activate._activate(b.get('code'))
                except Exception as e:
                    msg = str(e)
                    raise ApiError('لا يوجد اتصال بالإنترنت' if ('urlopen' in msg or 'timed out' in msg or 'Errno' in msg) else msg)
                if handoff.STATE.get('multi'):
                    # the last changes of every device are taken from Google, then the note "moved" is put there:
                    # the other devices read it and follow by themselves
                    try:
                        handoff.sync_round()
                        with WRITE_LOCK:
                            cloudsync.meta_set(conn, 'moved_to', json.dumps(dict(r), ensure_ascii=False))
                            conn.commit()
                        handoff.sync_round()
                    except Exception as e:
                        raise ApiError('Google could not be reached to tell the other devices — try again (%s)' % e)
                with WRITE_LOCK:
                    n = move_local(conn, r)
                restart_after_move()
                return {'ok': True, 'clinic': r.get('name'), 'files_kept': n, 'restart': 'ANDROID_ROOT' not in os.environ}
            if p0 == 'ai_report':          # an imaging / pathology report read into its fields
                r = conn.execute('SELECT * FROM files WHERE id=?', (int(b.get('file_id') or 0),)).fetchone()
                if not r:
                    raise ApiError('File not found', 404)
                full = file_full(conn, r)
                if not os.path.isfile(full):
                    raise ApiError('File is missing on disk', 404)
                if not (r['mime'] or '').startswith('image/') and r['mime'] != 'application/pdf':
                    raise ApiError('Only images or PDF can be read')
                with open(full, 'rb') as fh:
                    return features.ai_read_report(m.get('ai_key'), m.get('ai_model_ocr') or m.get('ai_model'), fh.read(), r['mime'], m.get('ai_prompt_ocr'))
            if p0 == 'ai_home':            # the sheet of readings at home, written by the patient
                return newfeats.ai_read_home(conn, b, m)
            if p0 == 'ai_sheet':           # a result sheet, read again or for the first time because the doctor asks
                return sheets.read_now(conn, int(b.get('file_id') or 0), True)
            if p0 == 'ai_test':
                if b.get('provider') == 'openai':
                    return {'text': features.ai_call('', 'gpt-6-luna', 'Reply with the single word OK.', 20)}
                return {'text': features.ai_call(m.get('ai_key'), 'claude-haiku-5-5', 'Reply with the single word OK.', 10)}
            if p0 == 'ai_usage':                  # per task: uses and cost in the last 30 days (this computer)
                return ai_usage_report(conn)
            if p0 == 'ai_stt':                    # one piece of the visit's sound → text (the sound is not kept)
                if user['role'] != 'doctor':
                    raise ApiError('Doctor only', 403)
                audio = base64.b64decode(b.get('data') or '')
                if len(audio) < 800:
                    return {'text': ''}
                vocab = m.get('scribe_vocab') or scribe_vocab(conn)
                return {'text': features.ai_stt(m.get('ai_model_stt') or features.STT_MODEL, audio, b.get('mime'), float(b.get('secs') or 0),
                                                'Iraqi Arabic medical consultation with English medical terms. ' + vocab)}
            if p0 == 'ai_scribe':                 # who said what + the findings for the record
                if user['role'] != 'doctor':
                    raise ApiError('Doctor only', 403)
                d = patient_full(conn, int(b.get('patient_id') or 0), user)
                ctx = ''
                if d:
                    d['_specialty'] = (conn.execute("SELECT v FROM meta WHERE k='specialty'").fetchone() or [''])[0]
                    try:
                        ctx = features.plan_context(d, {}, None)[:6000]
                    except Exception:
                        ctx = ''
                return features.ai_scribe(m.get('ai_key'), m.get('ai_model_scribe') or features.SCRIBE_MODEL, str(b.get('text') or ''),
                                          ctx, b.get('given') or [], m.get('ai_prompt_scribe'))
            if p0 == 'ai_plan':
                if user['role'] != 'doctor':
                    raise ApiError('Doctor only', 403)
                d = patient_full(conn, int(b.get('patient_id') or 0), user)
                if d:
                    d['_specialty'] = (conn.execute("SELECT v FROM meta WHERE k='specialty'").fetchone() or [''])[0]
                if not d:
                    raise ApiError('Patient not found', 404)
                v = dict(next((x for x in d['visits'] if x['id'] == int(b.get('visit_id') or 0)), {}))
                v.update({k: b[k] for k in ('complaint', 'exam', 'diagnosis', 'plan', 'imaging', 'bp_sys', 'bp_dia', 'hr', 'temp', 'spo2', 'rbs', 'weight', 'waist', 'meds') if k in b})
                return features.ai_plan(m.get('ai_key'), m.get('ai_model_plan') or features.PLAN_MODEL, d, v, d.get('family'), m.get('ai_prompt_plan'))
            if p0 in ('ai_chat', 'ai_chat_apply'):
                if user['role'] != 'doctor':
                    raise ApiError('Doctor only', 403)
                d = patient_full(conn, int(b.get('patient_id') or 0), user)
                if d:
                    d['_specialty'] = (conn.execute("SELECT v FROM meta WHERE k='specialty'").fetchone() or [''])[0]
                if not d:
                    raise ApiError('Patient not found', 404)
                v = dict(next((x for x in d['visits'] if x['id'] == int(b.get('visit_id') or 0)), {}))
                # the suggestions box comes as ai_box (older pages sent it as "plan", over the visit's own plan text)
                box = b.get('ai_box') if 'ai_box' in b else (b.get('plan') if isinstance(b.get('plan'), (dict, list)) else None)
                v.update({k: b[k] for k in ('complaint', 'exam', 'diagnosis', 'plan', 'imaging', 'bp_sys', 'bp_dia', 'hr', 'temp', 'spo2', 'rbs', 'weight', 'waist', 'meds')
                          if k in b and not isinstance(b[k], dict) and not (k != 'meds' and isinstance(b[k], list))})
                fn = features.ai_chat if p0 == 'ai_chat' else features.ai_chat_apply
                out = fn(m.get('ai_key'), m.get('ai_model_chat') or features.CHAT_MODEL, d, v, d.get('family'),
                         b.get('messages') or [], box, m.get('ai_prompt_chat'))
                return {'text': out} if p0 == 'ai_chat' else out
            if p0 == 'ai_doc':
                if user['role'] != 'doctor':
                    raise ApiError('Doctor only', 403)
                kind = b.get('kind') or ''
                if kind not in ('ref', 'rep', 'echo', 'lab'):
                    raise ApiError('Unknown document')
                d = patient_full(conn, int(b.get('patient_id') or 0), user)
                if d:
                    d['_specialty'] = (conn.execute("SELECT v FROM meta WHERE k='specialty'").fetchone() or [''])[0]
                if not d:
                    raise ApiError('Patient not found', 404)
                v = dict(next((x for x in d['visits'] if x['id'] == int(b.get('visit_id') or 0)), {}))
                v.update({k: b[k] for k in ('date', 'complaint', 'exam', 'diagnosis', 'plan', 'imaging', 'bp_sys', 'bp_dia', 'hr', 'temp', 'spo2', 'rbs', 'weight', 'meds') if k in b})
                return features.ai_doc(m.get('ai_key'), m.get('ai_model_' + kind) or (features.DEFAULT_MODEL if kind == 'lab' else features.PLAN_MODEL), d, v, kind,
                                       'ar' if b.get('lang') == 'ar' else 'en', (b.get('to') or '').strip()[:200], m.get('ai_prompt_' + kind))
            if p0 == 'ai_summary':
                d = patient_full(conn, int(b.get('patient_id') or 0), user)
                if d:
                    d['_specialty'] = (conn.execute("SELECT v FROM meta WHERE k='specialty'").fetchone() or [''])[0]
                if not d:
                    raise ApiError('Patient not found', 404)
                # the summary is kept and reused until the file changes (new visit, lab, medicine …) — no second payment for the same data
                prompt = features.summary_prompt(d, m.get('ai_prompt_sum'))
                h = hashlib.md5(((m.get('ai_model_sum') or m.get('ai_model') or features.DEFAULT_MODEL) + prompt).encode('utf-8')).hexdigest()
                pid = d['patient']['id']
                old = conn.execute('SELECT h, text, at FROM ai_summaries WHERE patient_id=?', (pid,)).fetchone()
                if old and old['h'] == h and not b.get('force'):
                    return {'text': old['text'], 'at': old['at'], 'cached': True}
                text = features.ai_summary(m.get('ai_key'), m.get('ai_model_sum') or m.get('ai_model'), d, prompt)
                at = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
                with WRITE_LOCK:
                    conn.execute('INSERT OR REPLACE INTO ai_summaries(patient_id, h, text, at) VALUES(?,?,?,?)', (pid, h, text, at))
                    conn.commit()
                return {'text': text, 'at': at}
        except RuntimeError as e:
            raise ApiError(str(e))

    # ---------------------------------------------------------------- GET
    def _get(self, conn, parts, qs, user):
        p0 = parts[0] if parts else ''
        arg = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        tb = {'visit': 'visits', 'patient': 'patients', 'lab': 'labs', 'file': 'files'}.get(p0)
        if arg and tb:
            arg = follow(conn, tb, arg)             # a number the sync changed: the same row under its new number
        if p0 == 'me':
            m = meta(conn)
            return {'user': user, 'setup': not conn.execute("SELECT 1 FROM users WHERE pin IS NOT NULL").fetchone(),
                    'clinic_name': m.get('clinic_name'), 'doctor_name': m.get('doctor_name') or '', 'brand': m.get('brand') or '',
                    'doctors': json.loads(m.get('doctors_list') or '[]')}
        if p0 == 'users':
            return [dict(name=r['name'], role=r['role']) for r in conn.execute('SELECT name, role FROM users WHERE active=1 ORDER BY role, name')]
        if p0 == 'mboot':           # phone page: same data shape as the online (Google) version
            m = meta(conn)
            pl = [[r['id'], r['name'] or '', r['birth_year'] or '', r['phone'] or '', r['address'] or '', r['last'] or '']
                  for r in conn.execute('''SELECT p.id, p.name, p.birth_year, p.phone, p.address, (SELECT MAX(date) FROM visits v WHERE v.patient_id=p.id) last
                                           FROM patients p ORDER BY p.name_norm''')]
            return {'user': user, 'clinic': m.get('clinic_name') or '', 'work': [m.get('work_from') or '13:00', m.get('work_to') or '21:00'],
                    'wa': m.get('wa_template') or '', 'theme': m.get('theme') or '', 'patients': pl,
                    'areas': [r[0] for r in conn.execute("SELECT name FROM vocab WHERE kind='area' ORDER BY uses DESC LIMIT 400")],
                    'occupations': [r[0] for r in conn.execute("SELECT name FROM vocab WHERE kind='occupation' ORDER BY uses DESC LIMIT 200")],
                    'labs': [[r['code'], r['name'], r['unit'] or '', r['low'], r['high']] for r in conn.execute('SELECT * FROM lab_tests ORDER BY seq')]}
        if p0 == 'mday':
            return [mrow(r) for r in appts(conn, qs.get('date') or today())]
        if p0 == 'daycounts':      # how many appointments / visits on each day (for the day bar)
            d1, d2 = iso(qs.get('from')) or today(), iso(qs.get('to')) or today()
            if qs.get('kind') == 'visit':
                if user['role'] != 'doctor':
                    raise ApiError('Doctor only', 403)
                q = 'SELECT date, COUNT(*) FROM visits WHERE COALESCE(legacy,0)=0 AND date BETWEEN ? AND ? GROUP BY date'
            else:
                q = 'SELECT date, COUNT(*) FROM appointments WHERE COALESCE(deleted,0)=0 AND COALESCE(hold,0)=0 AND date BETWEEN ? AND ? GROUP BY date'
            return dict(conn.execute(q, (d1, d2)).fetchall())
        if p0 == 'recall':
            return recall(conn)
        if p0 == 'money':
            if user['role'] != 'doctor':
                raise ApiError('Doctor only', 403)
            return money(conn, qs.get('from') or today()[:8] + '01', qs.get('to') or today())
        if p0 == 'mclin' and arg:
            if user['role'] != 'doctor':
                raise ApiError('Doctor only', 403)
            return cloudsync.clinical(conn, arg)
        if p0 == 'search':
            return search(conn, qs.get('q', ''))
        if p0 == 'similar':
            return similar(conn, qs.get('name', ''), qs.get('phone', ''), int(qs['exclude']) if qs.get('exclude') else None)
        if p0 == 'patient' and arg:
            d = patient_full(conn, arg, user)
            if d and d.get('visits'):
                m = moved(conn, 'visits', [v['id'] for v in d['visits']])
                if m:
                    d['moved'] = m
            return d
        if p0 == 'lists':
            return lists(conn, user)
        if p0 == 'appts':
            return appts(conn, qs.get('date') or today())
        if p0 == 'family_suggest' and arg:
            return family_suggest(conn, arg)
        if p0 == 'peer_file':          # another PC of this clinic on the same network asks for a file the server let go
            if not handoff.CTX.get('link') or not secrets.compare_digest(str(qs.get('k') or ''), handoff.peer_key()):
                raise ApiError('Not allowed', 403)
            full = locate_file(str(qs.get('name') or '').replace('__', '/'))
            if not full:
                raise ApiError('Not here', 404)
            with open(full, 'rb') as fh:
                return Raw(fh.read(), 'application/octet-stream')
        if p0 == 'file' and arg:
            r = conn.execute('SELECT * FROM files WHERE id=?', (arg,)).fetchone()
            if not r:
                return None
            full = file_full(conn, r)
            got = None
            if not os.path.isfile(full) and handoff.STATE.get('multi'):
                # added on another device: from the server, a PC on the clinic's network, or asked for from the clinic's PCs
                got = handoff.find_now(r['path'])
                full = file_full(conn, r)
            if not os.path.isfile(full):
                if got == 'asked':
                    raise ApiError('This picture is older than 7 days: it is being brought from the clinic\'s PCs — open it again in a minute (a PC of the clinic must be on).', 404)
                raise ApiError('This file is still on another device — it is being brought, it opens by itself in a moment.', 404)
            try:
                os.utime(full)            # the phone keeps the pictures opened most recently
            except OSError:
                pass
            with open(full, 'rb') as fh:
                return Raw(fh.read(), r['mime'] or 'application/octet-stream', hashlib.md5((r['path'] or '').encode('utf-8')).hexdigest())
        if p0 == 'files_here':                   # which of these pictures have arrived (the others are looked for meanwhile)
            here, asked = [], []
            for i in [int(x) for x in str(qs.get('ids') or '').split(',') if x.isdigit()][:80]:
                r = conn.execute('SELECT * FROM files WHERE id=?', (i,)).fetchone()
                if not r or os.path.isfile(file_full(conn, r)):
                    here.append(i)
                elif handoff.STATE.get('multi'):
                    handoff.find_later(r['path'])
                    if r['path'] in handoff.CTX.get('asked', {}):
                        asked.append(i)
            return {'here': here, 'asked': asked}
        if p0 == 'visits':
            return day_list(conn, qs.get('from') or today(), qs.get('to') or qs.get('from') or today())
        if p0 == 'sync':
            url, token = cloudsync.config(conn)
            return dict(cloudsync.STATE, url=url, has_token=bool(token),
                        pending=conn.execute('SELECT COUNT(*) FROM appointments WHERE uid IS NOT NULL AND updated_at > COALESCE(synced_at,0)').fetchone()[0])
        if p0 == 'registry':
            return features.registry(conn, qs.get('cond') or 'dm')
        if p0 == 'registry_counts':
            return features.registry_counts(conn)
        if p0 == 'stats':
            t = datetime.date.today()
            return features.stats(conn, qs.get('from') or (t - datetime.timedelta(days=30)).isoformat(), qs.get('to') or t.isoformat())
        if p0 == 'backups':
            return features.list_backups(CFG, ROOT)
        if p0 == 'dups':
            return dup_groups(conn)
        if p0 == 'dash':
            return dashboard(conn)
        if p0 == 'find':
            return find_patients(conn, qs)
        if p0 == 'health':                       # backup monitor for the top bar + the "System health" page
            url, token = cloudsync.config(conn)
            res = {'local_last': BACKUP_STATE.get('last'), 'local_error': BACKUP_STATE.get('error'),
                   'drive': bool(url and token) and not (PHONE and cloudsync.is_sb(url)), 'drive_last_ms': int(float(meta(conn).get('sync_backup_t') or 0)), 'sync_error': cloudsync.STATE.get('error')}
            res['usb'] = usb_state()
            res['bktest'] = newfeats.backup_state(conn)
            if qs.get('full'):
                import diag
                st = handoff.STATE
                errs = {}
                for src, n in conn.execute("SELECT src, COUNT(*) FROM errlog WHERE t >= date('now','localtime') GROUP BY src"):
                    errs[src] = n
                res.update(pc=errlog.PC, ver=errlog.VER, multi=st.get('multi'), offline=st.get('offline'), error=st.get('error'),
                           last_ok_t=st.get('last_ok_t'), pending=handoff.pending_now() if st.get('multi') else None,
                           snapshot_t=handoff.CTX.get('snap_t'), appt_sync_ok=cloudsync.STATE.get('last_ok'),
                           update=updater.STATE.get('error'), errors_today=errs, diag_last=diag.STATE.get('last'), diag_error=diag.STATE.get('error'),
                           patients=conn.execute('SELECT COUNT(*) FROM patients').fetchone()[0],
                           visits=conn.execute('SELECT COUNT(*) FROM visits').fetchone()[0],
                           db_mb=round(os.path.getsize(DB_PATH) / 1048576, 1), usb=usb_state())
            return res
        if p0 == 'pc':
            return dict(handoff.STATE, me=handoff.pc_name(), unsent=handoff.unsent_late(), update_ready=bool(updater.STATE.get('staged')),
                        token_bad=any('Wrong sync token' in str(x.get('error') or '') for x in (handoff.STATE, cloudsync.STATE)),
                        pending=handoff.pending_now() if handoff.STATE.get('multi') else 0, now_t=time.time())
        if p0 == 'status':
            return {'backup': BACKUP_STATE, 'db': DB_PATH,
                    'patients': conn.execute('SELECT COUNT(*) FROM patients').fetchone()[0],
                    'visits': conn.execute('SELECT COUNT(*) FROM visits').fetchone()[0],
                    'labs': conn.execute('SELECT COUNT(*) FROM labs').fetchone()[0],
                    'ips': local_ips(), 'port': CFG['port']}
        return newfeats.get(conn, p0, arg, qs, user)

    # ---------------------------------------------------------------- writes
    def _write(self, conn, method, parts, b, user):
        p0 = parts[0] if parts else ''
        arg = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        # a page opened before the sync gave a new row a new number still sends the old one: follow it
        tb = {'visit': 'visits', 'visit_ai': 'visits', 'patient': 'patients', 'lab': 'labs', 'file': 'files', 'link': 'links',
              'template': 'rx_templates'}.get(p0)
        if arg and tb:
            arg = follow(conn, tb, arg)
        if isinstance(b, dict):
            for k, t in (('patient_id', 'patients'), ('visit_id', 'visits')):
                if str(b.get(k) or '').isdigit():
                    b[k] = follow(conn, t, int(b[k]))
            its_visit(conn, b)
        if p0 == 'visit' and arg and method == 'PUT' and not conn.execute('SELECT 1 FROM visits WHERE id=?', (arg,)).fetchone():
            try:                                   # keep what was typed, so nothing is lost silently
                import errlog
                errlog.log('lost', 'a change of visit %s was not saved: the visit no longer exists' % arg,
                           json.dumps(b, ensure_ascii=False)[:20000])
            except Exception:
                pass
            raise ApiError('This visit no longer exists (deleted, or its patient was deleted or merged). '
                           'What you typed is kept in the error log — reopen the patient.', 410)

        if p0 == 'setup' and method == 'POST':
            if conn.execute('SELECT 1 FROM users WHERE pin IS NOT NULL').fetchone():
                raise ApiError('Already set up')
            # one doctor, or each doctor of a shared clinic with his own PIN, and the secretary
            docs = b.get('doctors') or [{'name': b.get('doctor_name'), 'pin': b.get('doctor_pin')}]
            people = [((d.get('name') or 'Doctor').strip(), 'doctor', str(d.get('pin') or '')) for d in docs]
            people.append(((b.get('secretary_name') or 'Secretary').strip(), 'secretary', str(b.get('secretary_pin') or '')))
            if any(len(x[2]) < 4 for x in people):
                raise ApiError('PIN must be at least 4 digits')
            if len({x[2] for x in people}) < len(people):
                raise ApiError('Each person needs a different PIN — the PIN alone decides who signs in')
            if len({x[0] for x in people}) < len(people):
                raise ApiError('Two people have the same name')
            for name, role, pin in people:
                conn.execute('INSERT OR REPLACE INTO users(name,role,pin) VALUES(?,?,?)', (name, role, hash_pin(pin)))
            return {'ok': True}
        if p0 == 'login' and method == 'POST':
            # The PIN alone identifies the user (PINs are unique); a name is still honoured if sent.
            ip = self.client_address[0]
            now = time.time()
            fails = [t for t in LOGIN_FAILS.get(ip, []) if now - t < 60]
            if len(fails) >= 40:
                raise ApiError('Too many attempts — wait a minute', 429)
            pin = str(b.get('pin') or '')
            r = None
            if len(pin) >= 4:
                q = 'SELECT * FROM users WHERE active=1 AND pin IS NOT NULL' + (' AND name=?' if b.get('name') else '')
                for row in conn.execute(q, (b.get('name'),) if b.get('name') else ()):
                    if check_pin(row['pin'], pin):
                        r = row
                        break
            if not r:
                fails.append(now)
                LOGIN_FAILS[ip] = fails
                raise ApiError('Wrong PIN', 401)
            LOGIN_FAILS.pop(ip, None)
            tok = secrets.token_urlsafe(24)
            conn.execute('INSERT INTO sessions VALUES(?,?,?)', (tok, r['id'], int(time.time())))
            conn.execute('DELETE FROM sessions WHERE created < ?', (int(time.time()) - SESS_DAYS * 86400,))
            self._cookie = tok
            out = {'ok': True, 'user': dict(name=r['name'], role=r['role'])}
            if b.get('want_token'):
                out['token'] = tok
            return out
        if p0 == 'logout':
            conn.execute('DELETE FROM sessions WHERE token=?', (self._token(),))
            self._cookie = ''
            return {'ok': True}
        if p0 == 'my_pin' and method == 'PUT':
            r = conn.execute('SELECT pin FROM users WHERE id=?', (user['id'],)).fetchone()
            if not check_pin(r['pin'], b.get('old') or ''):
                raise ApiError('Current PIN is wrong')
            if len(str(b.get('new') or '')) < 4:
                raise ApiError('PIN must be at least 4 digits')
            if pin_taken(conn, b['new'], user['id']):
                raise ApiError('This PIN is used by another user — choose a different one')
            conn.execute('UPDATE users SET pin=? WHERE id=?', (hash_pin(b['new']), user['id']))
            return {'ok': True}

        if p0 == 'patient':
            if method == 'POST':
                return {'id': save_patient(conn, None, b, user)}
            if method == 'PUT':
                return {'id': save_patient(conn, arg, b, user)}
            if method == 'DELETE':
                if user['role'] != 'doctor':
                    raise ApiError('Doctor only', 403)
                newfeats.to_trash(conn, 'patient', arg, user)
                # his coming appointments go too (on every device): an appointment of nobody would stay in the list
                conn.execute('UPDATE appointments SET deleted=1, updated_at=? WHERE patient_id=? AND date>=? AND COALESCE(deleted,0)=0',
                             (cloudsync.now_ms(), arg, today()))
                conn.execute('DELETE FROM patients WHERE id=?', (arg,))
                return {'ok': True}
        if p0 == 'merge' and method == 'POST':          # keep ← drop
            keep, drop = follow(conn, 'patients', int(b['keep'])), follow(conn, 'patients', int(b['drop']))
            if keep == drop:
                raise ApiError('Same patient')
            for i in (keep, drop):
                if not conn.execute('SELECT 1 FROM patients WHERE id=?', (i,)).fetchone():
                    raise ApiError('One of the two files no longer exists — search again', 404)
            for i, nm in zip((keep, drop), b.get('names') or []):         # what the page showed is what is merged
                if nm and norm_name(conn.execute('SELECT name FROM patients WHERE id=?', (i,)).fetchone()[0]) != norm_name(nm):
                    raise ApiError('The list on the page is old — open it again, then merge', 409)
            for t in ('visits', 'labs', 'files', 'history', 'orders', 'vaccines', 'home'):
                conn.execute('UPDATE %s SET patient_id=? WHERE patient_id=?' % t, (keep, drop))
            conn.execute('UPDATE appointments SET patient_id=?, updated_at=? WHERE patient_id=?', (keep, cloudsync.now_ms(), drop))
            conn.execute('UPDATE links SET a_id=? WHERE a_id=?', (keep, drop))
            conn.execute('UPDATE links SET b_id=? WHERE b_id=?', (keep, drop))
            conn.execute('DELETE FROM links WHERE a_id=b_id')
            conn.execute('DELETE FROM links WHERE id NOT IN (SELECT MIN(id) FROM links GROUP BY MIN(a_id,b_id), MAX(a_id,b_id))')
            k = dict(conn.execute('SELECT * FROM patients WHERE id=?', (keep,)).fetchone())
            d = dict(conn.execute('SELECT * FROM patients WHERE id=?', (drop,)).fetchone())
            fill = {c: d[c] for c in PAT_BASIC + PAT_CLINICAL + ['phone_norm'] if not k.get(c) and d.get(c)}
            if fill:
                conn.execute('UPDATE patients SET %s WHERE id=?' % ', '.join('%s=?' % c for c in fill), list(fill.values()) + [keep])
            opsync.put_into(conn, drop, keep)
            conn.execute('DELETE FROM patients WHERE id=?', (drop,))
            return {'id': keep}
        if p0 == 'visit_ai' and arg and method == 'PUT':     # chat / suggestions kept with the visit
            f = {k: (json.dumps(b[k], ensure_ascii=False) if b[k] is not None else None) for k in ('ai_chat', 'ai_plan') if k in b}
            if f:
                conn.execute('UPDATE visits SET %s WHERE id=?' % ', '.join('%s=?' % k for k in f), list(f.values()) + [arg])
            return {'ok': True}
        if p0 == 'visit_tidy' and method == 'POST':          # leaving a visit with nothing written in it
            return {'removed': tidy_visit(conn, follow(conn, 'visits', int(b.get('id') or 0)))}
        if p0 == 'dup_ignore' and method == 'POST':          # "not the same patient" in the duplicates list
            ids = sorted(int(x) for x in (b.get('ids') or []))
            try:
                ign = set(json.loads(meta(conn).get('dup_ignore') or '[]'))
            except ValueError:
                ign = set()
            ign |= {'%d-%d' % (a, c) for i, a in enumerate(ids) for c in ids[i + 1:]}
            conn.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('dup_ignore',?)", (json.dumps(sorted(ign)),))
            return {'ok': True}
        if p0 == 'visit':
            if method == 'POST':
                b['_doctor'] = user['name'] if user.get('role') == 'doctor' else ''
                return {'id': save_visit(conn, None, b)}
            if method == 'PUT':
                return {'id': save_visit(conn, arg, b)}
            if method == 'DELETE':
                newfeats.to_trash(conn, 'visit', arg, user)
                drop_auto_appt(conn, arg)
                conn.execute('DELETE FROM visits WHERE id=?', (arg,))
                return {'ok': True}
        if p0 == 'lab':
            if method == 'POST':
                ids = []
                for it in (b.get('items') or [b]):
                    if str(it.get('value') or '').strip() == '':
                        continue
                    ids.append(save_lab(conn, None, dict(it, patient_id=b.get('patient_id') or it.get('patient_id'),
                                                         date=it.get('date') or b.get('date'), visit_id=b.get('visit_id'))))
                return {'ids': ids}
            if method == 'PUT':
                return {'id': save_lab(conn, arg, b)}
            if method == 'DELETE':
                newfeats.note_lab(conn, arg, None)
                conn.execute('DELETE FROM labs WHERE id=?', (arg,))
                return {'ok': True}
        if p0 == 'lab_test' and method == 'DELETE':
            code = parts[1].upper()
            n = conn.execute('SELECT COUNT(*) FROM labs WHERE code=?', (code,)).fetchone()[0]
            if n:
                raise ApiError('%d result(s) of this test are saved in patient files - it cannot be deleted' % n)
            conn.execute('DELETE FROM lab_tests WHERE code=?', (code,))
            try:                                       # a built-in test stays deleted (it used to come back at the next start)
                off = set(json.loads(meta(conn).get('labs_removed') or '[]'))
            except ValueError:
                off = set()
            conn.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('labs_removed',?)", (json.dumps(sorted(off | {code})),))
            return {'ok': True}
        if p0 == 'lab_test' and method == 'PUT':
            code = parts[1].upper()
            f = {k: num(b[k]) for k in ('low', 'high', 'target') if k in b}
            for k in ('name', 'unit', 'grp'):
                if k in b:
                    f[k] = s(b[k])
            if not conn.execute('SELECT 1 FROM lab_tests WHERE code=?', (code,)).fetchone():
                conn.execute('INSERT INTO lab_tests(code,name,seq) VALUES(?,?,999)', (code, b.get('name') or code))
                if code in (meta(conn).get('labs_removed') or ''):          # added again by hand
                    try:
                        conn.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('labs_removed',?)",
                                     (json.dumps(sorted(set(json.loads(meta(conn)['labs_removed'])) - {code})),))
                    except ValueError:
                        pass
            if f:
                conn.execute('UPDATE lab_tests SET %s WHERE code=?' % ', '.join('%s=?' % k for k in f), list(f.values()) + [code])
            return {'ok': True}
        if p0 == 'appt':
            if method == 'POST':
                return {'id': save_appt(conn, None, b, user)}
            if method == 'PUT':
                return {'id': save_appt(conn, arg, b, user)}
            if method == 'DELETE':
                conn.execute('UPDATE appointments SET deleted=1, updated_at=? WHERE id=?', (cloudsync.now_ms(), arg))
                return {'ok': True}
        if p0 == 'link':
            if method == 'POST':
                a, c = follow(conn, 'patients', int(b['a_id'])), follow(conn, 'patients', int(b['b_id']))
                if a == c:
                    raise ApiError('Cannot link a patient to himself')
                if conn.execute('SELECT 1 FROM links WHERE (a_id=? AND b_id=?) OR (a_id=? AND b_id=?)', (a, c, c, a)).fetchone():
                    raise ApiError('Already linked')
                return {'id': conn.execute('INSERT INTO links(a_id, b_id, relation) VALUES(?,?,?)', (a, c, s(b.get('relation')) or '')).lastrowid}
            if method == 'DELETE':
                conn.execute('DELETE FROM links WHERE id=?', (arg,))
                return {'ok': True}
        if p0 == 'weight' and method == 'POST':      # secretary weighed the patient: goes on today's appointment (and visit)
            pid, d = int(b['patient_id']), iso(b.get('date')) or today()
            w = num(b.get('weight'))
            if w is None or not 2 <= w <= 300:
                raise ApiError('Weight must be between 2 and 300 kg')
            a = conn.execute('SELECT id FROM appointments WHERE patient_id=? AND date=? AND COALESCE(deleted,0)=0 AND COALESCE(hold,0)=0 ORDER BY id DESC', (pid, d)).fetchone()
            if a:
                save_appt(conn, a['id'], {'weight': w}, user)
                return {'appt': a['id']}
            if conn.execute('SELECT 1 FROM visits WHERE patient_id=? AND date=?', (pid, d)).fetchone():
                conn.execute('UPDATE visits SET weight=? WHERE patient_id=? AND date=?', (w, pid, d))
                return {'visit': True}
            p = conn.execute('SELECT name, phone FROM patients WHERE id=?', (pid,)).fetchone()
            if not p:
                raise gone()
            return {'appt': save_appt(conn, None, {'date': d, 'patient_id': pid, 'name': p['name'], 'phone': p['phone'], 'status': 'waiting', 'weight': w}, user), 'created': True}
        if p0 == 'appt_order' and method == 'PUT':
            for i, aid in enumerate(b.get('ids') or []):
                conn.execute('UPDATE appointments SET seq=?, updated_at=? WHERE id=?', (i + 1, cloudsync.now_ms(), int(aid)))
            return {'ok': True}
        if p0 == 'template':
            if method in ('POST', 'PUT'):
                lines = json.dumps([drug_caps(x).strip() for x in (b.get('lines') or []) if x.strip()], ensure_ascii=False)
                fd = num(b.get('follow_days'), int) if str(b.get('follow_days') or '').strip() else None
                vals = ((b.get('name') or 'Template').strip(), lines, s(b.get('diagnosis')), s(b.get('plan')), s(b.get('complaint')), s(b.get('exam')), fd)
                if method == 'POST':
                    return {'id': conn.execute('INSERT INTO rx_templates(name,lines,diagnosis,plan,complaint,exam,follow_days) VALUES(?,?,?,?,?,?,?)', vals).lastrowid}
                conn.execute('UPDATE rx_templates SET name=?, lines=?, diagnosis=?, plan=?, complaint=?, exam=?, follow_days=? WHERE id=?', vals + (arg,))
                return {'id': arg}
            if method == 'DELETE':
                conn.execute('DELETE FROM rx_templates WHERE id=?', (arg,))
                return {'ok': True}
        if p0 == 'list_item' and method == 'POST':       # add a drug line / diagnosis to the suggestions
            v = re.sub(r'\s+', ' ', str(b.get('value') or '')).strip()
            if v:
                if b.get('kind') == 'drug':
                    conn.execute('INSERT OR IGNORE INTO drugs(line) VALUES(?)', (drug_caps(v),))
                else:
                    conn.execute('INSERT OR IGNORE INTO diagnoses(name) VALUES(?)', (v,))
            return {'ok': True}
        if p0 == 'list_item' and method == 'DELETE':     # remove a drug line / diagnosis from the suggestions
            if b.get('kind') == 'drug':
                conn.execute('DELETE FROM drugs WHERE line=?', (b.get('value'),))
            else:
                conn.execute('DELETE FROM diagnoses WHERE name=?', (b.get('value'),))
            return {'ok': True}
        if p0 == 'meta' and method == 'PUT':
            for k in PUT_META:
                if k in b:
                    conn.execute('INSERT OR REPLACE INTO meta VALUES(?,?)', (k, str(b[k] if b[k] is not None else '')))
            return {'ok': True}
        if p0 == 'import_patients' and method == 'POST':     # a patient list in Excel (.xlsx), given to one doctor
            import base64, xlsx_import
            try:
                data = base64.b64decode(b.get('data') or '')
                return xlsx_import.import_into(conn, data, (b.get('doctor') or '').strip(), user['name'])
            except Exception as e:
                raise ApiError('Could not read this Excel file: %s' % e)
        if p0 == 'user':
            if method == 'POST':
                if len(str(b.get('pin') or '')) < 4:
                    raise ApiError('PIN must be at least 4 digits')
                if pin_taken(conn, b['pin']):
                    raise ApiError('This PIN is used by another user — choose a different one')
                conn.execute('INSERT INTO users(name,role,pin) VALUES(?,?,?)',
                             ((b.get('name') or '').strip(), 'doctor' if b.get('role') == 'doctor' else 'secretary', hash_pin(b['pin'])))
                return {'ok': True}
            if method == 'PUT':
                if b.get('pin'):
                    if len(str(b['pin'])) < 4:
                        raise ApiError('PIN must be at least 4 digits')
                    if pin_taken(conn, b['pin'], arg):
                        raise ApiError('This PIN is used by another user — choose a different one')
                    conn.execute('UPDATE users SET pin=? WHERE id=?', (hash_pin(b['pin']), arg))
                if 'active' in b:
                    if arg == user['id'] and not b['active']:
                        raise ApiError('You cannot disable yourself')
                    conn.execute('UPDATE users SET active=? WHERE id=?', (1 if b['active'] else 0, arg))
                    conn.execute('DELETE FROM sessions WHERE user_id=?', (arg,)) if not b['active'] else None
                return {'ok': True}
        if p0 == 'file':
            if method == 'POST':
                fid = save_file(conn, b, user)
                if user['role'] != 'doctor':
                    conn.commit()
                    if not newfeats.on(conn, 'aisheet'):
                        auto_read(fid)          # the secretary's result sheet: values read at once
                if newfeats.on(conn, 'aisheet'):
                    conn.commit()
                    sheets.read_later(fid)      # read now, shown to the doctor, filed when he agrees
                return {'id': fid}
            if method == 'PUT':
                if set(b) == {'seen'}:                 # the doctor opened a result brought by the secretary
                    conn.execute('UPDATE files SET seen=1 WHERE id=? AND COALESCE(seen,1)=0', (arg,))
                    return {'ok': True}
                if 'title' in b or 'date' in b:
                    conn.execute('UPDATE files SET title=COALESCE(?,title), date=COALESCE(?,date) WHERE id=?', (s(b.get('title')) if 'title' in b else None, iso(b.get('date')), arg))
                for k in ('kind', 'findings', 'conclusion'):      # the written report of the study
                    if k in b:
                        conn.execute('UPDATE files SET %s=? WHERE id=?' % k, (s(b[k]), arg))
                return {'ok': True}
            if method == 'DELETE':
                r = conn.execute('SELECT path FROM files WHERE id=?', (arg,)).fetchone()
                conn.execute('DELETE FROM files WHERE id=?', (arg,))
                if r:
                    try:
                        os.remove(file_full(conn, r))
                    except OSError:
                        pass
                return {'ok': True}
        if p0 == 'vocab':
            kind = b.get('kind')
            if kind not in ('occupation', 'area', 'labreq'):
                raise ApiError('Unknown list')
            if method == 'POST':
                for x in (b.get('items') or []):
                    remember_vocab(conn, kind, x)
                return {'ok': True}
            if method == 'DELETE':
                conn.execute('DELETE FROM vocab WHERE kind=? AND name=?', (kind, b.get('name')))
                return {'ok': True}
        if p0 == 'sync_config' and method == 'PUT':
            if (b.get('url') or '').strip() != (cloudsync.meta_get(conn, 'sync_url', '') or ''):
                try:        # another Google script: its hand-over count starts again, so this device uploads its data there
                    os.remove(os.path.join(os.path.dirname(DB_PATH), 'handoff.json'))
                except OSError:
                    pass
            cloudsync.meta_set(conn, 'sync_url', (b.get('url') or '').strip())
            if b.get('token') is not None and str(b.get('token')).strip():
                cloudsync.meta_set(conn, 'sync_token', str(b['token']).strip())
            cloudsync.meta_set(conn, 'sync_cursor', 0)          # new destination: start from scratch
            try:
                u, t = cloudsync.config(conn)
                handoff.remember_link(CONFIG_PATH, u, t)
            except Exception:
                pass
            conn.execute('UPDATE appointments SET synced_at=NULL')
            conn.execute('DELETE FROM sync_clinical')
            for k in ('sync_patients_hash', 'sync_config_hash', 'sync_clinical_t'):
                cloudsync.meta_set(conn, k, '')
            return {'ok': True}
        if p0 == 'sync_now' and method == 'POST':
            conn.commit()
            handoff.CTX['up_t'] = handoff.CTX['files_t'] = 0        # pictures too (the exchange starts after this answer)
            threading.Thread(target=cloudsync.sync_once, args=(connect, DB_PATH, WRITE_LOCK),
                             kwargs={'backup': bool(b.get('backup'))}, daemon=True).start()
            return {'ok': True}
        if p0 == 'backup' and method == 'POST':
            conn.commit()
            threading.Thread(target=do_backup, args=('manual',), daemon=True).start()
            return {'ok': True}
        return newfeats.write(conn, method, p0, arg, b, user)

    def _static(self, path):
        if path in ('', '/'):
            path = '/index.html'
        elif path in ('/m', '/m/'):
            path = '/m.html'
        full = os.path.normpath(os.path.join(STATIC, path.lstrip('/')))
        if not full.startswith(STATIC) or not os.path.isfile(full):
            return self._send(404, b'not found', 'text/plain')
        st = os.stat(full)
        tag = '"%x-%x"' % (int(st.st_mtime), st.st_size)
        if self.headers.get('If-None-Match') == tag:         # the browser has this file already: nothing to send
            self.send_response(304)
            self.send_header('ETag', tag)
            self.end_headers()
            return
        ctype = MIME.get(os.path.splitext(full)[1], 'application/octet-stream')
        body = STATIC_CACHE.get(full)
        if not body or body[0] != tag:
            with open(full, 'rb') as f:
                raw = f.read()
            gz = None
            if ctype.startswith(('text/', 'application/javascript', 'image/svg')) and len(raw) > 2048:
                import gzip as _gz
                gz = _gz.compress(raw, 6)
            body = STATIC_CACHE[full] = (tag, raw, gz)
        data, enc = body[1], None
        if body[2] and self._gzip_ok():
            data, enc = body[2], 'gzip'
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-cache')        # always asks, gets «not changed» in a moment
        self.send_header('ETag', tag)
        if enc:
            self.send_header('Content-Encoding', enc)
        self.end_headers()
        self.wfile.write(data)

    def _gzip_ok(self):
        """compress for the other devices on the clinic's Wi-Fi; this PC / this phone itself reads it faster as it is"""
        return 'gzip' in (self.headers.get('Accept-Encoding') or '') and self.client_address[0] not in ('127.0.0.1', '::1')


BROWSER = {}


def open_browser(url):
    """Opens the program in Chrome (or Edge) as a full-screen window without tabs or address bar.
    F11 leaves full screen. "fullscreen": false in config.json opens the normal browser instead.
    A separate browser profile in data/ makes Chrome honour the full-screen switch even when
    Chrome is already open for other things."""
    import webbrowser, subprocess
    if CFG.get('fullscreen', True) is False or os.name != 'nt':
        return webbrowser.open(url)
    cands = []
    for env in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
        b = os.environ.get(env)
        if b:
            cands += [os.path.join(b, 'Google', 'Chrome', 'Application', 'chrome.exe'),
                      os.path.join(b, 'Microsoft', 'Edge', 'Application', 'msedge.exe')]
    exe = next((c for c in cands if os.path.isfile(c)), None)
    if not exe:
        return webbrowser.open(url)
    prof = os.path.join(ROOT, 'data', 'browser-profile')
    try:
        os.makedirs(prof, exist_ok=True)
        BROWSER['proc'] = subprocess.Popen([exe, '--app=' + url, '--start-fullscreen', '--user-data-dir=' + prof,
                                            '--no-first-run', '--no-default-browser-check', '--disable-features=Translate'],
                                           close_fds=True)
    except Exception:
        webbrowser.open(url)


def local_ips():
    ips = set()
    try:
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.connect(('10.255.255.255', 1))
        ips.add(sk.getsockname()[0])
        sk.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except Exception:
        pass
    return sorted(i for i in ips if not i.startswith('127.'))


def close_browser():
    """Windows: close the program's own browser window (opened with data/browser-profile)"""
    if os.name != 'nt':
        return
    import subprocess
    NOWIN = 0x08000000
    p = BROWSER.get('proc')
    if p is not None and p.poll() is None:            # the browser this program started: close it with its windows
        try:
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], timeout=10, creationflags=NOWIN,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
    try:                                              # opened earlier / by another start
        import winos
        for pid in winos.processes(('chrome.exe', 'msedge.exe'), os.path.join(ROOT, 'data', 'browser-profile')):
            winos.end(pid)
    except Exception as e:
        try:
            errlog.log('close', 'browser window not closed: %s' % e)
        except Exception:
            pass


def close_console():
    """Windows: close the black window too — the .bat file ends with 'pause', which would keep it open.
    Every other process attached to this console (cmd.exe, the py launcher) is ended, then this one."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        arr = (ctypes.c_uint32 * 64)()
        n = ctypes.windll.kernel32.GetConsoleProcessList(arr, 64)
        me = os.getpid()
        for pid in list(arr)[:n]:
            if pid and pid != me:
                h = ctypes.windll.kernel32.OpenProcess(0x0001, False, pid)      # PROCESS_TERMINATE
                if h:
                    ctypes.windll.kernel32.TerminateProcess(h, 0)
                    ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        pass


def _close_later(delay):
    """the phone app puts its own shutdown_now() in place (no delay argument in older apps) — both are accepted"""
    f = globals()['shutdown_now']
    try:
        import inspect
        takes = len(inspect.signature(f).parameters) > 0
    except Exception:
        takes = True
    if takes:
        f(delay)
    else:
        time.sleep(delay)
        f()


def shutdown_now(delay=3):
    """Close button: the last upload was already done by the request — show the result for a moment,
    close the program's browser window, then stop the server (the black window closes with it)"""
    time.sleep(delay)
    try:
        errlog.log('close', 'closed with the Close button')
    except Exception:
        pass
    close_browser()
    close_console()
    os._exit(0)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128                       # a page asks for many things at once: none is turned away
    allow_reuse_address = os.name != 'nt'          # (on Windows this would let two programs share one port)

    def server_bind(self):
        # without the standard library's look-up of the computer's full name: seconds of waiting when there is no internet
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = 'clinic', self.server_address[1]

    def handle_error(self, request, client_address):
        e = sys.exc_info()[1]
        if not isinstance(e, (ConnectionError, TimeoutError, socket.timeout)):      # a closed page is not an error
            errlog.log('server', 'request: %s: %s' % (type(e).__name__, e), traceback.format_exc())


class Server6(Server):
    address_family = socket.AF_INET6


def listen(port):
    """the program's address. A browser opened on «localhost» tries the newer kind of address (::1) first; when nobody
    answers there, Windows makes it wait a quarter of a second before every single request — so this one answers on both"""
    host = os.environ.get('CLINIC_BIND') or '0.0.0.0'
    srv = None
    for n in range(20):                            # the port can take a moment to be free after a restart
        try:
            srv = Server((host, port), Handler)
            break
        except OSError:
            if single.answers(port):
                print(' The program is already running - opening it in the browser.')
                if not PHONE:
                    open_browser('http://localhost:%d' % port)
                    os._exit(0)
            time.sleep(0.5)
    if srv is None and not PHONE:                  # another program took this port: the next free one
        for p in range(port + 1, port + 10):
            try:
                srv = Server((host, p), Handler)
                print(' Port %d is used by another program - using %d.' % (port, p))
                errlog.log('server', 'port %d is used by another program: using %d' % (port, p))
                port = p
                break
            except OSError:
                continue
    if srv is None:
        raise RuntimeError('Port %d is used by another program (config.json: "port")' % port)
    if not PHONE:
        try:
            threading.Thread(target=Server6(('::1', port), Handler).serve_forever, daemon=True, name='localhost6').start()
        except (OSError, RuntimeError):            # a computer without IPv6: its browser does not try it either
            pass
    return srv, port


def main():
    cloudsync.PATHS.update(config=CONFIG_PATH, db=DB_PATH, files=FILES_DIR, on_file=auto_read)
    handoff.META_KEYS = tuple(k for k in META_KEYS if k not in ('rx_off_x', 'rx_off_y'))   # printer offsets belong to each PC
    relink.check(CFG, DB_PATH)
    import activate
    if activate.needed(CFG, handoff.settings(CFG, DB_PATH) is not None):    # a new clinic: the activation code first
        got = activate.run(CONFIG_PATH, int(CFG['port']), (lambda u: None) if '--no-browser' in sys.argv else open_browser, keep=True)
        if got.get('kind') == 'dental':
            import dental
            activate.stop()
            if '--no-browser' not in sys.argv:         # the page is open already and goes on by itself
                sys.argv.append('--no-browser')
            single.leave()
            sys.exit(dental.become(ROOT, got))
        CFG.update(load_config())
    handoff.TITLE = 'فهو يشفين' + (' — ' + CFG['clinic_name'] if CFG.get('clinic_name') else '')
    moved = os.path.join(os.path.dirname(DB_PATH), '.moved')
    if os.path.exists(moved) and os.path.exists(DB_PATH):       # just moved to the shared server: its change list starts here
        try:
            c0 = sqlite3.connect(DB_PATH)
            c0.execute("DELETE FROM meta WHERE k='ops_cursor'")
            c0.commit()
            c0.close()
            follow = os.path.join(os.path.dirname(DB_PATH), '.moved_follow')
            hj = os.path.join(os.path.dirname(DB_PATH), 'handoff.json')
            if os.path.exists(follow):      # a follower: its own changes are added on top of the server's copy
                with open(hj, 'w') as f:
                    json.dump({'seq': 0, 'sig': [0, 0]}, f)
                os.remove(follow)
            elif os.path.exists(hj):        # the first device: its copy is the one uploaded
                os.remove(hj)
            os.remove(moved)
        except Exception as e:
            print(' After the move: %s' % e)
    handoff.CTX['locate'] = locate_file
    if not PHONE and handoff.settings(CFG, DB_PATH) and not handoff._count(DB_PATH):      # nothing here yet: a page meanwhile
        activate.wait_page(int(CFG['port']), None if '--no-browser' in sys.argv or activate.ACT.get('srv') else open_browser)
        opened = bool(activate.ACT.get('srv'))
    else:
        opened = bool(activate.ACT.get('srv'))
    handoff.startup(CFG, DB_PATH, FILES_DIR, WRITE_LOCK)     # several PCs: fetch the newest data before opening it
    conn = db()
    init_schema(conn)
    try:
        activate.apply_profile(conn, CFG)
    except Exception as e:
        print(' Clinic profile:', e)
    try:
        # this device's own code (config.json, from its activation) wins: a copy of the data downloaded from another
        # device carries THAT device's code in it, which may be an old one — it must never replace this one's
        cu, ct = (CFG.get('sync_url') or '').strip(), (CFG.get('sync_token') or '').strip()
        if cu and ct and cloudsync.is_sb(cu):
            if cloudsync.config(conn) != (cu, ct):
                cloudsync.meta_set(conn, 'sync_url', cu)
                cloudsync.meta_set(conn, 'sync_token', ct)
                conn.commit()
        else:
            u, t = cloudsync.config(conn)
            if u and t:
                handoff.remember_link(CONFIG_PATH, u, t)
    except Exception as e:
        print(' ', e)
    try:            # newer data from the old program (app/incoming/*.json), each file once
        import import_add
        for name, st in import_add.run(conn, handoff.can_sync()):
            print(' Imported', name, st)
    except Exception as e:
        print(' Import of app/incoming failed:', e)
    if handoff.can_sync():  # one appointment per patient per day: older duplicates are removed
        try:
            n = cloudsync.dedupe(conn)
            conn.commit()
            if n:
                print(' Duplicate appointments removed:', n)
        except Exception as e:
            print(' Duplicate appointments not checked:', e)
    conn.close()
    port = int(CFG['port'])
    activate.stop()               # the «downloading the clinic's data» page gives the port back to the program
    srv, port = listen(port)
    CFG['port'] = port

    def my_address():             # where the other PCs of the clinic can fetch a file that left the server
        ips = local_ips()
        handoff.CTX['lan'] = ('http://%s:%d' % (ips[0], port)) if ips else ''
    for name, job in (('backup', backup_loop), ('cleanup', cleanup_loop), ('profile', profile_loop), ('move', move_watch),
                      ('shortcut', desktop_shortcut)) + (() if PHONE else (('address', my_address),)):
        threading.Thread(target=job, daemon=True, name=name).start()
    if not PHONE:                 # (the phone's pictures stay in its own 500 MB store)
        handoff.CTX['on_gone'] = keep_local      # an image another PC took off Google: this PC keeps its copy too
    threading.Thread(target=watchdog, args=(port,), daemon=True, name='watchdog').start()
    newfeats.start()
    cloudsync.GATE = handoff.can_sync
    threading.Thread(target=cloudsync.loop, args=(connect, DB_PATH, WRITE_LOCK), daemon=True).start()
    errlog.watch({'sync': cloudsync.STATE, 'handoff': handoff.STATE, 'update': updater.STATE, 'backup': BACKUP_STATE},
                 connect, DB_PATH, WRITE_LOCK, can_write=lambda: not handoff.STATE['readonly'])
    if handoff.STATE['enabled']:
        threading.Thread(target=handoff.loop, daemon=True).start()
        handoff.install_close_handler()
        bell.start(CFG)
    try:
        import diag
        diag.start(connect, DB_PATH, WRITE_LOCK)         # hourly error summary to the Google sheet "diag"
    except Exception as e:
        print(' Error summary not started: %s' % e)
    print('=' * 60)
    print(' Clinic server is running - do not close this window')
    print(' On this computer:     http://localhost:%d' % port)
    if not PHONE:
        for ip in local_ips():
            print(' From other devices:   http://%s:%d' % (ip, port))
    print(' Database: %s' % DB_PATH)
    print('=' * 60)
    if '--no-browser' not in sys.argv and not opened:      # (the waiting page turns into the program by itself)
        try:
            open_browser('http://localhost:%d' % port)
        except Exception:
            pass
    try:
        features.USAGE_SINK = ai_usage_note
        updater.loop()
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


class _Here:
    """this program's functions, for newfeats (sys.modules does not know them where the phone app runs this file)"""
    def __getattr__(self, k):
        try:
            return globals()[k]
        except KeyError:
            raise AttributeError(k)


newfeats.S = sheets.S = _Here()


if __name__ == '__main__':
    main()
