# 037 -- A resolution theorem prover with checked proofs

Complements 017 (DPLL SAT): resolution doesn't just say UNSAT, it *derives*
the empty clause from the input by resolving pairs of clauses on
complementary literals.

The interesting property is that the refutation is a **certificate**: the
prover emits every derivation step (clause, parent indices, pivot) and an
independent checker replays it:

- each parent index must precede the step,
- the pivot must be in one parent and its negation in the other,
- the derived clause must be *exactly* the resolvent,
- no tautologies, and the last clause must be the empty clause.

A proof can therefore be believed without believing the prover.

## Run it

```sh
python3 resolution.py              # refute pigeonhole(3,2)
python3 resolution.py --proof      # ... and print the checked derivation
```

```
UNSAT -- refutation with 20 steps (checked)
  0  axiom            {1, 2}
  ...
  9  {1, -4}  <- 0 + 6 on 2
```

## Test it

```sh
python3 -m unittest discover -v
```

## Design

- Clauses are frozensets of ints (positive = variable, negative = negated).
- Search is a given-clause loop: take the oldest unprocessed clause,
  resolve it against everything known, keep new non-tautological clauses.
- `prune` keeps only the steps the refutation actually depends on.
- DIMACS input is accepted; an empty clause (line `0`) is kept, because it
  is exactly what makes a formula unsatisfiable.

## What is tested (18 tests)

- The resolution rule itself (including the pivot precondition).
- The checker rejects every way a proof can be wrong: wrong clause, bad
  pivot, swapped parents, forward parent references, tautology steps,
  truncated proof.
- Prover vs brute-force satisfiability on 30 random CNFs: unsat formulas
  yield checked refutations, sat ones yield none.
- Pigeonhole(3,2) is refuted and the pruned proof checks.
- DIMACS parsing, including the empty clause.

Dependency-free.
