<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
-->
# binaric-topos

A native viewer for Binaric `.bnr` bundles, written in Binaric and drawn with
[Copper](https://github.com/lpreimesberger/binaric-copper). It is the desktop sibling of
[Topos](https://github.com/lpreimesberger/topos), and reads bundles directly, without the compiler.

**Status:** the bundle decoder works; the window is being built. The design is in
[docs/superpowers/specs](docs/superpowers/specs/2026-12-24-binaric-topos-design.md).

| directory | contents |
| --- | --- |
| `lib/` | pure cells: container, decoder, source printer, call graph |
| `app/` | cells that hold a capability |
| `test/` | `test/all.sh [more.bnr ...]` builds and runs every suite |
| `tools/` | contract table generator and an independent Python decoder used as the test oracle |
| `probes/` | small speed and drawing experiments |

After a compiler update, run `python3 tools/gen_contracts.py` to refresh the contract table.
