# 044 -- The simplex method, exactly, with certificates

Linear programming over exact rationals:

```
max c.x    subject to    A x <= b,    x >= 0
```

solved by a two-phase tableau simplex with Bland's rule -- and **every
answer carries a certificate** that an independent checker verifies:

| status | certificate | why it proves it |
|---|---|---|
| `optimal` | `x, y` with `x >= 0, A x <= b, y >= 0, A^T y >= c, c.x == b.y` | primal feasibility makes `x` achievable; dual feasibility bounds every feasible point by `b.y`; equality means `x` attains the bound (strong duality) |
| `infeasible` | `y` with `y >= 0, A^T y >= 0, b.y < 0` | if some `x >= 0` had `A x <= b`, then `0 <= (A^T y).x = y.(A x) <= b.y < 0` -- a contradiction (Farkas' lemma) |
| `unbounded` | `d` with `d >= 0, A d <= 0, c.d > 0` | `x + t d` stays feasible for every `t >= 0` while `c.(x + t d)` grows without bound |

So the output can be believed without believing the solver -- the same
bargain as 037 (resolution proofs), applied to optimisation instead of
satisfiability.

## Run it

```sh
python3 simplex.py
```

```
== max 3x + 2y  s.t.  x + y <= 4, x <= 2, y <= 3 ==
   status: optimal  pivots: 4
   x = [Fraction(2, 1), Fraction(2, 1)]  value = 10  y = [Fraction(2, 1), Fraction(1, 1), Fraction(0, 1)]
   certificate: checked
== x <= -1 and x >= 0: infeasible ==
   status: infeasible  pivots: 1
   Farkas y = [Fraction(1, 1), Fraction(0, 1)]
   certificate: checked
== max x1 + x2  s.t.  x1 - x2 <= 1: unbounded ==
   status: unbounded  pivots: 1
   ray d = [Fraction(1, 1), Fraction(1, 1)]
   certificate: checked
```

## Test it

```sh
python3 -m unittest discover -v
```

18 tests, three layers:

- **The checkers**: hand-written valid certificates pass; tampered ones
  (infeasible `x`, negative `y`, dual-infeasible `y`, a duality gap, a
  lying value, wrong dimensions, a zero ray) are rejected.
- **The solver vs brute force**: 200 random small LPs, every status
  certified and cross-checked by enumerating *every basis*
  (`brute_force` in `simplex.py`) -- the exponential method is the
  reference precisely because it shares no code path with the pivoting
  one. Plus the Beale cycling example and the Klee-Minty cube.
- **A real LP**: maximum bipartite matching as a linear program, held
  against an augmenting-path implementation. The constraint matrix is
  totally unimodular, so the LP optimum must equal the matching size.

## Design

- **Exact arithmetic.** Everything is `fractions.Fraction`: no epsilon,
  no tolerance, and `c.x == b.y` is a real equality test. The price is
  speed, which does not matter at these sizes.
- **Standard form** `max c.x s.t. M x = b, x >= 0` with `M = [A | I]`
  (slacks). Rows with `b_i < 0` are multiplied by -1 first, so the
  artificial basis starts feasible.
- **Phase I** maximises minus the sum of artificial variables. If the
  optimum is below zero, the LP is infeasible and the phase-I dual is
  already the Farkas vector. **Phase II** optimises the real objective
  from the phase-I basis.
- **Bland's rule** (smallest-index entering column, smallest-index basic
  variable among tied ratios) instead of Dantzig's rule: slower in
  practice, but it provably terminates -- no cycling on degenerate
  problems.
- **The dual is read off the slack columns.** `T = B^-1 (D M)` where
  `D` is the row-flip signs, so slack column `n+i` is `sign_i * (B^-1)_i`;
  multiplying by `c_B` and then by `sign_i` (to undo the flips) cancels
  the sign, and `y_i = sum_k c_B[k] T[k][n+i]`.

## Findings

- **A basic artificial variable is not harmless after phase I.** The
  first version kept the artificial columns in the phase-II tableau (the
  classic presentation just forbids them from entering). But a *basic*
  artificial at zero can still change: in a degenerate pivot its value
  grew from 0 to 3/2, silently breaking `M x = b` for the extracted `x`
  -- the solver reported "optimal" with a duality gap of 54. The fix is
  to pivot each basic artificial out and delete the columns before phase
  II. Certificates are what caught this: `c.x != b.y` is a property the
  solver cannot fake.
- **Row flips and duals don't commute trivially.** Flipping a row to make
  `b >= 0` flips the sign of the corresponding dual variable; reading `y`
  from the artificial block and mapping back gave the wrong sign. Reading
  it from the slack block, where the mapping cancels, is both simpler
  and correct.
- **Klee-Minty without the drama.** With Bland's rule the cube `n = 1..5`
  takes 1, 3, 5, 9, 15 pivots (values `100^(n-1)`) -- the exponential
  family only explodes for Dantzig's rule; Bland's anti-cycling comes
  from a very different (index-order) path. Beale's cycling example
  solves in 5 pivots.
- **The matching LP is the nicest test.** A continuous LP and a
  combinatorial algorithm agreeing on 40 random bipartite graphs is a
  stronger statement than either alone: it exercises the solver on
  degenerate, integral-optimum problems where the optimum is a matching.
