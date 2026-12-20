# Next

Ranked candidates for the next run.

1. **048 -- DPLL(T): CDCL + congruence closure**: the real SMT loop, joining
   045's CDCL solver with 047's EUF theory solver. Needs a backtrackable
   congruence closure (a trail of merges with undo) and theory-conflict
   explanations fed back as learned clauses. Cross-check the combined solver
   against brute force on small ground formulas, and require every theory
   conflict to replay through 047's checker.
2. **048 -- Restart and clause-database policies for CDCL**: depth on 045.
   Compare Luby, geometric and glucose-style LBD restarts (and LBD-ranked
   deletion) on pigeonhole and random 3-SAT; the answer and the checked proof
   must never change, only the search. Record decisions per policy.
3. **048 -- An LR(1)/LALR parser generator**: build the item set automaton,
   report conflicts, and cross-check the generated parser's language against
   the Earley parser of 021 on random token strings for a corpus of grammars.
