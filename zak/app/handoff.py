# -*- coding: utf-8 -*-
"""
Several clinic PCs taking turns — one at a time — through Google Drive (Python standard library only).

  * The PC that runs the program holds the "lease" (kept by the Apps Script, one holder at a time).
  * While it runs it uploads the whole database (gzip, ≈2 MB) every 2 minutes when something changed,
    plus every new attached file (scans, PDFs).
  * When another PC starts, it asks for the lease. If the first PC is still on, it is asked to hand over:
    it uploads a final copy, becomes read-only, and the new PC downloads the newest copy + missing files.
  * The closing PC uploads a last copy (Close button in the program, or closing the black window).

Nothing changes on a PC with no online link configured: the program works exactly as before.
"""
import base64, datetime, gzip, hashlib, http.client, json, os, shutil, socket, sqlite3, sys, tempfile, threading, time, urllib.error, uuid

import bell, cloudsync

PUSH_EVERY = 30           # seconds between uploads (only when the database changed); old copies are deleted for good by the script
ALIVE_MS = 90 * 1000      # a holder silent for longer than this is considered switched off
HANDOVER_WAIT = 180       # seconds a starting PC waits for the other PC to upload and hand over (while that PC is still alive)
POLL = 4                  # seconds between lease checks while waiting
STATE = {'enabled': False, 'holder': False, 'readonly': False, 'offline': False, 'conflict': False,
         'other': '', 'seq': 0, 'last_push': None, 'error': None, 'files_up': 0, 'files_down': 0,
         'multi': False, 'pending': 0, 'opseq': 0, 'last_sync': None, 'last_ok_t': time.time()}
META_KEYS = ()            # settings copied between devices (set by the server)
SNAPSHOT_EVERY = 3 * 3600  # several devices: a full copy on Google Drive for new devices and safety
_push_lock = threading.Lock()
CTX = {}


_ID = {}


