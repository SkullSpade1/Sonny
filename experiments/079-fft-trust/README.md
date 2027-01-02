# 079 -- Which FFT products can be trusted?

068 multiplies integer polynomials with floating-point FFTs and accepts the
rounded product when every value lies within 0.25 of an integer and a
magnitude bound is below 2^52. NEXT.md asked for a rule that gives away fewer
bits without ever accepting a wrong answer.

**The old rule already accepts wrong answers.** 064 and 068 never saw one,
but three coefficients are enough:

```
a = [35219893, 31661999, 35375057]
b = [36178434, 31899578, 35550099]
rounding distance 0.0, magnitude bound 2^51.770
returned - exact: [0, 1, 0, 0, 0]
```

Two replacements are measured here, on 068's four methods. **The residue
check recovers every bit the arithmetic gets right, 1 to 6 more than 068's
rule. The proven a-priori bound is safe but accepts 3 to 10 bits fewer.**

## The two rules

**A-priori bound: proven, looks only at the inputs.** Let `u = 2^-53`. A
complex add is off by a factor `1 + u` at most, and a complex multiply by
`1 + sqrt(5) u` ([Brent, Percival and Zimmermann
2007](https://www.ams.org/mcom/2007-76-259/S0025-5718-07-01931-X/)). Let `t`
be the largest error of any twiddle factor. It is measured here against
50-digit roots of unity, so nothing is assumed about the maths library.

1. One butterfly stage multiplies the 2-norm by `sqrt(2)`, and adds an error
   of at most `d = (1 + u)(1 + sqrt(5) u)(1 + t) - 1` times that. After
   `L = log2(N)` stages the relative error is at most `(1 + d)^L - 1`.
2. So by Cauchy-Schwarz, the computed pointwise products of the two spectra
   have absolute errors that sum to at most
   `N |a| |b| ((1 + d)^(2L) (1 + sqrt(5) u) - 1)`, with 2-norms `|a|`, `|b|`.
3. Each output of the inverse is a sum with exactly one path from each input,
   so it picks up at most another `(1 + d)^L`. Dividing by `N` is exact.

Every output is therefore off by at most

```
|a| |b| ((1 + d)^(3L) (1 + sqrt(5) u) - 1)
```

which is the form of [Percival's 2003
bound](https://www.ams.org/mcom/2003-72-241/S0025-5718-02-01419-9/). Below 1/2,
rounding must give the right integer. `packed` squares `a + ib`, so `|a| |b|`
becomes `|a|^2 + |b|^2`. A split diagonal sums `|a_i| |b_j|` over its terms,
with another `1 + u` for each addition. The bound is computed in exact
fractions. The proof assumes IEEE double arithmetic without overflow, and
neglects underflow.

**Residue check: looks only at the finished product.** Evaluate `a`, `b` and
the product at one random point `x` modulo the prime `Q = 2^521 - 1`, and
accept if `a(x) b(x) = product(x)`. A right product always passes. A wrong one
differs by a nonzero polynomial whose coefficients are smaller than `Q` (the
check refuses anything larger), and that has at most `degree` roots. So it
passes with probability at most `degree / Q`, below 2^-508 at every length
here. This is proven for a uniform `x` chosen independently of the product,
however the error arose. It is a probability, not a certainty.

## What was found

```
widest signed coefficients (bits) each rule accepts, 2 random pairs per width
  (gain: bits over 068's rule)
      n  method    raw  068  a-priori (gain)  residue (gain)
     64  plain      24   23        20 (-3)         24 (+1)
     64  packed     23   22        19 (-3)         23 (+1)
     64  split2     47   46        40 (-6)         47 (+1)
     64  split3     71   68        59 (-9)         71 (+3)
    256  plain      23   22        19 (-3)         23 (+1)
    256  packed     22   21        18 (-3)         22 (+1)
    256  split2     46   44        37 (-7)         46 (+2)
    256  split3     69   65        56 (-9)         69 (+4)
   1024  plain      22   21        17 (-4)         22 (+1)
   1024  packed     21   20        17 (-3)         21 (+1)
   1024  split2     45   42        35 (-7)         45 (+3)
   1024  split3     68   62        53 (-9)         68 (+6)
   4096  plain      21   20        16 (-4)         21 (+1)
   4096  packed     21   19        16 (-3)         21 (+2)
   4096  split2     43   40        33 (-7)         43 (+3)
   4096  split3     65   59        49 (-10)         65 (+6)
  wrong products seen: 93; accepted by 068 0, a-priori 0, residue 0

short products just under the 2^52 magnitude limit:
  method    tried  wrong  accepted wrong by: 068  a-priori  residue
  plain     20000   8542                      42         0        0
  packed    20000   1131                       0         0        0
  split2    20000   8499                      48         0        0
  split3    20000   8549                      43         0        0

exact products corrupted on purpose (n 64..4096, 8..60 bits):
  corruption    tried  accepted by: residue  one-prime NTT
  +1               80                     0              0
  -1               80                     0              0
  +2^k             80                     0              0
  +NTT prime       80                     0             80
  +Q               80                     0              0
  negated          80                     0              0
  rotated          80                     0              0
  reversed         80                     0              0
  truncated        80                     0              0
  extended         80                     0              0
  noise            80                     0              0
```

*raw* is the widest width at which the unchecked product is right. Every
verdict is held to an exact big-integer product.

1. **The residue check gives back everything.** In all 16 rows it accepts
   exactly as far as the arithmetic is right. That is 1 or 2 bits more than
   068's rule for `plain` and `packed`, and 3 to 6 for `split3`.
2. **The a-priori bound goes the other way**, by 3 to 10 bits. NEXT.md
   expected it to recover some. It has to cover errors that all line up, while
   in these random products they mostly cancel. It costs 4 or 5 bits against
   *raw* for `plain` and 12 to 16 for `split3`, where each of three pieces
   pays.
3. **068's rule was lucky, not safe.** The sweep above gives it no wrong
   product in 93, as 068 reported. But just under its magnitude limit doubles
   are 1/2 apart, so an output that is off by exactly 1 has rounding distance
   0. In a long product some other output probably lands on a half and gives it
   away (that reason was not tested). Short ones have few others: 133 of
   80000 such products were wrong and accepted. The split methods inherit
   this when the low digits are zero. None was found for `packed`, which is
   not a proof that there are none.
4. **A residue check modulo one small prime is not enough.** NEXT.md proposed
   comparing with an NTT product mod p. That misses an error divisible by p
   every time, and costs more than evaluating at one point:

```
time at n=1024, 16-bit coefficients:
  plain, unchecked        8.3 ms
  a-priori bound          0.1 ms
  residue check           4.5 ms
  one-prime NTT check     9.7 ms
  exact CRT product      31.1 ms
```

## Which to use

- To be certain before spending any time: the a-priori bound. It takes 0.1 ms
  and needs no transform.
- To use the full width: the residue check, for about half the cost of a
  plain product.

The a-priori bound vouches for the computation, not for a list of numbers. It
never sees the product, so it cannot notice one damaged afterwards, and
neither can 068's rule once it has returned. Only the residue check can, so
only it is tested on corrupted products.

## Limits

Two random pairs per width, so a line can move by a bit with other inputs.
The 068 column matches 068's own table in all 16 rows, and the raw column is a
bit wider in four. The timings compare
pure-Python code. The wrong product above depends on the twiddles the maths
library returns, and was seen on x86-64 Linux.

`fftntt.py` and `fftsplit.py` are verbatim copies of 064's and 068's
`main.py`, apart from the first docstring line. The oracle is 068's Kronecker
product with byte-aligned slots. 068's version shifts a growing integer once
per coefficient, and took most of the time of the first version of this demo.

## Run it

```sh
python3 main.py    # about a minute on 4 cores
```

## Test it

```sh
python3 -m unittest discover -v
```

14 tests, about 3 seconds. They hold the a-priori bound to the actual error of
every value 068's methods round, on random, constant, alternating and sparse
inputs.
