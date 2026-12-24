#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Checks that every cell prints byte for byte like the oracle; for the fixtures, like the compiler itself.
usage: test_print.py [extra.bnr ...]   (needs dist/test.bnr)"""
import json, os, pathlib, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o

def expect(b, ops):
    _, _, S, idx, roots, names, _ = o.bundle(b)
    known = {h: n for n, h in reversed(names)}; known.update({h: n for n, h in reversed(roots)})
    dbg = json.loads(S[0x8006]) if 0x8006 in S else {}
    return [o.show(o.obj(S[3][a:a + l]), known, dbg.get(h.hex(), {}), ops).encode() for h, a, l in idx]

def run(f, d, engine='birc'):
    (pathlib.Path(d) / 'x.bnr').write_bytes(f); t = time.time()
    r = subprocess.run(['binaric', 'run', str(ROOT / 'dist/test.bnr'), '--root', 't_print', '--engine', engine, '--fuel', 'unlimited',
                        '--fs-root', d, 'x.bnr', 'out.bin'], capture_output=True, text=True, timeout=150); t = time.time() - t
    out = pathlib.Path(d) / 'out.bin'
    if r.returncode or not out.exists(): return (r.stderr or r.stdout)[-400:], t
    b, p, res = out.read_bytes(), 0, []
    while p < len(b): l = struct.unpack_from('<I', b, p)[0]; res.append(b[p + 4:p + 4 + l]); p += 4 + l
    return res, t

def check(job):
    name, b, want, engine = job
    with tempfile.TemporaryDirectory() as d: got, t = run(b, d, engine)
    if isinstance(got, str): return f'FAIL {name} {engine}: {got}', t
    bad = [i for i, (g, w) in enumerate(zip(got, want)) if g != w]
    if len(got) != len(want): return f'FAIL {name}: {len(got)} cells, want {len(want)}', t
    if not bad: return None, t
    i = min(bad, key=lambda i: len(want[i])); g, w = got[i], want[i]
    at = next((k for k in range(min(len(g), len(w))) if g[k] != w[k]), min(len(g), len(w)))
    return f'FAIL {name} {engine}: {len(bad)} of {len(want)} cells; cell {i} at byte {at}\n  want {w[max(0, at - 60):at + 60]!r}\n  got  {g[max(0, at - 60):at + 60]!r}', t

def main():
    print(subprocess.run(['binaric', '--version'], capture_output=True, text=True).stdout.splitlines()[:2])
    with tempfile.NamedTemporaryFile('w', suffix='.md') as t:
        t.write(subprocess.run(['binaric', 'skill'], capture_output=True, text=True, check=True).stdout); t.flush(); ops = o.load_ops(t.name)
    fix = sorted((ROOT / 'fixtures/bnr').glob('*.bnr')); distinct = {}
    for f in fix + [pathlib.Path(a) for a in sys.argv[1:]]: distinct.setdefault(f.read_bytes(), f.name)
    jobs = [(n, b, expect(b, ops), 'birc') for b, n in distinct.items()]
    for f, j in zip(fix, jobs):
        J = json.loads(subprocess.run(['binaric', 'bundle', 'inspect', str(f), '--graph-json'], capture_output=True, text=True, check=True).stdout)
        real = {s['hash']: s['sexpr'].encode() for s in J['subgraphs']}; assert [real[h.hex()] for h, _, _ in o.bundle(j[1])[3]] == j[2], 'oracle differs from compiler'
    # Contracts this app has never heard of: same length, so only hashes stop matching.
    for f, j in zip(fix, jobs):
        b = j[1]
        for c in (b'binaric.stdout.write/1', b'binaric.fs.read/1', b'binaric.chan.recv/1', b'binaric.conn.read/1', b'binaric.net.accept/1'): b = b.replace(c, c[:-3] + b'Z/1')
        assert b != j[1]; jobs.append((f.name + ' with newer contracts', b, expect(b, ops), 'birc'))
    m, t = check(jobs[0]); print(f'{jobs[0][0]}: decode and print every cell, whole process {t:.3f} s')
    jobs.append(jobs[0][:3] + ('interp',))
    with ThreadPoolExecutor(min(8, max(1, (os.cpu_count() or 2) // 2))) as ex: res = list(ex.map(check, jobs))
    bad = [m for m, _ in res if m]; print('\n'.join(bad[:4]))
    print(f'{len(distinct)} distinct bundles, {sum(len(j[2]) for j in jobs[:-1])} cells, {sum(len(x) for j in jobs[:-1] for x in j[2])} bytes of source, {len(bad)} failures, slowest {max(t for _, t in res):.2f} s'); sys.exit(bool(bad))
main()
