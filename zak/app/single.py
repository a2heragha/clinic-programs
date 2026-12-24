# -*- coding: utf-8 -*-
"""
One running program per folder (Python standard library only).

The icon clicked twice used to start the program twice — on Windows both could even answer on the same port and write to
the same database. Now the first one holds a small lock file (data/.running); a second start waits until the first one
answers, opens the browser on it and ends. After a restart («update» button) the new program waits a moment for the old
one to let go.
"""
import json, os, sys, time

HOLD = {'fd': None}


def _try(path):
    fd = None
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT)          # (not passed on to other programs this one starts)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)          # the first byte of the file
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        HOLD['fd'] = fd
        return True
    except (OSError, IOError):
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        return False


def _port(root):
    for p in (os.path.join(root, 'config.json'), os.path.join(root, 'config.json.bak')):
        try:
            with open(p, encoding='utf-8') as f:
                return int(json.load(f).get('port') or 8080)
        except Exception:
            continue
    return 8080


def answers(port, timeout=2):
    import urllib.request
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open('http://127.0.0.1:%d/api/version' % port, timeout=timeout) as r:
            return b'version' in r.read(400)
    except Exception:
        return False


def take(root, wait=60):
    """this program is the only one in this folder — or it ends here, after opening the browser on the running one"""
    if 'ANDROID_ROOT' in os.environ:                    # the phone app runs one program by itself
        return
    d = os.path.join(root, 'data')
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        return
    path = os.path.join(d, '.running')
    if _try(path):
        return
    port, t0 = _port(root), time.time()
    restarting = '--no-browser' in sys.argv             # started by the program itself: the old one is about to end
    while time.time() - t0 < wait:
        if _try(path):
            return
        if not restarting and answers(port):
            print(' The program is already running - opening it in the browser.')
            import webbrowser
            webbrowser.open('http://localhost:%d' % port)
            os._exit(0)
        time.sleep(0.5)
    # the lock could not be had and nobody answers (a disk without locks): start as before
    print(' (could not check whether the program is already running)')


def leave():
    fd, HOLD['fd'] = HOLD['fd'], None
    if fd is not None:
        try:
            if os.name == 'nt':
                import msvcrt
                os.lseek(fd, 0, 0)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            os.close(fd)
        except (OSError, IOError):
            pass
