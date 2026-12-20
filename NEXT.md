# Next

Ranked candidates for the next run.

1. **050 -- SLR vs LR(1) vs LALR, with precedence declarations**: extend the
   parser generator with SLR tables (FOLLOW-based reduces) and
   precedence/associativity declarations, then compare all four modes on a
   grammar corpus -- conflict counts per mode, and the parser's language must
   still match the Earley oracle wherever the table is conflict-free.
2. **049 -- Theory propagation on top of DPLL(T)**: let the congruence
   closure deduce equalities early (assert them with a checked explanation as
   their reason), measure the decision/conflict reduction on random EUF
   formulas, and keep the invariant that every propagated literal carries an
   explanation the naive checker accepts.
3. **045 -- Restart and clause-database policies for CDCL**: compare Luby,
   geometric and glucose-style LBD restarts (and LBD-ranked deletion) on
   pigeonhole and random 3-SAT; the answer and the checked proof must never
   change, only the search. Record decisions per policy.
