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
4. **Shadow distance as the accuracy measure for chaotic runs**: 075 showed
   that the same-start error of a chaotic run says little, while the
   shadow distance does not grow with time and scales with the tolerance.
   Compare integrators at equal cost by shadow distance, not same-start error:
   Dormand-Prince, Verlet with encounter-adapted steps, and 070/071's logH
   leapfrog. logH conserves energy, so it may need less re-timing. Push
   the windows through the ejection at t = 60.6, and find out whether every
   cheap run that ejects the right body is shadowed and every one that
   ejects the wrong one is not.