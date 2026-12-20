# 039 -- A free list for the B-tree

Depth on 035. The on-disk B-tree kept every page it ever wrote: a merge
abandoned its right half, a root collapse abandoned the old root, and a
split always appended. For a store that churns -- insert, delete,
reinsert -- the file grows without bound while the live data stays the
same size. This experiment recycles those pages.

## Run it

```sh
python3 demo.py
```

The demo fills a tree, deletes everything (148 free pages), refills it,
and shows the file did not grow: 148 appends during the first fill,
148 reuses during the second.

## Test it

```sh
python3 -m unittest discover -v
```

## Design

- **The free list lives in the pages themselves.** The meta page holds
  only the head id; a free page's body is `{"free_next": <id or null>}`.
  No side structure to keep in sync, and a free page cannot be mistaken
  for a node -- nothing references it.
- **Allocation** pops the head (reading its next pointer first);
  **release** writes the marker with the old head and makes the page the
  new head. LIFO, so a just-merged pair is reused by the next split.
- **Where pages are released**: the merged-away right child in `_merge`,
  and the old root when an empty root collapses in `delete`. Those are
  the only two places 035 abandoned a page.
- **Cache interaction**: a released page is *discarded* from the node
  cache before the marker is written. If it stayed cached, a later LRU
  eviction would write the stale node back over the marker (or over
  whoever reused the page) -- the same aliasing class of bug 035 found
  with pinned pages, one level up. Free pages are read and written
  raw, never through the cache.
- **Crash behavior**: the marker is written immediately, the meta page
  (with the new head) only on close. A crash between them loses the
  freed pages -- a leak that `repair=True` accepts -- but can never make
  a page both reachable and free. The checksum covers free pages too,
  so any torn write is still detected.

## What the tests lean on

The accounting invariant, checked after random workloads and reopens:

> every page in the file is exactly one of {meta, reachable from the
> root, on the free list}

-- disjoint (no page is both live and free), complete (no page is lost),
and the free list itself has no duplicates or cycles. Around it:

- delete-everything returns every page but meta + root to the free list,
  for `t` in {2, 3, 4};
- refilling after that does not grow the file at all (a deterministic
  argument, not a sampled one: the second pass repeats the first pass's
  shapes, and the first pass's peak pages are all available);
- the free list survives close/reopen, and reuse works across it;
- steady-state churn: after warm-up, hundreds of reuses and at most a
  couple of appends per 1500 operations;
- a hand-made free-list cycle is detected loudly instead of hanging.

The 035 suite (reference model, structural invariants, tiny-cache stress,
corruption) runs unchanged against the new allocator.

## Notable

The first version of the steady-state test asserted the file *never*
grows after warm-up -- and failed by two pages. That assertion is not a
guarantee a free list can make: the in-use page count fluctuates, and any
new peak appends, however long you warm up. The honest property is
amortized: appends become rare (0 in the measured window) while reuses
stay frequent (306). Assert the mechanism, not a wish.

Also: the file never shrinks. Releasing the pages at the tail could
truncate the file, but the free list is a linked list, not a sorted set,
so finding the tail pages costs a scan; the high-water mark is kept and
documented instead.
