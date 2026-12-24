#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Checks the cell table (INDEX, ROOTS, NAMES) on real and damaged bundles.
usage: test_cells.py [extra.bnr ...]   (needs dist/test.bnr)"""
import os, pathlib, random, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o
WORKERS = min(8, max(1, (os.cpu_count() or 2) // 2))

def expect(b):
    """The cell table, or None if the bundle must be rejected."""
    try: _, _, S, idx, roots, names, _ = o.bundle(b)
    except Exception: return None
    at = {}; pos = 16 + 18 * struct.unpack_from('<H', b, 14)[0]
    for k, s in S.items(): at[k] = pos; pos += len(s)
    hs = [h for h, _, _ in idx]
    if not idx or any(x >= y for x, y in zip(hs, hs[1:])) or any(a + l > len(S[3]) for _, a, l in idx): return None
    ids = {h: i for i, h in enumerate(hs)}; rec = [[at[2] + 4 + 44 * i, at[3] + a, l, 0, 0, 0, 0, 0] for i, (_, a, l) in enumerate(idx)]
    for k, lst in ((1, roots), (0x8001, names)):
        p = at.get(k, 0) + 4
        for n, h in lst:
            if h not in ids: return None
            r = rec[ids[h]]; ln = len(n.encode())
            if not r[3]: r[3:5] = [p + 4, ln]
            if k == 1: r[5] |= 1
            p += 4 + ln + 32
    return b''.join(struct.pack('<8I', *r) for r in rec)

def run(case):
    name, data, engine = case; want = expect(data)
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / 'x.bnr').write_bytes(data)
        r = subprocess.run(['binaric', 'run', str(ROOT / 'dist/test.bnr'), '--root', 't_cells', '--engine', engine, '--fuel', 'unlimited',
                            '--fs-root', d, 'x.bnr', 'out.bin'], capture_output=True, text=True, timeout=120)
        out = pathlib.Path(d) / 'out.bin'
        if r.returncode or not out.exists(): return f'FAIL {name} {engine} trap {(r.stderr or r.stdout)[-300:]}', want
        b = out.read_bytes()
    ok, code, off, n = struct.unpack_from('<4I', b); got = b[16:] if ok else None
    if got != want or (ok and n * 32 != len(got)): return f'FAIL {name} {engine} want {want and len(want)} got ok={ok} code={code} off={off} n={n}', want
    return None, want

def main():
    print(subprocess.run(['binaric', '--version'], capture_output=True, text=True).stdout.splitlines()[:2])
    files = sorted((ROOT / 'fixtures/bnr').glob('*.bnr')) + [pathlib.Path(a) for a in sys.argv[1:]]
    distinct = {f.read_bytes(): f.name for f in files}; cases = [(n, b, 'birc') for b, n in distinct.items()]
    b, name = next(iter(distinct.items())); cases.append((name, b, 'interp'))
    secs = [struct.unpack_from('<HQQ', b, 16 + 18 * i) for i in range(struct.unpack_from('<H', b, 14)[0])]; rnd = random.Random(2)
    for k, a, l in secs:
        if k in (1, 2, 0x8001):
            for _ in range(200):
                i = a + rnd.randrange(l); cases.append((f'section {k:x} flip@{i}', b[:i] + bytes([b[i] ^ (1 << rnd.randrange(8))]) + b[i + 1:], 'birc'))
            for i in range(4): cases.append((f'section {k:x} count byte {i}', b[:a + i] + bytes([b[a + i] ^ 1]) + b[a + i + 1:], 'birc'))
    with ThreadPoolExecutor(WORKERS) as ex: res = list(ex.map(run, cases))
    bad = [m for m, _ in res if m]; print('\n'.join(bad[:8]))
    print(f'{len(distinct)} distinct bundles, {len(cases)} cases, {sum(w is not None for _, w in res)} valid, {len(bad)} failures'); sys.exit(bool(bad))
main()
