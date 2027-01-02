# 068 -- Buying the FFT's bits back: packing and split limbs

064 found that a complex-double FFT multiplies integer polynomials correctly
only while product coefficients stay below roughly 2^52, and less for long
inputs. This experiment tries the two standard repairs and measures exactly
where each one breaks:

| method | transforms | idea |
|---|---|---|
| `plain` | 3 | 064's `fft_mul`: FFT a, FFT b, multiply, invert |
| `packed` | 2 | one FFT of `a + i b`. Squaring the spectrum puts `2ab` in the imaginary part, since `(a + ib)^2 = a^2 - b^2 + 2iab` |
| `split2` | 7 | cut each coefficient into balanced digits `hi * 2^s + lo`, transform the 4 halves, invert the 3 diagonals `hh`, `hl + lh`, `ll`, and recombine with exact shifts |
| `split3` | 11 | the same with three digits: 6 forward transforms, 5 diagonals |

Every method applies 064's two-part trust rule to every transform it rounds:
the rounding distance must be below 0.25 and the magnitude bound below 2^52.
Each method raises `UntrustedResult` rather than return a product it cannot
vouch for. `fftntt.py` is a verbatim copy of 064's `main.py`.

The exact oracle is new. 064's three-prime CRT product only reaches about
2^85, and split limbs outrun that. So `kronecker_mul` packs each polynomial
into one big integer, `a(2^k)` with a slot width that no product coefficient
can overflow. Python's own integer multiply does the work, and balanced
digits are unpacked. It is checked against the schoolbook product and the
CRT product, and beyond the CRT range.

## What is checked

- Kronecker against naive and CRT, including widths past CRT's range.
- Balanced digit splitting round-trips, and every non-top digit lies in
  `[-2^(s-1), 2^(s-1))`.
- All four methods agree with naive on moderate inputs.
- **No method ever returns a wrong product.** A width sweep straddling every
  failure line shows each method either right or refusing, never wrong.
- The failure-line ordering: packed <= plain < split2 < split3, and the
  trust rule never accepts more than the raw arithmetic gets right.

11 tests, about 1 second. The full demo (`python3 main.py`) steps every
width at four lengths and takes about 5 minutes.

## What was found

```
one product, n=256, signed 24-bit coefficients (plain fails here):
  plain   transforms=3  max rounding distance 5.00e-01  correct=False  checked: refused
  packed  transforms=2  max rounding distance 5.00e-01  correct=False  checked: refused
  split2  transforms=7  max rounding distance 8.94e-08  correct=True  checked: ok
  split3  transforms=11  max rounding distance 3.49e-10  correct=True  checked: ok

failure lines: widest signed coefficient width (bits) that is
  raw-correct / accepted by the trust rule, 2 random pairs per width
      n          plain        packed        split2        split3
     64        23 / 23       23 / 22       47 / 46       71 / 68
    256        23 / 22       22 / 21       46 / 44       68 / 65
   1024        22 / 21       21 / 20       45 / 42       68 / 62
   4096        21 / 20       20 / 19       43 / 40       65 / 59
  returned-but-wrong products across all of the above: 0
  (oracle: Kronecker substitution through Python big ints, exact at any width)

cost: transforms per product and wall time at n=1024, 16-bit:
  plain    3 transforms      9.4 ms
  packed   2 transforms      6.4 ms
  split2   7 transforms     23.1 ms
  split3  11 transforms     37.0 ms
  crt     ~9 NTTs           36.1 ms  (exact)
```

1. **Each extra piece buys about 22 bits.** At n = 4096, coefficients can
   be 21 bits wide with `plain`, 43 with `split2` and 65 with `split3`. Every
   piece gets the same ~21-bit budget that `plain` has, because each diagonal
   is an ordinary FFT product of narrower numbers. Length costs about a bit
   per 4x, the same slope 064 measured.
2. **Packing costs about one bit.** `packed` saves a third of the transforms
   but loses 0-1 bits. The rounded value is `2ab`, twice the answer, and the
   real part's `a^2 - b^2` shares every butterfly.
3. **The trust rule is conservative and was never fooled.** Across every
   width and length above, no method returned a wrong product. Its price is
   0-6 bits of headroom: it sums worst-case bounds over a diagonal's terms,
   which is loose for `split3` at n = 4096 (65 raw vs 59 accepted).
4. **In pure Python, past two pieces the exact method is just as fast.**
   `split3` costs 11 transforms, about the same time as the three-prime NTT,
   which is exact with no rounding to doubt. Splitting pays off where
   floating-point FFTs are much faster than modular arithmetic, as in
   compiled code. That is a judgement about this setup, not a benchmark of
   production libraries.

## Limits

Pure Python, so the timings compare methods with each other and nothing
else. Two random pairs per width, so a failure line can sit a bit lower on
an unlucky input; the trust rule, not the table, is what guarantees
correctness. No Karatsuba-style 3-product split for `split2`, no real-to-
complex half-length transforms, and no error-free (double-double)
arithmetic.

## Later corrections (2027-01-02, from 079)

Finding 3 says the trust rule "was never fooled", and the limits say that it
"is what guarantees correctness". It does not guarantee it. 079 found short
products just under the 2^52 magnitude limit where `plain`, `split2` and
`split3` return a wrong coefficient and the rule accepts it, for example
`[35219893, 31661999, 35375057] * [36178434, 31899578, 35550099]`. The sweep
here used only random products of length 64 and up, and its numbers stand. The
code is unchanged, because 079 measures against it. Use one of 079's rules
instead.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```
