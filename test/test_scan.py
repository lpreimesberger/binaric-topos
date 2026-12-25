#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Checks call graph, contract use, flags and debug-name spans, on real bundles and ones with damaged objects.
usage: test_scan.py [extra.bnr ...]   (needs dist/test.bnr)"""
import hashlib, json, os, pathlib, random, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o
NONE = 0xffffffff
SEALED, TALLY = [], {}
VERDICT, SIGNED = ['unverified', 'verified', 'invalid'], ['unsigned', 'verified', 'invalid', 'signature']

def contract_rows():
    b = bytes.fromhex((ROOT / 'lib/tp_contracts.sexpr').read_text().split('#x"')[1].split('"')[0]); n = struct.unpack_from('<I', b)[0]
    return {b[a:a + l].decode(): i for i in range(n) for a, l in [struct.unpack_from('<II', b, 4 + 28 * i)]}
ROWS = contract_rows()

def expect(b):
    _, _, S, idx, _, _, _ = o.bundle(b); ids = {h: i for i, (h, _, _) in enumerate(idx)}; callees, uses, flags = [], [], []
    for h, a, l in idx:
        x = S[3][a:a + l]; fl = 0 if o.blake3(x) == h else 4; cs, us = [], []
        try:
            P = o.obj(x)
            for n in P.nodes:
                if 'target' in n and (c := ids.get(n['target'], NONE)) not in cs: cs.append(c)
                if n['k'] in ('bedrock', 'periph'): us.append(ROWS.get(n['cid'], NONE)); fl |= 0 if n['cid'] in ROWS else 32
                if n['k'] == 'chan_typed': us.append(65536 + n['op'])
                if n['k'] == 'theta': fl |= 16
        except Exception: fl = fl & 4 | 8; cs, us = [], []
        callees.append(cs); uses.append(us); flags.append(fl)
    callers = [[i for i, cs in enumerate(callees) if j in cs] for j in range(len(idx))]
    dbg = json.loads(S[0x8006]) if 0x8006 in S else {}
    return callees, callers, uses, flags, [dbg.get(h.hex()) for h, _, _ in idx]

def packages(b, ids):
    """Per cell, the package@seq/license/author/verdict the compiler reports, or None, and its verdict and keys for the bundle's
    own signatures. Only for undamaged cells."""
    with tempfile.NamedTemporaryFile(suffix='.bnr') as f:
        f.write(b); f.flush(); r = subprocess.run(['binaric', 'bundle', 'inspect', f.name, '--graph-json'], capture_output=True, text=True, check=True)
    doc = json.loads(r.stdout); og = {s['hash']: s.get('origin') for s in doc['subgraphs']}; st = doc['bundle']['signature_status']
    return [(lambda x: x and (x['package'], str(x['seq']), x['license'], x['author_fingerprint'], x['verification']))(og[h.hex()]) for h, _, _ in ids], 'invalid' if st.startswith('invalid') else st.split()[0]

def signers(b):
    """SHA-256 of the key of each signature in the file, apart from kinds of key we do not know."""
    s, out, p = o.bundle(b)[2].get(0x8002, b''), [], 4
    while p < len(s): n = struct.unpack_from('<I', s, p + 2)[0]; out += [hashlib.sha256(s[p + 6:p + 6 + n]).digest()] * (s[p] in (1, 2)); p += 6 + n; p += 4 + struct.unpack_from('<I', s, p)[0]
    return out

def section(b, kind, new):
    """Bundle %b with the contents of a section it has replaced."""
    T = [struct.unpack_from('<HQQ', b, 16 + 18 * i) for i in range(struct.unpack_from('<H', b, 14)[0])]
    at, ln = next((a, l) for k, a, l in T if k == kind); out = bytearray(b[:at] + new + b[at + ln:])
    for i, (k, a, l) in enumerate(T): struct.pack_into('<HQQ', out, 16 + 18 * i, k, a + (len(new) - ln if a > at else 0), len(new) if k == kind else l)
    return bytes(out)

def signed_cases(plain, packed, rnd):
    """Bundles signed by both kinds of key, by two people, by a kind of key nobody knows, and with changed signatures,
    changed roots and changed package records."""
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d); run = lambda *a: subprocess.run(['binaric', 'bundle', *map(str, a)], capture_output=True, check=True)
        for k, alg in (('ml', 'ml-dsa-87'), ('ed', 'ed25519')): run('keygen', '-o', d / k, '--alg', alg)
        (d / 'p.bnr').write_bytes(plain); run('sign', d / 'p.bnr', '--key', d / 'ml.bkey.json', '-o', d / 'ml.bnr')
        run('sign', d / 'p.bnr', '--key', d / 'ed.bkey.json', '-o', d / 'ed.bnr'); run('sign', d / 'ml.bnr', '--key', d / 'ed.bkey.json', '-o', d / 'two.bnr')
        fresh = []
        for k in ('ml', 'ed'):
            run('sign', d / 'q.bnr', '--key', d / f'{k}.bkey.json', '-o', d / 'q2.bnr') if (d / 'q.bnr').write_bytes(packed) else None
            for i, text in enumerate(('', 'quote " slash \\ / tab \t line \n control \x01 \x7f caf\u00e9 \u65e5\u672c \U0001f600')):
                subprocess.run(['binaric', 'pkg', 'record', str(d / 'q2.bnr'), '--key', str(d / f'{k}.bkey.json'), '--name', 'some/pkg', '--seq', '7', '--license', 'MIT', '--copyright', 'Copyright (c) 2026 \u65e5\u672c "x"',
                                '--summary', text, '-o', str(d / 'r.json')], capture_output=True, check=True, cwd=d)
                r = json.dumps(json.loads((d / 'r.json').read_text()), separators=(',', ':'), ensure_ascii=False)
                fresh.append((f'record signed by {k}, text {i}', section(packed, 0x8005, ('{"format":"binaric-bundle-provenance/2","packages":[{"record":' + r + '}]}').encode())))
        ml, ed, two = ((d / f'{n}.bnr').read_bytes() for n in ('ml', 'ed', 'two'))
    out = fresh + [('signed ml', ml), ('signed ed', ed), ('signed twice', two)]
    for n, b in (('ml', ml), ('ed', ed), ('two', two)):
        s = o.bundle(b)[2][0x8002]; k = struct.unpack_from('<I', s, 6)[0]
        spots = [rnd.randrange(10, 10 + k) for _ in range(3)] + [rnd.randrange(14 + k, len(s)) for _ in range(5)] + [len(s) - 1, 14 + k, 10]
        if n == 'two': spots = [10 + k // 2, 14 + k + 5, len(s) - 3, len(s) - 70]
        for i in spots: x = bytearray(s); x[i] ^= 1 << rnd.randrange(8); out.append((f'signed {n}, byte {i} changed', section(b, 0x8002, bytes(x))))
    s = o.bundle(ml)[2][0x8002]; out.append(('signed by an unknown kind', section(ml, 0x8002, s[:4] + b'\x09\0' + s[6:])))
    s2 = o.bundle(ed)[2][0x8002]; out.append(('signed, unknown kind and a good one', section(ml, 0x8002, b'\2\0\0\0\x09\0' + s[6:] + s2[4:])))
    out.append(('no signatures in the list', section(ml, 0x8002, b'\0' * 4)))
    out.append(('signature of another bundle', section(ml, 0x8002, o.bundle(resign(plain, packed))[2][0x8002])))
    prov = o.bundle(packed)[2][0x8005]; rec = json.loads(prov)
    def change(what, f): r = json.loads(prov); f(r['packages'][0]['record']); out.append((f'record, {what} changed', section(packed, 0x8005, json.dumps(r, separators=(',', ':'), ensure_ascii=False).encode())))
    r0 = rec['packages'][0]['record']; root = next(iter(r0['root_signatures']))
    def flip(h, i): return h[:i] + ('0' if h[i] != '0' else '1') + h[i + 1:]
    change('nothing', lambda r: None)
    for i in (0, 4000, 9253): change(f'signature digit {i}', lambda r: r['signature'].update(sig_hex=flip(r['signature']['sig_hex'], i)))
    change('sequence', lambda r: r.update(seq=r['seq'] + 1)); change('licence', lambda r: r.update(license='Apache-2.0'))
    change('summary', lambda r: r.update(summary='quote " slash \\ tab \t control \x01 caf\u00e9')); change('copyright', lambda r: r.update(copyright=r['copyright'] + ['Copyright (c) 2026 Someone']))
    change('bundle id', lambda r: r.update(bundle_id=flip(r['bundle_id'], 5))); change('effects', lambda r: r.update(effects=['io', 'trust']))
    change('entry caps', lambda r: r.update(entry_caps=['window'])); change('hash version', lambda r: r.update(hash_version=2))
    change('argument type', lambda r: r['root_signatures'][root].update(args=['bool'])); change('result type', lambda r: r['root_signatures'][root].update(results=[]))
    change('declared effects', lambda r: r['root_signatures'][root].update(declared_effects=['net'])); change('derived effects', lambda r: r['root_signatures'][root].update(derived_effects=['net']))
    change('interface caps', lambda r: r['root_signatures'][root].update(entry_caps=['kv'])); change('name', lambda r: r.update(name=r['name'] + 'x'))
    return out

def resign(a, b):
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d); subprocess.run(['binaric', 'bundle', 'keygen', '-o', d / 'k'], capture_output=True, check=True); (d / 'x.bnr').write_bytes(b)
        subprocess.run(['binaric', 'bundle', 'sign', d / 'x.bnr', '--key', d / 'k.bkey.json'], capture_output=True, check=True); return (d / 'x.bnr').read_bytes()

def with_claims(b, donor):
    """Bundle %b with its legacy claims moved into the newer format; with %donor, after that bundle's packages."""
    T = [struct.unpack_from('<HQQ', b, 16 + 18 * i) for i in range(struct.unpack_from('<H', b, 14)[0])]
    at, ln = next((a, l) for k, a, l in T if k == 0x8005); old = b[at:at + ln]; packs = b'[]'
    if donor: packs = json.dumps(json.loads(o.bundle(donor)[2][0x8005])['packages'], separators=(',', ':')).encode()
    new = b'{"format":"binaric-bundle-provenance/2","packages":' + packs + b',"unverified_claims":' + old + b'}'
    out = bytearray(b[:at] + new + b[at + ln:])
    for i, (k, a, l) in enumerate(T): struct.pack_into('<HQQ', out, 16 + 18 * i, k, a + (len(new) - ln if a > at else 0), len(new) if k == 0x8005 else l)
    return bytes(out)

