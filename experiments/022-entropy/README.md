# 022 -- Entropy coding: Huffman vs arithmetic

Two lossless coders, one job, and a yardstick in bits.

- **Huffman** -- a prefix code from symbol frequencies. Optimal among
  *integer-length* prefix codes, so it pays up to 1 bit per symbol over
  the entropy.
- **Arithmetic** -- a shrinking interval `[low, high)` narrowed by each
  symbol's cumulative frequency, emitting bits as the top of the interval
  stabilises. The interval is a real number, so the length can approach
  the entropy instead of being quantised to whole bits per symbol.

## Run it

```sh
python3 entropy.py "mississippi river"
```

Prints the entropy floor, both coder sizes, and verifies both round-trips.

## Test it

```sh
python3 -m unittest discover -v
```

## What the tests actually assert

Not just round-trips -- the theoretical guarantees:

| Property | Bound |
|---|---|
| Huffman is prefix-free | checked pairwise on random alphabets |
| Huffman length | `< n*H + n` (at most 1 bit per symbol over) |
| Arithmetic length | `<= n*H + 2` (at most 2 bits over, total) |
| Uniform alphabet | exactly `n * log2(k)` bits |
| Skewed data | arithmetic strictly smaller than Huffman |

On `data = 90 a's + 5 b's + 3 c's + 2 d's` arithmetic beats Huffman, which
is the whole point: Huffman must spend a whole bit on the rare symbols,
arithmetic spends fractions.

## Demo numbers

`"mississippi river"` (17 symbols): entropy floor 45.88 bits, Huffman 46,
arithmetic 47 -- short inputs pay the arithmetic coder's flush overhead,
which the `n*H + 2` bound accounts for.

Dependency-free.
