# 017 -- sat

A DPLL SAT solver over CNF formulas, with DIMACS input.

## What it explores

The satisfiability problem is the canonical hard search problem -- and a
surprisingly small amount of code solves it well. This experiment is the
classic DPLL loop, written to be read:

- **unit propagation** -- a clause with one literal left forces that literal;
- **pure literal rule** -- a variable occurring with only one polarity can be
  set to satisfy every clause containing it;
- **branching** -- pick the variable in the most clauses, try *true* first.

Every simplification returns `None` when a clause becomes empty: that branch
is a conflict, and the recursion backtracks. The model is just the assignment
dict built along the way.

## Files

- `sat.py` -- the solver (`solve`, `count_solutions`, `parse_dimacs`), plus a CLI.
- `test_sat.py` -- 22 tests.

## Testing approach

Examples are the seasoning; the meal is invariants:

- **Cross-check against brute force.** For 200 random CNF formulas on up to 7
  variables (tautologies and repeated literals included), `solve` must agree
  with exhaustive enumeration on satisfiability -- and any model it returns
  must actually satisfy the formula. 100 more formulas cross-check the exact
  solution count.
- **Known counting answers.** n-queens encoded as CNF: 4 -> 2, 5 -> 10,
  6 -> 4, 8 -> 92 solutions. A solver that gets all four is unlikely to be
  fooling itself.
- **Pigeonhole both ways.** PHP(n+1, n) must be unsatisfiable for n = 1..4
  (and the classic 6/5), PHP(n, n) satisfiable with each pigeon in exactly
  one hole. Unsatisfiability is the interesting direction: you can't check
  it by finding an answer, only by exhausting the search.

## Run it

```sh
python3 sat.py example.cnf      # s SATISFIABLE / s UNSATISFIABLE
python3 sat.py example.cnf --count
python3 -m unittest discover -v
```
