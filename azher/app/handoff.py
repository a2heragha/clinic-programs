# -*- coding: utf-8 -*-
"""
الحاسبة والهاتف بالتناوب — جهاز واحد في كل مرة — عبر Google Drive (بايثون القياسي فقط).

  * الجهاز الذي يشغّل البرنامج يحمل "القفل" (يحفظه سكربت Google، جهاز واحد في كل مرة).
  * أثناء العمل يرفع قاعدة البيانات كاملة (مضغوطة) كل دقيقتين إذا تغيّر فيها شيء.
  * عند تشغيل الجهاز الآخر يطلب القفل: إن كان الأول ما زال يعمل يُطلب منه التسليم،
    فيرفع آخر نسخة ويصبح للقراءة فقط، ثم ينزّل الجهاز الجديد أحدث نسخة.
  * الجهاز الذي يُغلق يرفع آخر نسخة (زر الإغلاق في البرنامج، أو إغلاق النافذة السوداء).

جهاز بلا رابط مزامنة يعمل كما كان تماماً.
Same design as Dr. Zakaria's program (zak-clinic/app/handoff.py), without attached files.
"""
import base64, datetime, gzip, hashlib, json, os, socket, sqlite3, sys, tempfile, threading, time, urllib.error, uuid

import cloudsync

TITLE = 'عيادة أزهر وعلي'
PUSH_EVERY = 120          # seconds between uploads (only when the database changed)
ALIVE_MS = 90 * 1000      # a holder silent for longer than this is considered switched off
HANDOVER_WAIT = 180       # seconds a starting device waits for the other one to upload and hand over
POLL = 4                  # seconds between lease checks while waiting
STATE = {'why': '', 'enabled': False, 'holder': False, 'readonly': False, 'offline': False, 'conflict': False,
         'other': '', 'seq': 0, 'last_push': None, 'error': None, 'multi': False, 'pending': 0, 'opseq': 0, 'last_sync': None}
# several devices at the same time (Supabase): settings copied between devices; a full copy for new devices now and then
META_KEYS = ('app_title', 'free_work_types', 'default_doctor', 'clinic_footer', 'clinic_title', 'extract_text', 'prayer_cfg')
SNAPSHOT_EVERY = 3 * 3600
_push_lock = threading.Lock()
CTX = {}


def pc_id():
    if os.environ.get('CLINIC_PC_ID'):
        return os.environ['CLINIC_PC_ID']
    return hashlib.sha1(('%s|%s' % (socket.gethostname(), uuid.getnode())).encode()).hexdigest()[:16]


def pc_name():
    return os.environ.get('CLINIC_PC_NAME') or socket.gethostname()


# ------------------------------------------------------------------ settings + local state
def settings(cfg, db_path):
    """link + token: config.json first (travels with the folder), otherwise the database of this device"""
    if cfg.get('handoff') is False:
        return None
    url, token = (cfg.get('sync_url') or '').strip(), (cfg.get('sync_token') or '').strip()
    if (not url or not token) and os.path.exists(db_path):
        try:
            c = sqlite3.connect(db_path)
            r = dict(c.execute("SELECT k, v FROM meta WHERE k IN ('sync_url','sync_token')").fetchall())
            c.close()
            url, token = url or (r.get('sync_url') or ''), token or (r.get('sync_token') or '')
        except Exception:
            pass
    return (url, token) if url and token else None


def remember_link(config_path, url, token):
    """keep the online link in config.json too, so a copied folder (or the phone) knows where to fetch the data"""
    try:
        with open(config_path, encoding='utf-8') as f:
            c = json.load(f)
    except Exception:
        c = {}
    if c.get('sync_url') == url and c.get('sync_token') == token:
        return
    c['sync_url'], c['sync_token'] = url, token
    with open(config_path, 'w', encoding='utf-8') as f:
        json.dump(c, f, ensure_ascii=False, indent=2)