def pc_id():
    """this computer's own mark among the clinic's devices. Kept in data/ once made: the network card it was made from can
    change (a USB adapter, Wi-Fi switched off), and the same computer then looked like a new device"""
    if os.environ.get('CLINIC_PC_ID'):
        return os.environ['CLINIC_PC_ID']
    if not _ID.get('id'):
        from common import read_json, write_json
        host = socket.gethostname()
        here = os.path.normcase(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        p = os.path.join(here, 'data', 'device.json')
        have = read_json(p, None) if os.path.exists(p) else None
        if have and have.get('id') and have.get('host') == host and have.get('dir', here) == here:
            _ID['id'] = have['id']
        elif not have and os.path.exists(os.path.join(here, 'data', 'clinic.db')):      # known to the server by this mark until now
            _ID['id'] = hashlib.sha1(('%s|%s' % (host, uuid.getnode())).encode()).hexdigest()[:16]
        else:       # a new folder, or one copied from another place: two copies with one mark would not see each other's changes
            _ID['id'] = uuid.uuid4().hex[:16]
        if (have or {}).get('dir') != here or have.get('id') != _ID['id']:
            try:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                write_json(p, {'host': host, 'dir': here, 'id': _ID['id']})
            except OSError:
                pass
    return _ID['id']


def pc_name():
    return os.environ.get('CLINIC_PC_NAME') or socket.gethostname()


# ------------------------------------------------------------------ settings + local state
def settings(cfg, db_path):
    """link + token: config.json first (travels with the folder), otherwise the database of this PC"""
    url, token = (cfg.get('sync_url') or '').strip(), (cfg.get('sync_token') or '').strip()
    if (not url or not token) and os.path.exists(db_path):
        try:
            c = sqlite3.connect(db_path)
            r = dict(c.execute("SELECT k, v FROM meta WHERE k IN ('sync_url','sync_token')").fetchall())
            c.close()
            url, token = url or (r.get('sync_url') or ''), token or (r.get('sync_token') or '')
        except Exception:
            pass
    if cfg.get('handoff') is False:
        return None
    return (url, token) if url and token else None


def remember_link(config_path, url, token):
    """keep the online link in config.json too, so a copied folder knows where to fetch the data"""
    from common import read_json, write_json
    c = read_json(config_path, {}) or {}
    if c.get('sync_url') == url and c.get('sync_token') == token:
        return
    c['sync_url'], c['sync_token'] = url, token
    write_json(config_path, c, indent=2)


def _state_path(db_path):
    return os.path.join(os.path.dirname(db_path), 'handoff.json')


def load_local(db_path):
    if not os.path.exists(_state_path(db_path)):           # taken away on purpose (a new link): no spare copy then
        return {'seq': 0, 'sig': None}
    from common import read_json
    return read_json(_state_path(db_path), None) or {'seq': 0, 'sig': None}


def save_local(db_path, st):
    from common import write_json
    write_json(_state_path(db_path), st)


def db_sig(db_path):
    out = []
    for p in (db_path, db_path + '-wal'):
        try:
            s = os.stat(p)
            out.append([int(s.st_mtime * 1000), s.st_size])
        except OSError:
            out.append(None)
    return out


# ------------------------------------------------------------------ talking to Google
def _call(action, timeout=120, **kw):
    url, token = CTX['link']
    return cloudsync.call(url, token, action, timeout=timeout, pc=pc_id(), name=pc_name(), **kw)


def _push_db(b64, **kw):
    """the full copy; on Supabase in parts of 700 KB (one request stays small on a weak line)"""
    if not cloudsync.is_sb(CTX['link'][0]) or len(b64) <= 700000:
        return _call('db_push', timeout=300, data=b64, **kw)
    SZ = 700000
    parts = (len(b64) + SZ - 1) // SZ
    r = None
    for i in range(parts):
        r = _call('db_push', timeout=180, data=b64[i * SZ:(i + 1) * SZ], part=i, parts=parts, **kw)
    return r


def alive_other(L):
    return bool(L.get('holder')) and L['holder'] != pc_id() and cloudsync.now_ms() - int(L.get('beat') or 0) < ALIVE_MS


def snapshot(db_path, src=None):
    """the whole database, compressed. src: an open connection that has begun reading — the copy is then of that moment,
    whatever is saved meanwhile (nobody has to wait for it)"""
    fd, tmp = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    own = src is None
    try:
        src, dst = src or sqlite3.connect(db_path), sqlite3.connect(tmp)
        try:
            src.backup(dst)
            dst.execute('PRAGMA journal_mode=DELETE')
        finally:
            dst.close()
            if own:
                src.close()
        with open(tmp, 'rb') as f:
            return gzip.compress(f.read(), 6)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _count(db_path):
    if not os.path.exists(db_path):
        return 0
    try:
        c = sqlite3.connect(db_path)
        try:
            return c.execute('SELECT COUNT(*) FROM patients').fetchone()[0]
        finally:
            c.close()
    except Exception:
        return 0


def patient_count(db_path):
    """(asked by the phone app too, which refuses to open with 0 patients on its first start: a clinic that is really
    new — the server said so — answers -1 there and opens)"""
    n = _count(db_path)
    return -1 if n == 0 and CTX.get('new_clinic') else n


def push_db(force=False, final=False):
    """upload the database if it changed since the last upload/download.
    final: this PC is read-only from now on (hand-over / Close), so its copy is complete on Google —
    closing the program changes the file stamp afterwards, which must not look like unsent changes next time"""
    db_path = CTX['db']
    if _count(db_path) == 0:            # never let an empty database replace the clinic's data on Google
        STATE['error'] = 'Empty database - not uploaded'
        return False
    with _push_lock:
        st = load_local(db_path)
        sig = db_sig(db_path)
        if not force and sig == st.get('sig'):
            if final and not st.get('clean'):
                st['clean'] = True
                save_local(db_path, st)
            return False
        t0 = time.time()
        with CTX['write_lock']:                 # a consistent copy: no write in the middle
            data = snapshot(db_path)
        if time.time() - t0 > 3:
            try:
                import errlog
                errlog.log('slow', 'copying the database for upload held saving for %.1f s' % (time.time() - t0))
            except Exception:
                pass
        r = _push_db(base64.b64encode(data).decode('ascii'))
        st.update(seq=int(r['seq']), sig=sig, clean=final)
        save_local(db_path, st)
        _save_base(db_path, gzip.decompress(data))
        STATE.update(seq=st['seq'], last_push=datetime.datetime.now().strftime('%H:%M'), push_t=time.time())
        return True


def _save_base(db_path, raw):
    try:
        import recover
        recover.save_base(db_path, raw)
    except Exception as e:
        _log('base', 'could not keep the copy of the uploaded data: %s' % e)


def _log(kind, text):
    try:
        import errlog
        errlog.log(kind, text)
    except Exception:
        pass


PART = 150000          # characters of each part: small answers get through a weak mobile connection


def _read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def db_pull_parts():
    """the newest full copy, in small parts (a big answer is often cut on mobile data). Each part is asked
    again until it arrives (up to ~15 times), and parts already received are kept on disk, so a new start
    goes on from where it stopped. An older script without parts answers with the whole copy at once."""
    def ask(i):
        for n in range(15):
            try:
                return _call('db_pull', timeout=90, part=i, size=PART)
            except Exception as e:
                no_net = isinstance(e, urllib.error.URLError) and not isinstance(getattr(e, 'reason', None), (socket.timeout, TimeoutError, ConnectionError))
                if n == 14 or no_net or isinstance(e, RuntimeError):     # no internet at all, or Google said no
                    raise
                print(' (part %d not received - trying again %d)' % (i + 1, n + 1))
                time.sleep(min(2 + 2 * n, 15))
    cache = os.path.join(os.path.dirname(CTX['db']), 'download-parts')
    done = _read_json(os.path.join(cache, 'complete.json'))
    if done and time.time() - float(done.get('at') or 0) < 1800:
        # the phone app has just downloaded every part itself (its own connections are much faster there)
        d = os.path.join(cache, _part_dir('%s_%s_%d' % (done.get('file'), done.get('seq'), PART)))
        try:
            parts = []
            for i in range(int(done['parts'])):
                with open(os.path.join(d, '%03d' % i)) as f:
                    parts.append(f.read())
            r = dict(done, ok=True, data=''.join(parts))
            shutil.rmtree(cache, ignore_errors=True)
            print(' The data downloaded by the phone app are used (%d parts).' % int(done['parts']))
            return r
        except Exception as e:
            print(' The parts downloaded by the phone app are not complete (%s) - downloading here.' % e)
    print(' Downloading the data: part 1 ...')
    r = ask(0)
    if 'parts' not in r or int(r.get('parts') or 1) <= 1:
        return r
    n = int(r['parts'])
    key = _part_dir('%s_%s_%d' % (r.get('file') or 'x', r.get('seq'), PART))
    if not os.path.isdir(os.path.join(cache, key)):
        shutil.rmtree(cache, ignore_errors=True)
    os.makedirs(os.path.join(cache, key), exist_ok=True)
    path = lambda i: os.path.join(cache, key, '%03d' % i)
    with open(path(0), 'w') as f:
        f.write(r.get('data') or '')
    for i in range(1, n):
        if os.path.exists(path(i)):
            continue
        x = ask(i)
        if x.get('file') != r.get('file'):          # a newer copy was saved meanwhile: start again with it
            return db_pull_parts()
        with open(path(i) + '.tmp', 'w') as f:
            f.write(x.get('data') or '')
        os.replace(path(i) + '.tmp', path(i))
        STATE['progress'] = '%d/%d' % (i + 1, n)
        print(' Downloading the data: part %d of %d' % (i + 1, n))
    parts = []
    for i in range(n):
        with open(path(i)) as f:
            parts.append(f.read())
    r['data'] = ''.join(parts)
    shutil.rmtree(cache, ignore_errors=True)
    return r


def _part_dir(name):
    """the server's copy is named like «sb:39» — Windows allows no «:» in a folder name (WinError 267)"""
    if os.name == 'nt':
        import re
        return re.sub(r'[:<>"/\\|?*]', '-', name)
    return name


def _pull(L, unsent):
    """pull_db with "unsent" passed beside it: the phone app wraps pull_db with a one-argument function"""
    CTX['_unsent'] = bool(unsent)
    try:
        return pull_db(L)
    finally:
        CTX.pop('_unsent', None)


def pull_db(L, unsent=None):
    """download the newest data. unsent: this PC had changes that were never uploaded —
    they are added on top of the downloaded data (recover.py) and uploaded with the next upload"""
    if unsent is None:
        unsent = CTX.get('_unsent', False)
    db_path = CTX['db']
    kept = None
    r = db_pull_parts()
    if not r.get('data'):
        return False
    raw = gzip.decompress(base64.b64decode(r['data']))
    part = db_path + '.part'
    with open(part, 'wb') as f:
        f.write(raw)
    c = sqlite3.connect(part)
    ok = c.execute('PRAGMA quick_check').fetchone()[0]
    c.close()
    if ok != 'ok':
        os.remove(part)
        raise RuntimeError('downloaded database is damaged (%s)' % ok)
    if _count(part) == 0 and _count(db_path) > 0:      # an empty copy never replaces real data
        os.remove(part)
        raise RuntimeError('the copy on Google Drive is empty - kept the data of this device')
    if os.path.exists(db_path):                 # keep this PC's old copy, just in case
        keep = os.path.join(os.path.dirname(db_path), 'before-download')
        os.makedirs(keep, exist_ok=True)
        c = sqlite3.connect(db_path)
        kept = os.path.join(keep, 'clinic_%s.db' % datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S'))
        d = sqlite3.connect(kept)
        c.backup(d)
        d.close()
        c.close()
        olds = sorted(os.listdir(keep))
        for o in olds[:-5]:
            try:
                os.remove(os.path.join(keep, o))
            except OSError:
                pass
    for x in (db_path + '-wal', db_path + '-shm'):
        if os.path.exists(x):
            os.remove(x)
    os.replace(part, db_path)
    if r.get('ops_on'):                         # several devices: this copy includes the changes up to opseq
        c = _conn()
        try:
            prepare_multi(c, int(r.get('opseq') or 0))
            c.commit()
        finally:
            c.close()
    save_local(db_path, {'seq': int(r['seq']), 'sig': db_sig(db_path)})
    STATE['seq'] = int(r['seq'])
    print(' Downloaded the newest data (saved by %s)' % (r.get('by') or 'another PC'))
    merged = None
    if unsent and kept:
        try:
            import recover
            merged = recover.merge_into(db_path, kept, recover.base_path(db_path))
        except Exception as e:
            print(' Could not add the changes of this PC automatically (%s) - they are kept in data/before-download.' % e)
            _log('recover', 'automatic merge failed: %s' % e)
    _save_base(db_path, raw)
    if merged:
        save_local(db_path, {'seq': int(r['seq']), 'sig': 'merged'})     # never equal to a real stamp: uploaded within 30 seconds
        print(' Added the changes that were never uploaded from this PC: %s' % merged)
        _log('recover', 'unsent changes of this PC added to the newer data: %s' % merged)
    return True


def _remote_name(rel):
    return rel.replace('\\', '/').replace('/', '__')


def local_files(files_dir):
    local = {}
    if os.path.isdir(files_dir):
        for dp, _, fns in os.walk(files_dir):
            for fn in fns:
                if fn.endswith('.part'):
                    continue
                full = os.path.join(dp, fn)
                local[_remote_name(os.path.relpath(full, files_dir))] = full
    return local


def skip_up(files_dir):
    """files this PC had before it moved to the shared server: they stay on the PCs (and on Google), not sent again"""
    if 'skip_up' not in CTX:
        try:
            with open(os.path.join(os.path.dirname(files_dir), 'files_moved.json'), encoding='utf-8') as f:
                CTX['skip_up'] = set(json.load(f))
        except Exception:
            CTX['skip_up'] = set()
    return CTX['skip_up']


def sync_files(files_dir, up=True, down=True, limit=None):
    r0 = _call('files_list', lan=CTX.get('lan') or '')
    CTX['peers'] = [x for x in (r0.get('peers') or []) if x and x != CTX.get('lan')]
    names = set(r0.get('names') or []) | set(r0.get('temp') or [])
    gone = set(r0.get('gone') or [])            # images taken off Google on purpose (read by AI, 2 days old)
    CTX['remote'] = names | gone                # what Google holds — so the 20-second tick can skip the listing
    CTX['gone'] = gone
    CTX['temp'] = set(r0.get('temp') or [])     # old ones a PC of the clinic brought back for a day
    CTX['list_t'] = time.time()
    local = local_files(files_dir)
    if gone and CTX.get('on_gone'):             # this device keeps its copy in the patients' images folder
        for name, full in list(local.items()):
            if name in gone:
                try:
                    CTX['on_gone'](os.path.relpath(full, files_dir).replace(os.sep, '/'))
                    local.pop(name)
                except Exception as e:
                    _log('files', 'keeping %s: %s' % (name, e))
    n = 0
    if up:
        skip = skip_up(files_dir)
        bad = CTX.setdefault('up_bad', {})              # a picture the server refused: tried again later, the others go on
        for name, full in local.items():
            if name not in names and name not in gone and name not in skip and name not in bell.SENDING:
                k, t = bad.get(name, (0, 0))
                if k and time.time() - t < min(60 * 2 ** k, 3600):
                    continue
                try:
                    with open(full, 'rb') as f:
                        _call('file_put', timeout=120 if cloudsync.is_sb(CTX['link'][0]) else 300, fname=name, data=base64.b64encode(f.read()).decode('ascii'))
                except (RuntimeError, OSError) as e:
                    if isinstance(e, OSError) and not isinstance(e, (FileNotFoundError, PermissionError)):
                        raise                           # no internet: all of them wait
                    bad[name] = (k + 1, time.time())
                    if not k:
                        _log('files', 'picture %s not uploaded: %s' % (name, e))
                    continue
                bad.pop(name, None)
                names.add(name)
                STATE['files_up'] += 1
                n += 1
                if limit and n >= limit:
                    break
    if down:
        for name in list(names):
            if name not in local:
                rel = name.replace('__', os.sep)
                dst = os.path.normpath(os.path.join(files_dir, rel))
                if not dst.startswith(os.path.normpath(files_dir)):
                    continue
                r = _call('file_get', timeout=300, fname=name)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst + '.part', 'wb') as f:
                    f.write(base64.b64decode(r['data']))
                os.replace(dst + '.part', dst)
                STATE['files_down'] += 1


def files_changed(rel=None):
    """a picture was attached on this device (server.save_file): sent at once (bell.py), or in the next round"""
    if not (rel and bell.send_picture(rel)):
        CTX['up_t'] = 0
    wake()


def upload_new_files(limit=3):
    """while running: upload attached files the server does not have yet — no listing when nothing is new, and the
    folder itself is looked through only after something was attached (or every 3 minutes)"""
    if time.time() - CTX.get('up_t', 0) < 180:
        return
    if 'remote' in CTX:
        new = set(local_files(CTX['files'])) - CTX['remote'] - skip_up(CTX['files']) - bell.SENDING
        bad, now = CTX.get('up_bad', {}), time.time()
        if not [x for x in new if x not in bad or now - bad[x][1] >= min(60 * 2 ** bad[x][0], 3600)]:
            CTX['up_t'] = time.time()
            return
    sync_files(CTX['files'], up=True, down=False, limit=limit)


# ------------------------------------------------------------------ asking the person at the PC
TITLE = 'فهو يشفين'


def ask(text, title=None):
    title = title or TITLE
    if os.name == 'nt':
        try:
            import ctypes
            return ctypes.windll.user32.MessageBoxW(0, text, title, 0x04 | 0x30 | 0x40000 | 0x100000) == 6   # Yes/No, warning, topmost, RTL
        except Exception:
            pass
    try:
        # phone (Termux): the terminal cannot join Arabic letters, so the question is repeated in English
        return input(text + '\n\nThe program is running on another PC. Move it to this device? (that PC saves its data and stops) [y/n] ').strip().lower().startswith('y')
    except EOFError:
        return True


def choose_offline():
    """start-up without internet: 'retry', 'exit' or 'offline' (work on this PC's data, at the user's own risk)"""
    text = ('لا يوجد اتصال بالإنترنت الآن، فلم يُتأكد من وجود بيانات أحدث على الخادم.\n\n'
            'Retry : إعادة المحاولة (بعد التأكد من الإنترنت)\n'
            'Abort : خروج من البرنامج\n'
            'Ignore : الاستمرار بدون نت على مسؤوليتك\n\n'
            'إن استمررت بدون نت: لا تستخدموا أي حاسبة أخرى أو الهاتف حتى يعود الإنترنت هنا وتُرفع البيانات، '
            'وإلا ستضيع بيانات المرضى المدخلة في إحدى الحاسبتين.')
    if os.name == 'nt':
        try:
            import ctypes
            r = ctypes.windll.user32.MessageBoxW(0, text, TITLE + ' — لا يوجد إنترنت',
                                                 0x02 | 0x30 | 0x100 | 0x40000 | 0x100000)   # Abort/Retry/Ignore, warning, Retry default
            return {3: 'exit', 4: 'retry', 5: 'offline'}.get(r, 'retry')
        except Exception:
            pass
    # the phone (and any other system): two yes/no questions, shown by the app as its own dialogs
    if ask('لا يوجد اتصال بالإنترنت الآن، فلم يُتأكد من وجود بيانات أحدث على الخادم.\n\nإعادة المحاولة؟'):
        return 'retry'
    if ask('الاستمرار بدون نت على مسؤوليتك؟\n\nلا تستخدموا أي جهاز آخر حتى يعود الإنترنت هنا وتُرفع البيانات.\n(لا = خروج من البرنامج)'):
        return 'offline'
    return 'exit'


def choose_unsent(name, beat_ms):
    """another PC stopped without uploading: 'retry' (look again), 'exit' or 'continue' here"""
    when = datetime.datetime.fromtimestamp(beat_ms / 1000).strftime('%Y-%m-%d %H:%M') if beat_ms else '?'
    text = ('الحاسبة «%s» لم تُغلق البرنامج بشكل صحيح، وقد تكون فيها بيانات مرضى لم تُرفع.\n'
            'آخر اتصال لها: %s\n\n'
            'الأفضل: شغّل البرنامج على تلك الحاسبة مع الإنترنت لترفع بياناتها، ثم أغلقه من زر الإغلاق، ثم عد إلى هنا.\n\n'
            'Retry : إعادة الفحص (بعد أن ترفع تلك الحاسبة بياناتها)\n'
            'Abort : خروج من البرنامج\n'
            'Ignore : الاستمرار هنا على مسؤوليتك\n\n'
            'إن استمررت هنا: بيانات تلك الحاسبة لا تضيع، وتُضاف تلقائياً عند تشغيلها لاحقاً مع الإنترنت، '
            'لكنها لن تظهر هنا حتى ذلك الحين.') % (name, when)
    if os.name == 'nt':
        try:
            import ctypes
            r = ctypes.windll.user32.MessageBoxW(0, text, TITLE + ' — بيانات لم تُرفع',
                                                 0x02 | 0x30 | 0x100 | 0x40000 | 0x100000)
            return {3: 'exit', 4: 'retry', 5: 'continue'}.get(r, 'retry')
        except Exception:
            pass
    if ask(text.split('Retry')[0].strip() + '\n\nإعادة الفحص؟'):
        return 'retry'
    if ask('الاستمرار هنا على مسؤوليتك؟\n(لا = خروج من البرنامج)'):
        return 'continue'
    return 'exit'


def tell(text, title=None):
    title = title or TITLE
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text, title, 0x40 | 0x40000 | 0x100000)
            return
        except Exception:
            pass
    print(' ' + text)


