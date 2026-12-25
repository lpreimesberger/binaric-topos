#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
"""Checks tools/topos-edit: every kind of bad edit is refused at the right place, good edits change exactly the cell and its
callers, saving never overwrites, and watching rebuilds on save.   usage: test_edit.py [extra.bnr ...]   (needs dist/topos-unpack.bnr)"""
import json, os, pathlib, re, shutil, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'test')); sys.path.insert(0, str(ROOT / 'tools/oracle'))
import bnrdec as o
from test_scan import expect
from test_unpack import closure
TOOL = str(ROOT / 'tools/topos-edit'); FIX = ROOT / 'fixtures/bnr/bhttpd.bnr'

def tool(*a): r = subprocess.run([TOOL, *map(str, a)], capture_output=True, text=True, timeout=200); return r.returncode, r.stdout + r.stderr
def wait(what, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        if what(): return True
        time.sleep(0.05)
    return False
def start(d, *more):
    """Starts watching, and returns once the first build is reported."""
    p = subprocess.Popen([TOOL, str(d / 'app.bnr'), '--no-viewer', *more], stdout=open(d / 'log', 'w'), stderr=subprocess.STDOUT)
    wait(lambda: p.poll() is not None or 'same as the original' in (d / 'log').read_text()); return p
def stop(p): p.send_signal(signal.SIGTERM); return p.wait(30)
def fresh(d, b):
    d.mkdir(exist_ok=True); (d / 'app.bnr').write_bytes(b); p = start(d); code = stop(p) if p.poll() is None else p.returncode
    return code, (d / 'log').read_text()

SWAP = lambda a, b: lambda s: s.replace(a, b, 1)
# name: (cell, change, parts the report must have, parts it must not have)
BAD = {
    'syntax': ('pad2', lambda s: s[:40], ['pad2.sexpr:', '1 problem'], ['iso_time']),
    'unknown variable': ('pad2', SWAP('prim lt %', 'prim lt %zz'), ['pad2.sexpr:', "unbound value '%zz", '1 problem'], ['iso_time']),
    'wrong type': ('pad2', SWAP('prim lt', 'prim str_concat'), ['pad2.sexpr:', 'expects', '1 problem'], ['iso_time']),
    'changed inputs': ('pad2', lambda s: '(program [] ((%x i64) (%y i64)) -> (str)\n  (%s (prim i64_to_str %x))\n  (results %s))\n', ['iso_time.sexpr', 'http_date.sexpr', 'arg_types mismatch', '@pad2', '2 problems'], ['serve_http', 'pad2.sexpr']),
    'unknown cell': ('iso_time', SWAP('@pad2', '@pad3'), ['iso_time.sexpr:', 'pad3', '1 problem'], ['format_log']),
    'old hash': ('iso_time', SWAP('@pad2', '#' + 'ab' * 32), ['iso_time.sexpr', '1 problem'], ['format_log']),
    'circle': ('pad2', lambda s: '(program [] ((%x i64)) -> (str)\n  (%s (call @iso_time %x))\n  (results %s))\n', ['circle', 'pad2', '1 problem'], []),
    'empty': ('pad2', lambda s: '', ['pad2.sexpr', '1 problem'], ['iso_time']),
    'package cell': ('http/pct_decode', lambda s: s + '; note\n', ['http%2fpct_decode.sexpr', 'package', '1 problem'], []),
    'root effects': ('serve_http', SWAP('(program [io ', '(program [io kv '), ['serve_http', '--allow-interface', '1 problem'], []),
}

def bad(job):
    name, d = job; cell, change, parts, never = BAD[name]; e = d / name; shutil.copytree(d / 'made/app.edit', e)
    p = e / 'src' / (cell.replace('/', '%2f') + '.sexpr'); s = p.read_text(); p.chmod(0o644); p.write_text(change(s))
    if p.read_text() == s: return f'FAIL {name}: the test changed nothing'
    code, said = tool('check', e); body = said.replace(str(e), '')
    if code != 1 or any(x not in body for x in parts) or any(x in body for x in never): return f'FAIL {name}: exit {code}\n{said[:900]}'
    code, said = tool('save', e, '-o', d / f'{name}.bnr')
    if code != 1 or (d / f'{name}.bnr').exists(): return f'FAIL {name}: saved a bad edit'
    p.write_text(s); code, said = tool('check', e)
    if code or 'same as the original' not in said: return f'FAIL {name}: undo: {said[:300]}'

def rest(d):
    e = d / 'rest'; shutil.copytree(d / 'made/app.edit', e); src = e / 'src'; pad = src / 'pad2.sexpr'; was = pad.read_text(); out = []
    def want(what, ok, said=''): out.append(None if ok else f'FAIL {what}: {str(said)[:600]}')
    pad.unlink(); c, s = tool('check', e); want('missing file', c == 1 and 'pad2.sexpr is missing' in s, s)
    pad.write_text(was); (src / 'more.sexpr').write_text(was); c, s = tool('check', e); want('extra file', c == 1 and 'more.sexpr is not a cell' in s, s); (src / 'more.sexpr').unlink()
    os.symlink('nowhere', src / '.#pad2.sexpr'); (src / 'pad2.sexpr~').write_text('('); (src / '.pad2.sexpr.swp').write_text('('); c, s = tool('check', e); want('editor leftovers', c == 0, s)
    pad.write_bytes(b'\xff\xfe'); c, s = tool('check', e); want('not text', c == 1 and 'UTF-8' in s, s)
    pad.write_text('; a comment\n' + was); c, s = tool('check', e); want('comment only', c == 0 and 'same as the original' in s, s)
    pad.write_text(was.replace('"0"', '"_"')); c, s = tool('check', e); want('good edit', c == 0 and 'edited pad2; 15 callers' in s, s)
    new = d / 'saved.bnr'; c, s = tool('save', e, '-o', new); want('save', c == 0 and new.exists() and 'unsigned' in s, s); b = new.read_bytes()
    c, s = tool('save', e, '-o', new); want('no overwrite', c == 1 and 'already exists' in s and new.read_bytes() == b, s)
    c, s = tool('save', e); want('save needs a name', c == 2, s); want('base untouched', (e / 'base.bnr').read_bytes() == FIX.read_bytes())
    pad.write_text(was); http = src / 'serve_http.sexpr'; h = http.read_text(); http.write_text(re.sub(r'%port\b', '%door', h)); c, s = tool('check', e); want('renamed root input', c == 0, s)
    http.write_text(h.replace('(program [io ', '(program [io kv ', 1)); c, s = tool('check', e, '--allow-interface'); want('allowed interface change', c == 0 and 'edited serve_http' in s, s)
    c, s = tool('check', d); want('wrong folder', c == 1 and 'not a topos-edit folder' in s, s)
    x = d / 'hurt.bnr'; x.write_bytes(FIX.read_bytes()[:60000]); c, s = tool(x); want('damaged bundle', c == 1 and 'damaged' in s and not (d / 'hurt.edit').exists(), s)
    return [x for x in out if x], len(out)

def live(d):
    """One session: a good save, a bad one, an editor that replaces the file, then stop, resume and a changed original."""
    d = d / 'live'; d.mkdir(); (d / 'app.bnr').write_bytes(FIX.read_bytes()); p = start(d); e = d / 'app.edit'; pad = e / 'src/pad2.sexpr'; was = pad.read_text(); out = []; took = []
    def want(what, ok): out.append(None if ok else f'FAIL watching, {what}: {(d / "log").read_text()[-500:]}\n{(e / "status").read_text()}')
    try:
        first = (e / 'current.bnr').read_bytes(); t = time.time(); pad.write_text(was.replace('"0"', '"_"'))
        want('good save', wait(lambda: re.search('^edited .* pad2$', (e / 'status').read_text(), re.M))); took.append(time.time() - t); good = (e / 'current.bnr').read_bytes(); want('current is new', good != first and (e / 'status').read_text().count('\ncaller ') == 15)
        pad.write_text(was[:50]); want('bad save', wait(lambda: '\nbad\n' in (e / 'status').read_text())); want('keeps the last good one', (e / 'current.bnr').read_bytes() == good and re.search(r'^error  [0-9a-f]{64} 0*[1-9]\d* \d{5} ', (e / 'status').read_text(), re.M) and (e / 'status').read_text().count('\ncaller ') == 15)
        (d / 'swap').write_text(was.replace('"0"', '"-"')); os.replace(d / 'swap', pad); want('replaced file', wait(lambda: '\ngood\n' in (e / 'status').read_text() and (e / 'current.bnr').read_bytes() not in (first, good)))
        c, s = tool(d / 'app.bnr'); want('second session refused', c == 1 and 'already being edited' in s)
    finally: code = stop(p) if p.poll() is None else 'gone'
    want('clean stop', code == 0)
    p = subprocess.Popen([TOOL, str(d / 'app.bnr'), '--no-viewer'], stdout=open(d / 'log', 'w'), stderr=subprocess.STDOUT); want('resume', wait(lambda: 'edited pad2' in (d / 'log').read_text())); stop(p)
    (d / 'app.bnr').write_bytes(b'x'); c, s = tool(d / 'app.bnr'); want('changed original', c == 1 and 'has changed since' in s)
    want('no leftovers', sorted(x.name for x in d.iterdir()) == ['app.bnr', 'app.edit', 'log']); return [x for x in out if x], len(out), took[0]

def bundle(job):
    i, name, b, d = job; d = d / f'all{i}'; code, log = fresh(d, b)
    if code or 'same as the original' not in log: return f'FAIL {name}: {log[-400:]}', 0
    e = d / 'app.edit'; _, callers, _, _, _ = expect(b); _, _, S, idx, _, _, _ = o.bundle(b); n = len(idx)
    here = {json.loads(l)[0]: json.loads(l)[1] for l in subprocess.run([sys.executable, '-c', CELLS, str(e)], capture_output=True, text=True).stdout.splitlines()}
    for k in sorted(range(n), key=lambda k: -len(closure(callers, k))):
        cell, locked = here[idx[k][0].hex()]; f = e / 'src' / (re.sub(r'[^A-Za-z0-9_.-]', lambda m: ''.join('%%%02x' % c for c in m[0].encode()), cell) + '.sexpr'); s = f.read_text(); m = re.search(r'\(const i64 (-?\d+)\)', s)
        reach = closure(callers, k)
        if locked or not m or any(here[idx[j][0].hex()][1] for j in reach): continue
        f.write_text(s[:m.start(1)] + str((int(m[1]) + 1) % 1000) + s[m.end(1):]); code, said = tool('save', e, '-o', d / 'new.bnr')
        if code or f'edited {cell}' not in said: return f'FAIL {name}: edit of {cell}: {said[-400:]}', 0
        if len(reach) > 1 and f'; {len(reach) - 1} caller' not in said: return f'FAIL {name}: edit of {cell} should change {len(reach) - 1} callers: {said[:300]}', 0
        old, new = {h for h, _, _ in idx}, {h for h, _, _ in o.bundle((d / 'new.bnr').read_bytes())[3]}
        if old & {idx[j][0] for j in reach} & new: return f'FAIL {name}: an old version is still in the new bundle', 0
        return None, len(reach)
    return None, 0
# Lists hash, name and lock of every cell through the tool's own reader.
CELLS = f'''
import sys, json, pathlib, tempfile, importlib.machinery, importlib.util
sys.dont_write_bytecode = True
l = importlib.machinery.SourceFileLoader("te", {TOOL!r}); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("te", l)); l.exec_module(m)
with tempfile.TemporaryDirectory() as t:
    b = m.Bundle(pathlib.Path(sys.argv[1]) / "base.bnr", pathlib.Path(t) / "b")
    for n, h in b.hash.items(): print(json.dumps([h, [n, n in b.locked]]))
'''

def main():
    distinct = {}
    for f in sorted((ROOT / 'fixtures/bnr').glob('*.bnr')) + [pathlib.Path(a) for a in sys.argv[1:]]: distinct.setdefault(f.read_bytes(), f.name)
    with tempfile.TemporaryDirectory() as t, ThreadPoolExecutor(min(6, max(2, (os.cpu_count() or 2) // 2))) as ex:
        d = pathlib.Path(t); code, log = fresh(d / 'made', FIX.read_bytes())
        if code: sys.exit(f'FAIL first start: {log}')
        L = ex.submit(live, d); R = ex.submit(rest, d); B = list(ex.map(bad, [(n, d) for n in BAD])); A = list(ex.map(bundle, [(i, n, b, d) for i, (b, n) in enumerate(distinct.items())]))
        (lbad, ln, took), (rbad, rn) = L.result(), R.result()
    fails = [x for x in B if x] + rbad + lbad + [m for m, _ in A if m]; print('\n'.join(fails[:8]))
    print(f'{len(BAD)} bad edits, {rn + ln} other checks, {len(distinct)} bundles opened and {sum(c > 0 for _, c in A)} edited, save to result {took:.2f} s, {len(fails)} failures'); sys.exit(bool(fails))
if __name__ == '__main__': main()
