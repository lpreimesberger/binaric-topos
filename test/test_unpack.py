#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Checks that unpacking a bundle to source and rebuilding it gives the same bundle ID and the same variable names, and that
after a change to one cell exactly that cell and its callers change.   usage: test_unpack.py [extra.bnr ...]   (needs dist/topos-unpack.bnr)"""
import json, os, pathlib, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'test')); sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o
from test_scan import expect

def cli(*a): return subprocess.run(['binaric', *map(str, a)], capture_output=True, text=True, timeout=120)
def unpack(d, b):
    (d / 'x.bnr').write_bytes(b); (d / 'src').mkdir(exist_ok=True)
    r = cli('run', ROOT / 'dist/topos-unpack.bnr', '--root', 'tp_unpack', '--engine', 'birc', '--fuel', 'unlimited', '--fs-root', d, 'x.bnr', 'src')
    return r.stdout.strip() if r.returncode == 0 else (r.stderr or r.stdout)[-300:]
def names(store): return json.loads(cli('store', 'list', '--store', store).stdout)['names']

def check(job):
    name, b = job
    with tempfile.TemporaryDirectory() as t:
        d = pathlib.Path(t); _, _, S, idx, roots, _, _ = o.bundle(b); n = len(idx)
        got = unpack(d, b)
        if got != str(n): return f'FAIL {name}: unpack said {got}, want {n}', 0
        rows = [l.split(' ', 2) for l in (d / 'src.cells').read_text().splitlines()]
        if [r[0] for r in rows] != [h.hex() for h, _, _ in idx]: return f'FAIL {name}: cell list', 0
        if [int(r[1]) & 1 for r in rows] != [int(h in {x for _, x in roots}) for h, _, _ in idx]: return f'FAIL {name}: roots', 0
        if len(list((d / 'src').iterdir())) != n: return f'FAIL {name}: two cells share a file', 0
        loose = [f.name for f in (d / 'src').iterdir() if re.search(r'\((?:call|spawn) #[0-9a-f]{64}', f.read_text())]
        if loose: return f'FAIL {name}: calls by hash in {loose[:3]}', 0
        r = cli('project', 'import-dir', d / 'src', '--store', d / 'a')
        if r.returncode: return f'FAIL {name}: rebuild {r.stderr[-300:]}', 0
        built = names(d / 'a')
        if any(built[r[2]] != r[0] for r in rows): return f'FAIL {name}: a cell changed without an edit', 0
        by = {r[0]: r[2] for r in rows}
        r = cli('store', 'export', *sorted({by[h.hex()] for _, h in roots}), '-o', d / 'o.bnr', '--store', d / 'a')
        if r.returncode: return f'FAIL {name}: export {r.stderr[-300:]}', 0
        if len(set(h for _, h in roots)) == len(roots) and not any(k.startswith('cell-') for k in (by[h.hex()] for _, h in roots)):
            ids = [json.loads(cli('bundle', 'inspect', p).stdout)['bundle_id'] for p in (d / 'x.bnr', d / 'o.bnr')]
            if ids[0] != ids[1]: return f'FAIL {name}: bundle ID differs', 0
        want, have = ({h: v for h, v in json.loads(o.bundle(x)[2].get(0x8006, b'{}')).items() if v} for x in (b, (d / 'o.bnr').read_bytes()))
        lost = [h for h, v in want.items() if h in by for k in v for q in v[k] if have.get(h, {}).get(k, {}).get(q) != v[k][q]
                and not re.fullmatch(r'%n\d+(_\d+)?|%r\d+_a\d+', v[k][q])]   # generated names are renumbered
        if lost: return f'FAIL {name}: variable names lost in {len(set(lost))} of {len(want)} cells', 0
        (d / 'again').mkdir(); again = unpack(d / 'again', (d / 'o.bnr').read_bytes())
        if again != str(n) or any((d / 'again/src' / f.name).read_bytes() != f.read_bytes() for f in (d / 'src').iterdir()): return f'FAIL {name}: prints differently after a rebuild', 0
        # Change a number in the cell with the most callers that has one.
        _, callers, _, _, _ = expect(b); reach = lambda i: closure(callers, i)
        for i in sorted(range(n), key=lambda i: -len(reach(i)))[:12]:
            f = d / 'src' / (re.sub(r'[^A-Za-z0-9_.-]', lambda m: ''.join('%%%02x' % c for c in m[0].encode()), rows[i][2]) + '.sexpr'); s = f.read_text()
            m = re.search(r'\(const i64 (-?\d+)\)', s)
            if not m: continue
            f.write_text(s[:m.start(1)] + str((int(m[1]) + 1) % 1000) + s[m.end(1):])
            r = cli('project', 'import-dir', d / 'src', '--store', d / 'b')
            if r.returncode: return f'FAIL {name}: edit of {rows[i][2]}: {r.stderr[-300:]}', 0
            new = names(d / 'b'); diff = {k for k in built if built[k] != new[k]}
            if diff != {rows[j][2] for j in reach(i)}: return f'FAIL {name}: edit of {rows[i][2]} changed {len(diff)} cells, want {len(reach(i))}', 0
            return None, len(diff)
        return None, 0

def closure(callers, i):
    seen, todo = {i}, [i]
    while todo:
        for c in callers[todo.pop()]:
            if c not in seen: seen.add(c); todo.append(c)
    return seen

def main():
    distinct = {}
    for f in sorted((ROOT / 'fixtures/bnr').glob('*.bnr')) + [pathlib.Path(a) for a in sys.argv[1:]]: distinct.setdefault(f.read_bytes(), f.name)
    with ThreadPoolExecutor(min(6, max(1, (os.cpu_count() or 2) // 2))) as ex: res = list(ex.map(check, [(n, b) for b, n in distinct.items()]))
    with tempfile.TemporaryDirectory() as t:
        d = pathlib.Path(t); b = next(iter(distinct)); at = len(b) // 3
        hurt = [unpack(d, b[:at] + bytes([b[at] ^ 1]) + b[at + 1:]), unpack(d, b[:at]), unpack(d, b'')]
    bad = [m for m, _ in res if m]
    if not all(h in ('-1', '-2') for h in hurt): bad.append(f'FAIL damaged bundles: {hurt}')
    print('\n'.join(bad[:6]))
    print(f'{len(distinct)} bundles rebuilt, {sum(c > 0 for _, c in res)} edited with {sum(c for _, c in res)} cells changed, {len(bad)} failures'); sys.exit(bool(bad))
if __name__ == '__main__': main()