def wait_handover(L):
    """the other PC was asked to hand over: wait while it uploads its last data.
    Waits as long as that PC is still alive (it beats every 20 s; uploading 2 MB on a slow line can take a minute),
    up to HANDOVER_WAIT seconds; takes over by force only when the other PC is silent (switched off / no internet)."""
    other = L.get('name') or 'the other PC'
    print(' Waiting for %s to upload its last data ...' % other)
    t0 = time.time()
    while time.time() - t0 < HANDOVER_WAIT:
        time.sleep(POLL)
        L = _call('lease')
        if L.get('holder') == pc_id():
            return L
        if not alive_other(L):
            print(' %s stopped answering - taking over.' % other)
            break
    else:
        print(' %s did not finish in %d seconds - taking over anyway.' % (other, HANDOVER_WAIT))
    return _call('claim', force=True)


# ------------------------------------------------------------------ start-up (before the database is opened)
def startup(cfg, db_path, files_dir, write_lock):
    link = settings(cfg, db_path)
    CTX.update(db=db_path, files=files_dir, write_lock=write_lock, link=link)
    if not link:
        return
    STATE['enabled'] = True
    _put_aside_damaged(db_path)
    if open_here(db_path):                      # this device has its data and its place in the change list
        return
    n = 0
    while True:
        r = _startup_once(db_path, files_dir)
        if r is None:
            return
        STATE['offline'] = r == 'offline'
        if _count(db_path) == 0:
            # nothing here yet: never open an empty program (it would ask for new PINs …) — wait for the data
            n += 1
            if r == 'offline':
                STATE['error'] = 'لا يوجد اتصال بالإنترنت — يُعاد الاتصال وحده (محاولة %d)' % n
            print(' The clinic\'s data could not be fetched yet (%s) - trying again ...' % (STATE['error'] or r))
            time.sleep(min(4 + 2 * n, 20))
            continue
        if r == 'error':
            return                              # this device's own data open; the reason is shown on the page
        STATE['error'] = 'No internet'
        c = choose_offline()
        if c == 'exit':
            print(' No internet - closed by the user.')
            sys.exit(0)
        if c == 'offline':
            print(' No internet - working on the data already on this PC (chosen by the user).')
            try:
                import errlog
                errlog.log('net', 'started without internet - the user chose to continue offline')
            except Exception:
                pass
            return
        print(' Retrying ...')
        STATE['offline'] = False


