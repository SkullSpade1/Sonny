# 057 -- BWT as a compressor front-end

The bzip2 pipeline built from scratch, one stage at a time, each stage held
to an independent oracle:

- **suffix array** -- prefix doubling: sort suffixes by a 2^k prefix, refine
  ranks until all are distinct.  O(n log^2 n), no dependencies.
- **Burrows-Wheeler transform** -- the last column of the sorted rotations,
  computed as `t[i-1]` over the suffix array of `data + sentinel` (bytes
  shifted to 1..256 so the sentinel 0 is uniquely smallest -- the condition
  the inverse's LF walk relies on).
- **move-to-front** -- each symbol becomes its index in a recency table,
  then moves to the front.  After a BWT, equal contexts sit together and
  the indices collapse toward zero.
- **zero-run RLE** -- a maximal run of zeros becomes `(0, count)`; the stage
  bz2 uses before its Huffman tables.  Runs longer than 255 split.
- **Huffman** -- optimal prefix-code lengths from a heap, canonical codes
  rebuilt by the decoder from the lengths alone (the property that lets
  the stream carry only lengths).

```
corpus              raw   huff  bwt+mtf   +rle   zlib    bz2
uniform            4096   4352     4363   4375   4107   4609
skewed iid         4096   2099     2434   2553   2358   2381
repeated motif     4096   2378      621    153     79    137
english-like       4096   1995      684    300    122    216
```

(`huff` is the same Huffman machinery with no BWT/MTF/RLE -- the baseline
each stage is measured against.  Corpora are experiment 056's, regenerated
identically.)

What the table says:

- **repeated motif / english-like**: the BWT is the whole game -- 2378 and
  1995 bytes collapse to 621 and 684, because sorting rotations groups equal
  contexts and MTF turns each group into low indices.  The zero-run stage
  then takes the motif 621 -> 153: after a BWT, long zero runs are exactly
  what "many equal contexts" looks like.  bz2 still wins (137/216) because it
  uses several Huffman tables per block and a tighter header, not because
  its core idea is different.
- **skewed iid**: every stage *hurts* (2099 -> 2434 -> 2553).  MTF is not
  entropy-preserving; it is a bet that symbols recur locally, and a
  memoryless source has no locality to exploit.  The Huffman code then pays
  for a longer, heavier-tailed alphabet.  A pipeline is only as good as the
  structure its front-end can expose.
- **uniform**: everything expands; ours by ~280 bytes of header and the
  Huffman table over a nearly flat alphabet.  Incompressible input is where
  a format's overhead shows, and bz2's block overhead is larger still.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```

37 tests.

## The contracts the tests hold

- **Suffix array vs. naive oracle**: equal to `sorted(range(n), key=suffix)`
  on random strings over 2-, 3- and 256-symbol alphabets; a permutation whose
  suffixes are strictly increasing; all-equal strings give the reverse index
  order; empty is empty.
- **BWT vs. rotation oracle**: the suffix-array construction equals the
  textbook "sort the rotations, take the last column" definition, including
  the primary index, on random strings.  The last column is a permutation of
  the shifted input with exactly one sentinel, and `last[primary]` is it.
- **Inverse BWT, exhaustively**: every binary string up to length 12 (8190
  strings) and every ternary string up to length 6 round trips, plus random
  strings up to length 150 over 1..256 symbols.  The LF mapping is one cycle
  over all rows.  A stream without a sentinel is rejected.
- **MTF**: round trips for table sizes 1, 2, 5, 257; outputs stay in range;
  an immediate repeat encodes as 0 (and only an immediate repeat).
- **Huffman**: lengths satisfy Kraft equality *exactly* (checked with
  `Fraction`) and the code is prefix-free; encode/decode round trips; the
  decoder reconstructs the same codes from lengths alone (insertion order of
  the dict is irrelevant); a single-symbol alphabet gets length 1.
- **Length table**: sparse-pair and dense modes both round trip (including
  symbol 256, which does not fit in a byte), and the shorter mode is chosen.
- **Zero-run RLE**: round trips including 255/256/300-long runs (split at
  255), never emits a lone zero, rejects a dangling marker and a zero count.
- **Pipeline**: both the RLE and no-RLE streams round trip on edge cases
  (empty, one byte, all byte values, long runs of `\x00` and `\xff`), 120
  random inputs, and all four corpora; BWT+MTF beats plain Huffman on the
  repetitive corpora; RLE never makes a concentrated stream bigger; uniform
  noise expands by at most a fixed header budget.

## Limits, documented not hidden

- One Huffman table per stream.  bz2 selects several per block and switches
  between them -- that, plus a smarter header, is most of its remaining edge.
- The suffix array is O(n log^2 n) with Python's sort; fine at these sizes,
  not a linear-time SA-IS.
- The header is `length(4) + primary(4) + rle flag(1) + symbol count(4) +
  length table`, ~10-290 bytes; on small inputs that dominates.
- No checksum and no block format: a corrupted stream is detected only when
  it fails to decode (the length check catches some, not all).
- The sentinel costs one extra symbol per stream -- the price of the clean
  inverse.

Dependency-free (stdlib only).
