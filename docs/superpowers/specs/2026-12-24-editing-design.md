<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
-->
# Editing bundles: design

Status: approved 2026-12-24, using your own editor (option A). Phase 5 of [the main design](2026-12-24-binaric-topos-design.md).

## 1. Goal

Open a `.bnr`, change a cell's source, see at once whether it compiles and what else it changed, and save
the result as a new `.bnr`. The original file is never modified.

Not in this version: editing by dragging the graph, typing inside the window, signing, and editing package cells. Projects that already have source should be edited there: a bundle does
not contain comments.

## 2. What we know

Tested on 2026-12-24 with compiler commit 36a7eec.

| Finding | Consequence |
| --- | --- |
| The window host grants no process access, so the app cannot run the compiler | A helper outside the window runs it |
| Unpacking and rebuilding without edits gave the same bundle ID for 47 of 48 local bundles, in about 0.3 s for 47 cells | Rebuild everything on every save |
| The one failure calls cells that have no name | Give unnamed cells a temporary name |
| `project export-sexpr` writes calls as `#hash`. Editing `pad2` then "succeeded", but its 15 direct and indirect callers kept the old version | Write calls as `@name`. With names, all 15 changed too |
| `project import-dir` binds each file as it goes, so a failure can leave some names already changed | Build in a fresh store every time |
| One broken cell is reported as 16 errors, 15 of them "pending import" | Show only the errors that are not "pending import" |
| Changing a cell's inputs is reported at each direct caller, as a type mismatch | Show the error on those callers |
| The compiler accepts an edited package cell without comment | We must enforce the lock |
| A rebuilt bundle is unsigned and has no package records | Say so in the window and when saving |

## 3. Choices

| Option | For | Against |
| --- | --- | --- |
| **A. Your own editor, live results in Topos (recommended)** | Small; undo, search and highlighting already work | Two windows |
| B. Type in the Topos window | One window | Needs a multi-line editor with selection, undo and clipboard, which Copper does not have; still needs the helper |
| C. Topos writes files, you run the commands | Smallest | You must know the commands and read 16 errors for one mistake |

B can be added on top of A later, because both use the same files and helper.

## 4. How it works

```sh
tools/topos-edit app.bnr
```

1. The helper creates `app.edit/` beside the bundle, with one `.sexpr` file per cell, and opens the viewer on it.
2. It rebuilds once with no edits. If the bundle ID is not identical, it stops and says editing is not safe for this bundle.
3. In the viewer, `e` opens the current cell in `$VISUAL` or `$EDITOR`. Any other editor works too.
4. On save, the helper rebuilds into a temporary store and checks the result (section 5).
5. If it is good, the viewer reloads and stays on the same cell. If not, it keeps the last good version and
   shows the error at its cell and line.
6. `tools/topos-edit save app.edit -o new.bnr` writes the result. It refuses to overwrite a file.

Closing the viewer stops the helper. The folder stays, and running the command again resumes from it.

| In `app.edit/` | Written by | Contents |
| --- | --- | --- |
| `src/*.sexpr` | you | one file per cell; `/` in a name becomes `%2f` |
| `base.bnr` | helper, once | copy of the original, to compare against |
| `current.bnr` | helper | last good build, replaced in one step |
| `status` | helper | result, errors, changed and locked cells, by hash |
| `request` | viewer | hash of the cell to open in the editor |

The viewer checks the time stamp of `status` twice a second and does nothing else while idle. `request` is the only file it writes.
The helper accepts only the hash of a cell it knows, and passes it to the editor as an argument, never through a shell.

**In the viewer:** the green READ-ONLY badge becomes EDITING. Cells you edited are marked in the index and on the map,
and cells that changed only because they call them get a fainter mark. Errors replace the line count above the source. While editing, the source pane shows your file, so line numbers and comments match your editor.

## 5. When an edit is refused

All of these must hold, or the last good build stays:

1. Every file compiles.
2. The roots have the same names, inputs, outputs and effects as before. Changing them needs `--allow-interface`,
   because other programs rely on them.
3. No package cell changed. Their files are read-only and the helper checks their hashes.
4. Every cell that calls an edited cell, directly or not, has a new hash. This catches the silent failure in section 2.
5. `binaric bundle verify` passes.

The helper never runs the edited program.

## 6. Parts

| Part | Language | Work |
| --- | --- | --- |
| `tp_unpack` | Binaric | write every cell with our printer, which keeps variable names and writes `@name` calls |
| `tools/topos-edit` | Python, standard library only | folder, watching, building, checks, saving |
| Viewer | Binaric | timer, reload, status, marks, `e` key |

## 7. Order and tests

1. **Unpack.** Every local bundle must rebuild to its original bundle ID, including the one with unnamed cells.
   Done 2026-12-24: all 48 do, every name you wrote is kept, and editing one cell changes exactly it and its callers.
2. **Helper.** Done 2026-12-24; a save shows its result in about 0.7 s for 47 cells. For each kind of mistake: broken syntax, wrong type, changed inputs, deleted file, edited package cell,
   changed root. Each must be refused with the right cell named and `current.bnr` unchanged. Edit one cell and compare
   the changed cells with the callers found by the independent Python decoder.
3. **Viewer.** Done 2026-12-24. Scripted runs for reload, errors and marks: a screen after a live reload must equal that of a
   viewer started on the final state. In a real window a save was on screen after about 0.65 s for 47 cells, with no
   measurable work while idle. Pressing `e` in a real window has not been tested, only by script.

## 8. Risks

- Two names for one cell: we write one file and give both names the result. Editing them separately is not possible.
- A compiler update may change what is accepted. Step 2 of section 4 detects that before any edit.
- Editors that save by replacing the file must be noticed too, so the helper compares contents, not only time stamps.

## 9. Adding, renaming and removing cells (added 2026-12-25)

Every build starts from the files in `src`, so a new file is a new cell and a missing one is a removed cell.

- A new cell is compiled at once, but the bundle holds only what the roots reach. Until it is called, a note says so.
- A new cell equal to an existing one has the same hash. Its extra name is left out, so copying a file to start a new cell
  does not rename the original in the bundle.
- A missing file is an error while something calls the cell, and always for a root.
- `rename` changes the file name and the `@name` in each caller, but not comments or strings. `app.edit/names` records
  original name to new name. The original bundle is then read as if its cells had always had the new names, so all checks in
  section 5 apply unchanged, and no hash may change because of a rename.
- The viewer follows its history by name, then by hash, so it stays on a renamed cell. If the name and the contents change
  between two builds it cannot tell, and treats the cell as removed.