def _state_path(db_path):
    return os.path.join(os.path.dirname(db_path), 'handoff.json')


def load_local(db_path):
    try:
        with open(_state_path(db_path), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {'seq': 0, 'sig': None}


def save_local(db_path, st):
    with open(_state_path(db_path), 'w', encoding='utf-8') as f:
        json.dump(st, f)


def db_sig(db_path):
    out = []
    for p in (db_path, db_path + '-wal'):
        try:
            s = os.stat(p)
            out.append([int(s.st_mtime * 1000), s.st_size])
        except OSError:
            out.append(None)
    return out


def count_patients(path):
    """patients in a database file (None = no file / unreadable)"""
    if not path or not os.path.exists(path):
        return None
    try:
        c = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
        n = c.execute('SELECT COUNT(*) FROM patients').fetchone()[0]
        c.close()
        return n
    except Exception:
        return 0


NO_DATA = ('لا توجد بيانات لهذه العيادة على الإنترنت بعد.\n\n'
           'افتح البرنامج أولاً على الجهاز الذي فيه بيانات المرضى، واتركه دقيقتين حتى يرفعها، '
           'ثم افتح البرنامج هنا من جديد.')
NEW_CLINIC = ('لا توجد بيانات لهذه العيادة على الإنترنت بعد.\n\n'
              'هل تبدأ الآن بسجل فارغ؟\n\n'
              'إن كان مرضاك محفوظين على جهاز آخر فاختر «لا»، وافتح البرنامج على ذلك الجهاز أولاً.')
OLD_SCRIPT = ('سكربت Google «مزامنة العيادة» قديم ولا يدعم نقل البيانات بين الحاسبة والهاتف.\n\n'
              'انشر Code.gs الجديد (Deploy ← Manage deployments ← Edit ← New version)، ثم شغّل البرنامج على الحاسبة، ثم افتحه هنا.')


# ------------------------------------------------------------------ talking to Google
def _call(action, timeout=120, **kw):
    url, token = CTX['link']
    return cloudsync.call(url, token, action, timeout=timeout, pc=pc_id(), name=pc_name(), **kw)


def alive_other(L):
    return bool(L.get('holder')) and L['holder'] != pc_id() and cloudsync.now_ms() - int(L.get('beat') or 0) < ALIVE_MS


def snapshot(db_path):
    fd, tmp = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    try:
        src, dst = sqlite3.connect(db_path), sqlite3.connect(tmp)
        src.backup(dst)
        dst.execute('PRAGMA journal_mode=DELETE')
        dst.close()
        src.close()
        with open(tmp, 'rb') as f:
            return gzip.compress(f.read(), 6)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def push_db(force=False, final=False):
    """upload the database if it changed since the last upload/download.
    final: this device is read-only from now on (hand-over / Close), so its copy on Google is complete —
    closing the program changes the file stamp afterwards, which must not look like unsent changes next time"""
    db_path = CTX['db']
    with _push_lock:
        st = load_local(db_path)
        sig = db_sig(db_path)
        if not force and sig == st.get('sig'):
            if final and not st.get('clean'):
                st['clean'] = True
                save_local(db_path, st)
            return False
        if not count_patients(db_path):         # never upload an empty database over the real one
            return False
        with CTX['write_lock']:                 # a consistent copy: no write in the middle
            data = snapshot(db_path)
        r = _call('db_push', timeout=300, data=base64.b64encode(data).decode('ascii'))
        st.update(seq=int(r['seq']), sig=sig, clean=final)
        save_local(db_path, st)
        STATE.update(seq=st['seq'], last_push=datetime.datetime.now().strftime('%H:%M'))
        return True


def pull_db(L):
    db_path = CTX['db']
    r = _call('db_pull', timeout=300)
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
    if not count_patients(part) and count_patients(db_path):
        os.remove(part)                         # an empty copy on Drive: keep this device's data and upload it instead
        print(' The online copy is empty - keeping the data of this device.')
        CTX['force_push'] = True
        return False
    if os.path.exists(db_path):                 # keep this device's old copy, just in case
        keep = os.path.join(os.path.dirname(db_path), 'before-download')
        os.makedirs(keep, exist_ok=True)
        c = sqlite3.connect(db_path)
        d = sqlite3.connect(os.path.join(keep, 'clinic_%s.db' % datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S')))
        c.backup(d)
        d.close()
        c.close()
        for o in sorted(os.listdir(keep))[:-5]:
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
    print(' Downloaded the newest data (saved by %s)' % (r.get('by') or 'the other device'))
    return True


# ------------------------------------------------------------------ asking the person at the device
def ask(text):
    if os.environ.get('CLINIC_TAKEOVER') == '1':        # the phone app: opening it means "work here now"
        return True
    if os.name == 'nt':
        try:
            import ctypes
            return ctypes.windll.user32.MessageBoxW(0, text, TITLE, 0x04 | 0x30 | 0x40000 | 0x100000) == 6   # Yes/No, warning, topmost, RTL
        except Exception:
            pass
    try:
        return input(text + '\n\nThe program is running on the other device. Move it here? [y/n] ').strip().lower().startswith('y')
    except (EOFError, OSError, RuntimeError):
        return True


def tell(text):
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text, TITLE, 0x40 | 0x40000 | 0x100000)
            return
        except Exception:
            pass
    print(' ' + text)


def wait_handover(L):
    """the other device was asked to hand over: wait while it uploads its last data (while it is still alive),
    up to HANDOVER_WAIT seconds; take over by force only when it is silent (switched off / no internet)."""
    other = L.get('name') or 'the other device'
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
def startup(cfg, db_path, write_lock):
    global TITLE
    link = settings(cfg, db_path)
    CTX.update(db=db_path, write_lock=write_lock, link=link, name=(cfg.get('clinic_name') or '').strip())
    TITLE = CTX['name'] or TITLE
    if not link:
        STATE['why'] = 'no_link'
        return
    STATE['enabled'] = True
    print(' Checking for newer data online ...')
    try:
        L = _call('lease')
        if cloudsync.is_supabase(link[0]) and not CTX.get('legacy'):
            return start_multi(L, db_path)
        if alive_other(L):
            if not ask('البرنامج يعمل الآن على: %s\n\nهل تريد نقله إلى هذا الجهاز؟\n'
                       'سيحفظ ذلك الجهاز آخر بياناته ثم يتوقف عن التعديل.' % (L.get('name') or '?')):
                print(' Not taken over - closing.')
                sys.exit(0)
            L2 = _call('claim', force=False)
            L = L2 if L2.get('holder') == pc_id() else wait_handover(L)
        if L.get('holder') != pc_id():
            L = _call('claim', force=True)
        STATE['holder'] = True
        st = load_local(db_path)
        if int(L.get('seq') or 0) > int(st.get('seq') or 0) or (int(L.get('seq') or 0) and not os.path.exists(db_path)):
            if st.get('sig') and not st.get('clean') and db_sig(db_path) != st['sig']:
                print(' Note: this device had changes that were never uploaded - its copy is kept in data/before-download.')
            pull_db(L)
        else:
            STATE['seq'] = int(st.get('seq') or 0)
        if not count_patients(db_path):         # nothing to work on: Drive has no data yet
            try:
                _call('release')
            except Exception:
                pass
            tell(NO_DATA)
            sys.exit(0)
        if CTX.pop('force_push', False):
            push_db(force=True)
    except SystemExit:
        raise
    except (urllib.error.URLError, OSError) as e:
        STATE['offline'] = True
        STATE['error'] = 'No internet'
        print(' No internet - working on the data already on this device.')
        if cloudsync.is_supabase(link[0]) and not CTX.get('legacy') and os.path.exists(db_path) and get_cursor() is not None:
            # this device already takes part in the shared list: its work is sent as soon as the line is back (before, a
            # program opened without internet did not exchange anything until it was closed and opened again)
            STATE.update(multi=True, holder=True, readonly=False)
            return ready()
        tell('لا يوجد إنترنت الآن.\nسيعمل البرنامج على البيانات الموجودة في هذا الجهاز.\n\n'
             'تأكد أن الجهاز الآخر لم يُستخدم منذ آخر مرة عُمل هنا، وإلا ستنقسم البيانات.')
    except Exception as e:
        if 'Unknown action' in str(e) or 'غير معروف' in str(e):   # the online script is older than this program
            STATE['enabled'] = False
            STATE['why'] = 'old_script'
            print(' Hand-over between devices is off: update Code.gs in the online version first.')
            if not count_patients(db_path):     # the phone has no data of its own: say why instead of opening an empty program
                tell(OLD_SCRIPT)
                sys.exit(0)
            return
        STATE['error'] = str(e)
        print(' Hand-over check failed: %s' % e)


# ------------------------------------------------------------------ while running
def can_sync():
    """the appointment sync may only run on the device holding the program (several devices: on every device)"""
    return not STATE['enabled'] or STATE['multi'] or (STATE['holder'] and not STATE['readonly'])


def hand_over():
    """the other device asked for the program: freeze, upload the last copy, release"""
    STATE['readonly'] = True
    push_db(force=True, final=True)         # if this fails the other device takes over by itself once this one is silent
    _call('release')
    STATE['holder'] = False
    print(' Handed over to %s - this device is now read-only. Restart the program here to take it back.' % STATE['other'])


def tick():
    if not STATE['enabled'] or STATE['readonly'] or STATE['conflict']:
        return
    if STATE['multi']:
        return tick_multi()
    try:
        L = _call('beat', timeout=60)
        STATE['offline'] = False
        if not STATE['holder']:                 # started without internet
            st = load_local(CTX['db'])
            if alive_other(L) or int(L.get('seq') or 0) > int(st.get('seq') or 0):
                STATE['conflict'] = True
                STATE['other'] = L.get('name') or ''
                STATE['error'] = 'The other device saved newer data while this one was offline'
                return
            _call('claim', force=True)
            STATE['holder'] = True
            return
        if L.get('holder') != pc_id():          # taken over by force (this device was silent too long)
            STATE.update(readonly=True, holder=False, other=L.get('name') or '')
            return
        if L.get('pending'):
            STATE['other'] = L.get('pending_name') or ''
            hand_over()
            return
        if time.time() - CTX.get('pushed_t', 0) >= PUSH_EVERY:
            CTX['pushed_t'] = time.time()
            push_db()
        STATE['error'] = None
    except (urllib.error.URLError, OSError):
        STATE['offline'] = True
        STATE['error'] = 'No internet'
    except Exception as e:
        if STATE['error'] != str(e):
            print(' Hand-over: %s' % e)
        STATE['error'] = str(e)


def loop(every=20):
    while True:
        tick()
        time.sleep(every)


def final_push():
    """on closing: last upload + let the other device start at once"""
    if not STATE['enabled'] or not STATE['holder'] or STATE['readonly']:
        return
    if STATE['multi']:
        return final_multi()
    STATE['readonly'] = True
    try:
        push_db(final=True)
        _call('release', timeout=30)
        STATE['holder'] = False
        print(' Last data uploaded.')
    except Exception as e:
        print(' Last upload failed: %s' % e)


def install_close_handler():
    """closing the black window (or Windows shutting down) → final_push (Windows gives a few seconds)"""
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


# ================================================================== several devices at the same time (opsync.py)
# Same way as Dr. Zakaria's program: every device works on its own copy; its changes are numbered online (Supabase)
# and applied on every other device about every 20 seconds. No hand-over, no read-only device.
def _conn():
    from common import connect
    return connect(CTX['db'])


def get_cursor(c=None):
    own = c is None
    c = c or _conn()
    try:
        r = c.execute("SELECT v FROM meta WHERE k='ops_cursor'").fetchone()
        return int(r[0]) if r and r[0] not in (None, '') else None
    except sqlite3.Error:
        return None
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
    c.execute("DELETE FROM meta WHERE k IN ('ops_mine', 'numbers_compared')")      # nothing in this copy was sent by this device
    set_cursor(c, cursor)


def pending_now():
    import opsync
    c = _conn()
    try:
        n = opsync.pending(c)
    finally:
        c.close()
    STATE['pending'] = n
    return n


def new_clinic(db_path, cursor=None):
    """a clinic that begins empty: its own name on the page, no address under its prescriptions (the program's own is the first
    clinic's), and any kind of work can be written. cursor: it takes part in the change list from there"""
    from common import init_schema
    c = _conn()
    try:
        with CTX['write_lock']:
            init_schema(c)
            put = lambda k, v: c.execute('INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)', (k, v))
            put('clinic_footer', '')
            put('free_work_types', '1')
            if CTX.get('name'):
                put('app_title', CTX['name'])
            c.commit()
            if cursor is not None:
                prepare_multi(c, cursor)
                c.commit()
    finally:
        c.close()


def start_multi(L, db_path):
    import opsync
    STATE.update(multi=True, holder=True, readonly=False)
    cur = get_cursor() if os.path.exists(db_path) else None
    st = load_local(db_path)
    if L.get('ops_on'):
        if cur is None and not int(L.get('seq') or 0) and not count_patients(db_path):
            new_clinic(db_path, 0)            # a clinic that began empty, no full copy yet: its change list tells everything from the start
        elif cur is None:
            # first start of this device on the new way: the shared copy (with its place in the change list)
            if os.path.exists(db_path) and st.get('sig') and not st.get('clean') and db_sig(db_path) != st['sig']:
                print(' Note: this device had changes that were never uploaded - its copy is kept in data/before-download.')
            print(' Several devices: downloading the shared data ...')
            if not pull_db(L) and get_cursor() is None:
                if not count_patients(db_path):
                    tell(NO_DATA)
                    sys.exit(0)
                raise RuntimeError('the shared copy could not be downloaded')
    else:
        if alive_other(L):
            # a device with the previous program is still working: one at a time until it is closed
            print(' %s is still working the previous way - one device at a time until it is closed.' % (L.get('name') or 'Another device'))
            STATE.update(multi=False, holder=False)
            CTX['legacy'] = True
            return startup_legacy(db_path)
        # the very first device: catch up with the newest full copy, then start the change list
        rs, ls = int(L.get('seq') or 0), int(st.get('seq') or 0)
        if rs > ls or (rs and not os.path.exists(db_path)):
            pull_db(L)
        if not count_patients(db_path):
            if rs or not ask(NEW_CLINIC):
                tell(NO_DATA)
                sys.exit(0)
            new_clinic(db_path)
        c = _conn()
        try:
            from common import init_schema
            init_schema(c)
            floor = opsync.id_max(c)
        finally:
            c.close()
        r = _call('ops_init', timeout=60, floor=floor)
        if r.get('already'):                  # another device started it at the same moment: take its copy
            return start_multi(_call('lease', timeout=25), db_path)
        c = _conn()
        try:
            with CTX['write_lock']:
                prepare_multi(c, 0)
                c.commit()
        finally:
            c.close()
        print(' Several devices: this device started the shared change list.')
        push_snapshot(force=True)
    ready()
    sync_round()


def ready():
    import opsync
    from common import init_schema
    c = _conn()
    try:
        with CTX['write_lock']:
            init_schema(c)
            opsync.install(c, META_KEYS)          # new columns since the last start are included
            c.commit()
    finally:
        c.close()
    STATE['opseq'] = get_cursor() or 0


def startup_legacy(db_path):
    link = CTX['link']
    STATE['enabled'] = True
    cfg = {'sync_url': link[0], 'sync_token': link[1]}
    return startup(cfg, db_path, CTX['write_lock'])


def _log_fn(kind, text):
    print(' [%s] %s' % (kind, text))


def sync_round():
    """send this device's changes, then apply the others'"""
    import opsync
    c = _conn()
    try:
        sent = opsync.push(c, lambda a, **kw: _call(a, **kw), CTX['write_lock'], pc_id())
        got = opsync.pull(c, lambda a, **kw: _call(a, **kw), CTX['write_lock'], pc_id(),
                          lambda: get_cursor(c) or 0, set_cursor, _log_fn)
        STATE['pending'] = opsync.pending(c)
    finally:
        c.close()
    STATE['last_sync'] = datetime.datetime.now().strftime('%H:%M:%S')
    if sent:
        STATE['last_push'] = datetime.datetime.now().strftime('%H:%M')
    return sent, got


def push_snapshot(force=False):
    """a full copy for devices starting fresh — only when everything of this device is sent
    (so the copy and its place in the change list match)"""
    import opsync
    db_path = CTX['db']
    if not count_patients(db_path):
        return False
    if not force and time.time() - CTX.get('snap_t', 0) < SNAPSHOT_EVERY:
        return False
    with CTX['write_lock']:
        c = _conn()
        try:
            if opsync.pending(c):
                return False
            cur = get_cursor(c) or 0
        finally:
            c.close()
        data = snapshot(db_path)
    r = _call('db_push', timeout=300, data=base64.b64encode(data).decode('ascii'), opseq=cur)
    CTX['snap_t'] = time.time()
    if not r.get('skipped'):
        st = load_local(db_path)
        st.update(seq=int(r['seq']), sig=db_sig(db_path), clean=True)
        save_local(db_path, st)
        STATE['seq'] = int(r['seq'])
    return True


def compare_once():
    """once on each device (and after each full copy): the numbers of its rows compared with the change list (opsync.compare)"""
    if CTX.get('compared') or time.time() < CTX.setdefault('compare_t', time.time() + 40):
        return
    import opsync
    CTX['compare_t'] = time.time() + 300                   # (not finished: in five minutes)
    c = _conn()
    try:
        if not c.execute("SELECT 1 FROM meta WHERE k='numbers_compared' AND v='1'").fetchone():
            r = opsync.compare(c, lambda a, **kw: _call(a, **kw), CTX['write_lock'], lambda: get_cursor(c) or 0, _log_fn)
            if r is None:
                return
            with CTX['write_lock']:
                c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('numbers_compared', '1')")
                c.commit()
        CTX['compared'] = True
    finally:
        c.close()


def tick_multi():
    if get_cursor() is None:                  # started without internet before this device joined: restart it online
        STATE['error'] = 'أعد تشغيل البرنامج والإنترنت متصل حتى ينضم هذا الجهاز'
        return
    try:
        sync_round()
        STATE['offline'] = False
        STATE['error'] = None
    except (urllib.error.URLError, OSError):
        STATE['offline'] = True
        STATE['error'] = 'No internet'
        return
    except Exception as e:
        if STATE['error'] != str(e):
            print(' Sync: %s' % e)
        STATE['error'] = str(e)
        return
    try:
        compare_once()
    except Exception as e:
        print(' Comparing the numbers: %s' % e)
    if not CTX.get('snap_t'):
        CTX['snap_t'] = time.time()           # the first full copy 3 hours after the start
    try:
        push_snapshot()
    except Exception as e:
        print(' Full copy: %s' % e)


def final_multi():
    """Close button: everything of this device online before the program stops"""
    try:
        sync_round()
        if pending_now():
            raise RuntimeError('%d changes are still waiting' % STATE['pending'])
        print(' Last data uploaded.')
        return True
    except Exception as e:
        print(' Last upload failed: %s' % e)
        return False
