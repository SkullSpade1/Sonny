# 073 -- Shadowing: is there a true orbit near the wrong one?

072 showed that a computed orbit of a chaotic system leaves the true orbit
of its own starting point after a time set by the Lyapunov exponent. The
Hénon map (`x' = 1 - 1.4 x^2 + y`, `y' = 0.3 x`) stretches errors by about
`e^0.42` per step, so a double-precision orbit is wrong in every digit after
about 80 steps.

The shadowing lemma (Anosov and Bowen; made computational by Hammel, Yorke &
Grebogi, 1987-88, and Grebogi, Hammel, Yorke & Sauer, 1990) says such an
orbit can still be right about something. For a hyperbolic system, every
orbit with small one-step errors stays close to *some* true orbit, just not
the one that starts from the same point. This experiment finds those true
orbits and checks each claim independently.

## How

- **`refine()`** runs Newton's method on the whole orbit at once. It splits
  the one-step errors along the unstable and stable directions, then carries
  the stable parts of the correction forward and the unstable parts
  backward, so no part of the correction ever grows. Done in Python's
  `Decimal` arithmetic, the one-step error falls quadratically down to the
  working precision.
- **The referee, `direct()`,** takes the first point of the refined orbit
  and simply iterates the exact map. It uses enough digits (0.2 per step
  plus 40) that the iteration cannot go wrong, which is confirmed by
  running it again with 30 more digits. If that true orbit stays within
  `delta` of the computer's orbit at every step, the computer's orbit was
  shadowed. No part of the refinement is trusted.

Standard library only. The computer's orbit uses the double nearest to 1.4,
so it is a noisy orbit of the exact map with that rounding included.

## What is checked

- The map's inverse and the Jacobian (against a finite difference at 50
  digits). The unstable and stable directions are carried exactly by the
  Jacobian. The two exponents sum to `log 0.3`, as they must because the
  determinant is constant, and the unstable one is the published 0.42.
- On a 300-step orbit: the same-start true orbit leaves it before step 120.
  Refinement converges quadratically (the gain in digits grows by 1.5x or
  more per iteration). The referee's true orbit stays within 1e-13 of the
  computer's orbit, and its two precisions agree to 1e-20.
- Controls: refining an orbit that is already true moves it by less than
  1e-35. An orbit spliced from two unrelated pieces (a real jump) gets no
  shadow. The shadow distance grows with the noise.
- A failure: the one noisy orbit in 30 that cannot be shadowed gets stuck
  within 2 steps of its sharpest near-tangency.

14 tests, under a second. The demo takes about 10 seconds; `--long` adds a
300,000-step orbit and a 10,000-step direct referee at 2040 digits (about 3
minutes).

## What was found

```
Henon map, a = 1.4, b = 0.3: a 1000-step double-precision orbit
  exponents over 5000 steps: lambda_u = 0.415, lambda_s = -1.619, sum -1.204 (log b = -1.204 exactly)
  the true orbit of the same starting point leaves it (by 1e-2) at step 75
  refinement at 240 digits: one-step error by iteration 4e-16, 4e-29, 5e-54, 5e-104, 7e-204, 4e-239
  refined orbit moved delta = 5.6e-15 from the computed one
  referee: the refined start, iterated directly, stays within 5.6e-15 of the computed orbit for all 1000 steps (two precisions agree to 2e-64)

longer orbits (refinement at 40 digits, no direct referee):
    steps    delta  min sine(u, s)  delta x sine
     1000  5.6e-15         1.1e-02       6.3e-17
    10000  4.8e-14         1.5e-03       7.4e-17
   100000  5.0e-13         2.2e-04       1.1e-16

shadow distance against noise (1000 steps, 5 seeds each):
    noise  shadowed  median delta  max delta  delta/noise
    1e-14       5/5       5.0e-12    7.6e-12        504.4
    1e-12       5/5       4.1e-10    6.0e-10        408.2
    1e-10       5/5       2.4e-08    6.5e-08        237.9
    1e-08       5/5       4.3e-06    1.3e-05        425.2
    1e-06       4/5       1.2e-04    2.1e-04        118.8
    1e-04       1/5       3.6e-03    3.6e-03         36.4
    1e-03       0/5

where shadowing is hard: 30 noisy orbits (noise 1e-8, 1000 steps)
  shadowed: 29/30; correlation of log(delta) with log(smallest sine between stable and unstable directions): -0.79
  delta x smallest sine / noise: median 0.78, range 0.07-1.63
  smallest sine 1.9e-05 (step 360) -> delta 6.3e-05; no shadow found: refinement stuck at step 361
  smallest sine 2.5e-04 (step 588) -> delta 1.3e-05
  smallest sine 4.1e-04 (step 545) -> delta 1.5e-05
```

