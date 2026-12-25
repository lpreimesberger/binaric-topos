<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
-->
# binaric-topos

A native viewer for Binaric `.bnr` bundles, written in Binaric and drawn with
[Copper](https://github.com/lpreimesberger/binaric-copper). It is the desktop sibling of
[Topos](https://github.com/lpreimesberger/topos), and reads bundles directly, without the compiler.

![The viewer showing a cell's source, with the cell index and its callers and callees](docs/images/viewer.png)

![The graph around a cell: callers left, callees right, package cells and runtime contracts far right](docs/images/graph.png)

![The bundle map: groups of cells joined by links that show how many calls they stand for](docs/images/map.png)

## Run it

You need `binaric` and `binaric-ui`, built from Binaric `1616dda` or later.

```sh
binaric store export topos -o dist/topos.bnr      # after: mkdir -p dist
binaric-ui run dist/topos.bnr --root topos --fs-root <folder with .bnr files> --width 1280 --height 720
```

The app can only see files under `--fs-root`.

| Key or click | Does |
| --- | --- |
| arrows, Enter | move through the list and open |
| `/`, Escape | search cells, clear the search |
| `[` `]` | back, forward |
| left, right | scroll long source lines |
| `@name` in the source, or a name on the right | go to that cell |
| `g`, `m`, or the tabs | switch between source, graph and map |
| in the graph: arrows, Enter, click | move between cells and open one |
| in the graph: `h` | show one or two hops of callers |
| in the map: drag, wheel, `+` `-` | move and zoom |
| in the map: `0`, Escape | show everything |
| in the map: click a group, or arrows and Enter | zoom to that group |
| in the map: click a cell | open it; click it again for its graph |
| `o`, or the logo | open another file |

**Working:** file picker, cell index and search, source, callers, callees, runtime contracts, hash checks, history, the graph
around a cell, the map of the whole bundle, and marking cells that claim to come from a package.
**Not yet:** signature checks (package claims show as unverified), and starting an edit or seeing its result from the viewer. The design is in
[docs/superpowers/specs](docs/superpowers/specs/2026-12-24-binaric-topos-design.md).

## Edit a bundle

```sh
binaric store export tp_unpack -o dist/topos-unpack.bnr   # once
tools/topos-edit app.bnr                                  # unpacks to app.edit/src and watches it
tools/topos-edit save app.edit -o new.bnr                 # writes the result
```

Edit the files in `app.edit/src` with any editor. On each save everything is rebuilt and you see what changed, or the error
and its line. Your original is never changed. Cells from a package are locked, and a change to what a root takes, returns or
may do needs `--allow-interface`. The new bundle is unsigned and has no package records.

| directory | contents |
| --- | --- |
| `lib/` | pure cells: container, decoder, source printer, call graph |
| `ui/` | pure cells: input handling and drawing |
| `app/` | cells that hold a capability, and the entry `topos` |
| `test/` | `test/all.sh [more.bnr ...]` builds and runs every suite |
| `tools/` | `topos-edit`, the contract table generator and an independent Python decoder used as the test oracle |
| `probes/` | small speed and drawing experiments |

After a compiler update, run `python3 tools/gen_contracts.py` to refresh the contract table.
