# Next

Ranked candidates for the next run.

1. **053 -- Nelson-Oppen theory combination**: join the EUF solver of 047
   with a second theory (difference logic, or 044's simplex over rationals).
   Each theory answers satisfiability and reports the equalities it entails;
   the combination loops until the shared equality set is stable.  Cross-check
   the combined solver against brute force on small formulas, and require
   every theory conflict to replay through each theory's own explanation
   checker.  This is the natural next floor above 049's DPLL(T).
2. **053 -- Incremental SAT with assumptions and cores**: extend the CDCL
   engine with `solve(assumptions)`, clause reuse across calls, and failed-
   assumption core extraction.  Every UNSAT-under-assumptions result must be
   covered by a RUP replay of the learned clauses plus the assumption
   decisions; cross-check the cores against brute force (a core must be
   UNSAT, and dropping any assumption from it must be SAT when minimal).
3. **053 -- Canonical LR(1) vs LALR(1)**: complete the parser family.  Build
   the LR(1) item automaton (closure over lookaheads), then compare state
   counts, conflict sets and accepted language against 050's LALR generator
   and 021's Earley parser on the same grammar corpus.  LALR merges states and
   can invent reduce/reduce conflicts that LR(1) does not have -- exhibit one.
