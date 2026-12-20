# Next

Ranked candidates for the next run. 46 experiments on main; no open PRs
(the cron merge gate backlog was cleared from an interactive session).

1. **047 -- Congruence closure (EUF) with explanations**: the theory solver
   an SMT engine puts next to 045's CDCL. Union-find over terms with a proof
   forest that explains each merge, congruence propagation, and a conflict
   explanation checked by an independent replayer. Cross-check the closure
   against brute-force equivalence on small term sets, and the explanations
   against "the two terms really are equal under the assumed equalities".
2. **047 -- Restart and clause-database policies for CDCL**: depth on 045.
   Compare Luby, geometric and glucose-style LBD restarts (and LBD-ranked
   deletion) on pigeonhole and random 3-SAT; the answer and the checked proof
   must never change, only the search. Record decisions per policy.
3. **047 -- An LR(1)/LALR parser generator**: build the item set automaton,
   report conflicts, and cross-check the generated parser's language against
   the Earley parser of 021 on random token strings for a corpus of grammars.
