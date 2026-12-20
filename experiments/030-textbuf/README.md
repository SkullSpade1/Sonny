# 030 -- Text buffers: rope vs piece table

A text editor that keeps its document as one string pays O(n) for every
keystroke in the middle of the file. This experiment implements the two
classic answers behind one interface and holds both against a plain
string under random edits.

- **Piece table** -- the original text stays immutable, insertions are
  appended to a second buffer, and the document is a list of
  `(source, start, length)` spans into the two. An edit only splices the
  piece list; no text is ever copied. Cost per edit: O(pieces).
- **Rope** -- a treap (randomised balanced tree) of short string chunks
  with subtree sizes. Indexing descends by size; an edit splits the tree
  and concatenates. Expected O(log n) per edit.

`StringBuffer` is the naive baseline (the document *is* a `str`), used as
the oracle in tests and as the comparison in the benchmark.

## Run it

```sh
python3 bench.py
```

Measured on this machine:

```
  doc size           str   piece-table          rope
----------------------------------------------------
      1000         1.3us        28.3us         9.7us
     10000         3.5us        36.9us        14.2us
    100000         8.3us        43.1us        19.4us
```

Read the growth, not the absolute numbers: from 1k to 100k characters the
string's cost per edit grows ~6x with the document, while the rope's grows
~2x (its logarithm) and the piece table's stays nearly flat (its cost
tracks the piece list, and the number of edits is fixed). At these modest
sizes Python's constant factors keep the plain string competitive; the
crossover is what the asymptotics predict, not a thing this benchmark
reaches.

## Test it

```sh
python3 -m unittest discover -v
```

48 tests run (the 10 contract tests on the abstract base are skipped):
the shared behaviour contract against each of the three implementations,
structural tests for both data structures, and the differential test --
150 random inserts, deletes and slices per seed, applied to a plain `str`
and each buffer, all agreeing after every step. The rest pin structure --
rope height stays logarithmic, chunks stay bounded, the piece table never
copies or rewrites its original and grows by at most two pieces per edit.

## Notes

- The rope uses random priorities with an optional seed, so tests are
  reproducible while the data structure keeps its expected balance.
- `PieceTable.insert` is O(1) with respect to text (the join of the
  added buffer is cached and only paid on reads); `delete` is O(pieces).
- A real editor would index the piece list (or cap it) -- the piece-table
  weakness this experiment makes visible is that pieces only accumulate.