With `--long`:

```
   300000  1.3e-11         9.1e-06       1.2e-16
  referee at 10000 steps (2040 digits): the direct true orbit stays within 4.8e-14 (two precisions agree to 7e-228)
```

**The wrong orbit is shadowed by a true one, very closely.** The true
orbit of the computer's own starting point leaves it by step 75. Yet a
different true orbit stays within 5.6e-15 of the computer's orbit for all 1000 steps. At 10,000 steps the distance is
4.8e-14, checked by iterating that orbit directly at 2040 digits. So the
computed orbit is not a picture of the orbit it claims to be, but it is a
faithful picture of *an* orbit of the map. Refinement makes this cheap to
confirm: five Newton iterations take the one-step error from 4e-16 to
4e-239.

**The shadow distance is set by the worst near-tangency.** The Hénon map is
not uniformly hyperbolic: its stable and unstable directions sometimes
nearly line up. Longer orbits meet sharper near-tangencies, and the shadow
distance grows to match. `delta x (smallest sine between the directions)`
stays near the noise level: 6e-17 to 1.2e-16 for the computer's own orbit,
from 1,000 to 300,000 steps. Across 30 noisy orbits at noise 1e-8, the
median of `delta x sine / noise` is 0.78 (range 0.07 to 1.6), and log
`delta` correlates with log sine at -0.79. A rule of thumb that held here
is `delta ~ noise / sine`.

**The shadow distance grows linearly with noise, until shadowing fails.**
From noise 1e-14 to 1e-8, `delta` is a steady 200-500 times the noise. That
is linear, not the square-root law Hammel, Yorke & Grebogi found for the
logistic map, which has a critical point rather than a near-tangency. At
noise 1e-6 one orbit in five cannot be shadowed. At 1e-4 four in five
cannot, and at 1e-3 none can.

**Where shadowing fails, it fails at a tangency.** The one orbit in 30 at
noise 1e-8 with no shadow has its sharpest near-tangency (sine 1.9e-5) at
step 360. Refinement stalls with its largest remaining one-step error at
step 361, and running 60 iterations instead of 12 does not get it past a
floor near 3e-9. This is the "glitch" of the shadowing literature: a step
whose error no nearby true orbit can absorb. At larger noise the stuck step
is not always next to the sharpest tangency, because by then the refinement
has wandered far from where it started.

## Limits

- "No shadow found" means Newton refinement did not converge. It does not
  prove that no shadow exists, although the stall at a tangency is what the
  theory predicts.
- One map with one set of parameters. Hénon at these values is chaotic but
  not uniformly hyperbolic, which is the interesting case, but the
  numbers here do not carry over to other systems.
- The direct referee needs about 0.2 digits per step, so it was run up to
  10,000 steps. The longer orbits rest on refinement alone.
- NEXT.md suggested trying short segments of 071's Pythagorean orbit. That
  needs a flow version of the refinement (the time direction is neutral, and
  close encounters are the three-body version of a tangency), so it is left
  for a later experiment.
