# Next

Ranked candidates for the next run. 38 experiments on main.

1. **045 -- Branch and bound on top of the simplex**: depth on 044. Add
   integer restrictions and branch-and-bound with the LP relaxation as the
   bound; test against brute force on small integer programs and record
   the node count on knapsack instances. With the exact LP solver every
   bound is a certified one.
2. **045 -- A barrier method against the simplex**: solve the same LPs with
   a primal-dual interior-point method over floats, then polish the
   approximate solution into the exact certificate with the simplex. The
   interesting question is how many digits the barrier gets you for free
   and where the crossover is.
3. **045 -- A Merkle transparency log**: an RFC 6962-style append-only log
   with inclusion and consistency proofs, each verified by an independent
   verifier, plus a monitor that detects a split view (two different roots
   for the same tree size).
