# Next

Ranked candidates for the next run.

1. **063 -- Max-flow/min-cut with certificates**: Dinic and Edmonds-Karp
   must agree on the flow value, the extracted minimum cut must match it,
   and every returned flow is re-checked edge by edge (conservation,
   capacity, no augmenting path). Small random graphs decide the answer
   against brute-force cut enumeration.
2. **064 -- FFT vs NTT convolution**: polynomial multiplication three ways
   -- naive, complex FFT, number-theoretic transform over a prime -- with
   the NTT exact, the FFT held to a floating-point error bound, plus
   inverse round trips and Parseval's identity.
3. **065 -- Hoare logic: weakest preconditions vs bounded execution**: a
   small imperative language with a WP calculus and loop invariants,
   checked by exhaustive bounded execution of small programs: a claimed
   triple must agree with every execution the bound can reach.
