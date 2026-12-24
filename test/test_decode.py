#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Compares every table tp_decode builds with the oracle, then feeds it damaged objects.
usage: test_decode.py [extra.bnr ...]   (needs dist/test.bnr)"""
import pathlib, random, struct, subprocess, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o
NONE = 0xffffffff

def tables(P):
    ln = o.linear
    nxt = {}
    for n in P.nodes:
        for a, b in zip(n['kids'], n['kids'][1:]): nxt[a] = b
    depth, regs, nodes, order = {}, b'', b'', b''
    first = 0; slots = {}
    for g in P.regions:
        par = g['parent']; depth[g['id']] = 0 if par is None else depth[P.nodes[par]['r']] + 1
        regs += struct.pack('<8I', NONE if par is None else par, g['ao'], g['ro'], len(g['nodes']), first, g['eo'], depth[g['id']], nxt.get(g['id'], NONE))
        slots[first] = g['nodes']; first += len(g['nodes'])
    for f in sorted(slots): order += struct.pack(f'<{len(slots[f])}I', *slots[f])
    for n in P.nodes:
        k = n['k']
        sub = n['lit'][0] if k == 'const' else o.PRIMS.index(n['op']) if k == 'prim' else n['op'] if k == 'chan_typed' else 0
        out = 65535 if k in ('bedrock', 'periph') else PA[sub] if k == 'prim' else o.nout(n, {})
        nodes += struct.pack('<BBH7I', o.KIND.index(k), sub, out, n['r'], n['po'], n['io'], len(n['in']), n['kids'][0] if n['kids'] else NONE, len(n['kids']), n.get('oto', 0))
    return regs, nodes, order
PA = bytes.fromhex('0101010101010101010101010101010202010102010101010101020102030202030102020202010101010101')

def run(d, engine='birc'):
    out = pathlib.Path(d) / 'out.bin'; out.unlink(missing_ok=True)
    r = subprocess.run(['binaric', 'run', str(ROOT / 'dist/test.bnr'), '--root', 't_decode', '--engine', engine, '--fuel', 'unlimited',
                        '--fs-root', d, 'x.bnr', 'out.bin'], capture_output=True, text=True, timeout=300)
    if r.returncode or not out.exists(): return None, (r.stderr or r.stdout)[-400:]
    b, p, cells = out.read_bytes(), 0, []
    while p < len(b):
        ok, code, off, nr, nn, _, eff = struct.unpack_from('<6IQ', b, p); p += 32
        t = (b[p:p + 32 * nr], b[p + 32 * nr:p + 32 * (nr + nn)], b[p + 32 * (nr + nn):p + 32 * nr + 36 * nn]); p += 32 * nr + 36 * nn
        cells.append((ok, code, off, nr, nn, eff, t))
    return cells, ''

def pack(objs):
    """A minimal container around raw objects; hashes are dummies, tp_sections does not read them."""
    ix, data = struct.pack('<I', len(objs)), b''
    for i, x in enumerate(objs): ix += i.to_bytes(32, 'big') + struct.pack('<QI', len(data), len(x)); data += x
    secs = [(1, bytes(4)), (2, ix), (3, data), (4, bytes(4))]; pos = 16 + 18 * 4; tab = b''
    for k, s in secs: tab += struct.pack('<HQQ', k, pos, len(s)); pos += len(s)
    return b'BINARIC\0' + struct.pack('<HIH', 1, 3, 4) + tab + b''.join(s for _, s in secs)

def try_obj(x):
    try: return o.obj(x)
    except Exception: return None

def main():
    print(subprocess.run(['binaric', '--version'], capture_output=True, text=True).stdout.splitlines()[:2])
    files = sorted((ROOT / 'fixtures/bnr').glob('*.bnr')) + [pathlib.Path(a) for a in sys.argv[1:]]
    seen, bad, ncell, nnode, kinds = set(), 0, 0, 0, set(); objs = []
    with tempfile.TemporaryDirectory() as d:
        def check(name, data, raws, engine='birc'):
            nonlocal bad, ncell, nnode
            (pathlib.Path(d) / 'x.bnr').write_bytes(data); got, err = run(d, engine)
            if got is None or len(got) != len(raws): bad += 1; print('FAIL', name, 'got', got and len(got), 'want', len(raws), err); return
            for i, (raw, g) in enumerate(zip(raws, got)):
                P = try_obj(raw); ncell += 1
                if P is None: ok = g[0] == 0
                else:
                    nnode += len(P.nodes); kinds.update(n['k'] for n in P.nodes)
                    ok = g[0] == 1 and g[3:6] == (len(P.regions), len(P.nodes), P.eff) and g[6] == tables(P)
                if not ok:
                    bad += 1
                    if bad < 8: print('FAIL', name, 'object', i, 'oracle', 'rejects' if P is None else 'accepts', 'got', g[:6])
        for i, f in enumerate(files):
            data = f.read_bytes()
            if data in seen: continue
            seen.add(data); _, _, S, idx, *_ = o.bundle(data); raws = [S[3][a:a + l] for _, a, l in idx]
            objs += raws; t = time.time(); check(f.name, data, raws)
            if i == 0: print(f'{f.name}: decode every cell, whole process {time.time() - t:.3f} s'); check(f.name, data, raws, 'interp')
        print(f'{len(seen)} distinct bundles, {ncell} cells, {nnode} nodes, kinds {sorted(kinds)}, {bad} failures')
        rnd = random.Random(1); small = sorted({x for x in objs if len(x) < 3000}); rnd.shuffle(small); muts = []
        for x in small[:150]:
            for _ in range(12):
                i = rnd.randrange(len(x)); muts.append(x[:i] + bytes([x[i] ^ (1 << rnd.randrange(8))]) + x[i + 1:])
            muts.append(x[:rnd.randrange(len(x))]); muts.append(x + b'\0')
        ncell = 0; base = bad
        for i in range(0, len(muts), 200): check(f'mutants {i}', pack(muts[i:i + 200]), muts[i:i + 200])
        print(f'{ncell} damaged objects, {sum(try_obj(m) is not None for m in muts)} still valid to the oracle, {bad - base} failures')
    sys.exit(bool(bad))
main()
