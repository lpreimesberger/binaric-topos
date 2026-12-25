<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: Copyright (c) 2026 Creative Artistic Technology (CAT) Camp, Lee Preimesberger
-->
# Binaric Topos: design

Date: 2026-12-24. Status: direction approved in chat; text revised after one review round, not yet read by the user.

## 1. Goal

A native `.bnr` viewer, and later editor, written in Binaric and drawn with Copper. It opens a
bundle directly: no compiler, no exported JSON. `../topos` is the reference for behavior and look.

Vocabulary follows topos: **bundle**, **cell**, **sealed cell**, **bedrock**, **readout**.

**Not in scope:** writing `.bnr` files, checking types, light/phosphor themes,
native file dialogs, drag and drop, the clipboard.

## 2. Constraints

| Constraint | Consequence |
| --- | --- |
| `binaric-ui` grants only `(cap window)` and, with `--fs-root`, `(cap fs_root)` | In-app file picker; no calling the compiler |
| Only effects `ui` and `fs` were admitted | Signatures could not be verified. Since Binaric `f32b4e8` they can, see "Signatures" |
| No recursion, maps or arrays | Packed tables in `bytes`; explicit stacks in a `buf` |
| `buf_new` stops at 65,535 bytes | Larger tables start from `buf_of_bytes` of a zero block |
| 4,096 draw commands and 256 KiB per frame | Draw only visible rows and map cells; stop before the frame is full |
| Buffers are copied on every write before binaric `1616dda` | Requires a host at or after `1616dda` |

The installed `binaric` and `binaric-ui` are links into a working tree, so test and benchmark
output must record `binaric --version`.

## 3. Architecture

```text
file -> tp_open -> bundle tables -> tp_calls -> call graph -+
                        |                                   +-> state -> views -> Copper frame
                        +-> tp_decode (one cell) -> tp_print ---+
```

One entry, `app/topos.sexpr`, holds the capabilities and runs the loop: poll, update, lay out if
the layout key changed, draw, present. All other cells are pure and live in `lib/`, prefix `tp_`.
UI state is one `bytes` of i32 slots, as in Copper's `store_browser`.

### 3.1 Bundle tables

Every offset is absolute into the file, which is kept whole and shared. Integers are u32
little-endian unless stated.

- **Sections:** fixed slots of `(offset, length)`, in the order ROOTS, INDEX, OBJECTS, IMPORTS,
  NAMES, SIGNATURES, BUILDS, META, PROVENANCE, DEBUG_NAMES. An absent optional section is `(0, 0)`; the
  first four are required.
- **Cells:** one 32-byte record per INDEX entry, in INDEX order: hash offset, object offset,
  object length, name offset, name length, flags, debug-name offset, debug-name length. Flags: 0 root, 1 sealed, 2 damaged (hash
  mismatch), 3 undecodable, 4 has a loop; bits 16 to 31 hold package id + 1. INDEX is sorted by hash, so hash to cell id is a binary search.
- **Bundle scan** (`tp_calls`), one light pass over every object at open: two adjacency lists
  (callees, callers) as `count + 1` start positions then cell ids; a third from cell to
  contract rows, one entry per use; and the loop flag. It decodes every object with `tp_decode`. A target missing from INDEX is `0xffffffff`, shown as
  a missing cell. An undecodable cell contributes no edges and gets its flag. Hashes are checked here.
- **Packages:** name, sequence, license and author fingerprint per package.

A name comes from ROOTS, else NAMES; the first wins when a hash has several. The UI shows an unnamed
cell by short hash. Printed source uses `@name` only when the name is a safe token
(`is_safe_call_name`, `sexpr.rs:235`), otherwise `#` and the full hash.

"Sealed" is set after the scan. Legacy PROVENANCE maps hash to origin directly and is never signed. Format `/2` lists
`packages[].record.root_hashes`: take those present in INDEX, handle packages in the compiler's order
(`bundle.rs:1805`), first claim wins, spread along call edges from packages whose signature is valid, then add
`unverified_claims`. See "Signatures" at the end.

### 3.2 Decoded cell

`tp_decode` makes one pass with an explicit stack and assigns region and node ids in preorder.

- **Region, 32 bytes:** parent node (`0xffffffff` for the root), args offset, results offset,
  node count, first slot in the order table, results-edge offset, depth, next sibling region
  (`0xffffffff` if last). Sibling ids are not consecutive, so always follow this link.
- **Node, 32 bytes:** kind u8, sub u8 (primitive, literal tag or typed op), output count u16
  (`0xffff` for bedrock and periph: look it up by contract),
  region, payload offset, inputs offset, input count, first child region, child count,
  output-types offset (0 if from a table).
- **Order:** for each region a contiguous run mapping rank to node id. Edges store ranks, so this
  resolves any edge in constant time. The run is reserved when the region header is read,
  and the total can never exceed object length / 7, the smallest node. Input and results-edge offsets are filled in
  after the child regions, which sit inline before them.

Offsets here are relative to the object. Type lists are re-read from the object when printed.

### 3.3 Printer

`tp_print` reproduces the compiler's `sexpr` text byte for byte, and records as it goes:

- a line table: byte offset of each line
- node and region line ranges, for the Regions tab and readout bands
- link ranges: byte range to cell id, for call targets

