# Next

Ranked candidates for the next run.

1. **Relational domains: difference-bound matrices on 060's language**:
   intervals cannot see that `x - y == 0` after `x = y`. Add a
   difference-bound domain (`x - y <= c`, Floyd-Warshall closure, incremental
   closure, widening) to 060's abstract machine and hold it to the same
   concrete oracle: every concrete state inside the abstract one, and measure
   which asserts the relational domain proves that intervals cannot.
2. **Buying the FFT's bits back: split limbs and error-free products**:
   064 found the complex FFT goes wrong just under 2^53. Split each
   coefficient into 15-16 bit halves (three or four FFTs instead of one),
   or use real-input packing, and measure how far each trick moves the
   failure line -- held to 064's `crt_mul` as the exact oracle, and to the
   same two-part trust rule (rounding distance and magnitude bound).
3. **Invariant inference on 065's machine words**: 065 found that a correct
   hand-written invariant can still give thousands of states away. Infer loop
   invariants automatically -- Houdini-style pruning of a candidate pool of
   linear (in)equalities, then interpolation-flavoured strengthening -- and
   measure each inferred invariant's precondition against 065's exact
   greatest fixpoint: how close does inference get to weakest?
