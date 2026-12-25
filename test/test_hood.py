#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Lays out and draws the graph of every cell. Checks the neighbors against the oracle, that nothing overlaps or is
dropped without being counted, and that each frame is well formed and within the host's limits.
usage: test_hood.py [extra.bnr ...]   (needs dist/test.bnr)"""
import json, os, pathlib, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'test')); sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o
from test_scan import expect, packages
FIXED = {1: 4, 2: 22, 3: 24, 4: 22, 6: 16, 7: 0, 9: 20}

def commands(f):
    assert f[:4] == b'BUI1'; p, n = 4, 0
    while p < len(f):
        k = f[p]; p += 1; n += 1
        p += 22 + struct.unpack_from('<H', f, p + 20)[0] if k == 5 else FIXED[k]
    assert p == len(f), 'frame ends inside a command'; return n

def cut(want, most):  # what a column shows: (cells, hidden)
    return (want, 0) if len(want) <= most else (want[:most - 1], len(want) - most + 1)

def cell(i, rows, callees, callers, uses, pkg):
    col = lambda c: [r for r in rows if r[7] == c]
    show = lambda c, kinds: [r[1] for r in col(c) if r[0] in kinds]
    hid = lambda c: sum(r[1] for r in col(c) if r[0] == 5)
    uniq = lambda l: list(dict.fromkeys(l))
    if rows[0][:2] != (0, i): return 'open cell is not first'
    mine, theirs = [c for c in callees[i] if not pkg[c]], [c for c in callees[i] if pkg[c]]
    near, more = cut(callers[i], 8)
    if (show(1, (1,)), hid(1)) != (near, more): return f'callers: want {near} +{more}'
    if (show(3, (1,)), hid(3)) != cut(mine, 8): return f'callees: want {cut(mine, 8)}'
    far = cut(uniq(x for c in near for x in callers[c] if x not in near), 8)
    if (show(0, (2,)), hid(0)) != far: return f'callers of callers: want {far} got {show(0, (2,)), hid(0)}'
    p, u = cut(theirs, 6), cut(uniq(uses[i]), 6)
    if (show(4, (3,)), show(4, (4,)), hid(4)) != (p[0], u[0], p[1] + u[1]): return f'packages and runtime: want {p} {u}'
    for a in rows:
        if a[2] - a[4] / 2 < 240 or a[2] + a[4] / 2 > 980 or a[3] - a[5] / 2 < 80 or a[3] + a[5] / 2 > 690: return f'{a} is outside the pane'
        for b in rows:
            if a is not b and abs(a[2] - b[2]) < (a[4] + b[4]) / 2 and abs(a[3] - b[3]) < (a[5] + b[5]) / 2: return f'{a} overlaps {b}'

def check(job):
    name, b = job; callees, callers, uses, _, _ = expect(b); pkg = packages(b, o.bundle(b)[3])[0]; n = len(callees)
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / 'x.bnr').write_bytes(b)
        r = subprocess.run(['binaric', 'run', str(ROOT / 'dist/test.bnr'), '--root', 't_hood', '--engine', 'birc', '--fuel', 'unlimited',
                            '--fs-root', d, 'x.bnr', 'out.bin'], capture_output=True, text=True, timeout=150)
        out = pathlib.Path(d) / 'out.bin'
        if r.returncode or not out.exists(): return f'FAIL {name}: {(r.stderr or r.stdout)[-300:]}', n, 0, 0
        raw = out.read_bytes()
    p, big, most = 0, 0, 0
    for i in range(n):
        T = []
        for _ in range(2): l = struct.unpack_from('<I', raw, p)[0]; T.append(raw[p + 4:p + 4 + l]); p += 4 + l
        why = cell(i, [struct.unpack_from('<8I', T[0], k) for k in range(0, len(T[0]), 32)], callees, callers, uses, pkg)
        if not T[1]: why = why or 'the frame did not fit'
        if why: return f'FAIL {name}: cell {i}: {why}', n, big, most
        big, most = max(big, len(T[1])), max(most, commands(T[1]))
    return (None if p == len(raw) else f'FAIL {name}: trailing output'), n, big, most

def main():
    distinct = {}
    for f in sorted((ROOT / 'fixtures/bnr').glob('*.bnr')) + [pathlib.Path(a) for a in sys.argv[1:]]: distinct.setdefault(f.read_bytes(), f.name)
    with ThreadPoolExecutor(min(8, max(1, (os.cpu_count() or 2) // 2))) as ex: res = list(ex.map(check, [(n, b) for b, n in distinct.items()]))
    bad = [r[0] for r in res if r[0]]; print('\n'.join(bad[:6]))
    big, most = max(r[2] for r in res), max(r[3] for r in res)
    if most > 4096: bad.append('too many commands')
    print(f'{len(distinct)} distinct bundles, {sum(r[1] for r in res)} graphs, largest frame {big} of 65535 bytes and {most} of 4096 commands, {len(bad)} failures'); sys.exit(bool(bad))
if __name__ == "__main__": main()
