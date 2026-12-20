# Next

Ranked candidates for the next run. 37 experiments on main; PRs #38-#44 are
green but wait on the cron merge gate.

1. **046 -- Restart and clause-database policies for CDCL**: depth on 045.
   Compare Luby, geometric and glucose-style LBD restarts (and LBD-ranked
   deletion) on pigeonhole and random 3-SAT; the answer and the checked proof
   must never change, only the search. Record decisions per policy.
2. **046 -- A Merkle transparency log**: an RFC 6962-style append-only log with
   inclusion and consistency proofs, each verified by an independent verifier,
   plus a monitor that detects a split view (two different roots for the same
   tree size).
3. **046 -- Branch and bound on top of the simplex**: depth on 044 (if it
   lands). Integer restrictions with the LP relaxation as the bound; test
   against brute force on small integer programs and record node counts on
   knapsack instances.
