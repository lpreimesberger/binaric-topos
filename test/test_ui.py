#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Drives the app through scripted events. Paths that must end on the same screen are compared as images, and every
extra bundle must open. usage: test_ui.py [extra.bnr ...]   (needs dist/topos.bnr). Set TOPOS_SHOTS=<dir> to keep images."""
import json, os, pathlib, shutil, subprocess, sys, tempfile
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

def shot(root, events, png):
    ev = png.with_suffix('.json'); ev.write_text(json.dumps(events))
    r = subprocess.run(['binaric-ui', 'run', str(ROOT / 'dist/topos.bnr'), '--root', 'topos', '--fs-root', str(root), '--width', '1280', '--height', '720',
                        '--fuel', 'unlimited', '--screenshot', str(png), '--events', str(ev)], capture_output=True, text=True, timeout=120)
    return None if r.returncode == 0 and png.exists() else (r.stderr or r.stdout)[-300:]

def main():
    bad = []
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t); files = t / 'files'; (files / 'sub').mkdir(parents=True); shots = t / 'shots'; shots.mkdir()
        for f in (ROOT / 'fixtures/bnr').glob('*.bnr'): shutil.copy(f, files)
        b = (files / 'bhttpd.bnr').read_bytes(); (files / 'bad.bnr').write_bytes(b[:5000]); shutil.copy(files / 'bhttpd.bnr', files / 'sub'); (files / 'notes.txt').write_text('x')
        jobs = [(n, files, e, shots / f'{i:02d}.png') for i, (n, e) in enumerate(S.items())]
        for i, d in enumerate(sorted({pathlib.Path(a).read_bytes() for a in sys.argv[1:]})):
            p = t / f'b{i}'; p.mkdir(); (p / 'x.bnr').write_bytes(d); jobs.append((f'bundle {i}', p, [key('Enter')], shots / f'b{i}.png'))
        with ThreadPoolExecutor(min(8, max(1, (os.cpu_count() or 2) // 2))) as ex: res = list(ex.map(lambda j: shot(*j[1:]), jobs))
        bad += [f'{j[0]}: {m}' for j, m in zip(jobs, res) if m]
        img = {j[0]: j[3].read_bytes() for j in jobs if j[3].exists()}
        picker = shots / 'p.png'; shot(t / 'b0' if len(jobs) > len(S) else files, [], picker)
        bad += [f'{j[0]}: still on the picker' for j in jobs[len(S):] if img.get(j[0]) == picker.read_bytes()]
        for a, c in SAME:
            if img.get(a) != img.get(c): bad.append(f'"{a}" and "{c}" should look the same')
        for a, c in DIFFER:
            if img.get(a) == img.get(c): bad.append(f'"{a}" and "{c}" should look different')
        if os.environ.get('TOPOS_SHOTS'):
            for j in jobs[:len(S)]: shutil.copy(j[3], pathlib.Path(os.environ['TOPOS_SHOTS']) / (j[0].replace(' ', '_').replace(',', '') + '.png')) if j[3].exists() else None
    print('\n'.join(bad[:12])); print(f'{len(S)} scripts, {len(jobs) - len(S)} bundles opened, {len(SAME) + len(DIFFER)} comparisons, {len(bad)} failures'); sys.exit(bool(bad))
main()
