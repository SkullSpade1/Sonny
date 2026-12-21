# Next

Ranked candidates for the next run.

1. **FFT vs NTT convolution**: polynomial multiplication three ways -- naive
   O(n^2), a complex Cooley-Tukey FFT, and a number-theoretic transform over
   a prime -- with the naive product as the oracle. The NTT is exact modulo
   the prime; the FFT is held to a measured floating-point error bound;
   check inverse round trips, Parseval's identity, and that both transforms
   agree with naive on random polynomials. The question: where does the FFT
   stop being trustworthy, and how far does the NTT carry exactness before
   the modulus wraps?
2. **Hoare logic: weakest preconditions vs bounded execution**: a small
   imperative language (assign, seq, if, while with an annotated invariant)
   and a weakest-precondition calculus that turns a program + postcondition
   into a precondition predicate. Hold it to exhaustive bounded execution of
   small programs: every state satisfying the WP predicate must never fail an
   assertion within the bound, and every state just outside it must produce a
   concrete failing execution -- the precondition must be *weakest*, not
   merely sound. Cross-check loop rules by induction: the invariant holds
   initially, is preserved, and implies the postcondition on exit.
3. **Relational domains: difference-bound matrices on 060's language**:
   intervals cannot see that `x - y == 0` after `x = y`. Add a
   difference-bound domain (`x - y <= c`, Floyd-Warshall closure, incremental
   closure, widening) to 060's abstract machine and hold it to the same
   concrete oracle: every concrete state inside the abstract one, and measure
   which asserts the relational domain proves that intervals cannot.
