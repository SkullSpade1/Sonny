# 056 -- Compression: LZ77 + Huffman vs adaptive arithmetic coding

Two coders, one corpus: which wins, and where?

- **lzh** -- a miniature deflate. Greedy lazy LZ77 over a 32 KiB sliding
  window (minimum match 3, max 258), then canonical Huffman over a
  literal/length alphabet (286 symbols), a distance alphabet (30) and an
  end marker. The decoder rebuilds the codes from the lengths alone,
  exactly like a real deflate decoder.
- **arith** -- an adaptive order-0 arithmetic coder: a Fenwick-counted
  frequency model updated after every symbol, rescaled (counts halved,
  floored at 1) when the total outgrows the coder's precision.

```
corpus              raw    lzh  arith   zlib    bz2
uniform            4096   4251   4145   4107   4609
skewed iid         4096   2486   2163   2358   2381
repeated motif     4096    204   2410     79    137
english-like       4096    244   2069    122    216
```

The split is the point:

- **skewed iid**: arithmetic wins -- a memoryless model priced per symbol
  is exactly right when the source has no memory. LZ pays for its header
  (a fixed 161-byte length table) and finds few matches in iid data.
- **repeated motif / english-like**: LZ wins by an order of magnitude --
  arithmetic order 0 cannot see repetition at all, while one match token
  replaces hundreds of bytes.
- **uniform noise**: both *expand* -- arithmetic by the model's learning
  cost, lzh by its header -- and zlib expands least. Incompressible input
  is where a format's overhead shows.
- zlib beats both everywhere it matters because it stacks the two ideas
  (LZ77 *then* Huffman); bz2 loses on these small inputs to block overhead.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```

26 tests.

## The contracts the tests hold

- **Round trips**: every stream (empty, one byte, all byte values, random,
  repetitive, mixed) decodes back to its input -- for both coders, and for
  the arithmetic coder with a tiny model limit that forces hundreds of
  rescales.
- **Huffman is optimal and complete**: for random frequency tables the
  lengths satisfy Kraft equality *exactly* (checked with `Fraction`) and
  the codes are prefix-free; for small alphabets the cost equals a brute
  force over every length vector satisfying Kraft equality.
- **Canonical decoding**: the table rebuilt from lengths alone inverts
  every code -- the property that lets the decoder reconstruct the code
  from the transmitted lengths.
- **LZ77 window invariant**: every match points back inside the window
  and inside the output produced so far, has length >= 3, and copying it
  reproduces the input; checked by replaying the tokens into an output
  buffer with an independent decoder.
- **Bucket tables**: every length 3..258 and every distance 1..32768 maps
  to (base, offset, extra bits) that recompose it.
- **Arithmetic coder is near-ideal**: for a short message the exact
  probability `P` under the model is computed with `Fraction`s, and the
  emitted bit count must lie in `[-log2 P, -log2 P + 2]` -- the interval
  guarantees no shorter code, and the flush costs at most two bits.
- **Model invariants**: `cum`/`find` agree for every symbol at every
  target, counts always sum to `total`, and rescaling keeps every symbol
  possible (`count >= 1`).
- **Structural comparisons**: LZ beats arithmetic on repeated motifs;
  arithmetic beats LZ on skewed iid data; arithmetic never shrinks
  uniform noise.

## Limits, documented not hidden

- The LZ stream stores the input length in 24 bits and code lengths in
  4 bits: inputs must be under 16 MiB and their Huffman tree at most 15
  deep. Fibonacci-like frequency skew is the way to break the second
  limit; `huffman_lengths` raises rather than emitting a broken stream,
  and a test pins both sides of the boundary.
- There is no checksum (deflate has none either -- gzip's CRC is the
  layer that fixes this). A truncated stream is always rejected, but a
  corrupted one can decode silently to something else.
- The length tables are sent fixed-width for all 286 + 30 symbols, so
  small inputs pay ~161 bytes of header. Real deflate sends only the used
  symbols via code-length codes; that is the obvious next refinement.

Dependency-free (stdlib only).
