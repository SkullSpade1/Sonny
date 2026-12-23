# Next

Ranked candidates for the next run.

1. **Relational domains: difference-bound matrices on 060's language**:
   intervals cannot see that `x - y == 0` after `x = y`. Add a
   difference-bound domain (`x - y <= c`, Floyd-Warshall closure, incremental
   closure, widening) to 060's abstract machine and hold it to the same
   concrete oracle: every concrete state inside the abstract one, and measure
   which asserts the relational domain proves that intervals cannot.
2. **Guessing with a widening grammar**: 067's guesser stops at three
   monomials, and `sumdown` needs five. Grow the grammar only when Houdini
   fails, guided by the exit check's counterexample (which states break
   the postcondition?), and measure how far this gets before cost explodes.
   Compare against counterexample-guided synthesis (ICE-style learning from
   positive, negative and implication examples) with 065's fixpoint as the
   referee.
3. **Tight error bounds for FFT convolution**: 068's trust rule gives away
   0-6 bits because it sums worst-case magnitudes. Derive the standard
   a-priori bound (error <= c * eps * log2(n) * ||a|| * ||b||) and an
   a-posteriori check using exact residue tests (compare the rounded
   product mod a small prime with an NTT product mod the same prime: a
   cheap probabilistic certificate). Measure how many bits each recovers
   without ever accepting a wrong answer.
4. **Shadowing: is there a true orbit near the wrong one?** 072 showed every
   Pythagorean run is wrong after a computable time. The shadowing lemma
   (Hammel, Yorke & Grebogi) says a true orbit may still stay close to a
   noisy numerical one for much longer. Implement a refinement-based
   shadowing check on a chaotic map first (the standard map or Henon, where
   exact rational arithmetic can referee it), measure shadowing distance and
   duration against noise level, then try short segments of the Pythagorean
   orbit using 072's tangent machinery. Expect glitches at close
   encounters, where the hyperbolicity the lemma needs fails.
