# 027 -- Incremental computation

A demand-driven engine: nodes are either **inputs** (values set from
outside) or **derived** (functions of other nodes). Reading a node after
an edit revalidates its dependency cone and recomputes only what actually
changed -- and a recomputed value that did not change stops propagation
(**early cutoff**).

This is experiment 026's spreadsheet idea generalized: a cell is a node,
a formula is a derived function, an edit is a revision.

## Run it

```sh
python3 incr.py
```

```
total: 32.4
after qty=4 -> total: 43.2
evaluations: {'subtotal': 2, 'tax': 2, 'total': 2}
```

Setting `price` to its own value opens a revision but triggers no
recomputation -- the last line shows each node ran exactly twice: once
initially, once for the real edit.

## Test it

```sh
python3 -m unittest discover -v
```

## Design

- Every node tracks `changed_at` (the revision when its value last
  changed) and `verified_at` (the revision when it was last known
  valid). Validation walks dependencies first; a node recomputes only
  if some dependency's `changed_at` is newer than the node's
  `verified_at`.
- `verified_at` is also what makes diamonds cheap: a shared node is
  validated at most once per revision, however many paths reach it.
- Dependencies are recorded during evaluation, so a node may depend on
  different things in different revisions (branching on another input).
- A validation stack detects cycles in dynamic dependencies and raises
  `CycleError`; breaking the cycle restores normal evaluation.
- Errors thrown by a derived function are not memoized: the node stays
  uncomputed and the next read retries.

## What the tests pin down

- **Incremental == from scratch** after every edit of random DAGs
  (5 seeds x 60 edits), each node compared against an independent
  recursive evaluator.
- **No node runs twice in one revision**, even at the bottom of a
  diamond with two changed paths.
- **Untouched subgraphs run zero times**: any node with no path to the
  edited input keeps its evaluation count.
- Early cutoff, dynamic dependency switching, a 100-deep chain,
  forward references, and cycle detection + recovery.

Dependency-free.
