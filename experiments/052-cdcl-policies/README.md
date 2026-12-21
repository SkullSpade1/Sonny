# 052 -- CDCL policies: when to restart, what to forget

045 built the CDCL engine and showed that learning pays off.  This
experiment is about the two policies wrapped around that engine:

- **Restarts.**  Throw away the trail (keeping every learned clause) so the
  solver leaves a bad branch.  Too rare and it stays stuck; too often and it
  never gets deep enough to learn anything specific.
- **Clause-database reduction.**  The learned database grows with every
  conflict.  Forgetting the useless clauses keeps propagation cheap; forgetting
  the useful ones throws away the pruning.

Both are classic "knobs": MiniSat-era defaults, Glucose's LBD-driven
variants, and plenty of folklore.  Here they are made interchangeable and
held to one contract.

## The contract

A policy may change the **search** -- decisions, conflicts, propagations,
restarts, database size -- but never:

1. the **answer** (SAT/UNSAT, and every SAT model satisfies the clauses), or
2. the **derivation**: every learned clause must still be RUP with respect to
   the original clauses plus the learned clauses before it, and an UNSAT
   verdict must be covered by unit propagation over original + learned.

That second half is what distinguishes a policy experiment from a tuning
exercise: the proof does not care which policy produced it.

## The policies

Restarts (`on_conflict(lbd) -> bool`):

| name | rule |
|---|---|
| `none` | never restart |
| `luby` | budget `luby(i) * base` (the MiniSat shape: 1 1 2 1 1 2 4 ...) |
| `geometric` | budget grows by `factor` after each restart |
| `glucose` | restart when the average LBD of the last `window` conflicts exceeds `factor` times the global average |

Deletion (`select(candidates, limit)`, candidates are learned, non-binary and
not currently a reason for an assignment):

| name | rule |
|---|---|
| `none` | keep everything |
| `size` | delete the longest clauses first |
| `lbd` | delete the highest-LBD clauses first; glue (LBD <= 2) is immune |

Reduction runs every `reduce_every` conflicts once the learned database has
`max_learned` live clauses, and deletes at most half of the eligible
candidates.

## Run it

```sh
python3 cdcl.py
```

Prints the full policy cross-product on pigeonhole(6,5) and pigeonhole(7,6)
-- the family where learning is supposed to pay off.

## Test it

```sh
python3 -m unittest discover -v
```

## Measurements

`python3 cdcl.py`, `restart_base=50`, `reduce_every=100`, `max_learned=100`.
Every row is UNSAT -- that is the point of the table.

pigeonhole(6,5) -- 30 vars, 81 clauses:

| restart | delete | decisions | conflicts | restarts | max db |
|---|---|---|---|---|---|
| none | none | 194 | 155 | 0 | 154 |
| none | lbd | 198 | 156 | 0 | 110 |
| luby | none | 192 | 156 | 2 | 155 |
| luby | lbd | 210 | 163 | 2 | 117 |
| geometric | none | 192 | 156 | 1 | 155 |
| geometric | lbd | 210 | 163 | 1 | 117 |
| glucose | none | 194 | 155 | 0 | 154 |
| glucose | lbd | 198 | 156 | 0 | 110 |

pigeonhole(7,6) -- 42 vars, 133 clauses:

| restart | delete | decisions | conflicts | restarts | max db |
|---|---|---|---|---|---|
| none | none | 1135 | 914 | 0 | 913 |
| none | lbd | 1229 | 977 | 0 | 207 |
| luby | none | 1399 | 1078 | 13 | 1077 |
| luby | lbd | 3336 | 2497 | 26 | 210 |
| geometric | none | 1293 | 972 | 4 | 971 |
| geometric | lbd | 1533 | 1192 | 4 | 206 |
| glucose | none | 3658 | 755 | 221 | 754 |
| glucose | lbd | 9140 | 1487 | 521 | 208 |

Honest readings:

- **The answer never moved**, and every learned clause from every configuration
  replayed as RUP.  That is the contract; the rest is search behaviour.
- **Glucose-style restarts trade depth for conflicts.**  On PHP(7,6) they
  restart 221 times and take 3658 decisions against 1135 with no restarts --
  but they hit fewer conflicts (755 vs 914).  Decisions are not a pure work
  measure: a restart-heavy run backtracks more and propagates less per
  decision.  With LBD deletion stacked on top the same policy costs 9140
  decisions: policies interact, and the interaction is not the sum of their
  separate reputations.
- **LBD deletion does bound the database.**  Peak learned clauses fall from
  913 to 207 on PHP(7,6) (no restarts) with the same UNSAT answer, at about an
  8% decision cost.  With aggressive restarts the cost is much larger
  (1078 -> 2496 decisions), because deletion and restarts both discard context.
- **On PHP(6,5) every policy is within 192-210 decisions.**  Policy
  differences need a big enough instance to exist; a small benchmark cannot
  tell the policies apart and should not be used to tune them.
- **Random 3-SAT at 40-60 vars is not a policy benchmark.**  Probing 30
  instances at the phase transition gave 5-100 decisions each -- most are
  decided during propagation, before any policy fires.  Pigeonhole is the
  discriminating family here, and it is a structured UNSAT family, so these
  numbers say nothing about industrial SAT instances.

## Design

- Restart and deletion policies are plain objects with a one-method
  interface (see above); `Solver(clauses, restart=..., deletion=...)` takes a
  name or an instance, so tests can pin parameters (`LubyRestart(base=5)`,
  `GlucoseRestart(window=4, factor=1.0, min_conflicts=0)`) without a config
  file.
- Every learned clause is appended to `learned_log` even after it is
  deleted, so the proof replay is independent of the deletion policy.
- The solver is 045's engine (two-watched literals, 1UIP analysis with
  self-subsuming minimisation, VSIDS with phase saving) re-implemented with
  the policies plugged into the conflict loop.
- Reference engines in the same file: naive repeated-scan unit propagation,
  a RUP checker, brute force, random CNF and pigeonhole generators.

## What is tested (21 tests)

- The Luby sequence values, and the actual restart points produced by the
  Luby and geometric budgets (5 5 10 5 ... -> restarts at 5, 10, 20, 25 ...).
- Glucose restarts only once its window is full and only when recent LBD
  exceeds the global average; a no-restart policy never fires.
- Deletion policies rank as advertised; LBD deletion never selects glue.
- Watched propagation derives exactly what naive propagation derives (same
  conflict verdict, same forced values) on 80 random formulas with random
  partial assignments.
- Brute-force agreement on 15 random CNFs under all 12 policy combinations;
  every SAT model is validated against the clauses.
- Every learned clause replays as RUP under representative combinations, and
  every UNSAT verdict is covered by unit propagation over original + learned
  clauses; a tampered clause is rejected.
- Pigeonhole answers agree across all 12 combinations, including PHP(6,5);
  trivially empty/conflicting formulas are handled.
- Restart and deletion counters move only when the policy is enabled.
- Deletion never removes a learned clause that is the reason for a live
  assignment.
- Determinism: the same configuration twice gives identical stats and an
  identical learned-clause sequence.
- On PHP(7,6) restarts change the decision count but not the answer.

Dependency-free.
