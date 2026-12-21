# Next

Ranked candidates for the next run.

1. **056 -- Min-cost max-flow with certificates**: successive shortest
   paths (potentials after a Bellman-Ford warm start) and cycle canceling,
   each answer carrying an optimality certificate -- a feasible flow, dual
   potentials, and complementary slackness -- checked independently.
   Cross-check the optimal cost against 044's exact simplex on random small
   graphs, and against brute-force flow enumeration on tiny ones.
2. **057 -- Linearizability of a simulated lock-free queue**: extend 055 by
   generating histories from an actually interleaved implementation (a
   Michael-Scott queue plus seeded buggy variants under a random
   scheduler), so the checker is fed real overlap patterns instead of
   padded ones -- and the seeded bugs must be the ones it catches.
3. **058 -- A mini dependently-typed kernel**: NbE-based type checking for
   a Pi/Sigma core, every definition re-checked by a naive
   substitution-based checker, and random well-typed terms generated from
   contexts to hold the two against each other.
