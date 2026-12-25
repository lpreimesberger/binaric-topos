#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Drives the app through scripted events. Paths that must end on the same screen are compared as images, and every
extra bundle must open. usage: test_ui.py [extra.bnr ...]   (needs dist/topos.bnr). Set TOPOS_SHOTS=<dir> to keep images."""
import itertools, json, os, pathlib, shutil, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
key = lambda k: {'kind': 'key_down', 'key': k}
def typ(s): return [{'kind': 'text_input', 'text': c} for c in s]
def click(x, y): return [{'kind': 'pointer_move', 'x': x, 'y': y}, {'kind': 'pointer_down', 'x': x, 'y': y}, {'kind': 'pointer_up', 'x': x, 'y': y}]
def move(x, y): return [{'kind': 'pointer_move', 'x': x, 'y': y}]
def scroll(n): return [{'kind': 'scroll', 'dy_x10': 400 if n > 0 else -400}] * abs(n)
OPEN = [key('ArrowDown'), key('ArrowDown'), key('ArrowDown'), key('Enter')]   # folder sub, bad.bnr, legacy, bhttpd
AWAY = move(600, 20)
GRAPH = OPEN + AWAY + typ('g')
MAP = OPEN + AWAY + typ('m')
def drag(x, y, dx, dy): return move(x, y) + [{'kind': 'pointer_down', 'x': x, 'y': y}] + move(x + dx // 2, y + dy // 2) + move(x + dx, y + dy) + [{'kind': 'pointer_up', 'x': x + dx, 'y': y + dy}]
LOG = GRAPH + typ('/log_w') + [key('Enter'), key('Escape')]

S = {
    'picker': [], 'bad file': [key('ArrowDown'), key('Enter')], 'open': OPEN, 'open by click': click(300, 104 + 26 * 3 + 5) + AWAY,
    'folder and back': [key('Enter'), key('Enter')], 'folder': [key('Enter')],
    'link': OPEN + click(1040, 261) + AWAY, 'source link': OPEN + click(550, 205) + AWAY, 'index click': OPEN + click(60, 90 + 22 * 19 + 5) + AWAY,
    'link, back': OPEN + click(1040, 261) + AWAY + typ('['), 'link, back, forward': OPEN + click(1040, 261) + AWAY + typ('[]'),
    'link, back button': OPEN + click(1040, 261) + click(262, 24) + AWAY,
    'open moved': OPEN + AWAY, 'search': OPEN + typ('/LOG'), 'search, erase': OPEN + typ('/LOGx') + [key('Backspace')], 'search, clear': OPEN + typ('/LOG') + [key('Escape')],
    'no match': OPEN + typ('/zzzz'), 'scroll index': OPEN + move(60, 300) + scroll(4), 'scroll both ways': OPEN + move(60, 300) + scroll(4) + scroll(-9) + AWAY,
    'sideways': OPEN + [key('ArrowRight')] * 3, 'sideways and back': OPEN + [key('ArrowRight')] * 3 + [key('ArrowLeft')] * 5,
    'small window': OPEN + [{'kind': 'resized', 'w': 800, 'h': 400}], 'tiny window': OPEN + [{'kind': 'resized', 'w': 60, 'h': 40}],
    'graph': GRAPH, 'graph tab': OPEN + click(340, 65) + AWAY, 'graph and back': GRAPH + typ('g'), 'graph, then source tab': GRAPH + click(270, 65) + AWAY,
    'graph, one hop': LOG + typ('h'), 'graph, two hops': LOG, 'hops back': LOG + typ('hh'), 'graph, link': GRAPH + click(1040, 261) + AWAY,
    'graph, hop button': LOG + click(900, 65) + AWAY, 'graph key': GRAPH + [key('ArrowRight')], 'graph key, there and back': GRAPH + [key('ArrowRight'), key('ArrowLeft')],
    'graph key, open': GRAPH + [key('ArrowRight'), key('Enter')], 'graph click': GRAPH + click(699, 236) + AWAY, 'graph, click second': GRAPH + click(699, 508) + AWAY,
    'graph, small window': GRAPH + [{'kind': 'resized', 'w': 800, 'h': 400}], 'graph, wide': LOG + [{'kind': 'resized', 'w': 1280, 'h': 500}],
    'graph after search': GRAPH + typ('/file_e') + [key('Enter'), key('Escape')], 'graph of a package cell': GRAPH + typ('/prims/index') + [key('Enter'), key('Escape')],
    'graph, busy': GRAPH + typ('/handle_plain') + [key('Enter'), key('Escape')],
    'map': MAP, 'map tab': OPEN + click(400, 65) + AWAY, 'map to graph': MAP + typ('m'), 'map to graph by g': MAP + typ('g'), 'map to source': MAP + click(270, 65) + AWAY,
    'map, drag': MAP + drag(700, 600, 60, -40) + AWAY, 'map, drag there and back': MAP + drag(700, 600, 60, -40) + drag(700, 560, -60, 40) + AWAY, 'map, drag then fit': MAP + drag(700, 600, 60, -40) + AWAY + typ('0'),
    'map, tiny drag': MAP + drag(353, 224, 2, 0) + AWAY, 'map, zoom': MAP + typ('++'), 'map, zoom then fit': MAP + typ('++0'), 'map, zoom then escape': MAP + typ('++') + [key('Escape')],
    'map, wheel in': MAP + move(700, 300) + scroll(-5) + AWAY, 'map, wheel out': MAP + move(700, 300) + scroll(30) + AWAY, 'map, wheel elsewhere': MAP + move(60, 300) + scroll(3) + scroll(-3) + AWAY,
    'map, click cell': MAP + click(353, 224) + AWAY, 'map, pick in index': MAP + typ('/serve_loop') + [key('Enter')] + [key('Escape')], 'map, click group': MAP + click(640, 415) + AWAY,
    'map, keys': MAP + [key('ArrowRight'), key('ArrowRight')], 'map, keys to group': MAP + [key('ArrowRight'), key('ArrowRight'), key('ArrowRight'), key('Enter')],
    'map, small window': MAP + [{'kind': 'resized', 'w': 800, 'h': 400}], 'map, tiny window': MAP + [{'kind': 'resized', 'w': 60, 'h': 40}] + typ('0') + [{'kind': 'scroll', 'dy_x10': -400}],
    'map, hint is no button': MAP + click(900, 65) + AWAY + typ('m'),
    'map, open cell again': MAP + click(353, 157 + 30) + AWAY,
    'back to picker': OPEN + typ('o'), 'quit': OPEN + [{'kind': 'close_requested'}],
}
SAME = [('open', 'open by click'), ('folder and back', 'picker'), ('link, back', 'link, back button'), ('source link', 'link'), ('link', 'link, back, forward'),
        ('search', 'search, erase'), ('sideways and back', 'open'), ('scroll both ways', 'open moved'), ('graph', 'graph tab'), ('map', 'map tab'), ('map to graph', 'graph'), ('map, hint is no button', 'graph'), ('map to graph by g', 'graph'), ('map to source', 'open moved'), ('map', 'map, drag there and back'), ('map', 'map, drag then fit'),
        ('map', 'map, zoom then fit'), ('map', 'map, zoom then escape'), ('map', 'map, wheel elsewhere'), ('map, tiny drag', 'map, click cell'), ('map, click group', 'map, keys to group'), ('map, open cell again', 'graph'),
        ('graph and back', 'open moved'), ('graph, then source tab', 'open moved'),
        ('hops back', 'graph, two hops'), ('graph, one hop', 'graph, hop button'), ('graph key, there and back', 'graph'), ('graph click', 'graph, link'), ('graph key, open', 'graph click')]
DIFFER = [('map', 'graph'), ('map', 'open moved'), ('map', 'map, drag'), ('map', 'map, zoom'), ('map', 'map, wheel in'), ('map', 'map, wheel out'), ('map', 'map, click cell'), ('map', 'map, click group'), ('map', 'map, keys'), ('map', 'map, small window'), ('map', 'map, pick in index'),
          ('graph', 'open moved'), ('graph', 'graph key'), ('graph', 'graph click'), ('graph click', 'graph, click second'), ('graph, one hop', 'graph, two hops'), ('graph', 'graph, small window'), ('graph, two hops', 'graph, wide'), ('graph after search', 'graph of a package cell'),
          ('open moved', 'link, back'), ('picker', 'open'), ('picker', 'bad file'), ('open', 'link'), ('open', 'search'), ('search', 'no match'), ('open', 'scroll index'), ('open', 'sideways'), ('open', 'small window'), ('picker', 'folder'), ('index click', 'open')]

def trust_cases(t, plain):
    """Bundles and trusted keys for every wording: (name, folder, events, trusted keys)."""
    run = lambda *a: subprocess.run(['binaric', *map(str, a)], capture_output=True, check=True)
    k = t / 'k'; run('bundle', 'keygen', '-o', k); (t / 'p.bnr').write_bytes(plain); run('bundle', 'sign', t / 'p.bnr', '--key', f'{k}.bkey.json', '-o', t / 's.bnr'); s = (t / 's.bnr').read_bytes()
    sec = {x[0]: x[1:] for x in (struct.unpack_from('<HQQ', plain, 16 + 18 * i) for i in range(struct.unpack_from('<H', plain, 14)[0]))}
    prov = json.loads(plain[sec[0x8005][0]:sum(sec[0x8005])]); au = prov['packages'][0]['record']['author']; (t / 'a.bpub.json').write_text(json.dumps({'format': 'binaric-pubkey-v1', **au}))
    for d in ('none', 'signer', 'auditor', 'author', 'author as auditor'): (t / d).mkdir()
    for d, pub, role in (('signer', f'{k}.bpub.json', 'author'), ('auditor', f'{k}.bpub.json', 'auditor'), ('author', t / 'a.bpub.json', 'author'), ('author as auditor', t / 'a.bpub.json', 'auditor')):
        run('trust', 'add', pub, '--label', 'Somebody', '--role', role, '--trust-dir', t / d)
    obj = next(struct.unpack_from('<HQQ', s, 16 + 18 * i)[1] for i in range(16) if struct.unpack_from('<H', s, 16 + 18 * i)[0] == 3)
    flip = lambda b, i: b[:i] + bytes([b[i] ^ 1]) + b[i + 1:]
    dg = plain.index(b'"sig_hex":"') + 500; bad = plain[:dg] + (b'0' if plain[dg:dg + 1] != b'0' else b'1') + plain[dg + 1:]
    for n, b in (('plain', plain), ('signed', s), ('wrong', flip(s, len(s) - 1)), ('changed', flip(s, obj + 400)), ('record', bad)): (t / f'f {n}').mkdir(); (t / f'f {n}' / 'x.bnr').write_bytes(b)
    go = [key('Enter')] + AWAY; pkg = go + typ('/prims/index') + [key('Enter'), key('Escape')]; near = go + typ('g/parse_request') + [key('Enter'), key('Escape')]
    F = lambda n: t / f'f {n}'
    return [('unsigned', F('plain'), go, t / 'none'), ('unknown signer', F('signed'), go, t / 'none'), ('trusted signer', F('signed'), go, t / 'signer'), ('auditor', F('signed'), go, t / 'auditor'),
            ('other key trusted', F('signed'), go, t / 'author'), ('wrong signature', F('wrong'), go, t / 'signer'), ('wrong signature, no keys', F('wrong'), go, t / 'none'), ('changed cell', F('changed'), go, t / 'signer')] \
         + [(f'{w}, {n}', F(f), e, t / r) for w, e in (('package', pkg), ('graph', near)) for n, f, r in (('trusted', 'plain', 'author'), ('signed', 'plain', 'none'), ('wrong role', 'plain', 'author as auditor'), ('invalid', 'record', 'author'))] \
         + [('map, good', F('plain'), go + typ('m'), t / 'none'), ('map, trusted', F('plain'), go + typ('m'), t / 'author'), ('map, invalid', F('record'), go + typ('m'), t / 'none')]
TSAME = [('unknown signer', 'other key trusted'), ('wrong signature', 'wrong signature, no keys'), ('package, signed', 'package, wrong role'), ('graph, signed', 'graph, wrong role'), ('map, good', 'map, trusted')]
TALL = [['unsigned', 'unknown signer', 'trusted signer', 'auditor', 'wrong signature', 'changed cell'], ['package, trusted', 'package, signed', 'package, invalid'], ['graph, trusted', 'graph, signed', 'graph, invalid'], ['map, good', 'map, invalid']]

def shot(root, events, png, trust):
    ev = png.with_suffix('.json'); ev.write_text(json.dumps(events))
    r = subprocess.run(['binaric-ui', 'run', str(ROOT / 'dist/topos.bnr'), '--root', 'topos', '--fs-root', str(root), '--trust-dir', str(trust), '--width', '1280', '--height', '720',
                        '--fuel', 'unlimited', '--screenshot', str(png), '--events', str(ev)], capture_output=True, text=True, timeout=120)
    return None if r.returncode == 0 and png.exists() else (r.stderr or r.stdout)[-300:]

def main():
    bad = []
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t); files = t / 'files'; (files / 'sub').mkdir(parents=True); shots = t / 'shots'; shots.mkdir()
        for f in (ROOT / 'fixtures/bnr').glob('*.bnr'): shutil.copy(f, files)
        b = (files / 'bhttpd.bnr').read_bytes(); (files / 'bad.bnr').write_bytes(b[:5000]); shutil.copy(files / 'bhttpd.bnr', files / 'sub'); (files / 'notes.txt').write_text('x')
        tc = t / 'trust'; tc.mkdir(); trust = trust_cases(tc, b)
        jobs = [(n, files, e, shots / f'{i:02d}.png', tc / 'none') for i, (n, e) in enumerate(S.items())]
        for i, d in enumerate(sorted({pathlib.Path(a).read_bytes() for a in sys.argv[1:]})):
            p = t / f'b{i}'; p.mkdir(); (p / 'x.bnr').write_bytes(d); jobs.append((f'bundle {i}', p, [key('Enter')], shots / f'b{i}.png', tc / 'none'))
        nb = len(jobs); jobs += [(n, f, e, shots / f't{i}.png', r) for i, (n, f, e, r) in enumerate(trust)]
        with ThreadPoolExecutor(min(8, max(1, (os.cpu_count() or 2) // 2))) as ex: res = list(ex.map(lambda j: shot(*j[1:]), jobs))
        bad += [f'{j[0]}: {m}' for j, m in zip(jobs, res) if m]
        img = {j[0]: j[3].read_bytes() for j in jobs if j[3].exists()}
        picker = shots / 'p.png'; shot(t / 'b0' if nb > len(S) else files, [], picker, tc / 'none')
        bad += [f'{j[0]}: still on the picker' for j in jobs[len(S):nb] if img.get(j[0]) == picker.read_bytes()]
        diff = [p for g in TALL for p in itertools.combinations(g, 2)]
        for a, c in SAME + TSAME:
            if img.get(a) != img.get(c): bad.append(f'"{a}" and "{c}" should look the same')
        for a, c in DIFFER + diff:
            if img.get(a) == img.get(c): bad.append(f'"{a}" and "{c}" should look different')
        if os.environ.get('TOPOS_SHOTS'):
            for j in jobs[:len(S)] + jobs[nb:]: shutil.copy(j[3], pathlib.Path(os.environ['TOPOS_SHOTS']) / (j[0].replace(' ', '_').replace(',', '') + '.png')) if j[3].exists() else None
    print('\n'.join(bad[:12])); print(f'{len(S)} scripts, {nb - len(S)} bundles opened, {len(trust)} signature cases, {len(SAME) + len(DIFFER) + len(TSAME) + len(diff)} comparisons, {len(bad)} failures'); sys.exit(bool(bad))
main()
