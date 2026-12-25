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
around a cell, the map of the whole bundle, marking cells that claim to come from a package, and editing with your own editor.
**Not yet:** signature checks (package claims show as unverified), and adding or renaming cells while editing. The design is in
[docs/superpowers/specs](docs/superpowers/specs/2026-12-24-binaric-topos-design.md).

## Edit a bundle

```sh
binaric store export tp_unpack -o dist/topos-unpack.bnr   # once, and dist/topos.bnr as above
tools/topos-edit app.bnr                                  # unpacks to app.edit/ and opens the viewer on it
tools/topos-edit save app.edit -o new.bnr                 # writes the result
```

Press `e` to open the cell on screen in your editor (`$VISUAL`, then `$EDITOR`, then the desktop's text editor), or edit the
files in `app.edit/src` directly. On each save everything is rebuilt and the viewer shows the result.

![Editing: an error shown at its line, with marks on the cells that changed](docs/images/edit.png)

| In the viewer | Means |
| --- | --- |
| filled green square | you edited this cell |
| hollow green square | it changed because it calls a cell you edited |
| red square, red line | the error; click its text above the source to go there |
| `locked` | it comes from a package and cannot be edited |

After an error the callers, graph and map still show the last version that worked; the source is always your file.
Closing the viewer stops the tool, and running the same command again resumes. `--no-viewer` only watches and rebuilds.
Your original is never changed. A change to what a root takes, returns or may do needs `--allow-interface`. The new bundle
is unsigned and has no package records.

| directory | contents |
| --- | --- |
| `lib/` | pure cells: container, decoder, source printer, call graph |
| `ui/` | pure cells: input handling and drawing |
| `app/` | cells that hold a capability, and the entry `topos` |
| `test/` | `test/all.sh [more.bnr ...]` builds and runs every suite |
| `tools/` | `topos-edit`, the contract table generator and an independent Python decoder used as the test oracle |
| `probes/` | small speed and drawing experiments |

After a compiler update, run `python3 tools/gen_contracts.py` to refresh the contract table.
