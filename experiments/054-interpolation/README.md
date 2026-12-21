# 054 -- Craig interpolation from resolution refutations

If `A /\ B` is unsatisfiable, a Craig interpolant is a formula `I` over
the variables that `A` and `B` share with

```
A |= I          I /\ B unsatisfiable
```

-- an explanation of *why* `A` and `B` cannot both hold, phrased entirely
in their common vocabulary.  Interpolation is the bridge between proof
theory and verification: it is what turns a refutation into a fact about
the shared state of two systems (predicate abstraction, bounded model
checking, the interpolation engines inside SMT solvers).

This experiment builds interpolants out of real proofs:

- a DPLL solver logs every derived clause as a resolution step (on a
  conflict it resolves propagated literals away until only decisions
  remain), so the refutation is a **DAG** of input clauses and resolvents;
- the interpolant is computed bottom-up over that DAG with a rule derived
  from one invariant (see the design notes below);
- the answer is checked two ways: against the **definition** by exhaustive
  enumeration (small instances), and by an independent SAT solver on the
  Tseitin encoding of the interpolant, for every instance.

## Run it

```sh
python3 interpolation.py
```

```
== interpolation ==
  [A] (~x1 | x2)
  [B] (x1)
  [B] (~x2)
  refutation:
    (~x2)        axiom [B]
    (~x1 | x2)   axiom [A]
    (~x1)        resolve on x2
    (x1)         axiom [B]
    ()           resolve on x1
  interpolant: (x1 & x2) | ~x1
  shared variables: [1, 2]
  check: valid
```

`A` says `x1 -> x2`, `B` says `x1 /\ ~x2`: the interpolant is equivalent
to `~x1 | x2` (which is `A` itself) -- it is not the simplest one, but it
is a valid one, and that is the point of a proof-driven construction:
whatever comes out must be justified by the proof, and then checked.

## Test it

```sh
python3 -m unittest discover -v
```

22 tests.

## Design

- **Literals are ints; clauses are frozensets.**  Sides are `"A"` or `"B"`;
  a shared variable is one that occurs on both sides.
- **The proof is a store of `ProofClause`s.**  Input clauses are axioms
  (with a side); a resolvent records `(pos, neg)` parents -- pivot positive
  in `pos`, negative in `neg` -- and the pivot.  Nothing is deleted, so
  every node's parents stay reachable.
- **DPLL logs its work.**  Unit propagation assigns with a *reason*
  clause; at a conflict, the latest propagated literal is resolved away
  against its reason until only decision literals remain.  Branching on
  `v` combines the two returned clauses: inherit one if it does not
  mention `v`, otherwise resolve them.  The root returns the empty clause.
- **The interpolation invariant.**  For a clause `C`, let `C_A` / `C_B` be
  the parts of `C` over each side's variables (shared literals belong to
  both).  Every node keeps

  ```
  A |= C_A \/ I(C)          B |= C_B \/ ~I(C)
  ```

  At the root both `C_A` and `C_B` are empty -- exactly the Craig property.
  Axioms need `I = false` for `A` and `I = true` for `B`.  A resolution step
  `C = C1 (+) C2` on pivot `v` gives, case by case:

  ```
  v local to A :  I = I1 \/ I2
  v local to B :  I = I1 /\ I2
  v shared     :  I = (v /\ I2) \/ (~v /\ I1)
  ```

- **Two independent checkers.**  `check_interpolant` Tseitin-encodes the
  candidate and asks a separately written DPLL whether `A /\ ~I` or
  `B /\ I` is satisfiable; `projection_check` enumerates every assignment
  and compares the candidate's truth table against the definition: true on
  every shared projection of an `A`-model, false on every one of a
  `B`-model.  The DPLL oracle itself is cross-checked against brute force.
- **The refutation is checked too.**  `check_refutation` replays the whole
  DAG: every axiom must be an input clause, every resolvent must be the
  resolvent of its parents on its recorded pivot, and the root must be
  empty.

## Findings

- **The obvious shared-pivot rule is wrong.**  Under the invariant, a
  shared pivot `v` yields `v -> I1` and `~v -> I2` on the `A` side, and
  `v -> ~I2` and `~v -> ~I1` on the `B` side -- only one fact per side is
  available, and which one depends on `v`.  So neither `I1 \/ I2` nor
  `I1 /\ I2` can satisfy both sides.  On `A = ~p \/ q`, `B = p /\ ~q` the
  polarity rule ("pivot in the positive parent? use `\/` : use `/\`")
  produces `true`, which fails `B /\ I`; the `ite` form above produces
  `(x1 & x2) | ~x1`, which passes.  The counterexample is a test
  (`test_naive_polarity_rule_is_unsound`).
- **Interpolants are not unique.**  The demo's answer `(x1 & x2) | ~x1` is
  equivalent to -- but uglier than -- `~x1 | x2`.  Different refutations
  (different branching orders) give different but equally valid answers;
  the tests only ever assert the definition, never the shape.
- **The proof genuinely shares nodes.**  DPLL returns a clause to a parent
  that may reuse it in both branches; a test asserts the reachable DAG is
  smaller than the fully unfolded tree on random instances, so the
  postorder traversal is doing real work rather than walking a tree.
- **Constants only when forced.**  If both sides are satisfiable no
  constant can be an interpolant, and the tests assert the computed
  formula is non-constant in those cases.  If one side is unsatisfiable
  alone a constant is *allowed* -- the construction need not produce one,
  but it always does when the two sides share no variables at all (nothing
  else is expressible).
- **Pigeonhole.**  For PHP(n+1, n) split into "every pigeon has a hole"
  (A) and "no hole holds two pigeons" (B), the interpolant is a valid
  formula over all 2*n variables -- verified by the projection oracle for
  (3,2) and (4,3).

Dependency-free.
