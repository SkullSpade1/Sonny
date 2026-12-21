# 067 -- Where invariant candidates come from: fixed, mined, guessed

066's Houdini was sound and optimal for its pool, and its one failure was a
missing template. This experiment keeps Houdini as the pruner and 065's
fixpoint as the referee, and changes only **where the candidates come from**:

- **fixed**: 066's generic pool of bounds, orderings, sums, products and
  `x == y*z + w` (15-118 atoms).
- **mined**: read off the program text, the way a person derives an
  invariant by hand:
  - the postcondition's conjuncts;
  - the postcondition with an input replaced by a loop variable (Gries's
    "replace a constant by a variable");
  - the loop guard relaxed (`i < n` becomes `i <= n`);
  - equalities and bounds from initialisation;
  - the direction each counter moves;
  - the precondition's own atoms.

  That is 6-17 atoms, each tagged with the rule that produced it.
- **guessed**: Daikon-style. Run the program from sample states and record
  the loop-head states. Keep every relation in a grammar (up to three
  weighted monomials, `c1*m1 + c2*m2 + c3*m3 == k`, products of two
  variables included), plus bounds and orderings, that holds on every
  sample. A guess is not a proof; Houdini throws out the ones the loop does
  not preserve.

Benchmarks: 066's five (`mult`, `countdown`, `lockstep`, `divide`,
`triangle`) plus `squares`, `twice` and `sumdown`. Everything runs on 3-bit
wrapping machine words, exhaustively. `hoare.py` and `houdini.py` are
verbatim copies of 065's and 066's `main.py`. 067 replaces one method,
`LoopProblem.preimage`, with a faster equivalent that is tested against the
original.

## What is checked

- The speed shortcuts against the slow versions: grammar masks against
  formula masks, the fast preimage against 066's, and the entry filter.
  Houdini's result with and without the filter is identical.
- Mined pools contain the textbook invariants (`r == i*m`, `s == i*i`,
  `2s == i(i+1)`), prove seven of the eight benchmarks, and stay under 20
  atoms.
- Every guess holds on every sample, samples are reachable loop-head states,
  and more runs mean fewer wrong guesses.
- No source ever proves an invalid triple, across whole precondition
  families.

14 tests, about 4 seconds. The demo (`python3 main.py`) takes about a
minute, mostly spent on guessing.

## What was found

