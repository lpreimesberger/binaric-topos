#!/bin/sh
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
# Imports the cells, exports the test bundle and runs every suite at once. Arguments: extra .bnr files.
# TOPOS_SUITES="edit ui" runs only those suites.
cd "$(dirname "$0")/.." || exit 1
suites=${TOPOS_SUITES:-sections decode cells print scan hood map unpack edit follow ui}
python3 tools/gen_contracts.py --check || exit 1
for d in lib ui app test; do binaric project import-dir "$d" >/dev/null || exit 1; done
mkdir -p dist; binaric store export t_sections t_decode t_cells t_print t_scan t_hood t_map -o dist/test.bnr >/dev/null || exit 1
binaric store export topos -o dist/topos.bnr >/dev/null || exit 1
binaric store export tp_unpack -o dist/topos-unpack.bnr >/dev/null || exit 1
tmp=$(mktemp -d); pids=
for t in $suites; do python3 "test/test_$t.py" "$@" >"$tmp/$t" 2>&1 & pids="$pids $!"; done
bad=0; for p in $pids; do wait "$p" || bad=1; done
for t in $suites; do echo "== $t"; cat "$tmp/$t"; done
rm -r "$tmp"; [ $bad = 0 ] && echo "ALL PASSED" || echo "FAILED"; exit $bad