def open_here(db_path):
    """a device that already exchanges its changes opens at once on its own data — no question to the server first, so
    a start without internet (or with a renewed sync code) is the same: the exchange begins, and goes on trying, in
    the background. Returns False when the start needs the server (the first start of this device)."""
    if not os.path.exists(db_path) or os.path.exists(_full_flag(db_path)):
        return False
    _drop_empty(db_path)
    try:
        if not os.path.exists(db_path) or get_cursor() is None:
            return False
        import opsync
        from common import init_schema
        c = _conn()
        try:
            with CTX['write_lock']:
                init_schema(c)                        # (before: what an update adds used to be exchanged from the second start only)
                opsync.install(c, META_KEYS)          # new columns since the last start are included
                c.commit()
        finally:
            c.close()
        STATE.update(multi=True, holder=True, readonly=False, opseq=get_cursor() or 0, seq=int(load_local(db_path).get('seq') or 0))
        return True
    except Exception as e:
        _log('sync', 'opening on this device\'s data: %s' % e)
        STATE.update(multi=False, holder=False)
        return False


def _put_aside_damaged(db_path):
    """a database that cannot be read (power cut, bad disk) is kept under another name and the clinic's data are fetched
    again from the server, instead of a program that does not start"""
    if not os.path.exists(db_path):
        return
    try:
        c = sqlite3.connect(db_path, timeout=15)
        try:
            c.execute('SELECT count(*) FROM sqlite_master').fetchone()
            for t in ('meta', 'patients', 'visits'):
                try:
                    c.execute('SELECT count(*) FROM %s' % t).fetchone()
                except sqlite3.OperationalError as e:
                    if 'no such table' not in str(e):
                        raise
        finally:
            c.close()
    except sqlite3.OperationalError as e:            # busy / locked: not damaged
        if 'malformed' not in str(e) and 'disk image' not in str(e):
            return
        _aside(db_path, e)
    except sqlite3.DatabaseError as e:
        _aside(db_path, e)


