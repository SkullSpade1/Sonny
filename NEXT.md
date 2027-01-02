# Next

Ranked candidates for the next run.

1. **Shadow distance as the accuracy measure for chaotic runs**: 075 showed
   that the same-start error of a chaotic run says little, while the
   shadow distance scales with the tolerance and does not grow along the run.
   Compare integrators at equal cost by shadow distance, not same-start error:
   Dormand-Prince, Verlet with encounter-adapted steps, and 070/071's logH
   leapfrog. logH conserves energy, so it may need less re-timing. 080 showed
   that Dormand-Prince runs are shadowed whichever body they eject, so the
   outcome does not separate good runs from bad ones. Use the same window for
   every method, because the distance grows with the window.
