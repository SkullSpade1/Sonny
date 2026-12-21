# 066 -- Houdini: inferring loop invariants, held to exact answers

065 verified loops with hand-written invariants and compared them against
the exact greatest fixpoint. This experiment removes the hand. Given a
program `prefix; while b do body end`, a precondition P and a postcondition
Q, **Houdini** infers an invariant from a pool of candidate atoms:

1. keep the candidates that hold in every state reaching the loop head from
   a P-state;
2. drop any candidate the body does not preserve, assuming the conjunction
   of everything still kept, and repeat until nothing changes;
3. what survives is inductive, and if it also implies Q on exit, then
   `{P} prog {Q}` is proved.

The pool is generated, not written per program. It holds bounds
`x >= c` and `x <= c` for c in {0, 1}, orderings `x <= y`, equalities
`x == y`, sums `x == y + z`, products `x == y * z`, and the
division-shaped `x == y * z + w`. That is 15 to 118 candidates per benchmark.

Everything runs on 065's wrapping machine words (`hoare.py` is a verbatim
copy of 065's `main.py`, the way 049 copied 047's `euf.py`). Predicates are
bitmasks over the whole state space, so every comparison is exact.

## What is checked

- **Soundness:** every triple Houdini proves is valid by 065's fixpoint
  wlp, over every benchmark and every precondition in the family.
- **Optimality:** on random 9- and 10-candidate sub-pools, Houdini's result
  equals the largest inductive subset found by brute force over all 2^n
  subsets. The union of all inductive subsets is itself inductive, which is
  the theorem that makes Houdini's greedy dropping safe.
- **Over-approximation:** the inferred invariant is inductive and contains
  the exact reachable set at the loop head. The size difference says how
  coarse the pool's vocabulary is.
- **Completeness:** over preconditions built from atoms on the program's
  inputs and their pairwise conjunctions, how many valid triples are proved.

15 tests, about 11 seconds.

## What was found

```
machine: 3-bit words, values -4..3, arithmetic wraps

mult: {n >= 0} r := 0; i := 0; while i < n do r := r + m; i := i + 1 end {r == n * m}
  pool: 118 candidates over i, m, n, r
  houdini: kept 4 in 3 rounds (dropped 98 at entry, 16 by steps)
  e.g. i <= n; r == i * m
  invariant covers 80 states; exact reachable set 80; contains it: True
  triple valid (065 fixpoint): True; proved: True

countdown: {n >= 0} i := n; while i > 0 do i := i - 1 end {i == 0}
  pool: 15 candidates over i, n
  houdini: kept 3 in 2 rounds (dropped 10 at entry, 2 by steps)
  e.g. i <= n
  invariant covers 10 states; exact reachable set 10; contains it: True
  triple valid (065 fixpoint): True; proved: True

lockstep: {true} i := 0; j := 0; while i < n do i := i + 1; j := j + 1 end {i == j}
  pool: 45 candidates over i, j, n
  houdini: kept 5 in 3 rounds (dropped 30 at entry, 10 by steps)
  e.g. i <= j; i == j; j <= i
  invariant covers 32 states; exact reachable set 14; contains it: True
  triple valid (065 fixpoint): True; proved: True

divide: {d >= 1} q := 0; r := x; while r >= d do r := r - d; q := q + 1 end {q * d + r == x && r < d}
  pool: 118 candidates over d, q, r, x
  houdini: kept 5 in 3 rounds (dropped 103 at entry, 10 by steps)
  e.g. r <= x; x == d * q + r
  invariant covers 68 states; exact reachable set 33; contains it: True
  triple valid (065 fixpoint): True; proved: True

triangle: {n >= 0} s := 0; i := 0; while i < n do i := i + 1; s := s + i end {s + s == n * (n + 1)}
  pool: 45 candidates over i, n, s
  houdini: kept 3 in 4 rounds (dropped 27 at entry, 15 by steps)
  e.g. i <= n
  invariant covers 80 states; exact reachable set 10; contains it: True
  triple valid (065 fixpoint): True; proved: False
  exit fails at {'i': 0, 'n': 0, 's': -3}: the pool cannot say what the loop maintains

triangle again, with one more template in the pool: s + s == i * (i + 1)
  proved: True; invariant covers 20 states (reachable 10)

completeness over a precondition family (atoms over inputs and their pairwise conjunctions):
  bench       pres  valid  proved  unsound
  mult         106     66      66        0
  countdown     29     22      22        0
  lockstep      29     29      29        0
  divide       106    106     106        0
  triangle      29     22      19        0

houdini == largest inductive subset (brute force over 2^10 subsets): 40/40
```

1. **With the right vocabulary, inference is exact.** For `mult` the
   surviving conjunction (`r == i * m`, `i <= n`, plus two bounds) covers
   exactly the 80 reachable states, the strongest invariant there is. It is
   the same invariant 065 wrote by hand, found by elimination.
2. **No false proofs, and complete on four of five benchmarks.** Across 299
   (benchmark, precondition) pairs Houdini proved nothing invalid. On
   `mult`, `countdown`, `lockstep` and `divide` it proved every valid triple
   in the family.
3. **`triangle` is the documented failure, and it is a vocabulary failure.**
   The invariant `2s == i(i+1)` is not in the pool, so Houdini keeps only
   `i <= n` and the exit check fails. It misses exactly the three
   preconditions under which the loop actually runs (`n >= 0`, `n >= 1`,
   and their conjunction). It still proves the 19 where the loop body never
   executes. Adding that one template proves the triple: the algorithm was
   fine, and the pool was the limit.
4. **`divide` is partially correct from every state.** On machine words
   `q*d + r == x` is maintained modulo 2^W whatever `d` is, and the loop only
   exits with `r < d`. So even `d <= 0` is "valid": those runs either diverge
   or land correctly. All 106 preconditions are valid and all are proved.
   Total correctness would need `d >= 1`, which this experiment does not
   check.

## Limits

The pool is fixed templates over constants {0, 1}. Houdini finds the best
*conjunction* of a pool and nothing outside it, so disjunctive invariants
are out of reach by construction. Programs must be a straight-line prefix
followed by one loop. Everything is 3-bit and exhaustive: these are exact
statements about this small machine, not about unbounded integers.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```
