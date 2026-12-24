# -*- coding: utf-8 -*-
"""
Every hour: a short summary of this device's error log to the sheet "diag" of the clinic's Google spreadsheet
(action 'diag' of the script). The same kind of error is one line with its count, so the support can see what
happens on the clinic PCs without visiting them. Nothing about patients is sent: only the program's own messages.
"""
import datetime, sqlite3, threading, time

EVERY = 3600
STATE = {'last': None, 'error': None}


def _meta(conn, k, default=None):
    r = conn.execute('SELECT v FROM meta WHERE k=?', (k,)).fetchone()
    return r[0] if r and r[0] is not None else default


def summary(conn, since_id):
    """[{src, msg, n, first, last, detail}] of the errors after since_id, the same message once with its count"""
    groups = {}
    top = since_id
    for i, t, src, msg, detail in conn.execute('SELECT id, t, src, msg, detail FROM errlog WHERE id>? ORDER BY id', (since_id,)):
        top = max(top, i)
        key = (src, (msg or '')[:90])
        g = groups.get(key)
        if not g:
            g = groups[key] = {'src': src, 'msg': (msg or '')[:300], 'n': 0, 'first': t, 'last': t,
                               'detail': (detail or '')[-600:]}
        g['n'] += 1
        g['last'] = t
    rows = sorted(groups.values(), key=lambda g: -g['n'])[:200]
    return rows, top


def status_line(conn, handoff):
    st = handoff.STATE
    ok = st.get('last_ok_t')
    parts = ['pending %s' % st.get('pending', 0),
             'last sync %s' % (datetime.datetime.fromtimestamp(ok).strftime('%m-%d %H:%M') if ok else '-'),
             'offline' if st.get('offline') else 'online',
             ] + ['%s %d' % (n, conn.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]) for n, t in (
                 ('patients', 'patients'), ('visits', 'visits'), ('meds', 'visit_meds'), ('labs', 'labs'), ('files', 'files'))] + [
             'change %s' % (_meta(conn, 'ops_cursor') or '-'), 'numbers %s' % (_meta(conn, 'numbers_result') or '-')]
    if st.get('error'):
        parts.append('error: %s' % st['error'])
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    return {'src': 'status', 'msg': handoff.pc_name() + ' · ' + ' · '.join(parts), 'n': 1, 'first': now, 'last': now, 'detail': ''}


def send_once(connect, db_path, write_lock):
    import cloudsync, errlog, handoff
    conn = connect(db_path)
    try:
        url, token = cloudsync.config(conn)
        if not (url and token):
            return 0
        try:
            since = int(_meta(conn, 'diag_sent_id', 0) or 0)
        except ValueError:
            since = 0
        if since == 0:                           # first time: only the last 3 days, not the whole history
            r = conn.execute("SELECT MIN(id) FROM errlog WHERE t >= datetime('now','localtime','-3 days')").fetchone()
            since = (r[0] or 1) - 1
        rows, top = summary(conn, since)
        rows.insert(0, status_line(conn, handoff))
        cloudsync.call(url, token, 'diag', timeout=60, rows=rows, pc=handoff.pc_id(), name=errlog.PC, ver=errlog.VER)
        with write_lock:
            conn.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('diag_sent_id',?)", (str(top),))
            conn.commit()
        STATE.update(last=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), error=None)
        return len(rows)
    finally:
        conn.close()


def loop(connect, db_path, write_lock):
    time.sleep(300)                              # after the start-up work
    while True:
        try:
            send_once(connect, db_path, write_lock)
        except Exception as e:                   # no internet / older script: the next hour
            STATE['error'] = str(e)
        time.sleep(EVERY)


def start(connect, db_path, write_lock):
    threading.Thread(target=loop, args=(connect, db_path, write_lock), name='diag', daemon=True).start()
