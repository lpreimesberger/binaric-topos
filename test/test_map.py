#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Checks the bundle map: which group each cell is in, its call depth, the calls between groups, that nothing overlaps,
and that frames are well formed and within the host's limits.
usage: test_map.py [extra.bnr ...]   (needs dist/test.bnr)"""
import collections, json, os, pathlib, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'test')); sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o
from test_scan import expect, packages
from test_hood import commands

def model(b):
    """Group label per cell and depth per cell, worked out the slow, obvious way."""
    callees, callers, _, _, _ = expect(b); _, _, _, idx, roots, names, _ = o.bundle(b); n = len(idx); pkg = packages(b, idx)[0]
    nm = {}
    for k, h in names: nm.setdefault(h, k)
    for k, h in reversed(roots): nm[h] = k
    name = [nm.get(h) for h, _, _ in idx]; rs = {h for _, h in roots}; root = [h in rs for h, _, _ in idx]
    reach = [set() for _ in range(n)]
    for r in range(n):
        if root[r]:
            todo, seen = [r], {r}
            while todo:
                for c in callees[todo.pop()]:
                    if c < n and c not in seen: seen.add(c); todo.append(c)
            for c in seen: reach[c].add(r)
    group = []
    for i in range(n):
        if pkg[i]: group.append((3, pkg[i][:2]))
        elif root[i]: group.append((0, i))
        elif name[i] and name[i].find('/') > 0: group.append((2, name[i].split('/')[0]))
        else: group.append((4, None) if not reach[i] else (1, None) if len(reach[i]) > 1 else (0, *reach[i]))
    depth = [None] * n
    for seeds in ([i for i in range(n) if root[i]], [i for i in range(n) if not callers[i]], list(range(n))):
        q = collections.deque(i for i in seeds if depth[i] is None)
        for i in q: depth[i] = 0
        while q:
            i = q.popleft()
            for c in callees[i]:
                if c < n and depth[c] is None: depth[c] = depth[i] + 1; q.append(c)
    links = collections.Counter((group[i], group[c]) for i in range(n) for c in callees[i] if c < n and group[i] != group[c])
    return group, depth, links

def check(job):
    name, b = job; group, depth, links = model(b); n = len(group)
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / 'x.bnr').write_bytes(b); t = time.time()
        r = subprocess.run(['binaric', 'run', str(ROOT / 'dist/test.bnr'), '--root', 't_map', '--engine', 'birc', '--fuel', 'unlimited',
                            '--fs-root', d, 'x.bnr', 'out.bin'], capture_output=True, text=True, timeout=150)
        out = pathlib.Path(d) / 'out.bin'
        if r.returncode or not out.exists(): return f'FAIL {name}: {(r.stderr or r.stdout)[-300:]}', n, 0, 0, 0
        raw = out.read_bytes()
    p, T = 0, []
    while p < len(raw): l = struct.unpack_from('<I', raw, p)[0]; T.append(raw[p + 4:p + 4 + l]); p += 4 + l
    m = T[0]; ng, nl, w, h, n2 = struct.unpack_from('<5I', m); no = lambda why: (f'FAIL {name}: {why}', n, nl, 0, 0)
    if n2 != n or len(m) != 32 + 32 * ng + 16 * n + 24 * nl: return no('table sizes')
    G = [struct.unpack_from('<8I', m, 32 + 32 * i) for i in range(ng)]; C = [struct.unpack_from('<4I', m, 32 + 32 * ng + 16 * i) for i in range(n)]
    K = [struct.unpack_from('<6I', m, 32 + 32 * ng + 16 * n + 24 * i) for i in range(nl)]
    pair = {}
    for i in range(n):
        if pair.setdefault(C[i][0], group[i]) != group[i]: return no(f'cell {i} is in the wrong group')
        if G[C[i][0]][0] != group[i][0]: return no(f'cell {i}: group kind')
        if C[i][3] != depth[i] + 1: return no(f'cell {i}: depth {C[i][3] - 1}, want {depth[i]}')
        g = G[C[i][0]]
        if not (g[4] + 60 <= C[i][1] <= g[4] + g[6] - 60 and g[5] + 88 <= C[i][2] <= g[5] + g[7] - 48): return no(f'cell {i} is outside its group')
    if len(set(pair.values())) != ng or len(pair) != ng: return no('a group is split or empty')
    if [g[0] for g in G] != sorted(g[0] for g in G): return no('group order')
    if [g[3] for g in G] != [sum(c[0] == i for c in C) for i in range(ng)]: return no('group sizes')
    if {(pair[a], pair[z]): c for a, z, c, *_ in K} != dict(links) or len(K) != len(links): return no('calls between groups')
    if any(k[5] != (G[k[1]][0] == 3) for k in K): return no('package links')
    if len({(c[1], c[2]) for c in C}) != n: return no('two cells share a place')
    for i, a in enumerate(G):
        if a[4] + a[6] > w or a[5] + a[7] > h: return no('a group is outside the map')
        for z in G[:i]:
            if a[4] < z[4] + z[6] + 64 and z[4] < a[4] + a[6] + 64 and a[5] < z[5] + z[7] + 64 and z[5] < a[5] + a[7] + 64: return no('groups touch')
    if any(not x for x in T[1:]): return no('a frame did not fit')
    return None, n, nl, max(map(len, T[1:])), max(map(commands, T[1:]))

def main():
    distinct = {}
    for f in sorted((ROOT / 'fixtures/bnr').glob('*.bnr')) + [pathlib.Path(a) for a in sys.argv[1:]]: distinct.setdefault(f.read_bytes(), f.name)
    with ThreadPoolExecutor(min(8, max(1, (os.cpu_count() or 2) // 2))) as ex: res = list(ex.map(check, [(n, b) for b, n in distinct.items()]))
    bad = [r[0] for r in res if r[0]]; print('\n'.join(bad[:6])); big, most = max(r[3] for r in res), max(r[4] for r in res)
    if most > 4096: bad.append('too many commands')
    print(f'{len(distinct)} maps, {sum(r[1] for r in res)} cells, {sum(r[2] for r in res)} links, largest frame {big} of 65535 bytes and {most} of 4096 commands, {len(bad)} failures'); sys.exit(bool(bad))
if __name__ == '__main__': main()