def _aside(db_path, e):
    to = '%s.damaged-%s' % (db_path, datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    for x in ('', '-wal', '-shm'):
        try:
            if os.path.exists(db_path + x):
                os.replace(db_path + x, to + x)
        except OSError:
            pass
    print(' The database of this device could not be read (%s) - kept as %s; the data are fetched again.' % (e, os.path.basename(to)))
    _log('crash', 'database not readable (%s): put aside as %s, fetched again from the server' % (e, os.path.basename(to)))


def _full_flag(db_path):
    return os.path.join(os.path.dirname(db_path), '.full_start')


def check_list_once():
    """once after a start: does the server keep a change list for this clinic? (a clinic put on a new server from an
    old copy has none: the next start then begins it, as a first start does)"""
    if CTX.get('list_checked'):
        return
    L = _call('lease', timeout=25)
    CTX.setdefault('snap_t', float(L.get('t') or 0) / 1000.0)       # when the last full copy was made, by any device
    if not L.get('ops_on'):
        open(_full_flag(CTX['db']), 'w').close()
        raise RuntimeError('The server has no change list for this clinic yet - close the program and open it again')
    CTX['list_checked'] = True


def _startup_once(db_path, files_dir):
    print(' Checking for newer data online ...')
    try:
        L = _call('lease', timeout=25)          # weak internet: give up quickly and open on this PC's data
        if not CTX.get('legacy'):
            return start_multi(L, db_path, files_dir)
        if alive_other(L):
            if not ask('البرنامج يعمل الآن على الحاسبة: %s\n\nهل تريد نقله إلى هذه الحاسبة؟\n'
                       'ستحفظ تلك الحاسبة آخر بياناتها ثم تتوقف عن التعديل.' % (L.get('name') or '?')):
                print(' Not taken over - closing.')
                sys.exit(0)
            L2 = _call('claim', force=False)
            L = L2 if L2.get('holder') == pc_id() else wait_handover(L)
        while L.get('holder') and L['holder'] != pc_id() and not alive_other(L):
            # that PC was never closed with its Close button (no internet, power cut): it may hold data not uploaded
            c = choose_unsent(L.get('name') or '?', int(L.get('beat') or 0))
            if c == 'exit':
                print(' Closed: %s should be started first, with internet, to upload its data.' % (L.get('name') or '?'))
                sys.exit(0)
            if c == 'continue':
                _log('net', 'started although %s may hold data not uploaded (chosen by the user)' % (L.get('name') or '?'))
                break
            L = _call('lease', timeout=25)
            if alive_other(L):
                return _startup_once(db_path, files_dir)        # that PC is running now: ask to move the program here
        if L.get('holder') != pc_id():
            L = _call('claim', timeout=25, force=True)
        STATE['holder'] = True
        st = load_local(db_path)
        rs, ls = int(L.get('seq') or 0), int(st.get('seq') or 0)
        if rs > ls or (rs and not os.path.exists(db_path)) or (rs and ls > rs):
            # ls > rs: this PC counted on another (older) link — the data on this link wins, this PC's changes are added
            unsent = (bool(st.get('sig')) and not st.get('clean') and db_sig(db_path) != st['sig']) or ls > rs
            if unsent:
                print(' This PC had changes that were never uploaded - adding them to the newer data ...')
            _pull(L, unsent)
        else:
            STATE['seq'] = int(st.get('seq') or 0)
        try:       # only the list of pictures on the server: the pictures themselves come in the background after the start
            sync_files(files_dir, up=False, down=False)
        except Exception as e:
            print(' Attached files: list not read (%s) - will retry later' % e)
    except SystemExit:
        raise
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        print(' No internet (%s)' % e)
        return 'offline'
    except Exception as e:
        if 'Unknown action' in str(e):          # the online script is older than this program: work as a single PC
            STATE['enabled'] = False
            print(' Hand-over between PCs is off: update Code.gs in the online version first.')
            return
        STATE['error'] = str(e)
        print(' Hand-over check failed: %s' % e)
        return 'error'


# ------------------------------------------------------------------ while running
def can_sync():
    """the appointment/phone sync may only run on the PC holding the lease (several devices: on every device)"""
    return not STATE['enabled'] or STATE['multi'] or (STATE['holder'] and not STATE['readonly'])


def hand_over():
    """another PC asked for the program: freeze, upload the last copy, release"""
    STATE['readonly'] = True
    push_db(force=True, final=True)         # if this fails the other PC takes over by itself once this PC is silent
    try:
        sync_files(CTX['files'], up=True, down=False)
    except Exception:
        pass
    _call('release')
    STATE['holder'] = False
    print(' Handed over to %s - this PC is now read-only. Restart the program here to take it back.' % STATE['other'])


NET = {'fails': 0}
OFFLINE_AFTER = 3          # consecutive failed beats (~1 minute) before the PC is shown as offline


SAID = {}


def _once(what, e, every=1800):
    """the same trouble is written to the error log once in half an hour, not at every round"""
    k = '%s|%s' % (what, str(e)[:80])
    if time.time() - SAID.get(k, 0) > every:
        SAID[k] = time.time()
        _log('sync', '%s: %s' % (what, e))


def _net_log(what, e):
    try:
        import errlog
        errlog.log('net', '%s: %s: %s' % (what, type(e).__name__, e))
    except Exception:
        pass


def tick():
    if STATE['multi']:
        return tick_multi()
    if not STATE['enabled'] or STATE['readonly'] or STATE['conflict']:
        return
    try:
        try:
            L = _call('beat', timeout=60)
        except (urllib.error.URLError, OSError) as e:
            NET['fails'] += 1
            _net_log('beat failed (%d)' % NET['fails'], e)
            if NET['fails'] >= OFFLINE_AFTER:
                STATE['offline'] = True
                STATE['error'] = 'No internet'
            return
        NET['fails'] = 0
        STATE['offline'] = False
        STATE['last_ok_t'] = time.time()
        if not STATE['holder']:                 # started without internet
            st = load_local(CTX['db'])
            if alive_other(L) or int(L.get('seq') or 0) > int(st.get('seq') or 0):
                STATE['conflict'] = True
                STATE['other'] = L.get('name') or ''
                STATE['error'] = 'The other PC saved newer data while this PC was offline'
                return
            _call('claim', force=True)
            STATE['holder'] = True
            return
        if L.get('holder') != pc_id():          # taken over by force (this PC was silent too long)
            STATE.update(readonly=True, holder=False, other=L.get('name') or '')
            return
        if L.get('pending'):
            STATE['other'] = L.get('pending_name') or ''
            hand_over()
            return
        if time.time() - CTX.get('pushed_t', 0) >= PUSH_EVERY:
            CTX['pushed_t'] = time.time()
            try:
                push_db()
            except (urllib.error.URLError, OSError) as e:      # the link works (beat answered): a slow upload is not "no internet"
                _net_log('upload failed, retried in 30 s', e)
                CTX['pushed_t'] = 0
                STATE['error'] = 'Upload failed - retrying'
                return
        try:
            upload_new_files(limit=3)
        except (urllib.error.URLError, OSError) as e:
            _net_log('file upload failed', e)
        STATE['error'] = None
    except Exception as e:
        if STATE['error'] != str(e):
            print(' Hand-over: %s' % e)
        STATE['error'] = str(e)


WAKE = threading.Event()


def wake(now=False):
    """something was saved or attached on this device: send it now, not at the next round (now: without waiting for more)"""
    if now:
        CTX['now'] = True
    WAKE.set()


PHONE = 'ANDROID_ROOT' in os.environ
UI = {'t': time.time()}        # when a page of the program last asked for something


def ui_used():
    """a page asked for something: a phone taken up again after a while fetches the others' changes at once"""
    idle, UI['t'] = time.time() - UI['t'], time.time()
    if PHONE and idle > 120:
        wake()


def idle_every(every):
    """a phone lying in the pocket asks the server less often (battery, mobile data); a PC never waits"""
    if not PHONE:
        return every
    idle = time.time() - UI['t']
    return every if idle < 300 else max(every, 60) if idle < 1800 else max(every, 300)


def loop(every=20):
    while True:
        try:
            tick()
        except Exception as e:                 # never let this thread die
            _log('sync', 'round: %s: %s' % (type(e).__name__, e))
        if STATE.get('multi') and cloudsync.is_sb((CTX.get('link') or ('',))[0]):
            every = 10                         # the shared server: other devices' changes and pictures within ~10 s
        f = NET['fails']                       # no line: try less often (20, 40, 60 s), at once again when it answers
        t0, limit = time.time(), idle_every(every) if not f else min(every * 2 ** min(f, 3), 60)
        look = 10
        while True:
            left = limit - (time.time() - t0)
            if left <= 0:
                break
            if WAKE.wait(min(left, look) if f else left):
                WAKE.clear()
                if not f:
                    if not CTX.pop('now', None):
                        time.sleep(0.4 if bell.STATE['line'] else 1.5)            # a few saves together in one round
                    break
                limit = min(limit, 15)         # something was saved: tried again 15 s after the last try, not at every save
            elif f and left > look and NET.get('line') is False and (not PHONE or time.time() - UI['t'] < 300) and reachable(3):
                break                          # the line is back: at once, not at the end of the waiting time
        WAKE.clear()


def reachable(timeout=4):
    """does the server's address answer at all"""
    import urllib.parse
    u = urllib.parse.urlparse((CTX.get('link') or ('',))[0] or 'https://script.google.com')
    try:
        socket.create_connection((u.hostname or 'script.google.com', u.port or (80 if u.scheme == 'http' else 443)), timeout=timeout).close()
        return True
    except OSError:
        return False


def online(timeout=4):
    """a quick look whether the server can be reached at all (the Close button must not wait minutes for nothing)"""
    for _ in range(2):
        if reachable(timeout):
            return True
    if PHONE:                                  # behind a VPN / private DNS only Android's own connections may work
        try:
            _call('ping', timeout=8)
            return True
        except Exception:
            return False
    return False


def unsent_late(grace=75):
    """for the status badge: changes waiting longer than one upload round (saving every few seconds is normal;
    they are uploaded every 30 s, so only a wait past `grace` seconds means something is wrong)"""
    if not unsent():
        STATE['push_t'] = time.time()
        return False
    return time.time() - STATE.setdefault('push_t', time.time()) > grace


def unsent():
    """True when this PC has changes that are not on Google Drive yet"""
    if STATE['multi']:
        return pending_now() > 0
    if not STATE['enabled'] or not STATE['holder'] or STATE['readonly'] or not CTX.get('db'):
        return False
    st = load_local(CTX['db'])
    return db_sig(CTX['db']) != st.get('sig')


def final_push():
    """on closing: last upload + let the next PC start at once.
    Returns (ok, error). On failure this PC keeps working (not read-only), so nothing is lost by trying."""
    if STATE['multi']:
        return final_multi()
    if not STATE['enabled'] or not STATE['holder'] or STATE['readonly']:
        return True, None
    STATE['readonly'] = True                   # no more changes while the last copy is uploaded
    STATE['closing'] = True
    try:
        push_db(final=True)
        try:
            sync_files(CTX['files'], up=True, down=False)
        except Exception as e:
            print(' Attached files not uploaded yet: %s' % e)
        _call('release', timeout=30)
        STATE['holder'] = False
        print(' Last data uploaded.')
        return True, None
    except Exception as e:
        STATE['readonly'] = False              # still the holder: keep working, try again later
        STATE['closing'] = False
        print(' Last upload failed: %s' % e)
        return False, str(e)


def install_close_handler():
    """Windows: the X of the black window is switched off (close with the program's own Close button, which
    uploads first); Ctrl+C or a forced close still uploads in the few seconds Windows allows; and switching
    Windows off waits, with a message, until the last data is on Google Drive"""
    if os.name != 'nt':
        return
    try:
        import ctypes
        @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
        def handler(ev):
            if ev in (0, 1, 2, 5, 6):
                final_push()
            return 0
        CTX['handler'] = handler            # keep a reference
        ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True)
    except Exception:
        pass
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            menu = ctypes.windll.user32.GetSystemMenu(hwnd, False)
            ctypes.windll.user32.DeleteMenu(menu, 0xF060, 0)      # SC_CLOSE: no X button
            ctypes.windll.user32.DrawMenuBar(hwnd)
    except Exception:
        pass
    threading.Thread(target=_shutdown_guard, name='shutdown-guard', daemon=True).start()


def _shutdown_guard():
    """a hidden window that receives "Windows is shutting down": it holds the shutdown with a reason text
    (Windows shows it on the shutdown screen) until the last upload is done"""
    try:
        import ctypes
        from ctypes import wintypes
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u32.DefWindowProcW.restype = LRESULT
        u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u32.ShutdownBlockReasonCreate.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
        u32.ShutdownBlockReasonDestroy.argtypes = [wintypes.HWND]
        WM_QUERYENDSESSION, WM_ENDSESSION = 0x0011, 0x0016
        reason = 'جارٍ رفع بيانات العيادة إلى الخادم… انتظر قليلاً — Uploading clinic data'

        def proc(hwnd, msg, wp, lp):
            try:
                if msg == WM_QUERYENDSESSION:
                    if unsent() or (STATE['holder'] and not STATE['readonly']):
                        u32.ShutdownBlockReasonCreate(hwnd, reason)
                        ok, err = final_push()
                        u32.ShutdownBlockReasonDestroy(hwnd)
                    return 1
                if msg == WM_ENDSESSION:
                    return 0
            except Exception:
                return 1
            return u32.DefWindowProcW(hwnd, msg, wp, lp)

        wndproc = WNDPROC(proc)
        CTX['wndproc'] = wndproc
        class WNDCLASS(ctypes.Structure):
            _fields_ = [('style', wintypes.UINT), ('lpfnWndProc', WNDPROC), ('cbClsExtra', ctypes.c_int), ('cbWndExtra', ctypes.c_int),
                        ('hInstance', wintypes.HINSTANCE), ('hIcon', wintypes.HICON), ('hCursor', wintypes.HANDLE), ('hbrBackground', wintypes.HBRUSH),
                        ('lpszMenuName', wintypes.LPCWSTR), ('lpszClassName', wintypes.LPCWSTR)]
        wc = WNDCLASS()
        wc.lpfnWndProc = wndproc
        k32.GetModuleHandleW.restype = wintypes.HMODULE
        k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        wc.hInstance = k32.GetModuleHandleW(None)
        wc.lpszClassName = 'ZakClinicShutdownGuard'
        u32.RegisterClassW(ctypes.byref(wc))
        u32.CreateWindowExW.restype = wintypes.HWND
        u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        hwnd = u32.CreateWindowExW(0, wc.lpszClassName, 'Zak Clinic', 0, 0, 0, 0, 0, None, None, wc.hInstance, None)
        if not hwnd:
            return
        k32.SetProcessShutdownParameters(0x3FF, 0)                  # be asked first
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))
    except Exception as e:
        print(' Shutdown guard not available: %s' % e)


