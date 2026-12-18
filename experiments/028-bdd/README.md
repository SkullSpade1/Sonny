# 028 -- Ordered binary decision diagrams

A boolean function as a canonical DAG of decision nodes `(var, lo, hi)`:
"if `var` then `hi` else `lo`", reduced (no `lo == hi`, no duplicates)
and ordered (one fixed variable order).

The two properties that make BDDs worth implementing:

- **Canonicity** -- under a fixed order, two functions are equal exactly
  when their root node ids are equal. Equivalence checking is pointer
  equality.
- **Sharing** -- `apply` is memoised on `(op, node, node)`, so equal
  subfunctions are literally the same node and repeated work vanishes.

## Run it

```sh
python3 bdd.py queens 8
python3 bdd.py php 4 3
```

```
8-queens: 92 solutions; BDD has 72579 nodes
PHP(4 pigeons, 3 holes): 0 assignments; BDD has 263 nodes
```

## Test it

```sh
python3 -m unittest discover -v
```

## Design

- **All 16 binary ops** are 4-bit truth-table integers; `apply` is the
  classic top-variable recursion with memoisation, and commutative ops
  normalise their argument order so `(a, b)` and `(b, a)` share a cache
  entry.
- **#SAT** walks the DAG once, weighting each edge by `2^(skipped
  levels)`: variables that don't appear on a path are counted, not
  enumerated. `any_sat` returns a witness by preferring the `hi` child
  when it isn't `FALSE`.
- **Demos** are encodings as conjunctions of at-most-one constraints:
  n-queens (one queen per column, at most one per row/diagonal) and
  pigeonhole (exactly one hole per pigeon, at most one pigeon per hole).

## What the tests lean on

Three independent engines judge every construction:

- the AST evaluator (`eval_expr`) over all assignments -- for semantics,
  restriction, and the 16 ops;
- brute-force enumeration -- for `count_sat` and `any_sat` witnesses on
  random formulas;
- closed-form combinatorics -- n-queens solutions (4 -> 2, 5 -> 10,
  6 -> 4) and injections `holes! / (holes - pigeons)!`.

Canonicity is tested as a claim: node identity must agree with
truth-table equivalence on random formula pairs.

## Notable

The pigeonhole test caught a real encoding bug. The first version said
only "each pigeon in at least one hole" + "each hole at most one
pigeon"; with spare holes nothing forbids one pigeon from occupying
several, so `PHP(1, 3)` counted 7 models instead of 3. Counting is
unforgiving -- an off-by-one constraint changes the number -- and the
combinatorial expectation was the engine that exposed it. Adding
at-most-one per pigeon turned the count into the injection number.

Terminals are stored with level `n` ("beyond every variable"), so the
min-level logic in `apply` treats them as sitting below all decision
nodes and needs no special-casing.

Dependency-free.
