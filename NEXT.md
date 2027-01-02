# Next

Ranked candidates for the next run.

1. **Tight error bounds for FFT convolution**: 068's trust rule gives away
   0-6 bits because it sums worst-case magnitudes. Derive the standard
   a-priori bound (error <= c * eps * log2(n) * ||a|| * ||b||) and an
   a-posteriori check using exact residue tests (compare the rounded
   product mod a small prime with an NTT product mod the same prime: a
   cheap probabilistic certificate). Measure how many bits each recovers
   without ever accepting a wrong answer.
2. **Shadow distance as the accuracy measure for chaotic runs**: 075 showed
   that the same-start error of a chaotic run says little, while the
   shadow distance does not grow with time and scales with the tolerance.
   Compare integrators at equal cost by shadow distance, not same-start error:
   Dormand-Prince, Verlet with encounter-adapted steps, and 070/071's logH
   leapfrog. logH conserves energy, so it may need less re-timing. Push
   the windows through the ejection at t = 60.6, and find out whether every
   cheap run that ejects the right body is shadowed and every one that
   ejects the wrong one is not.