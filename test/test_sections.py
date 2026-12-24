#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Compares tp_sections with an independent parse, on real and damaged bundles.
usage: test_sections.py [extra.bnr ...]   (needs dist/test.bnr)"""
import os, pathlib, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
SLOT = {1: 0, 2: 1, 3: 2, 4: 3, **{0x8001 + i: 4 + i for i in range(6)}}

def expect(b):
    """None if the bundle must be rejected, else the flat slot list."""
    if len(b) < 16 or b[:8] != b'BINARIC\0': return None
    bv, hv, n = struct.unpack_from('<HIH', b, 8)
    if bv != 1 or hv != 3 or not 1 <= n <= 64 or len(b) < 16 + 18 * n: return None
    pos, out, seen = 16 + 18 * n, [0] * 20, set()
    for i in range(n):
        k, o, l = struct.unpack_from('<HQQ', b, 16 + 18 * i)
        if o != pos or l > len(b) - pos or k in seen or (k not in SLOT and k < 0x8000): return None
        pos += l
        if k in SLOT:
            seen.add(k); out[2 * SLOT[k]:2 * SLOT[k] + 2] = [o, l]
    return out if pos == len(b) and {1, 2, 3, 4} <= seen else None

def run(d, engine):
    r = subprocess.run(['binaric', 'run', str(ROOT / 'dist/test.bnr'), '--root', 't_sections', '--engine', engine,
                        '--fuel', 'unlimited', '--fs-root', d, 'x.bnr'], capture_output=True, text=True)
    line = next((l for l in r.stdout.splitlines() if l[:2] in ('0 ', '1 ')), None)
    if r.returncode or line is None: return 'TRAP ' + (r.stderr or r.stdout)[-300:]
    v = list(map(int, line.split()))
    return v[3:] if v[0] else None

def main():
    print(subprocess.run(['binaric', '--version'], capture_output=True, text=True).stdout.splitlines()[:2])
    fixtures = sorted((ROOT / 'fixtures/bnr').glob('*.bnr'))
    cases = [(p.name, p.read_bytes()) for p in fixtures + [pathlib.Path(a) for a in sys.argv[1:]]]
    b = fixtures[0].read_bytes(); n = struct.unpack_from('<H', b, 14)[0]; end = 16 + 18 * n
    ends = [sum(struct.unpack_from('<QQ', b, 18 + 18 * i)) for i in range(n)]
    cuts = {0, 1, 7, 8, 9, 13, 15, 16, 17, end - 1, end, len(b) - 1} | {e + d for e in ends for d in (-1, 0)}
    cases += [(f'cut@{c}', b[:c]) for c in sorted(cuts)] + [('trailing', b + b'\0')]
    for i in range(end):
        for x in (0x01, 0x80): cases.append((f'flip@{i}^{x:02x}', b[:i] + bytes([b[i] ^ x]) + b[i + 1:]))
    jobs = [(name, data, e) for i, (name, data) in enumerate(cases) for e in (('birc', 'interp') if i < 4 else ('birc',))]
    def one(job):
        name, data, engine = job; want = expect(data)
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / 'x.bnr').write_bytes(data); got = run(d, engine)
        return None if got == want else f'FAIL {name} {engine} want {want} got {got}'
    with ThreadPoolExecutor(min(8, max(1, (os.cpu_count() or 2) // 2))) as ex: bad = [m for m in ex.map(one, jobs) if m]
    print('\n'.join(bad[:8]))
    print(f'{len(cases)} cases, {sum(expect(d) is not None for _, d in cases)} valid, {len(bad)} failures'); sys.exit(bool(bad))
main()
