# 043 -- Resolution with subsumption and hyper-resolution

Depth on 037 (a resolution prover whose refutations are checked by an
independent checker). Two classical refinements of the calculus:

- **Subsumption**: clause C subsumes D when C is a subset of D -- C is the
  stronger statement, every model of C satisfies D. D is then redundant and
  leaves the search. The certificate stays append-only: a deleted clause is
  never selected as a given clause again, but its step remains so later
  parents can still point at it.
- **Hyper-resolution**: one inference resolves a *nucleus* (a clause with
  negative literals) against several *electrons* (positive clauses),
  removing all the nucleus's negative literals at once. It is elaborated
  into a chain of ordinary binary resolution steps -- so the checker, which
  knows nothing about the hyper rule, still verifies the whole certificate.

The rule is trusted only as far as its chain is checked.

## Run it

```sh
python3 resolution_search.py           # pigeonhole(3,2) and a Horn chain
python3 resolution_search.py --proof   # ... and print the smallest derivation
python3 resolution_search.py f.cnf     # any DIMACS file
```

```
pigeonhole(3,2):
plain              UNSAT  proof  20 steps  clauses  73  resolutions  723 ...
subsumption        UNSAT  proof  21 steps  clauses  59  resolutions   79 ...
hyper only         no refutation (SAT or step limit)
horn chain (hyper is complete here):
hyper only         UNSAT  proof   7 steps  clauses   7  resolutions    0  hyper   3
```

## Test it

```sh
python3 -m unittest discover -v
```

## Findings

- **Subsumption is the big win.** On pigeonhole(3,2) it cuts the search
  from 73 clauses / 723 resolutions to 59 / 79. On pigeonhole(4,3) the
  plain prover never refutes within the 20k-step cap, while with
  subsumption it is refuted from 1181 clauses and the pruned, checked
  proof has 77 steps.
- **A smaller search does not mean a shorter proof.** The pruned
  certificate for pigeonhole(3,2) is 21 steps with subsumption vs 20
  without: the proof records the path the search took, not how much work
  it did.
- **Hyper-resolution is complete on Horn sets** -- there it is SLD
  resolution, the engine under Prolog: the 4-clause Horn chain refutes in
  3 hyper steps and 0 binary resolutions. On non-Horn input it is a
  heuristic: on the pigeonhole family every hyper chain ended in a clause
  binary resolution had already derived, so it added nothing. Its value is
  the elaboration pattern -- a new inference rule without a new checker.

## What is tested (21 tests)

- The resolution rule and its pivot precondition.
- The checker rejects each way a proof can be wrong: wrong clause, bad
  pivot, forward parent reference, truncated proof, tautology axiom.
- Subsumption: weaker clauses are rejected, stronger ones delete the
  weaker (which stays in the certificate), and the active set is never
  mutually subsuming after a real run.
- Verdict agreement with brute-force satisfiability on random CNFs, in
  every mode, and every emitted refutation passes the checker.
- Hyper chains end exactly at the hyper-resolvent and consist only of valid
  binary steps; hyper-only refutes the Horn chain; hyper-only refutations
  are sound on random input.
- Pigeonhole(4,3) is refuted with subsumption; the empty-clause axiom and
  DIMACS parsing.

Dependency-free.
