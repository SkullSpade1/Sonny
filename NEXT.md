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
4. **Measuring chaos directly: Lyapunov exponents**: 071 saw the prediction
   horizon grow by ~9 time units per decade of tolerance on the Pythagorean
   problem, from just two points. Measure the maximal Lyapunov exponent
   properly (tangent-map / variational equations, with Benettin
   renormalisation) for the Pythagorean problem and for a perturbed
   figure-eight (stable, so the exponent should be ~0), and check it against
   the horizon-vs-tolerance slope across many tolerances. The two
   estimates are independent, so each can referee the other.
