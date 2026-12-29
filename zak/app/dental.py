# -*- coding: utf-8 -*-
"""The dental clinics have a program of their own (azher/app). When this one meets a dental clinic — its folder (the package
«فهو يشفين» unpacked over it) or its activation code — it puts the dental program in its own place and starts it:

  · a dental clinic's data are never opened by this program (it would take away the tables' change tracking)
  · the dental program comes with the package (the folder «dental» beside «app»), or from GitHub"""
import os, shutil, sqlite3, subprocess, sys, time


def _db(root, cfg=None):
    from common import read_json
    p = (cfg or read_json(os.path.join(root, 'config.json'), {}) or {}).get('db') or 'data/clinic.db'
    return p if os.path.isabs(p) else os.path.join(root, p)


def _tables(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def here(root):
    """the data in this folder are a dental clinic's: works on teeth and payments, and nobody's visits"""
    p = _db(root)
    if not os.path.exists(p) or not os.path.getsize(p):
        return False
    try:
        c = sqlite3.connect(p, timeout=15)
        try:
            t = _tables(c)
            return {'works', 'payments'} <= t and not ('visits' in t and c.execute('SELECT 1 FROM visits LIMIT 1').fetchone())
        finally:
            c.close()
    except sqlite3.Error:
        return False


def _clean(root):
    """what this program left in the dental clinic's database when it was opened by mistake: empty tables and its own
    change tracking (the dental program makes its own again at its start). A copy is kept first"""
    p = _db(root)
    if not os.path.exists(p):
        return
    with open(os.path.join(root, 'app', 'schema.sql'), encoding='utf-8') as f:
        import re
        mine = set(re.findall(r'CREATE TABLE IF NOT EXISTS (\w+)', f.read()))
    c = sqlite3.connect(p, timeout=30)
    try:
        t = _tables(c)
        if 'visits' not in t:
            return
        d = os.path.join(root, 'backups')
        os.makedirs(d, exist_ok=True)
        to = sqlite3.connect(os.path.join(d, 'clinic_%s_before-repair.db' % time.strftime('%Y-%m-%d_%H%M%S')))
        try:
            c.backup(to)
        finally:
            to.close()
        for (n,) in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'ol\\_%' ESCAPE '\\'").fetchall():
            c.execute('DROP TRIGGER IF EXISTS "%s"' % n)
        for n in ('visits', 'visit_meds', 'lab_tests', 'drugs', 'diagnoses', 'users', 'sessions', 'vocab', 'files'):
            if n in t and n in mine and not c.execute('SELECT 1 FROM "%s" LIMIT 1' % n).fetchone():
                c.execute('DROP TABLE "%s"' % n)
        c.commit()
    finally:
        c.close()


def _fetch(root):
    """the dental program's files, ready in a folder"""
    d = os.path.join(root, 'dental')
    if os.path.exists(os.path.join(d, 'server.py')) and os.path.exists(os.path.join(d, 'opsync.py')):
        return d
    import updater
    print(' Downloading the dental program ...')
    keep = dict(updater.CTX)
    try:
        updater.CTX.clear()
        updater.CTX.update(app=os.path.join(root, 'dental_new'), cfg={'repo': 'a2heragha/clinic-programs', 'path': 'azher/app', 'branch': 'main'})
        return updater.stage(updater.latest())
    finally:
        updater.CTX.clear()
        updater.CTX.update(keep)


def _swap(root, src):
    """the dental program in the place of this one (app/): the clinic's own icon and shortcuts go on working"""
    import json
    app = os.path.join(root, 'app')
    names = set()
    for dp, dns, fns in os.walk(src):
        dns[:] = [n for n in dns if n != '__pycache__']
        for fn in fns:
            rel = os.path.relpath(os.path.join(dp, fn), src)
            names.add(rel)
            to = os.path.join(app, rel)
            os.makedirs(os.path.dirname(to), exist_ok=True)
            shutil.copyfile(os.path.join(dp, fn), to + '.part')
            for i in range(20):
                try:
                    os.replace(to + '.part', to)
                    break
                except PermissionError:              # Windows: an antivirus holds the file for a moment
                    if i == 19:
                        raise
                    time.sleep(0.3)
    with open(os.path.join(app, 'update_source.json'), 'w', encoding='utf-8') as f:
        json.dump({'repo': 'a2heragha/clinic-programs', 'path': 'azher/app', 'branch': 'main'}, f)
    names.add('update_source.json')
    names.add('.version')
    for dp, dns, fns in os.walk(app, topdown=False):              # nothing of this program stays among the dental one's files
        for fn in fns:
            p = os.path.join(dp, fn)
            if os.path.relpath(p, app) not in names:
                try:
                    os.remove(p)
                except OSError:
                    pass
        if dp != app and not os.listdir(dp):
            os.rmdir(dp)
    for n in ('app.prev', 'app.staged'):                          # «the version before» of another program: never go back to it
        shutil.rmtree(os.path.join(root, n), ignore_errors=True)


def become(root, answer=None):
    """answer: the server's answer to a dental clinic's activation code. Returns the exit code of the dental program"""
    from common import read_json, write_json
    print(' This is a dental clinic - its own program is put in place ...')
    p = os.path.join(root, 'config.json')
    src = _fetch(root)
    if answer is None:
        _clean(root)
    cfg = read_json(p, {}) or {}
    if answer is not None:
        import cloudsync
        cfg.update(sync_url=cloudsync.SB_URL, sync_token=answer['token'], clinic_code=answer.get('clinic'), clinic_name=answer.get('name'))
    elif cfg.get('port') == 8090 and not cfg.get('sync_url'):     # the package's own settings had replaced the clinic's
        cfg['port'] = 8080
    cfg.pop('update', None)
    if os.name == 'nt':
        import winos                                              # (before its file goes)
    _swap(root, src)
    write_json(p, cfg, indent=2)
    shutil.rmtree(src, ignore_errors=True)
    if os.name == 'nt':
        try:
            bat = next((os.path.join(root, n) for n in ('تشغيل فهو يشفين.bat',) if os.path.exists(os.path.join(root, n))), None)
            if bat:
                winos.shortcut(os.path.join(winos.desktop(), 'برنامج الأسنان.lnk'), bat, root)
        except Exception as e:
            print(' Desktop icon: %s' % e)
    print(' Done - starting the dental program.')
    return subprocess.call([sys.executable, os.path.join(root, 'app', 'server.py')] + sys.argv[1:], cwd=root)
