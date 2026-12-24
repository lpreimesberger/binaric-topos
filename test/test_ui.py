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

S = {
    'picker': [], 'bad file': [key('ArrowDown'), key('Enter')], 'open': OPEN, 'open by click': click(300, 104 + 26 * 3 + 5) + AWAY,
    'folder and back': [key('Enter'), key('Enter')], 'folder': [key('Enter')],
    'link': OPEN + click(1040, 239) + AWAY, 'source link': OPEN + click(550, 205) + AWAY, 'index click': OPEN + click(60, 90 + 22 * 19 + 5) + AWAY,
    'link, back': OPEN + click(1040, 239) + AWAY + typ('['), 'link, back, forward': OPEN + click(1040, 239) + AWAY + typ('[]'),
    'link, back button': OPEN + click(1040, 239) + click(262, 24) + AWAY,
    'open moved': OPEN + AWAY, 'search': OPEN + typ('/LOG'), 'search, erase': OPEN + typ('/LOGx') + [key('Backspace')], 'search, clear': OPEN + typ('/LOG') + [key('Escape')],
    'no match': OPEN + typ('/zzzz'), 'scroll index': OPEN + move(60, 300) + scroll(4), 'scroll both ways': OPEN + move(60, 300) + scroll(4) + scroll(-9) + AWAY,
    'sideways': OPEN + [key('ArrowRight')] * 3, 'sideways and back': OPEN + [key('ArrowRight')] * 3 + [key('ArrowLeft')] * 5,
    'small window': OPEN + [{'kind': 'resized', 'w': 800, 'h': 400}], 'tiny window': OPEN + [{'kind': 'resized', 'w': 60, 'h': 40}],
    'back to picker': OPEN + typ('o'), 'quit': OPEN + [{'kind': 'close_requested'}],
}
SAME = [('open', 'open by click'), ('folder and back', 'picker'), ('link, back', 'link, back button'), ('source link', 'link'), ('link', 'link, back, forward'),
        ('search', 'search, erase'), ('sideways and back', 'open'), ('scroll both ways', 'open moved')]
DIFFER = [('open moved', 'link, back'), ('picker', 'open'), ('picker', 'bad file'), ('open', 'link'), ('open', 'search'), ('search', 'no match'), ('open', 'scroll index'), ('open', 'sideways'), ('open', 'small window'), ('picker', 'folder'), ('index click', 'open')]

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
