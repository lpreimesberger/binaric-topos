#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Checks that the viewer follows an edit and that topos-edit answers it. Screens after a live reload must equal those of a viewer
that starts on the final state.   usage: test_follow.py   (needs dist/topos.bnr and dist/topos-unpack.bnr)"""
import atexit, json, os, pathlib, pty, re, shutil, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
NOBODY = pathlib.Path(tempfile.mkdtemp()); atexit.register(NOBODY.rmdir)   # an empty set of trusted keys
sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o
TOOL = str(ROOT / 'tools/topos-edit'); FIX = ROOT / 'fixtures/bnr/bhttpd.bnr'
key = lambda k: {'kind': 'key_down', 'key': k}
typ = lambda s: [{'kind': 'text_input', 'text': c} for c in s]
def click(x, y): return [{'kind': 'pointer_move', 'x': x, 'y': y}, {'kind': 'pointer_down', 'x': x, 'y': y}, {'kind': 'pointer_up', 'x': x, 'y': y}, {'kind': 'pointer_move', 'x': 600, 'y': 20}]
NONE = [{'kind': 'none'}]
def goto(name): return NONE + typ('/' + name) + [key('Enter'), key('Escape')]
PAD = goto('pad2')
out = []
def want(what, ok, said=''): out.append(None if ok else f'FAIL {what}: {str(said)[:500]}')
def wait(what, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        if what(): return True
        time.sleep(0.02)
    return False

def command(folder, events, png):
    ev = png.with_suffix('.json'); ev.write_text(json.dumps(events))
    return ['binaric-ui', 'run', str(ROOT / 'dist/topos.bnr'), '--root', 'topos', '--fs-root', str(folder), '--trust-dir', str(NOBODY), '--width', '1280', '--height', '720', '--fuel', 'unlimited', '--screenshot', str(png), '--events', str(ev)]
def shot(d, name, folder, events):
    png = d / f'{name}.png'; r = subprocess.run(command(folder, events, png), capture_output=True, text=True, timeout=120)
    want(f'{name} runs', r.returncode == 0 and png.exists(), r.stderr); return png.read_bytes() if png.exists() else name.encode()

def replace(a, b): t = b.with_name('.t'); shutil.copyfile(a, t); os.replace(t, b)
def reload(d, name, before, after, events, more=[]):
    """Starts on %before; once the viewer has asked to edit a cell, puts %after in its place, as topos-edit would."""
    f = d / f'{name}.edit'; shutil.copytree(before, f); png = d / f'{name}.live.png'
    p = subprocess.Popen(command(f, events + typ('e') + NONE * 8000 + more, png), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    asked = wait(lambda: p.poll() is not None or (f / 'request').exists()) and p.poll() is None
    for s in (after / 'src').iterdir():
        if not (f / 'src' / s.name).exists() or s.read_bytes() != (f / 'src' / s.name).read_bytes(): replace(s, f / 'src' / s.name)
    for s in (f / 'src').iterdir():
        if not (after / 'src' / s.name).exists(): s.unlink()
    replace(after / 'current.bnr', f / 'current.bnr'); replace(after / 'status', f / 'status'); early = p.poll() is None
    err = p.communicate(timeout=120)[1]; want(f'{name}: reload', asked and early and p.returncode == 0, f'asked {asked}, changed in time {early}, {err}')
    return png.read_bytes() if png.exists() else b''

def states(d):
    """Edit folders in each state, made by the real tool."""
    (d / 'app.bnr').write_bytes(FIX.read_bytes()); e = d / 'app.edit'; S = {}
    def run(what):
        p = subprocess.Popen([TOOL, str(d / 'app.bnr'), '--no-viewer'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); p.stdout.readline(); p.stdout.readline(); p.send_signal(signal.SIGTERM); p.communicate(timeout=60)
        S[what] = d / f'{what}.state'; shutil.copytree(e, S[what])
    def rename(a, b): subprocess.run([TOOL, 'rename', str(e), a, b], check=True, capture_output=True)
    run('base'); rename('pad2', 'util/two'); run('moved'); rename('util/two', 'pad2')
    pad = e / 'src/pad2.sexpr'; was = pad.read_text(); iso = e / 'src/iso_time.sexpr'; iso0 = iso.read_text()
    good = '; two digits — é\n' + was.replace('"0"', '"_"'); pad.write_text(good); run('good')
    rename('pad2', 'util/two'); run('moved edited'); rename('util/two', 'pad2')
    sep = e / 'src/util%2fsep.sexpr'; sep.write_text('(program [] () -> (str)\n  (results "_"))\n'); run('idle'); pad.write_text('(program [] ((%n i64)) -> (str)\n  (%s (call @util/sep))\n  (results %s))\n'); run('added'); sep.write_text('('); run('added bad'); sep.unlink()
    pad.write_text(good.replace('prim lt', 'prim not')); run('bad'); pad.write_text('; more\n' * 60 + good.replace('prim lt', 'prim not')); run('far')
    pad.write_text('(program [] ((%x i64) (%y i64)) -> (str)\n  (%s (prim i64_to_str %x))\n  (results %s))\n'); run('callers')
    pad.write_text(was)
    for f in ('iso_time', 'http_date'):
        s = (e / f'src/{f}.sexpr').read_text(); (e / f'src/{f}.sexpr').write_text(re.sub(r'\(call @pad2 .*%\w+\)', '(const str "00")', s))
    run('unused'); return S

def rows(folder): return [(l[:6].strip(), l[7:71], int(l[72:77]), int(l[78:83]), l[84:]) for l in (folder / 'status').read_text().splitlines()[3:]]

def screens(d, S):
    with ThreadPoolExecutor(min(6, max(2, (os.cpu_count() or 2) // 2))) as ex:
        go = {}
        def s(name, state, ev): go[name] = ex.submit(shot, d, name, S[state], ev)
        def r(name, a, b, ev, more=[]): go[name] = ex.submit(reload, d, name, S[a], S[b], ev, more)
        for st in S: s(f'{st} start', st, NONE)
        for st in S: s(f'{st} pad2', st, PAD)
        for pane in 'gm': s(f'good {pane}', 'good', PAD + typ(pane)); s(f'bad {pane}', 'bad', PAD + typ(pane))
        r('base to good', 'base', 'good', PAD); r('good to bad', 'good', 'bad', PAD); r('bad to good', 'bad', 'good', PAD); r('good to base', 'good', 'base', PAD); r('good to far', 'good', 'far', PAD)
        r('graph', 'base', 'good', PAD + typ('g')); r('map', 'base', 'good', PAD + typ('m')); r('map to bad', 'good', 'bad', PAD + typ('m')); r('gone', 'base', 'unused', PAD)
        s('moved two', 'moved', goto('util/two')); r('follows a rename', 'base', 'moved', PAD); r('renamed and edited at once', 'base', 'moved edited', PAD)
        s('sep', 'added', goto('util/sep')); r('a new cell arrives', 'base', 'added', PAD, goto('util/sep')[1:]); s('sep bad', 'added bad', goto('util/sep'))
        two = goto('iso_time') + goto('pad2'); s('history', 'good', two + typ('[')); r('history kept', 'base', 'good', two, typ('['))
        s('forward', 'good', two + typ('[]')); r('forward kept', 'base', 'good', two + typ('['), typ(']'))
        s('jump', 'far', NONE + click(500, 65)); s('jump from map', 'far', NONE + typ('m') + click(500, 65)); s('jump in graph', 'bad', PAD + typ('g') + click(500, 65)); s('bad tab', 'bad', PAD + typ('g') + click(270, 65))
        s('callers iso', 'callers', goto('iso_time')); s('no picker', 'good', PAD + typ('o')); s('no picker by click', 'good', PAD + click(40, 20))
        s('small', 'bad', PAD + [{'kind': 'resized', 'w': 600, 'h': 300}]); s('tiny', 'bad', PAD + [{'kind': 'resized', 'w': 60, 'h': 40}]); s('sideways', 'good', PAD + [key('ArrowRight')] * 2 )
        img = {k: f.result() for k, f in go.items()}
    for a, b in [('base to good', 'good pad2'), ('good to bad', 'bad pad2'), ('bad to good', 'good pad2'), ('good to base', 'base pad2'), ('good to far', 'jump'), ('graph', 'good g'), ('map', 'good m'), ('map to bad', 'bad m'), ('history kept', 'history'), ('forward kept', 'forward'),
                 ('follows a rename', 'moved two'), ('a new cell arrives', 'sep'), ('jump', 'jump from map'), ('jump in graph', 'bad tab'), ('no picker', 'good pad2'), ('no picker by click', 'good pad2')]: want(f'"{a}" looks like "{b}"', img[a] == img[b])
    for a, b in [('base pad2', 'good pad2'), ('good pad2', 'bad pad2'), ('good start', 'base start'), ('far start', 'jump'), ('renamed and edited at once', 'base pad2'), ('moved two', 'base pad2'), ('sep', 'added pad2'), ('sep', 'sep bad'), ('idle pad2', 'good pad2'), ('history', 'forward'), ('far pad2', 'jump'), ('good g', 'bad g'), ('good m', 'bad m'), ('gone', 'base pad2'), ('callers iso', 'callers start'), ('sideways', 'good pad2')]: want(f'"{a}" differs from "{b}"', img[a] != img[b])
    # The rest needs the pictures of a few folders that are damaged or carry a note.
    plain = d / 'plain'; plain.mkdir(); shutil.copy(FIX, plain / 'current.bnr'); picker = shot(d, 'plain', plain, NONE)
    for i, junk in enumerate([b'', b'\n' * 5, b'topos-edit 1\nx\n', os.urandom(3000), b'topos-edit 2']):
        (plain / 'status').write_bytes(junk); want(f'other status file {i}', shot(d, f'junk{i}', plain, NONE) == picker)
    (plain / 'status').unlink(); shot(d, 'ask in a plain folder', plain, NONE + [key('Enter')] + typ('e')); want('no request in a plain folder', not (plain / 'request').exists())
    whole = (S['bad'] / 'status').read_bytes(); hurt = d / 'hurt.state'; shutil.copytree(S['bad'], hurt)
    cuts = [whole[:n] for n in (13, 14, 22, 30, 100, 200, len(whole) - 40)] + [whole.replace(b' 00005 ', b' 99999 '), whole.replace(b'error  1', b'error  z'), whole + b'\n\n\nerror\nnote\n' + b'x' * 400]
    for i, c in enumerate(cuts): (hurt / 'status').write_bytes(c); shot(d, f'cut{i}', hurt, PAD + click(500, 65) + typ('gm'))
    (hurt / 'status').write_bytes(whole + b'note   ' + b'0' * 64 + b' 00000 00000 set EDITOR first\n'); want('a note shows', shot(d, 'note', hurt, PAD) != img['bad pad2'])
    (hurt / 'src/pad2.sexpr').write_bytes(b'\xff\xfe'); (hurt / 'status').write_bytes(whole); shot(d, 'not text', hurt, PAD)
    (hurt / 'src/pad2.sexpr').write_text(''.join(f'é—\t"{i}—é' for i in range(200)) + '\r\n' + '("' + ''.join(f'é{i}' for i in range(200))); wide = [shot(d, f'wide{i}', hurt, PAD + [key('ArrowRight')] * i) for i in (0, 1, 2, 3, 7, 20)]; want('odd text scrolls', len(set(wide)) == len(wide), len(set(wide)))
    # `e` names the cell on screen, by its hash in current.bnr.
    f = d / 'ask.state'; shutil.copytree(S['good'], f); shot(d, 'ask', f, PAD + typ('e')); pad = [h for k, h, _, _, n in rows(f) if n == 'pad2'][0]
    want('request names the cell', (f / 'request').read_text() == pad + '\n'); (f / 'request').unlink(); shot(d, 'search e', f, NONE + typ('/e')); want('typing e in the search asks nothing', not (f / 'request').exists())
    if os.environ.get('TOPOS_SHOTS'):
        for x in d.glob('*.png'): shutil.copy(x, pathlib.Path(os.environ['TOPOS_SHOTS']) / ('follow_' + x.name.replace(' ', '_')))

def facts(S):
    """The status file against the independent decoder."""
    for st in S:
        have = {h.hex() for h, _, _ in o.bundle((S[st] / 'current.bnr').read_bytes())[3]}; base = {h.hex() for h, _, _ in o.bundle(FIX.read_bytes())[3]}
        got = rows(S[st]); marked = {h for k, h, *_ in got if k in ('edited', 'caller')}
        want(f'{st}: marks are exactly the new cells', marked & have == (have - base or marked) and (st == 'unused' or marked <= have), (len(marked), len(have - base)))
        want(f'{st}: errors', len([1 for r in got if r[0] == 'error']) == {'bad': 1, 'far': 1, 'callers': 2, 'added bad': 1}.get(st, 0) and all(r[1] in have for r in got if r[0] == 'error'), got[-3:])
    want('a rename marks that cell only', [(r[0], r[4]) for r in rows(S['moved']) if r[0] != 'sealed'] == [('edited', 'util/two')], rows(S['moved'])[:3])
    want('a cell nobody calls is a note', [r[4] for r in rows(S['idle']) if r[0] == 'note'] == ['not in the bundle until something calls it: util/sep'], rows(S['idle'])[-2:])
    want('a new cell is marked', ('edited', 'util/sep') in [(r[0], r[4]) for r in rows(S['added'])], rows(S['added'])[:3])
    far = [r for r in rows(S['far']) if r[0] == 'error'][0]; want('line of the error', far[2] == 65, far)

def session(d):
    """topos-edit with stand-ins for the window and the editors."""
    d = d / 'session'; b = d / 'bin'; b.mkdir(parents=True); (d / 'app.bnr').write_bytes(FIX.read_bytes()); e = d / 'app.edit'; log = d / 'log'
    def script(name, text): (b / name).write_text('#!/bin/sh\n' + text); (b / name).chmod(0o755)
    script('binaric-ui', f'echo "$@" > {d}/args; while [ ! -e {d}/close ]; do sleep 0.05; done; echo no display; exit $(cat {d}/close)\n')
    script('myedit', f'echo "$@" >> {d}/opened; sed -i \'s/"0"/"_"/\' "$2"\n'); script('failing', 'exit 3\n')
    script('nano', f'echo start >> {d}/term; trap "" INT; [ -t 0 ] && while [ ! -e {d}/done ]; do sleep 0.05; done; echo end >> {d}/term\n')
    env = dict(os.environ, PATH=f'{b}:{os.environ["PATH"]}', EDITOR='', VISUAL='')
    def start(editor, **kw): return subprocess.Popen([TOOL, str(d / 'app.bnr')], env=dict(env, EDITOR=editor), stdout=open(log, 'w'), stderr=subprocess.STDOUT, **kw)
    status = lambda: (e / 'status').read_text() if (e / 'status').exists() else ''
    def ask(name, was={}):
        h = was.get(name) or next(l.split(' ')[0] for l in cells if l.split(' ')[2] == name); (e / 'request').write_text(h + '\n'); return wait(lambda: not (e / 'request').exists())
    t = d / 'u'; (t / 'src').mkdir(parents=True); shutil.copy(FIX, t / 'x.bnr'); subprocess.run(['binaric', 'run', ROOT / 'dist/topos-unpack.bnr', '--root', 'tp_unpack', '--engine', 'birc', '--fuel', 'unlimited', '--fs-root', t, 'x.bnr', 'src'], capture_output=True)
    cells = (t / 'src.cells').read_text().splitlines()
    p = start('myedit --wait')
    want('starts the viewer', wait(lambda: (d / 'args').exists() or p.poll() is not None) and f'--fs-root {e}' in (d / 'args').read_text(), log.read_text())
    want('request is taken', ask('pad2')); want('the editor gets the file', wait(lambda: (d / 'opened').exists()) and (d / 'opened').read_text().strip() == f'--wait {e}/src/pad2.sexpr', (d / 'opened').read_text() if (d / 'opened').exists() else '')
    want('its save is built', wait(lambda: re.search('^edited .* pad2$', status(), re.M)), status())
    want('an old hash still works', ask('pad2') and wait(lambda: (d / 'opened').read_text().count('\n') == 2)); ask('http/pct_decode'); want('locked cells do not open', wait(lambda: 'so it is locked' in status()) and (d / 'opened').read_text().count('\n') == 2, status())
    for bad in ['zz' * 32, '../../../etc/passwd' + 'x' * 50, '; touch ' + str(d) + '/owned;' + 'x' * 60]: (e / 'request').write_text(bad + '\n'); want('odd request is dropped', wait(lambda: not (e / 'request').exists()))
    time.sleep(0.5); want('odd requests start nothing', (d / 'opened').read_text().count('\n') == 2 and not (d / 'owned').exists() and p.poll() is None)
    (d / 'close').write_text('0'); want('closing the window stops it', p.wait(20) == 0 and 'topos-edit save' in log.read_text(), log.read_text()); (d / 'close').unlink()
    p = start('failing'); wait(lambda: '15 callers' in log.read_text()); ask('pad2'); want('a failing editor is reported', wait(lambda: 'failing could not open the cell (exit 3)' in status()), status())
    (d / 'close').write_text('1'); want('a viewer that cannot start is reported', wait(lambda: 'no display' in log.read_text()) and p.poll() is None, log.read_text()); (d / 'close').unlink(); p.send_signal(signal.SIGINT); want('Ctrl-C stops it', p.wait(20) == 0)
    p = start('no-such-editor'); wait(lambda: '15 callers' in log.read_text()); ask('pad2'); want('a missing editor is reported', wait(lambda: 'cannot open an editor' in status()), status()); p.send_signal(signal.SIGTERM); p.wait(20)
    p = start('nano', stdin=subprocess.DEVNULL); wait(lambda: '15 callers' in log.read_text()); ask('pad2'); want('nano without a terminal', wait(lambda: 'nano needs a terminal' in status()), status()); p.send_signal(signal.SIGTERM); p.wait(20)
    # In a terminal: nothing is printed over the editor, Ctrl-C is the editor's, and closing the window waits for it.
    m, s = pty.openpty(); p = subprocess.Popen([TOOL, str(d / 'app.bnr')], env=dict(env, VISUAL='nano'), stdin=s, stdout=s, stderr=s, start_new_session=True); os.close(s); os.set_blocking(m, False); seen = b''
    def read():
        nonlocal seen
        try: seen += os.read(m, 65536)
        except OSError: pass
        return seen
    wait(lambda: b'15 callers' in read()); ask('pad2'); want('nano starts', wait(lambda: (d / 'term').exists())); mark = len(read())
    ask('iso_time'); want('one terminal editor at a time', wait(lambda: 'close pad2.sexpr in the terminal first' in status()), status())
    f = e / 'src/pad2.sexpr'; f.write_text(f.read_text().replace('"_"', '"-"')); n = (e / 'current.bnr').read_bytes(); want('builds while nano is open', wait(lambda: (e / 'current.bnr').read_bytes() != n)); os.kill(p.pid, signal.SIGINT); (d / 'close').write_text('0'); time.sleep(0.6)
    want('quiet and alive while nano is open', len(read()) == mark and p.poll() is None, seen[mark:]); (d / 'done').write_text(''); want('stops after nano', wait(lambda: read() and p.poll() is not None, 20) and p.returncode == 0 and b'good: edited pad2' in seen[mark:], seen[mark:]); os.close(m)

def main():
    with tempfile.TemporaryDirectory() as t, ThreadPoolExecutor(2) as ex:
        d = pathlib.Path(t).resolve(); L = ex.submit(session, d); S = states(d); facts(S); screens(d, S); L.result()
    bad = [x for x in out if x]; print('\n'.join(bad[:12])); print(f'{len(out)} checks, {len(bad)} failures'); sys.exit(bool(bad))
if __name__ == '__main__': main()