# ================================================================== several devices at the same time (opsync.py)
def _conn():
    from common import connect
    return connect(CTX['db'])


def get_cursor(c=None):
    own = c is None
    c = c or _conn()
    try:
        r = c.execute("SELECT v FROM meta WHERE k='ops_cursor'").fetchone()
        return int(r[0]) if r and r[0] not in (None, '') else None
    finally:
        if own:
            c.close()


def set_cursor(c, v):
    c.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('ops_cursor',?)", (str(int(v)),))
    STATE['opseq'] = int(v)


def prepare_multi(c, cursor):
    """this database takes part in the change list from `cursor` on"""
    import opsync
    from common import init_schema
    init_schema(c)
    opsync.install(c, META_KEYS)
    c.execute('DELETE FROM oplog')
    c.execute('DELETE FROM sync_batch')
    c.execute("DELETE FROM meta WHERE k IN ('ops_mine', 'numbers_compared')")   # nothing in this copy was sent by this device …
    c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('appts_all', '1')")     # … and its own later changes come with the others'
    set_cursor(c, cursor)


def pending_now():
    import opsync
    if not CTX.get('db'):
        return 0
    c = _conn()
    try:
        n = opsync.pending(c)
    finally:
        c.close()
    STATE['pending'] = n
    return n


def _drop_empty(db_path):
    """a start stopped half way can leave an empty database file: it is put aside, so the data are fetched again"""
    try:
        if not os.path.exists(db_path):
            return
        c = sqlite3.connect(db_path)
        try:
            ok = c.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN ('meta','patients')").fetchone()[0] == 2
        finally:
            c.close()
        if not ok:
            os.replace(db_path, db_path + '.empty-%d' % int(time.time()))
            print(' An empty database (an earlier start stopped half way) was put aside.')
    except Exception as e:
        print(' Database check: %s' % e)


def start_multi(L, db_path, files_dir):
    """start-up on the new way: no PC hand-over — every device works and exchanges its changes"""
    import opsync
    _drop_empty(db_path)
    STATE.update(multi=True, holder=True, readonly=False)
    cur = get_cursor() if os.path.exists(db_path) else None
    st = load_local(db_path)
    CTX['snap_t'] = float(L.get('t') or 0) / 1000.0      # when the last full copy was made, by any device
    CTX['list_checked'] = True
    if not int(L.get('seq') or 0):
        CTX['new_clinic'] = True                          # the server holds no copy of this clinic yet
    if L.get('ops_on'):
        if cur is None:
            # first start of this device on the new way: the full copy on Google (with its place in the change list);
            # what this device had and never uploaded is added on top of it
            unsent = os.path.exists(db_path) and bool(st.get('sig')) and not st.get('clean') and db_sig(db_path) != st['sig']
            print(' Several devices: downloading the shared data ...')
            if not _pull(L, unsent) and get_cursor() is None:
                # a new clinic whose first device has no patient yet: no full copy there — every change from the beginning
                c = _conn()
                try:
                    with CTX['write_lock']:
                        prepare_multi(c, 0)
                        c.commit()
                finally:
                    c.close()
    else:
        if alive_other(L):
            # a PC with the previous program is still working: the change list starts only when it is closed
            # (it would not be able to upload any more) — this time, one PC at a time as before
            print(' %s is still running the previous way - one PC at a time until it is closed.' % (L.get('name') or 'Another PC'))
            STATE.update(multi=False, holder=False)
            CTX['legacy'] = True
            return _startup_once(db_path, files_dir)
        # the very first device: catch up with the newest full copy, then start the change list
        rs, ls = int(L.get('seq') or 0), int(st.get('seq') or 0)
        if rs > ls or (rs and not os.path.exists(db_path)) or (rs and ls > rs):
            unsent = (bool(st.get('sig')) and not st.get('clean') and db_sig(db_path) != st['sig']) or ls > rs
            _pull(L, unsent)
        c = _conn()
        try:
            floor = opsync.id_max(c)
        finally:
            c.close()
        try:
            r = _call('ops_init', timeout=60, floor=floor)
        except RuntimeError as e:
            if 'Unknown action' not in str(e):
                raise
            # the online script is older: one PC at a time, as before
            print(' The online script is older than this program - one PC at a time.')
            STATE.update(multi=False, holder=False)
            CTX['legacy'] = True
            return _startup_once(db_path, files_dir)
        if r.get('already'):                  # another device started it at the same moment: take its copy
            return start_multi(_call('lease', timeout=25), db_path, files_dir)
        c = _conn()
        try:
            with CTX['write_lock']:
                prepare_multi(c, 0)
                c.commit()
        finally:
            c.close()
        print(' Several devices: this device started the shared change list.')
        push_snapshot(force=True)
    c = _conn()
    try:
        with CTX['write_lock']:
            opsync.install(c, META_KEYS)          # new columns since the last start are included
            c.commit()
    finally:
        c.close()
    STATE['opseq'] = get_cursor() or 0
    try:
        os.remove(_full_flag(db_path))
    except OSError:
        pass
    if cur is None:
        sync_round()      # first start of this device: everything before it opens
    # otherwise the program opens at once on this device's data; the first round (a moment later, in the background)
    # brings the other devices' changes. Pictures: in the background (PCs) or when opened (phone) — never before the start


def _log_fn(kind, text):
    _log(kind, text)


def dedupe_once():
    """copies left by a batch sent twice: looked for once after each start, in the background (not before it opens)"""
    if CTX.get('deduped'):
        return
    CTX['deduped'] = True
    import opsync
    c = _conn()
    try:
        with CTX['write_lock']:
            gone = opsync.dedupe(c)
            c.commit()
        if gone:
            _log_fn('sync', 'removed %d repeated medicine / lab lines' % gone)
    finally:
        c.close()


def compare_once():
    """once on each device (and after each full copy): the numbers of its rows compared with the change list (opsync.compare)"""
    if CTX.get('compared') or time.time() < CTX.setdefault('compare_t', time.time() + 40) or not cloudsync.is_sb(CTX['link'][0]):
        return
    import opsync
    CTX['compare_t'] = time.time() + 300                   # (not finished: in five minutes)
    c = _conn()
    try:
        if not c.execute("SELECT 1 FROM meta WHERE k='numbers_compared' AND v=?", (opsync.COMPARE,)).fetchone():
            with _round:
                r = opsync.compare(c, lambda a, **kw: _call(a, **kw), CTX['write_lock'], lambda: get_cursor(c) or 0, _log_fn)
                if r is None:
                    return
            with CTX['write_lock']:
                c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('numbers_compared', ?)", (opsync.COMPARE,))
                c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('numbers_result', ?)", (' '.join('%s %s' % (t, '/'.join(map(str, n))) for t, n in r.items()) or 'same',))
                c.commit()
        CTX['compared'] = True
    finally:
        c.close()


_round = threading.RLock()         # one exchange at a time: the loop, the Close button and the update button share it


def sync_round(wait=600):
    """send this device's changes, then apply the others'"""
    if not _round.acquire(timeout=wait):
        raise RuntimeError('Another exchange with the server is still running')
    try:
        return _sync_round()
    finally:
        _round.release()


