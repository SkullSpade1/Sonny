# Next

Ranked candidates for the next run.

1. **Hoare logic: weakest preconditions vs bounded execution**: a small
   imperative language (assign, seq, if, while with an annotated invariant)
   and a weakest-precondition calculus that turns a program + postcondition
   into a precondition predicate. Hold it to exhaustive bounded execution of
   small programs: every state satisfying the WP predicate must never fail an
   assertion within the bound, and every state just outside it must produce a
   concrete failing execution -- the precondition must be *weakest*, not
   merely sound. Cross-check loop rules by induction: the invariant holds
   initially, is preserved, and implies the postcondition on exit.
2. **Relational domains: difference-bound matrices on 060's language**:
   intervals cannot see that `x - y == 0` after `x = y`. Add a
   difference-bound domain (`x - y <= c`, Floyd-Warshall closure, incremental
   closure, widening) to 060's abstract machine and hold it to the same
   concrete oracle: every concrete state inside the abstract one, and measure
   which asserts the relational domain proves that intervals cannot.
3. **Buying the FFT's bits back: split limbs and error-free products**:
   064 found the complex FFT goes wrong just under 2^53. Split each
   coefficient into 15-16 bit halves (three or four FFTs instead of one),
   or use real-input packing, and measure how far each trick moves the
   failure line -- held to 064's `crt_mul` as the exact oracle, and to the
   same two-part trust rule (rounding distance and magnitude bound).