```
the mined pool, and what Houdini keeps of it, per benchmark:
  mult: 13 candidates, kept 4, proved {n >= 0}: True
      (r == (i * m))    [post[n:=i]]
      (i <= n)    [guard]
      (0 <= i)    [init]
      (0 <= n)    [pre]
  countdown: 6 candidates, kept 3, proved {n >= 0}: True
      (0 <= i)    [guard]
      (i <= n)    [init]
      (0 <= n)    [pre]
  lockstep: 8 candidates, kept 3, proved {true}: True
      (i == j)    [post]
      (0 <= i)    [init]
      (0 <= j)    [init]
  divide: 16 candidates, kept 4, proved {d >= 1}: True
      (((q * d) + r) == x)    [post]
      (0 <= q)    [init]
      (r <= x)    [init]
      (1 <= d)    [pre]
  triangle: 11 candidates, kept 4, proved {n >= 0}: True
      ((s + s) == (i * (i + 1)))    [post[n:=i]]
      (i <= n)    [guard]
      (0 <= i)    [init]
      (0 <= n)    [pre]
  squares: 11 candidates, kept 4, proved {n >= 0}: True
      (s == (i * i))    [post[n:=i]]
      (i <= n)    [guard]
      (0 <= i)    [init]
      (0 <= n)    [pre]
  twice: 11 candidates, kept 4, proved {n >= 0}: True
      (j == (i + i))    [post[n:=i]]
      (i <= n)    [guard]
      (0 <= i)    [init]
      (0 <= n)    [pre]
  sumdown: 11 candidates, kept 3, proved {n >= 0}: False
      (0 <= i)    [guard]
      (i <= n)    [init]
      (0 <= n)    [pre]

completeness over each benchmark's precondition family, contradictions removed (valid triples proved):
  bench       pres  valid        fixed        mined      guessed  union
  mult          90     50    50 ( 118)    50 (  14)    50 (2434)     50
  countdown     21     14    14 (  15)    14 (   7)    14 ( 116)     14
  lockstep      21     21    21 (  45)    21 (  10)    21 (1181)     21
  divide        90     90    90 ( 118)    90 (  17)    90 ( 626)     90
  triangle      21     14    11 (  45)    14 (  12)    14 (1123)     14
  squares       21     14    14 (  45)    14 (  12)    14 (1125)     14
  twice         21     14    14 (  45)    14 (  12)    14 (1132)     14
  sumdown       21     14    11 (  45)     5 (  12)    11 ( 878)     11
  total               231          225          222          228    228
  (pool sizes in parentheses; guessed uses 8 sampled runs per precondition; unsound proofs across all four: 0)
  time: fixed 2.8s, mined 2.0s, guessed 37.1s

how many sampled runs does guessing need? (benchmark precondition, 20 seeds each)
  bench              runs=1        runs=2        runs=3        runs=4        runs=8
  mult         20/20 (1416)  20/20 ( 447)  20/20 (  97)  20/20 (  80)  20/20 (   1)
  triangle     20/20 ( 424)  20/20 (  93)  20/20 (  84)  20/20 (  10)  20/20 (   0)
  squares      20/20 ( 432)  20/20 (  98)  20/20 (  85)  20/20 (  13)  20/20 (   0)
  divide       20/20 ( 515)  20/20 ( 405)  20/20 ( 327)  20/20 ( 211)  20/20 (  54)
  (proved out of 20; mean guesses Houdini had to drop)

sumdown is beyond all three: its invariant is s + s + i * (i + 1) == n * (n + 1)
  mined pool + that one atom: proved True
  fixed pool + that one atom: proved True
  in monomials it is 2s + i*i + i - n*n - n == 0: five terms, and the guessing grammar stops at three
```

1. **Mining is the cheapest way to the hard invariants.** With a mean of 12
   atoms, against fixed's 45-118 and guessing's hundreds to thousands, the
   program-derived pool proves the general claim on every benchmark except
   `sumdown`. That includes `triangle`, which 066's fixed pool could not do.
   The rule doing the work is always the same: substitute the loop counter
   for the input in the postcondition (`r == n*m` becomes `r == i*m`,
   `s == n*n` becomes `s == i*i`).
2. **Mining is narrow.** On `sumdown` with `n` pinned to 1, a *linear*
   invariant (`n == s + i`) suffices, and the generic pool has it. The mined
   pool aims at the general claim and doesn't, so it proves 5 of 14 there
   against fixed's 11. Each source misses what the others catch. Over all
   eight families, fixed proves 225, mined 222 and guessed 228 of 231 valid
   triples.
3. **Guessing never lost the invariant; sampling only bought speed.** A true
   invariant holds on *every* sample, so it always survives guessing as long
   as the grammar can express it. In this setup even one sampled run proved
   every benchmark claim tested (20/20 seeds), because Houdini removes the
   junk. What more runs buy is less junk to remove: on `mult`, the mean
   number of wrong guesses fell from 1416 (one run) to 1 (eight runs).
   `divide` stays noisy longest (54 at eight runs), because short runs give
   few distinct states.
4. **`sumdown` is beyond all three.** Its invariant,
   `s + s + i*(i+1) == n*(n+1)`, has five monomials. Postcondition
   substitution produces the wrong one (`2s == i(i+1)`), and the guessing
   grammar stops at three terms. Given that one atom, either pool proves the
   triple. The three misses in the 231 are exactly `sumdown`'s
   preconditions under which the loop runs.

## Limits

Everything is 3-bit and exhaustive, with small preconditions. The guessing
grammar is capped at three terms, and its cost grows fast with more:
three-term guesses already dominate the run time. Mining covers one loop
after a straight-line prefix, and its rules are a handful of textbook
heuristics, not a general method.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```
