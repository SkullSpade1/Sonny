# 035 -- An on-disk B-tree

A B-tree whose nodes are pages in a single file, with an LRU page cache
in front of them. The read-optimized counterpart to 033's LSM-tree: an
LSM-tree batches writes and pays at read time; a B-tree updates in place
and keeps every read one tree-walk.

## Run it

```sh
python3 demo.py
```

## Test it

```sh
python3 -m unittest discover -v
```

## Design

- **Shape**: classic B-tree of minimum degree `t` -- every node holds
  `t-1 .. 2t-1` keys, an internal node with `k` keys has `k+1` children,
  all leaves at the same depth.
- **Page format**: page 0 is the meta page (magic, `t`, root id, checksum
  of all data pages); every other page is one node: 4-byte length, JSON,
  zero padding to 256 bytes. A page that would overflow raises instead of
  silently corrupting.
- **Insert**: split full children on the way down (CLRS 18.2).
- **Delete**: top-down (CLRS 18.3) -- before descending into a child,
  borrow from a sibling or merge so it holds at least `t` keys; deleting a
  key found in an internal node swaps in its in-order predecessor first.
  The only fix-up afterwards is collapsing an empty root.
- **Page cache**: fixed-capacity LRU with *pinning*. An operation can
  hold a parent and child at once; an eviction mid-operation would write
  a half-updated node and lose the rest. Pinned pages are never evicted,
  and the pin set is cleared between operations.
- **Durability**: write-through pages plus a checksum refreshed on
  `close()`. An unclean shutdown leaves a stale checksum and `open()`
  refuses the file until `repair=True` -- explicitly, like fsck.

## What the tests lean on

A sorted dict as the reference model, checked after every random
operation, across `t` in {2, 4} and cache sizes {1, 8}, with periodic
close/reopen. On top of the value comparison, the B-tree invariants are
walked directly on the pages: key bounds per subtree, `children ==
keys + 1`, uniform leaf depth, sorted keys. Corruption tests flip one
padding byte (JSON still valid, only the checksum can notice) and expect
a loud error, plus a page of garbage that must fail even with
`repair=True`.

## Notable

The randomized stress at `cache_size=1` found a real bug that the
normal-size cache never showed: `new_page` handed out a fresh page
without pinning it first, so the next `get` in the same operation could
evict it -- the algorithm then kept mutating a detached object and the
edits vanished. It is the classic buffer-pool aliasing bug, and the
lesson is that a cache handing out mutable objects must pin them for as
long as the caller holds the reference.

Two smaller lessons: values must be JSON-able (a tuple comes back as a
list after the round-trip), and pages are append-only -- merged-away and
split-in-two pages are abandoned, so the file only grows. A real store
would keep a free list; that is future work.

Dependency-free (stdlib only).
