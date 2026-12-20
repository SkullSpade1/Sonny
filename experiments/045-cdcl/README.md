# 045 -- CDCL: learning from every conflict

The third SAT experiment, and the one that completes the family:

- **017 (DPLL)**: branch, propagate, backtrack -- a decision is undone and
  the same mistake can be made again.
- **028 (BDD)**: canonical representation; equivalence is free, but the
  DAG can blow up.
- **037 (resolution)**: UNSAT has a *certificate* -- every derivation step
  can be checked.
- **045 (this)**: CDCL puts the certificate *inside the search*. Every
  conflict yields a learned clause, so the search never repeats a mistake,
  and the learned clauses are themselves a proof log: each one must be
  derivable from the formula so far by unit propagation alone (RUP).

## The machinery

- **Two-watched literals.** Each clause watches two literals; a clause is
  visited only when one of them becomes false. Propagation is then the
  standard swap-the-watch loop.
- **1UIP conflict analysis.** Walk the implication graph back to the first
  unique implication point; the resulting clause is asserting at the
  backjump level. Learned clauses are then minimised by self-subsumption
  (drop a literal when its reason clause is covered by the rest).
- **VSIDS + phase saving.** Variables in recent conflicts get bumped with
  exponential decay; a heap picks the most active unassigned variable, and
  the last polarity is reused after backtracking.
- **Restarts and clause database reduction.** Luby restarts, and deletion
  of the lowest-LBD half of learned clauses once the database grows.

## The certificate

The solver optionally emits a DRAT-style proof log (`--proof`): one line
per learned clause, `d ...` for deletions, and the empty clause when the
formula is refuted. `check_drat` replays it with a *naive* unit
propagation over a plain clause list -- no watches, no solver state -- and
requires every addition to be RUP. A proof can be believed without
believing the prover.

## Run it

```sh
python3 cdcl.py                 # solve pigeonhole(4,3)
python3 cdcl.py --proof         # ... and replay the DRAT proof
```

```
pigeonhole(4,3) (12 vars, 22 clauses): UNSAT
  CDCL: 9 decisions, 7 conflicts, 6 learned, 55 propagations
  plain DPLL agrees: UNSAT (5 decisions)
  DRAT proof replayed by the RUP checker: PASS -- ok: empty clause derived
```

## Test it

```sh
python3 -m unittest discover -v
```

## Measurements

Defaults (restarts on, no database reduction), pigeonhole -- the family
where learning is supposed to pay off.  Decisions are the algorithmic
measure; wall time is pure-Python:

| instance | vars | clauses | CDCL decisions | CDCL time | DPLL decisions | DPLL time |
|---|---|---|---|---|---|---|
| PHP(4,3) | 12 | 22 | 9 | 0.00s | 5 | 0.00s |
| PHP(5,4) | 20 | 45 | 37 | 0.00s | 23 | 0.00s |
| PHP(6,5) | 30 | 81 | 194 | 0.01s | 119 | 0.02s |
| PHP(7,6) | 42 | 133 | 1135 | 0.14s | 719 | 0.18s |
| PHP(8,7) | 56 | 204 | 4475 | 1.86s | 5039 | 1.72s |
| PHP(9,8) | 72 | 297 | 21830 | 45.79s | 40319 | 20.77s |

Honest readings:

- The decision counts **cross over at PHP(8,7)** and CDCL needs about half
  the decisions at PHP(9,8) -- learning pays off as the problem grows, but
  small instances are cheaper for plain DPLL.
- Wall time does **not** follow decisions: each conflict costs analysis,
  minimisation and propagation over a growing learned database, and in
  Python that constant is brutal.  On PHP(9,8) DPLL is faster in seconds
  while CDCL explores fewer branches.
- Restarts are a knob, not an article of faith: on pigeonhole they cost
  decisions -- PHP(8,7) needs 3811 decisions with restarts off, 4475 at
  Luby(1000) and 4688 at Luby(100).  `restarts=False` on PHP(9,8) gives
  13791 decisions in ~12s -- the learned clauses carry the pruning, the
  restarts just throw away a deep trail.

## Design

- Clauses are plain lists of ints; a clause id indexes the clause database.
- Input clauses are normalised (duplicates dropped, tautologies skipped);
  unit clauses are enqueued before search.
- The proof log is text: `<lits> 0` for an addition, `d <lits> 0` for a
  deletion.  Deletions are replayed by the checker but not trusted: a RUP
  check is monotone in the clause set, so deleting clauses can only make
  the checked property stronger.
- DIMACS input is accepted (`cdcl.py file.cnf`).

## What is tested (20 tests)

- The watched-literal engine derives exactly what naive unit propagation
  derives (same conflict verdict, same forced values) on random formulas
  with random partial assignments.
- Brute-force agreement on 120 random CNFs; every SAT model is validated
  against the clauses.
- Every UNSAT proof from a random fuzz replays through the RUP checker;
  a tampered proof is rejected; a SAT run's log never claims an empty
  clause.
- The 1UIP invariant, recorded during search: exactly one literal at the
  conflict level per learned clause, and the backjump level is strictly
  below the conflict level.
- All configurations (restarts on/off, database reduction on/off) return
  the same verdict and valid models.
- Pigeonhole: PHP(4,3) unsat with a checked proof, PHP(3,3) sat.
- CDCL needs fewer decisions than DPLL on PHP(8,7) (deterministic).
- The proof checker's own edges: RUP basics, Luby sequence values,
  missing empty clause, a hand-written proof.

Dependency-free.
