# -*- coding: utf-8 -*-
"""the real server's «Realtime» part: how long from the ring on one device to the other one hearing it (no clinic's bell: a random name)"""
import os, secrets, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app'))
import bell, cloudsync
tok = secrets.token_hex(16)
got, lines = [], [{'ws': None}, {'ws': None}]
for i in (0, 1):
    def run(i=i):
        try:
            bell.listen(cloudsync.SB_URL, tok, lambda k: got.append((i, k, time.time())), lines[i])
        except Exception as e:
            got.append((i, 'broken: %r' % e, time.time()))
    threading.Thread(target=run, daemon=True).start()
end = time.time() + 30
while time.time() < end and not (lines[0]['ws'] and lines[1]['ws']) and not [g for g in got if 'broken' in g[1]]:
    time.sleep(.05)
print(got, flush=True)
assert lines[0]['ws'] and lines[1]['ws'], got
ms = []
for n in range(10):
    k = len(got)
    t = time.time()
    assert bell.ring('f', lines[0])
    while len(got) == k and time.time() - t < 10:
        time.sleep(.002)
    assert got[-1][:2] == (1, 'f'), got[-3:]
    ms.append(round((got[-1][2] - t) * 1000))
    time.sleep(.3)
time.sleep(60)                                       # the beats keep the line open
k = len(got)
bell.ring('n', lines[1])
time.sleep(3)
assert got[-1][:2] == (0, 'n') and len(got) == k + 1, got[-3:]
print('::notice title=bell::ring to hearing, ms: %s · still open after a minute' % ms)
