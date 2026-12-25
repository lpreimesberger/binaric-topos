<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
-->
# binaric-topos

[![build](https://github.com/lpreimesberger/binaric-topos/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/lpreimesberger/binaric-topos/actions/workflows/build.yml)

A native viewer for Binaric `.bnr` bundles, written in Binaric and drawn with
[Copper](https://github.com/lpreimesberger/binaric-copper). It is the desktop sibling of
[Topos](https://github.com/lpreimesberger/topos), and reads bundles directly, without the compiler.

![The viewer showing a cell's source, with the cell index and its callers and callees](docs/images/viewer.png)

![The graph around a cell: callers left, callees right, package cells and runtime contracts far right](docs/images/graph.png)

![The bundle map: groups of cells joined by links that show how many calls they stand for](docs/images/map.png)

## Run it

You need `binaric` and `binaric-ui`, built from Binaric `f32b4e8` or later.

```sh
binaric store export topos -o dist/topos.bnr      # after: mkdir -p dist
binaric-ui run dist/topos.bnr --root topos --fs-root <folder with .bnr files> --allow-trust --width 1280 --height 720
```

The app can only see files under `--fs-root`, and can read, but not change, your list of trusted keys.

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
around a cell, the map of the whole bundle, signature checks for bundles and
packages, and editing with your own editor, including new, renamed and removed cells. The design is in
[docs/superpowers/specs](docs/superpowers/specs/2026-12-24-binaric-topos-design.md).

## Signatures

The top right corner is about the bundle, the badge on a package cell about that package.

| Bundle | Package | Means |
| --- | --- | --- |
| `signed by <label>` | `TRUSTED` | the signature is right and the key is one you trust |
| `signed, unknown key ...` | `SIGNED` | the signature is right, but it is not a key you trust |
| `SIGNATURE INVALID` | `INVALID` | the signature is wrong: do not rely on it |
| `CONTENTS CHANGED` | | a cell is not what its hash says, so not what was signed |
| `unsigned` | `UNVERIFIED` | there is no signature to check |

Add a key you trust with `binaric trust add <key.bpub.json> --label <name>`. For packages it must have the role `author`, which
is the default; a bundle signer with only another role is shown with that role.

A signature covers the names and contents of the roots and everything they call. The names of other cells are not signed.
This view is for reading: `binaric bundle verify` checks more, and is what to use before running something.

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

### Add, rename and remove cells

```sh
tools/topos-edit add app.edit util/sep              # starts app.edit/src/util%2fsep.sexpr
tools/topos-edit rename app.edit pad2 util/pad2     # renames the file and every call to it
```

Both also work while the viewer is open; save open files in your editor first.

- **Add:** any new `.sexpr` file in `src` is a new cell. It is in the bundle once something calls it, and until then only checked.
  A copy of a cell counts as that cell until you change it.
- **Rename:** names are not part of a cell's hash, so callers do not change. Renaming a root needs `--allow-interface`.
- **Remove:** delete the file when nothing calls the cell any more. While something does, the error says what.

Not possible yet: adding or removing a root, and renaming a package's cells.

| directory | contents |
| --- | --- |
| `lib/` | pure cells: container, decoder, source printer, call graph |
| `ui/` | pure cells: input handling and drawing |
| `app/` | cells that hold a capability, and the entry `topos` |
| `test/` | `test/all.sh [more.bnr ...]` builds and runs every suite |
| `tools/` | `topos-edit`, the contract table generator and an independent Python decoder used as the test oracle |
| `probes/` | small speed and drawing experiments |

After a compiler update, run `python3 tools/gen_contracts.py` to refresh the contract table. If that changes any file, also set
`BINARIC_COMMIT` to the new compiler commit in `.github/workflows/build.yml`.

GitHub builds the bundles and runs every suite on each push and pull request. The bundles are attached to each run as `bundles`.