def _sync_round():
    import opsync
    dedupe_once()
    c = _conn()
    try:
        sent = 0
        for _ in range(12):                    # (a long list — an Excel import, a day without internet — in one round)
            left = opsync.pending(c)
            if not left:
                break
            sent += opsync.push(c, lambda a, **kw: _call(a, **kw), CTX['write_lock'], pc_id())
            if opsync.pending(c) >= left:
                break
        def ask(a, **kw):
            r = _call(a, **kw)
            if r.get('appts') is not None:     # the time of the last change of an appointment
                cloudsync.hint(c, r['appts'])
            return r
        got = opsync.pull(c, ask, CTX['write_lock'], pc_id(),
                          lambda: get_cursor(c) or 0, set_cursor, _log_fn)
        STATE['pending'] = opsync.pending(c)
        if got:                                # appointments that were waiting for a patient's file
            with CTX['write_lock']:
                if cloudsync.link_waiting(c):
                    cloudsync.dedupe(c)
                c.commit()
        if sent and c.execute('SELECT 1 FROM appointments WHERE uid IS NOT NULL AND updated_at > COALESCE(synced_at,0) LIMIT 1').fetchone():
            cloudsync.wake()                   # appointments of a patient who had to go first
    finally:
        c.close()
    STATE['last_sync'] = datetime.datetime.now().strftime('%H:%M:%S')
    if got:
        CTX['files_t'] = 0                 # rows of new pictures may have come with them: fetched in this round
        bell.ticked()
    if sent:
        STATE.update(last_push=datetime.datetime.now().strftime('%H:%M'), push_t=time.time())
        bell.ring()
    return sent, got


def push_snapshot(force=False):
    """a full copy for devices starting fresh — only when everything of this device is sent (so the copy and its
    place in the change list match)"""
    import opsync
    db_path = CTX['db']
    if not force and time.time() - CTX.get('snap_t', 0) < (SNAPSHOT_EVERY if not PHONE else 24 * 3600):     # a phone: only when no PC did
        return False
    if _count(db_path) == 0:
        return False
    if not force and cloudsync.is_sb(CTX['link'][0]):       # another device may have made one meanwhile
        t = float(_call('lease', timeout=25).get('t') or 0) / 1000.0
        if t > CTX.get('snap_t', 0):
            CTX['snap_t'] = t
            return push_snapshot(force) if time.time() - t >= (SNAPSHOT_EVERY if not PHONE else 24 * 3600) else False
    c = _conn()
    try:
        with CTX['write_lock']:                   # only for the moment the copy begins; saving goes on while it is made
            if opsync.pending(c):
                return False
            c.execute('BEGIN')
            cur = get_cursor(c) or 0
        data = snapshot(db_path, src=c)
        c.rollback()
    finally:
        c.close()
    r = _push_db(base64.b64encode(data).decode('ascii'), opseq=cur)
    CTX['snap_t'] = time.time()
    if not r.get('skipped'):
        st = load_local(db_path)
        st.update(seq=int(r['seq']), sig=db_sig(db_path), clean=True)
        save_local(db_path, st)
        STATE['seq'] = int(r['seq'])
    return True


def _write(dst, raw):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst + '.part', 'wb') as f:
        f.write(raw)
    os.replace(dst + '.part', dst)
    STATE['files_down'] += 1


def fetch_file(rel):
    dst = os.path.normpath(os.path.join(CTX['files'], rel))
    if not dst.startswith(os.path.normpath(CTX['files'])):
        return
    name = _remote_name(rel)
    # a picture attached before the pictures storage started (22/12/2026, the date is in its name): straight from
    # the database, no useless try in the storage first
    import re
    m = re.search(r'(20\d{6})_\d{6}_', name)
    old = cloudsync.is_sb(CTX['link'][0]) and bool(m) and m.group(1) < '20261222'
    r = _call('file_get', timeout=300, fname=name, **({'_db': True} if old else {}))
    _write(dst, base64.b64decode(r['data']))


def peer_key():
    """what a PC of the same clinic shows to get a file from another PC on the clinic's network"""
    return hashlib.sha256(('peer:' + (CTX.get('link') or ('', ''))[1]).encode()).hexdigest()


def fetch_from_peers(rel):
    import urllib.request
    """the file is no longer on the server: from another PC of the clinic on the same network (Wi-Fi / cable)"""
    import urllib.parse
    dst = os.path.normpath(os.path.join(CTX['files'], rel))
    if not dst.startswith(os.path.normpath(CTX['files'])):
        return False
    for lan in CTX.get('peers') or []:
        try:
            u = '%s/api/peer_file?name=%s&k=%s' % (lan.rstrip('/'), urllib.parse.quote(_remote_name(rel)), peer_key())
            with urllib.request.urlopen(urllib.request.Request(u), timeout=6) as resp:
                raw = resp.read()
            if raw:
                _write(dst, raw)
                return True
        except Exception:
            continue
    return False


def quick_peers(rel):
    """a picture attached a moment ago on another PC of the clinic's network. PCs that did not answer are left alone for 10 minutes"""
    all_, dead = CTX.get('peers') or [], CTX.setdefault('peers_dead', {})
    live = [p for p in all_ if time.time() - dead.get(p, 0) > 600]
    if not live:
        return False
    import urllib.request
    for p in live:
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(p.rstrip('/') + '/api/version', timeout=1.5).read()
        except Exception:
            dead[p] = time.time()
    CTX['peers'] = [p for p in live if p not in dead or time.time() - dead[p] > 600]
    try:
        return bool(CTX['peers']) and fetch_from_peers(rel)
    finally:
        CTX['peers'] = all_


def on_server(name):
    """does the server hold this picture now? None = the list is not known"""
    if 'remote' not in CTX:
        return None
    return name in CTX.get('temp', ()) or (name in CTX['remote'] and name not in CTX.get('gone', ()))


def refresh_list(every=600):
    """the list of the pictures on the server, asked again when it is older than `every` seconds"""
    if time.time() - CTX.get('list_t', 0) < every:
        return
    CTX['list_t'] = time.time()
    sync_files(CTX['files'], up=False, down=False)


def age_days(name):
    """days since the picture was attached (the date is in its name); None when the name has none"""
    import re
    m = re.search(r'(20\d\d)(\d\d)(\d\d)_\d{6}_', name)
    if not m:
        return None
    try:
        return (datetime.date.today() - datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))).days
    except ValueError:
        return None


def find_file(rel, ask=True, now=True):
    """server → a PC on the clinic's network → ask the clinic's PCs to bring it back to the server (once an hour).
    now: somebody is looking at it (the server is asked even when its list does not name it)"""
    down = NET['fails'] and NET.get('line') is False              # no internet now: only the clinic's own network
    if not down and (now or on_server(_remote_name(rel)) is not False):
        try:
            fetch_file(rel)
            return 'ok'
        except Exception:
            pass
    if fetch_from_peers(rel):
        return 'ok'
    if ask and not down:
        asked = CTX.setdefault('asked', {})
        if time.time() - asked.get(rel, 0) > 3600:
            try:
                _call('file_req', timeout=30, fname=_remote_name(rel))
                asked[rel] = time.time()
            except Exception:
                return 'none'
        return 'asked'
    return 'none'


FINDING, _find_lock = {}, threading.Lock()                     # pictures being looked for · {path: {'ev', 'r'}}
LOOKED = {}                                                    # {path: (time of the last search, searches in vain)}
_find_slots, _wait_slots = threading.Semaphore(3), threading.Semaphore(2)


def find_later(rel):
    """look for this picture in the background (one search at a time for each; again after 20, 40, 80 s … 10 minutes)"""
    with _find_lock:
        job = FINDING.get(rel)
        if job:
            return job
        t, n = LOOKED.get(rel, (0, 0))
        if n and time.time() - t < min(20 * 2 ** (n - 1), 600):
            return None
        job = FINDING[rel] = {'ev': threading.Event(), 'r': None}

    def work():
        try:
            with _find_slots:
                job['r'] = find_file(rel)
        except Exception as e:
            job['r'] = 'none'
            _log('files', 'Looking for a picture: %s' % e)
        finally:
            with _find_lock:
                FINDING.pop(rel, None)
                if job['r'] == 'ok':
                    LOOKED.pop(rel, None)
                else:
                    LOOKED[rel] = (time.time(), LOOKED.get(rel, (0, 0))[1] + 1)
            job['ev'].set()
    threading.Thread(target=work, name='picture', daemon=True).start()
    return job


def find_now(rel, wait=8):
    """somebody is looking at this picture: the page waits for it a few seconds, two pictures at a time, the others are
    asked for again (/api/files_here). A browser has six places for one program: pictures that took minutes on a weak line
    left none for anything else, and the whole program seemed frozen"""
    job = find_later(rel)
    if job and _wait_slots.acquire(blocking=False):
        try:
            job['ev'].wait(wait)
        finally:
            _wait_slots.release()
    return (job and job['r']) or ('asked' if rel in CTX.get('asked', {}) else 'coming')


