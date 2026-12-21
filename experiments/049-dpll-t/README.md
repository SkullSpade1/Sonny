# 049 -- DPLL(T): CDCL meets congruence closure

The SMT loop, in the small: a CDCL core decides the Boolean structure,
a congruence closure decides the theory of equality over uninterpreted
functions, and the two talk only through explanations.

- **045 (CDCL)** gave the SAT engine a proof log: every learned clause is
  RUP.
- **047 (congruence closure)** gave the theory solver an explanation: every
  conflict is a derivation an independent checker replays.
- **049 (this)** joins them: the theory's explanation becomes a *blocking
  clause* in the SAT search, so a theory mistake is learned, not repeated.

## The pieces

- **`smt.py`** -- a compact CDCL core (watched literals, 1UIP learning,
  deterministic first-unassigned decisions) and the DPLL(T) driver.
  Each equality atom is one SAT variable; a true atom asserts the
  equality, a false one asserts the disequality.  The theory state is
  kept in lockstep with the SAT trail: assertions are made as literals
  are assigned, and popped when the trail backtracks.
- **`euf.py`** -- 047's union-find congruence closure made *backtrackable*.
  Every mutation (a merge, a signature change, a term registration) is
  journaled, so `mark()` / `pop_to()` restore the exact prior state.
  Explanations still come from the proof forest and are still checked by
  a naive closure written independently of the union-find.

## The interaction

When the theory finds a disequality whose sides have become equal, it
returns the conflict together with the assumed equalities actually used
in the derivation.  The negation of that set -- the disequality's equality
plus the negated equalities -- is a theory lemma: a clause implied by
congruence closure alone.  It is added to the clause database and
analysed like any other conflict, so the SAT engine learns from it and
backjumps.  If the lemma has no literal at the current decision level it
cannot be analysed there, and the solver gives the levels back instead
(this branch is defensive -- it never fires on the random instances -- and
is driven directly by a test).

## What is checked

- The solver agrees with brute force (all Boolean assignments, theory
  consistency by the naive closure) on random EUF formulas.
- Every theory conflict is replayed by the 047 checker: each literal it
  cites was really assumed, and the derivation holds.
- Every blocking clause is entailed by congruence closure alone: negate it
  and the naive closure must derive a contradiction.
- Every SAT answer carries a model that satisfies the CNF *and* the theory.
- After every pop in a long random push/assert/pop sequence, the
  backtrackable closure equals a rebuild from the surviving assertions --
  classes, disequalities and first conflict alike.

## Run it

```sh
python3 smt.py                 # hand examples + 200 random instances
python3 smt.py --seed 3 -n 300
python3 -m unittest discover -v # 34 tests
```

```
== DPLL(T): CDCL + congruence closure ==
a = b, b = c, a != c                       UNSAT  decisions 0   theory conflicts 1   lemmas 0
a = b, f(a) != f(b)                        UNSAT  decisions 0   theory conflicts 1   lemmas 0
f(a) = b, f(a) = c, b != c                 UNSAT  decisions 0   theory conflicts 1   lemmas 0
a = b, c = d, f(a, d) != f(b, c)           UNSAT  decisions 0   theory conflicts 1   lemmas 0
  conflict: f(a, d) = f(b, c) contradicted by b = a, d = c
    assumed     b = a
    assumed     d = c
    congruent   f(b, c) = f(a, d)
  replayed by the naive checker: True
x = y, u = v implies f(x, u) = f(y, v)     SAT    decisions 3   theory conflicts 0   lemmas 0
f(a) = b, f(b) = c, f(c) = a, a != b       SAT    decisions 0   theory conflicts 0   lemmas 0

random instances (seed 1): 200 solved, 144 SAT / 56 UNSAT, brute force agrees on all
  search: 316 decisions, 27 conflicts resolved
  theory: 16 conflicts, all replayed by the naive checker; 10 blocking clauses
```

## What this is not

- No theory propagation (the closure could deduce equalities early; here
  it only reports conflicts) and no model-based combination of theories.
- No restarts or VSIDS in the SAT core: the interesting object is the
  interaction, not the heuristics (045 already measured those).
- The final UNSAT has no single proof log: the SAT part is clause
  resolution, while each theory lemma carries its own checked explanation.
  A production SMT solver would print a proof of each lemma instead.
