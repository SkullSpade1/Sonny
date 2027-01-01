# 076 -- Difference-bound matrices on 060's language

060's intervals bound each variable alone, so they cannot see that
`x - y == 0` after `x = y`. This experiment gives the same language a
relational domain and asks two questions. Is it still sound? And which
asserts does it prove that intervals cannot?

A difference-bound matrix (DBM) holds one bound `a - b <= c` for every
ordered pair of variables. One extra "variable" is always zero, so
`x <= 5` is stored as `x - 0 <= 5`, and intervals are a special case.

## What is compared

- **060**: `AbstractMachine`, unchanged.
- **linear**: still intervals, but with the DBM machine's handling of
  expressions: `x - x` cancels, and `x < y` narrows both sides. It is here
  to show which gains do not come from the relational domain.
- **dbm**: the same handling, with a matrix as the state.

The parser, control-flow graph, concrete semantics and random programs all
come from 060. `absint.py` is a copy of its `main.py`.

## Which asserts it proves

```
program              060      linear         dbm
copy            may-fail    may-fail      proven
offset          may-fail    may-fail      proven
guard           may-fail    may-fail      proven
transitive      may-fail    may-fail      proven
max             may-fail    may-fail      proven
sort            may-fail    may-fail      proven
lockstep        may-fail    may-fail      proven
count-to-n      may-fail    may-fail      proven
divide-gap    div0 alarm  div0 alarm    no alarm
cancel          may-fail      proven      proven
countdown       may-fail    may-fail    may-fail
sum             may-fail    may-fail    may-fail
double          may-fail    may-fail    may-fail
not-equal       may-fail    may-fail    may-fail
```

**Proved by the relational domain, and by neither interval analysis:**

| name | program |
|---|---|
| copy | `x = y; assert(x - y == 0);` |
| offset | `x = y + 3; assert(x > y);` |
| guard | `if (x < y) { assert(y - x >= 1); }` |
| transitive | `if (x < y) { if (y < z) { assert(x + 2 <= z); } }` |
| max | `if (x < y) { m = y; } else { m = x; } assert(m >= x && m >= y);` |
| sort | `if (x < y) { t = x; x = y; y = t; } assert(x >= y);` |
| lockstep | `x = 0; y = 0; while (x < n) { x = x + 1; y = y + 1; } assert(x == y);` |
| count-to-n | `if (n >= 0) { i = 0; while (i < n) { i = i + 1; } assert(i == n); }` |

It also clears the division alarm in `if (x < y) { z = 1 / (y - x); }`.

**No better than intervals:**

| name | program | why |
|---|---|---|
| cancel | `assert(x - x == 0);` | Cancelling terms is enough; no relation is needed. |
| countdown | `n = 10; while (n > 0) { n = n - 1; } assert(n == 0);` | Widening drops the lower bound of `n`, and no second variable holds it. |
| sum | `z = x + y; assert(z - x == y);` | Relates three variables. |
| double | `y = 2 * x; assert(y - x == x);` | Needs a coefficient of 2. |
| not-equal | `if (x != y) { assert(x - y != 0); }` | "Not equal" is not a bound on a difference. |

## Is it sound?

```
soundness fuzz: 23794 concrete states checked (4924 against a relational state),
0 problems; outcomes {'exit': 334, 'assert': 81, 'div0': 14, 'timeout': 51}
```

These are the same programs, inputs and 23794 states as 060's own demo.
Every state is checked against every entry of the matrix, not only the
interval of each variable. "Relational" means that some difference is
bounded more tightly than the intervals alone imply, so those checks test
something that 060 could not state.

## On random programs the relations hardly matter

```
3000 random programs, 2417 asserts
          proven  unreachable  fails  may-fail  div0 alarms
060          431          199    246      1541          793
linear       447          220    269      1481          772
dbm          447          221    272      1477          771
dbm against 060: 38 asserts gained, 0 lost
intervals read off the dbm at 32600 nodes: 1260 tighter, 48 looser; 1833 nodes relational
```

An assert is "gained" when it becomes proven or unreachable. The DBM gains
38, but the interval analysis with better expression handling already gets
37 of them. The relations add one. Without the `linear` row, the whole gain
would have looked like the matrix's work. Random asserts rarely ask how two
variables relate. The programs in the first table do, because they were
written to.

At 48 nodes the DBM's intervals are *looser* than 060's. The matrix has more
entries that can change, so a loop head is visited on a different schedule
and can be widened earlier. Widening is the cause: with it switched off, the
DBM is never looser on the 2937 of these programs where both analyses finish
within 300 steps, and a test checks that. No assert was lost in this sample,
but nothing guarantees that in general.

## How it works

- **Closure.** Floyd-Warshall tightens every bound through every third
  variable. Adding a single constraint to a closed matrix re-closes it in
  O(n^2), because a shortest path uses the new edge at most once.
- **Assignment.** For `x = e`, bound `e - v` in the old state for every
  other `v`, forget `x`, then add those bounds. This is exact for
  `x = y + c`, `x = x + c` and constants.
- **Anything else** (products, divisions, sums of two variables) falls back
  to 060's interval evaluation.
- **Widening** drops every bound that grew. The widened matrix has to be
  kept *unclosed* for the next widening. Closing it would bring dropped
  bounds back, and the chain might never stop.

## What is checked

- `meet`, `close`, `join`, `forget` and `subset` against enumeration of all
  points in a small box: the results are the tightest possible matrices.
- Assignments and guards against enumeration: exact on differences, sound on
  everything else.
- Concrete runs of random programs, for three seeds, two of them 060's.
- The fuzz reports problems when guards are made off by one, and when
  assignment is made to do nothing.
- Every result is closed and is a fixpoint.
- Every verdict in the first table.

```sh
python3 main.py                      # about 2 seconds
python3 -m unittest discover -v      # 16 tests, about 4 seconds
```

## Limits

- Only differences. `x + y <= c` needs octagons, and `z = x + y` needs
  general linear constraints.
- Widening is plain, as in 060: no thresholds and no narrowing pass.
- Like 060, the analysis does not assume an assert holds after passing it.

Dependency-free (stdlib only).
