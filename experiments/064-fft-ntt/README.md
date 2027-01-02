# 064 -- FFT vs NTT: polynomial multiplication three ways

Multiply integer polynomials (convolve integer sequences) with the schoolbook
product as the oracle, and two fast transforms that share one butterfly
network:

- **naive_mul** -- O(n^2), exact: the oracle everything is held to.
- **fft_mul** -- iterative radix-2 Cooley-Tukey over complex doubles, then
  round to the nearest integer. Fast, and trustworthy only up to a point.
- **ntt_mul** -- the same butterflies over Z/pZ for an NTT-friendly prime
  p = c * 2^k + 1 with primitive root g. Exact, but only modulo p.
- **crt_mul** -- three NTTs under 998244353, 167772161 and 469762049,
  recombined by the Chinese remainder theorem into the exact *signed* product
  while every coefficient stays under p1 p2 p3 / 2 (about 2^85). It refuses,
  with `OverflowError`, inputs whose magnitude bound says it might not.
- **bigint_mul** -- big-integer multiplication as limb convolution plus carry
  propagation, checked against Python's own `int` multiply.

The question from NEXT.md: *where does the FFT stop being trustworthy, and
how far does the NTT carry exactness before the modulus wraps?*

## What is checked

- The FFT against the O(n^2) DFT straight from the definition, round trips
  to 1e-9 up to length 1024, linearity, Parseval's identity, the impulse and
  constant transforms, and the shift theorem.
- The NTT against its definition under all three primes, exact round trips,
  and the primes themselves: primality, 2-adicity >= 23, `g` a primitive root
  (`g^((p-1)/q) != 1` for every prime `q | p-1`), roots of unity of order
  exactly `n`. A single NTT is shown to wrap: `(p-1 + x) * 2` comes back as
  `p-2` in the constant term.
- CRT reconstruction of 200 random residues across the full 2^85 range,
  `crt_mul` against naive on signed 31-bit coefficients and at the edge
  (2^40 coefficients, products near 2^84).
- `bigint_mul` against Python ints for random signed operands up to 3000 bits.

35 tests, about 3 seconds.

## What was found

```
FFT rounding distance, random coefficients < 2^bits (3 trials each):
  bits             n=64           n=256          n=1024          n=4096
     8          2.3e-10         9.3e-10         4.7e-09         3.0e-08
    12          6.0e-08         2.4e-07         1.2e-06         6.7e-06
    16          1.1e-05         6.1e-05         3.7e-04         2.4e-03
    18          2.4e-04         9.8e-04         6.8e-03         3.9e-02
    20          3.9e-03         2.3e-02         1.2e-01 5.0e-01 (3 bad)
    22          6.2e-02         3.8e-01 5.0e-01 (3 bad) 5.0e-01 (3 bad)
    24  5.0e-01 (3 bad) 5.0e-01 (3 bad) 0.0e+00 (3 bad) 0.0e+00 (3 bad)

first coefficient width at which fft_mul gives a wrong product:
  n=   64: 24 bits (product coefficients up to ~2^54)
  n=  256: 23 bits (product coefficients up to ~2^54)
  n= 1024: 21 bits (product coefficients up to ~2^52)
  n= 4096: 20 bits (product coefficients up to ~2^52)

all-maximal coefficients (worst case for magnitude), n=1024:
  16 bits: rounding distance 1.5e-03, correct
  18 bits: rounding distance 2.3e-02, correct
  19 bits: rounding distance 1.2e-01, correct
  20 bits: rounding distance 3.1e-01, correct
  21 bits: rounding distance 5.0e-01, WRONG

the self-check: is a small rounding distance enough to trust?
  300 random products (n 16..1024, 14..28 bits): 165 trusted, 0 of those wrong
  wrong answers with rounding distance < 0.25 (distance check alone): 90

big integers: 19999-bit x 20000-bit via base-10^4 limbs and CRT-NTT: matches Python int: True
  same limbs via complex FFT: matches: True
  base 2^24 limbs via complex FFT: matches: False
```

1. **The error is smooth and predictable until it is not.** The rounding
   distance grows about 16x for every 2 extra coefficient bits (it tracks
   the product magnitude B^2), and 5-6x for every 4x in length. Then it hits
   0.5 and the answers are simply wrong.
2. **The failure line sits just under 2^53, and longer transforms fail
   earlier.** At n = 64 the FFT holds until products reach about 2^54 (the
   mantissa itself runs out); at n = 4096 it fails around 2^52, because the
   error accumulated over 12 butterfly levels eats the last bits first.
3. **The rounding distance alone is a liar.** Past 2^53 every double *is* an
   integer, so a badly wrong product reports a rounding distance of exactly
   `0.0` (the 24-bit row at n >= 1024). In the 300-product battery, 90 wrong
   answers had a distance below 0.25. The self-check this experiment keeps
   (`fft_trustworthy`) needs both: distance < 0.25 **and** the magnitude
   bound `min(len) * max|a| * max|b|` below 2^52. With both, 165 of 300
   results were trusted and none of them was wrong -- an empirical result
   over this battery, not a proof; the honest proof is to use `crt_mul`.
4. **The NTT never wobbles, it wraps.** Each prime is exact up to p ~ 2^30;
   three of them carry exactness to 2^85, which covers 31-bit coefficients
   at any length this code can reach. Past that, `crt_mul` refuses instead
   of guessing.
5. **For big integers the limb size is the whole story.** 20000-bit
   operands in base 10^4 limbs multiply correctly through either transform;
   in base 2^24 limbs the FFT result is wrong (products ~2^58) and
   `fft_mul_checked` raises rather than return it, while CRT stays exact.

## Limits

Pure Python, so nothing here is fast: the point is the error behaviour, not
the speed. Only radix-2 lengths, no real-input packing or split-limb tricks
(the usual fixes that buy the FFT back a few bits), and the trust rule's
threshold is measured, not derived from a rigorous error bound.

## Later corrections (2027-01-02, from 079)

Finding 3 says of `fft_trustworthy` that none of the trusted results was wrong,
"an empirical result over this battery, not a proof". It is in fact not safe:
079 found short products just under the 2^52 magnitude limit that are wrong and
still pass, and so does `fft_mul_checked`. The battery's shortest length was 16
and it never aimed at that limit. Its numbers stand. Use one of 079's rules
instead.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```
