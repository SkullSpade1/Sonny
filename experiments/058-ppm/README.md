# 058 -- Context modelling: PPM vs order-0 arithmetic coding

056 split compression into "model" and "match finder" and found LZ winning
on structured data. This experiment isolates the model half: one
arithmetic coder, two models, the same corpora.

- **ord0** -- adaptive Laplace counts over the alphabet (the 056 baseline).
- **ppm** -- prediction by partial matching: try the longest context first,
  escape to a shorter one when the symbol has never been seen there,
  fall back to uniform at order -1.

```
corpus              raw   ord0   ppm1   ppm2   ppm3   zlib
uniform            4096   4145   4605   4621   4621   4107
skewed iid         4096   1160   1040   1072   1111   1330
repeated motif     4096   2414    549    103    104     79
english-like       4096   2264   1290    570    608    981
markov-2           4096    946    274     14     14     31
```

Sizes in bytes, each stream including its own header (4 bytes for the
arithmetic streams). `zlib` is stdlib deflate as a reference point, not a
competitor: it stacks an LZ match finder on top of a Huffman coder.

## What the numbers say

- **Context is where the compression is.** On English-like text PPM-2
  beats order-0 by 4x and zlib by 1.7x; on a Markov-2 source it beats
  order-0 by 68x. Order-0 sees only symbol frequencies; PPM sees what
  came before.
- **LZ keeps its home turf.** On the repeated motif zlib wins (79 vs
  103): a match token can copy a whole motif, while PPM's contexts only
  reach two symbols back.
- **Higher order is not free.** PPM-3 is *worse* than PPM-2 on
  English-like text (608 vs 570): order-3 contexts are sparse, so most
  of their probability mass is escape, and escaping costs bits.
- **Uniform noise: everything expands.** PPM pays for every new context
  that never repeats (4605 vs order-0's 4145). A model with nothing to
  learn is pure overhead.
- **Odd but honest**: even on iid data PPM-1 beats order-0 (1040 vs
  1160). The escape mechanism acts like a smoothing prior: it never
  commits fully to a context's empirical counts.

## The PPM subset, exactly specified

Escape method C (escape frequency = number of distinct symbols in the
context), full update (every context of the new symbol is incremented),
exclusion (a symbol already seen in a higher context is removed from
every lower one), no update exclusion, order -1 uniform over the symbols
not excluded. Real PPM variants add: update exclusion, SEE, PPM* with
deterministic contexts of unbounded length, and different escape
estimators (A, B, D, X). This one is small enough to hold to exact
probabilities.

One corner is documented rather than hidden: when every alphabet symbol
has already been seen in a higher context, the escape mass at order -1
has nowhere to land. A legal message never escapes there (its symbol
would have been coded above), so it costs nothing -- but the model is
only sub-normalized by exactly that dead mass, and the test asserts the
exact identity `sum(p) + escape_mass == 1` in that state.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```

30 tests.

## The contracts the tests hold

- **Round trips**: empty, one symbol, every byte value, repetitive,
  long random; alphabets of 1..6 symbols and 256 bytes; PPM orders 0..3;
  models forced to rescale hundreds of times (`max_total=16`).
- **Two engines, one probability**: `PPMModel.probability` is compared
  as an exact `Fraction` against an independent naive model that
  rescans the history with plain dicts, for every symbol at every step
  of random messages. Same for the per-context intervals the coder uses.
- **The code is near-ideal**: the exact message probability `P` is
  accumulated with `Fraction`s and the emitted bit count `L` must satisfy
  `P * 2^L <= 4` -- at most two bits over the information content.
- **The bits land in the exact interval**: a Fraction-based reference
  encoder computes `[low, high)`; the emitted bit string, read as a
  binary fraction, must satisfy `low <= bits < high`.
- **Model invariants**: per-context tables have `escape == |distinct|`,
  entries in alphabet order, and `total == sum(entries) + escape`;
  counts equal the naive scan; probabilities sum to one (with the dead
  escape accounted for); a context-less escape is free (`[0, 1)` of 1).
- **Structural claims**: PPM-2 beats PPM-1 beats order-0 on a Markov-2
  source with a wide margin; PPM-2 halves PPM-1 on English-like text;
  order-0 never shrinks uniform noise; PPM beats order-0 on a repeated
  motif.

## Limits, documented not hidden

- The stream is a 4-byte length header plus arithmetic bits: no
  checksum, so a corrupted stream can decode silently to something else
  (truncated streams are rejected by the length header only).
- 32-bit arithmetic registers, and counts are rescaled at 2^15. Inputs
  up to 2^32-1 symbols by the header; memory grows with distinct contexts
  (one dict entry per distinct context-symbol pair).
- No exclusion of the escape symbol itself and no SSE/SEE: a production
  PPM (PPMd) would compress these corpora noticeably better.
- Per symbol the coder walks each context's entry list; this is a clear
  implementation, not a fast one.

Dependency-free (stdlib only).