It writes through a chunked buffer, never by appending to a growing string. Contract surface names,
output counts, effects and capability laws come from `tp_contracts`, a constant cell generated by `tools/gen_contracts.py`
from the installed compiler's inventory. An unknown contract prints its full id, gets its output
count from the highest port used, and marks the cell "newer than this app". That count can be low
if trailing outputs are unused.

- **Typed channels** are not a plain lookup: `chan_send_t` has 3 outputs and `chan_recv_t` 4 for copyable
  messages, but both have 2 when the message type is linear (contains a cap or `buf`).
- **Variable names** follow `claim_unique_var` (`sexpr.rs:255-326`): per region, arguments then outputs in
  order; use the debug name if it is a safe token and still free, else `%r{region}_a{i}`, `%n{node}` or
  `%n{node}_{port}`, then suffixes `_0`, `_1`. Capture binders are always `%g{node}_a{i}` and `%m{node}_a{i}`.
- **DEBUG_NAMES** is JSON keyed by hash, then `"id:port"`. Locate one cell's span, then scan it once into a table.

## 4. Views

| Phase | View | Notes |
| --- | --- | --- |
| 2 | Picker, index, inspector (Readout, Ports, Regions), history, status bar | New: offset-indexed list, scrollbar, text field, source pane |
| 3 | Neighborhood, breadcrumb, readout bands and notes | Hexagons are pre-rendered images |
| 4 | Bundle map | Drawn directly each frame: measured at 6 to 15 ms for 47 to 151 cells, so no cached image is needed |
| 5 | Editing | Section 6 |

New widgets take Copper's calling convention so they can move upstream later. Colors, sizes and
wording follow the sealed topos design system. Approved deviations: flat fills replace gradients and
glow, and there is no animation. That repo is never modified from here.

## 5. Errors

`tp_open` and `tp_decode` return `(ok, code, offset, ...)` and never read out of range. The UI names
the problem and the byte offset, and keeps the previous bundle open.

Rejected: bad magic, bundle version other than 1, hash version other than 3, section gaps, overlaps,
duplicates or trailing bytes, an unknown section kind below `0x8000`, unsorted INDEX, nesting deeper
than 64, more than 100,000 nodes in a cell, a missing required section, an empty or wrongly sized INDEX,
object ranges outside OBJECTS, offsets above 32 bits, bad edges (wrong destination slot, argument out of range, source
rank not below the current node). Tolerated, because the compiler already rejects them and they cannot cause a bad
read: nonzero padding, IMPORTS disagreeing with the code, source ports out of range (shown as `?`). One undecodable cell shows an error in place of its
source; the rest of the bundle stays usable.

Object hashes are checked with `@blake3_hash` (pure, natively accelerated). A mismatch marks the
cell "damaged".

## 6. Editing (outline only)

The app writes `.sexpr` files under `--fs-root`; the user runs the CLI to check and rebuild. Known
traps: calls must print `@name` and not `#hash`; `/` in names becomes `%2f` in file names;
`store propagate --all` updates direct callers only, so rebuild with `project import-dir`; rebuilt
bundles lose provenance and must be signed again. This phase gets its own spec.

## 7. Testing

- **Oracle:** `tools/oracle/bnrdec.py` is an independent decoder that agreed with the compiler on
  95 local bundles. `binaric bundle inspect --graph-json` is the authority.
- **Decoder:** dump cells produce text compared with the oracle, on both fixtures and every local bundle.
- **Printer:** output must equal the compiler's `sexpr` for every cell.
- **Malformed input:** truncation at every section boundary and single-byte changes must return an
  error or a decoded result, never trap.
- **UI:** scripted `--events` with `--screenshot`, plus one live check per phase, because headless
  presenting does not rasterize.
- **Speed**, exported `.bnr` on BIRC. Never judge it with `binaric run x.sexpr --store`, which can
  be over 1,000 times slower. Targets: 141 KB fixture opens under 0.3 s; largest cell opens under
  0.1 s; an ordinary frame builds under 16 ms.

## 8. Risks

1. Live-window latency is unmeasured. Check it with a bare window early in phase 1.
2. A new contract makes the generated table stale. Regenerate it in the build and test for drift.
3. Format changes need code here. The version checks make that a clear error.
4. Byte loops cost 0.3 to 0.7 microseconds per byte, so work per frame must follow what is visible,
   not the size of the bundle.

## Signatures (added 2026-12-25)

Binaric `f32b4e8` added `verify_mldsa87_ctx`, allowed checks without a key in `binaric-ui`, and added the read-only `(cap trust)`.

- `tp_sigs` checks the bundle's signatures (ML-DSA-87 and Ed25519) over `BLAKE3("binaric-bundle-v1" || ROOTS)`. One wrong
  signature makes the bundle invalid, as in the compiler.
- `tp_record` rebuilds the signed form of a package record from its JSON (`canonical_record_bytes` in `pkg.rs`) and checks it. A record
  that cannot be read, such as one with an effect we do not know, stays unverified and is never called valid.
- `tp_prov` spreads a package to the cells it calls only when its signature is valid, like the compiler.
- `tp_vouch` is the only cell that sees the trusted keys. It looks keys up by SHA-256 and writes labels into the package rows.
- Differences from the compiler: it refuses to open a bundle with a wrong cell hash or a malformed record, while this app opens
  it and says what is wrong. License and package name rules are not checked here.