def groups(b, n):
    v = struct.unpack(f'<{len(b) // 4}I', b); return [list(v[n + 1 + v[i]:n + 1 + v[i + 1]]) for i in range(n)]

def check(job):
    name, b, engine = job; want = expect(b); n = len(want[3])
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / 'x.bnr').write_bytes(b); t = time.time()
        r = subprocess.run(['binaric', 'run', str(ROOT / 'dist/test.bnr'), '--root', 't_scan', '--engine', engine, '--fuel', 'unlimited',
                            '--fs-root', d, 'x.bnr', 'out.bin'], capture_output=True, text=True, timeout=150); t = time.time() - t
        out = pathlib.Path(d) / 'out.bin'
        if r.returncode or not out.exists(): return f'FAIL {name}: {(r.stderr or r.stdout)[-300:]}', t, want
        raw = out.read_bytes()
    p, T = 0, []
    while p < len(raw): l = struct.unpack_from('<I', raw, p)[0]; T.append(raw[p + 4:p + 4 + l]); p += 4 + l
    recs = [struct.unpack_from('<8I', T[0], 32 * i) for i in range(n)]
    got = [groups(x, n) for x in T[1:4]] + [[r[5] & 60 for r in recs], [json.loads(b[r[6]:r[6] + r[7]]) if r[7] else None for r in recs]]
    if not name.startswith('damaged'):
        pk = [tuple(b[a:a + l].decode() for a, l in (struct.unpack_from('<II', T[4], 64 * k + 8 * i) for i in range(4))) + (VERDICT[struct.unpack_from('<I', T[4], 64 * k + 32)[0]],) for k in range(len(T[4]) // 64)]
        wp, ws = packages(b, o.bundle(b)[3]); gp = [pk[(r[5] >> 16) - 1] if r[5] & 2 else None for r in recs]
        gs = SIGNED[struct.unpack_from('<I', T[5])[0]]; keys = [T[5][i:i + 32] for i in range(4, len(T[5]), 32)]; wk = signers(b)
        if gs != ws or (ws == 'verified' and keys != wk): return f'FAIL {name}: bundle signature: want {ws} got {gs}, keys right: {keys == wk}', t, want
        if name.startswith('record signed') and {x and x[4] for x in wp} != {'verified', None} - ({None} if None not in wp else set()): return f'FAIL {name}: the compiler does not accept it', t, want
        TALLY[gs] = TALLY.get(gs, 0) + 1
        if gp != wp: i = next(i for i in range(n) if gp[i] != wp[i]); return f'FAIL {name}: package of cell {i}: want {wp[i]} got {gp[i]}', t, want
        SEALED.append(sum(x is not None for x in gp))
    for what, g, w in zip(('callees', 'callers', 'contracts', 'flags', 'debug names'), got, want):
        if g != w: i = next(i for i in range(n) if g[i] != w[i]); return f'FAIL {name} {engine}: {what} of cell {i}: want {str(w[i])[:200]} got {str(g[i])[:200]}', t, want
    return None, t, want

def main():
    print(subprocess.run(['binaric', '--version'], capture_output=True, text=True).stdout.splitlines()[:2])
    distinct = {}
    for f in sorted((ROOT / 'fixtures/bnr').glob('*.bnr')) + [pathlib.Path(a) for a in sys.argv[1:]]: distinct.setdefault(f.read_bytes(), f.name)
    jobs = [(n, b, 'birc') for b, n in distinct.items()]; m, t, _ = check(jobs[0]); print(f'{jobs[0][0]}: open and scan, whole process {t:.3f} s')
    old, new = ((ROOT / 'fixtures/bnr' / f).read_bytes() for f in ('bhttpd-legacy.bnr', 'bhttpd.bnr'))
    jobs += [('newer claims', with_claims(old, None), 'birc'), ('newer claims after packages', with_claims(old, new), 'birc')]
    rnd = random.Random(3); extra = signed_cases(old, new, rnd); jobs += [(n, x, 'birc') for n, x in extra] + [(n, x, 'interp') for n, x in extra[:2]]
    b, name = next(iter(distinct.items())); jobs.append((name, b, 'interp'))
    at = next(a for k, a, l in (struct.unpack_from('<HQQ', b, 16 + 18 * i) for i in range(16)) if k == 3); idx = o.bundle(b)[3]
    for k in range(100):
        x = bytearray(b)
        for _ in range(3): _, a, l = rnd.choice(idx); x[at + a + rnd.randrange(l)] ^= 1 << rnd.randrange(8)
        jobs.append((f'damaged {k}', bytes(x), 'birc'))
    with ThreadPoolExecutor(min(8, max(1, (os.cpu_count() or 2) // 2))) as ex: res = list(ex.map(check, jobs))
    bad = [m for m, _, _ in res if m]; print('\n'.join(bad[:6])); fl = [f for _, _, w in res for f in w[3]]
    print(f'{len(distinct)} distinct bundles, {len(jobs)} cases, {sum(len(c) for _, _, w in res for c in w[0])} calls, {sum(f & 4 > 0 for f in fl)} damaged and {sum(f & 8 > 0 for f in fl)} undecodable cells, {sum(SEALED)} package cells, bundle signatures {TALLY}, {len(bad)} failures')
    sys.exit(bool(bad))
if __name__ == "__main__": main()
