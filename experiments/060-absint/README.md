# 060 -- Abstract interpretation: intervals with widening

One small imperative language, two semantics, one contract.

- **concrete** (`concrete_run`): executes a program from a given
  environment over the control-flow graph, recording the state before
  every statement it visits. `unknown(x)` draws a fresh input value.
- **abstract** (`AbstractMachine`): a fixpoint over the same graph in the
  interval domain -- each variable over-approximated by `[lo, hi]`, with
  `None` bounds standing for the infinities -- joined at merges and
  *widened* at loop heads so ascending chains terminate. Branch conditions
  narrow the state (`x < 3` on the true edge gives `x in [-inf, 2]`), and
  a branch whose narrowed state is empty is dropped as unreachable.

The contract is containment, and the tests check it against real runs:
every concrete state at a visited node lies inside that node's abstract
state; an `assert` the analysis proves can never fail; a division the
analysis does not flag can never divide by zero.

```
program           steps  widens   asserts (proven/may/fail)   div0 alarms
abs-value             7       0   1/0/0                       0
divide-guard          8       0   1/0/0                       0
countdown            10       1   0/1/0                       0
unbounded             8       1   0/0/0                       0

soundness fuzz: 23794 concrete states checked, 0 problems; outcomes
{'exit': 334, 'assert': 81, 'div0': 14, 'timeout': 51}
```

The fuzz table is the point: 81 concrete runs ended in a failed assert
and 14 in a division by zero, and none of them contradicted the abstract
result. `countdown` shows the honest cost of intervals: after widening
the loop head to `n in [-inf, 10]`, `assert(n == 0)` is only `may-fail` --
the interval domain cannot express "the loop ran exactly ten times".

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```

20 tests.

## The contracts the tests hold

- **The domain is a lattice, checked exhaustively**: on all small
  intervals, `+`, `-` and `*` contain every concrete result and are
  *exactly* `[min, max]` on finite operands; `/` is sound everywhere and
  exact for finite operands with a sign-definite divisor (floor
  division's extrema sit on the corners); `join` is the least upper bound
  (above both operands, below every common upper bound); `widen` is above
  the join, leaves an unchanged value alone, and drives an ascending chain
  to a fixpoint.
- **The parser respects precedence**: `1 + 2 * 3`, comparison below
  arithmetic, `&&` below comparison, `||` below `&&`; `!e` and `-e` are
  desugared to `e == 0` and `0 - e`.
- **The concrete semantics is sane**: branch and loop control, final
  environments, and the three failure outcomes (`assert`, `div0`,
  `timeout` under a step budget).
- **The abstract fixpoint equals direct evaluation on straight-line
  programs** -- every intermediate node state, with no widening involved.
- **Random programs agree with random runs**: 50 programs x 8 environments
  from a seeded generator (loops, branches, asserts, divisions, inputs);
  thousands of visited states must be contained, proven asserts must never
  fail, unflagged divisions must never divide by zero. The generator is
  checked to actually produce assert violations and divisions by zero, so
  agreement is not vacuous.
- **Dead code is detected**: the body of `while (0)` has no abstract state
  and is never visited concretely.
- **Widening earns its keep, by contrast**: on `x = 0; while (x >= 0) { x = x + 1; }`
  the analysis without widening exhausts its step budget, with widening it
  terminates -- and the exit of `while (x < 10) { x = x + 1; }` still knows
  `x >= 10` exactly.
- **The result is a genuine fixpoint**: one more transfer from every final
  state stays inside the successors' states.
- **Precision claims, pinned**: assert statuses (`proven` / `may-fail` /
  `fails` / unreachable-`None`), division alarms, and branch refinements.

## Limits, documented not hidden

- Intervals are non-relational: the analysis cannot see that two variables
  move together (`x - y == 0` after `x = y` is not expressible), which is
  why loop counters lose their exact value after widening.
- Widening is plain (a moved bound jumps to infinity); no widening with
  thresholds or narrowing pass, so the first widen is often the last word.
- Division on unbounded operands falls back to the corner rule and can
  return `[-inf, +inf]` where a smarter domain would keep a bound.
- Integer division is Python's floor division in both semantics; the
  abstract one is exact only where the corners are (they are proven to be
  for sign-definite divisors).

Dependency-free (stdlib only).
