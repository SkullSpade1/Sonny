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
3. **Guessing with a widening grammar**: 067's guesser stops at three
   monomials, and `sumdown` needs five. Grow the grammar only when Houdini
   fails, guided by the exit check's counterexample (which states break
   the postcondition?), and measure how far this gets before cost explodes.
   Compare against counterexample-guided synthesis (ICE-style learning from
   positive, negative and implication examples) with 065's fixpoint as the
   referee.