def prefetch_today(limit=3):
    """the phone: the pictures of today's and tomorrow's booked patients, a few each round, so they open at once"""
    if time.time() - CTX.get('pre_t', 0) < 60:
        return 0
    CTX['pre_t'] = time.time()
    import datetime
    d0 = datetime.date.today()
    c = _conn()
    try:
        rows = c.execute('''SELECT f.path FROM files f JOIN appointments a ON a.patient_id = f.patient_id
                            WHERE a.date IN (?, ?) ORDER BY f.date DESC LIMIT 60''',
                         (d0.isoformat(), (d0 + datetime.timedelta(days=1)).isoformat())).fetchall()
    finally:
        c.close()
    n, miss = 0, CTX.setdefault('pre_miss', {})
    for (rel,) in rows:
        dst = os.path.normpath(os.path.join(CTX['files'], rel))
        if os.path.exists(dst) or time.time() - miss.get(rel, 0) < 3600:
            continue
        if find_file(rel, ask=False) != 'ok':
            miss[rel] = time.time()
            continue
        n += 1
        if n >= limit:
            break
    return n


def fetch_new(limit=8):
    """the phone, with the quick line: the pictures brought today and not opened yet, before they are asked for"""
    if not bell.STATE['line'] or time.time() - CTX.get('files_t', 0) < 20:
        return 0
    CTX['files_t'] = time.time()
    c = _conn()
    try:
        rows = c.execute("SELECT path FROM files WHERE COALESCE(seen,1)=0 AND created_at >= date('now','localtime','-1 day') ORDER BY id DESC LIMIT 30").fetchall()
    finally:
        c.close()
    n, miss = 0, CTX.setdefault('miss', {})
    for (rel,) in rows:
        if os.path.exists(os.path.normpath(os.path.join(CTX['files'], rel))) or time.time() - miss.get(rel, 0) < 30:
            continue
        try:
            fetch_file(rel)
            n += 1
        except RuntimeError:
            miss[rel] = time.time()                       # on its way: the bell rings again when it is there
        if n >= limit:
            break
    if n:
        bell.ticked()
    return n


def serve_requests():
    """a phone (or a PC that was off) asked for a file the server no longer has: this PC brings it back for a day"""
    if 'ANDROID_ROOT' in os.environ or not CTX.get('locate'):
        return 0
    r = _call('file_reqs', timeout=30)
    n = 0
    for name in r.get('names') or []:
        full = CTX['locate'](name.replace('__', '/'))
        if full and os.path.isfile(full):
            with open(full, 'rb') as f:
                _call('file_put', timeout=300, fname=name, data=base64.b64encode(f.read()).decode('ascii'), temp=1)
            n += 1
    return n


def download_missing(limit=10):
    """attached files whose row came from another device: fetch the file itself"""
    if time.time() - CTX.get('files_t', 0) < 60:          # looked through once a minute, and at once after new rows came
        return 0
    CTX['files_t'] = time.time()
    c = _conn()
    try:
        rows = c.execute('SELECT path FROM files').fetchall()
    finally:
        c.close()
    n = 0
    for (rel,) in rows:
        dst = os.path.normpath(os.path.join(CTX['files'], rel))
        if not dst.startswith(os.path.normpath(CTX['files'])) or os.path.exists(dst):
            continue
        miss = CTX.setdefault('miss', {})
        tries = CTX.setdefault('miss_n', {})
        name = _remote_name(rel)
        old, sb = age_days(name), cloudsync.is_sb(CTX['link'][0])
        gone = on_server(name) is False and (name in CTX.get('gone', ()) or (old is not None and old > 2))
        # just attached on another device: 10, 20, 40 s … every 5 minutes; an old one that only another PC of the clinic
        # holds (not on the server any more): after 30 minutes, 1, 2, 4 … 12 hours — not hundreds of times a day
        wait = (min(1800 * 2 ** max(tries.get(rel, 0) - 1, 0), 43200) if tries.get(rel) else 0) if gone else min(5 * 2 ** tries.get(rel, 0), 300)
        if time.time() - miss.get(rel, 0) < wait:
            continue
        if sb and tries.get(rel, 0) >= (1 if gone else 3):
            refresh_list()                                # still not there: look at the server's list instead of guessing
        if gone:          # no longer on the server (7 days): from a PC on the clinic's network, or asked for
            if find_file(rel, now=not tries.get(rel)) != 'ok':
                miss[rel] = time.time()
                tries[rel] = tries.get(rel, 0) + 1
                continue
        else:
            try:
                fetch_file(rel)
            except RuntimeError:
                if not (bell.STATE['on'] and quick_peers(rel)):          # not on the server yet: straight from the PC that has it, on a weak line
                    miss[rel] = time.time()               # (the other device uploads it soon)
                    tries[rel] = tries.get(rel, 0) + 1
                    continue
        miss.pop(rel, None)
        tries.pop(rel, None)
        n += 1
        if n >= limit:
            break
    if n:
        bell.ticked()
    return n


def tick_multi():
    if not NET['fails']:                   # (without internet: the changes are tried first, the pictures wait)
        try:
            upload_new_files(limit=5)      # pictures first: the other devices then find the file as soon as its row arrives
        except (urllib.error.URLError, http.client.HTTPException, OSError):
            pass                           # no internet: the exchange below says so, once
        except Exception as e:
            _log('files', 'pictures: %s' % e)
    try:
        check_list_once()
        sync_round()
        if NET['fails'] >= OFFLINE_AFTER:
            _log('net', 'online again after %d minutes' % max(1, round((time.time() - NET.get('t0', time.time())) / 60)))
        if NET['fails']:
            cloudsync.wake(now=True)           # the appointments too, without waiting for their own next try
        NET['fails'] = 0
        STATE['offline'] = False
        STATE['error'] = None
        STATE['last_ok_t'] = time.time()
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        NET['fails'] += 1
        NET['line'] = isinstance(e, cloudsync.ServerBusy)          # False: the server could not be reached at all
        if NET['fails'] == 1:
            NET['t0'] = time.time()
        if NET['fails'] == OFFLINE_AFTER:                  # one line per interruption, not one per try
            _net_log('no answer from the server (3 tries)', e)
        if NET['fails'] >= OFFLINE_AFTER:
            STATE['offline'] = True
            STATE['error'] = 'No internet'
        return
    except Exception as e:
        NET['fails'] = 0
        STATE['offline'] = False
        if STATE['error'] != str(e):
            print(' Sync: %s' % e)
            _log('sync', str(e))
        STATE['error'] = str(e)
        return
    # the phone fetches a picture only when it is opened
    for job in (lambda: upload_new_files(limit=3), (lambda: fetch_new() + prefetch_today(limit=3)) if PHONE else (lambda: download_missing(limit=10)), compare_once, push_snapshot, serve_tick):
        try:
            job()
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            _once('files / full copy: %s' % type(e).__name__, e)
        except Exception as e:
            _once('files / full copy', e)


def final_multi():
    """Close button: everything of this device to Google before the program stops"""
    STATE['closing'] = True
    if not online():
        STATE['closing'] = False
        return False, 'No internet connection'
    cloudsync.FAST['on'] = True
    try:
        for n in range(5):                     # (more than one batch of changes, or one saved meanwhile)
            sync_round(wait=40)
            if not pending_now():
                break
        try:
            CTX['up_t'] = 0
            upload_new_files(limit=60)         # only what was attached and not sent yet
        except Exception as e:
            print(' Attached files not uploaded yet: %s' % e)
        if pending_now():
            raise RuntimeError('%d changes are still waiting' % STATE['pending'])
        print(' Last data uploaded.')
        return True, None
    except Exception as e:
        STATE['closing'] = False
        print(' Last upload failed: %s' % e)
        return False, str(e)
    finally:
        cloudsync.FAST['on'] = False


def serve_tick():
    if time.time() - CTX.get('served_t', 0) > 60:          # once a minute is enough
        CTX['served_t'] = time.time()
        serve_requests()
    if cloudsync.is_sb(CTX['link'][0]) and time.time() - CTX.get('dbfiles_t', 0) > 86400:
        CTX['dbfiles_t'] = time.time()      # pictures kept in the database before Storage: its own 7-day clean-up runs on listing
        try:
            cloudsync.call(CTX['link'][0], CTX['link'][1], 'files_list', timeout=60, _db=True)
        except Exception:
            pass


def drop_remote(rels):
    """take files off Google (their names stay in the 'gone' list there, so no device uploads them again)"""
    names = [_remote_name(r) for r in rels]
    _call('file_del', timeout=120, fnames=names)
    CTX.setdefault('gone', set()).update(names)
    CTX.setdefault('remote', set()).update(names)
