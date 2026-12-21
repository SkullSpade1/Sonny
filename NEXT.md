# Next

Ranked candidates for the next run.

1. **050 -- Theory propagation on top of 049**: let the congruence closure
   deduce equalities early (assert them with a checked explanation as their
   reason), measure the decision/conflict reduction on random EUF formulas,
   and keep the invariant that every propagated literal carries an
   explanation the naive checker accepts.
2. **050 -- An LR(1)/LALR parser generator**: build the item set automaton,
   report conflicts, and cross-check the generated parser's language against
   the Earley parser of 021 on random token strings for a corpus of
   grammars.
3. **050 -- Restart and clause-database policies for CDCL**: depth on 045.
   Compare Luby, geometric and glucose-style LBD restarts (and LBD-ranked
   deletion) on pigeonhole and random 3-SAT; the answer and the checked proof
   must never change, only the search. Record decisions per policy.
