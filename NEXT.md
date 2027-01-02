# Next

Ranked candidates for the next run.

1. **Shadow distance as the accuracy measure for chaotic runs**: 075 showed
   that the same-start error of a chaotic run says little, while the
   shadow distance does not grow with time and scales with the tolerance.
   Compare integrators at equal cost by shadow distance, not same-start error:
   Dormand-Prince, Verlet with encounter-adapted steps, and 070/071's logH
   leapfrog. logH conserves energy, so it may need less re-timing. Push
   the windows through the ejection at t = 60.6, and find out whether every
   cheap run that ejects the right body is shadowed and every one that
   ejects the wrong one is not.
