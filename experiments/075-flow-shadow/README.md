# 075 -- Shadowing a flow: is the wrong three-body orbit close to a true one?

073 showed that a double-precision Hénon orbit, wrong after 75 steps, stays
within 1e-14 of *some* true orbit for 10,000 steps. This experiment asks the
same of the Pythagorean three-body problem. There, 071 saw Dormand-Prince at
rtol 1e-6 leave the true orbit of its own starting point (by 1e-2) at
t = 18.8. Is that run still a faithful picture of a different true orbit?

## How

- **The flow as a map.** The orbit is cut into segments, and the
  segment-length flow map `Phi` plays the part of the Hénon map. A cheap run
  sampled at the segment ends is a pseudo-orbit with one-step errors
  `e_k = p_{k+1} - Phi(p_k)`.
- **Smallest-correction Newton.** Phase space has 12 dimensions, and
  several directions are neither stable nor unstable: energy, momentum,
  angular momentum, and the shift along the orbit. So 073's stable/unstable
  split does not apply. Each Newton step instead takes the smallest
  correction that removes the linearised errors,
  `phi_{k+1} - D_k phi_k = -e_k` with `sum |phi_k|^2` minimal. Here `D_k`
  is the segment's 12x12 Jacobian, from the variational equations with
  072's analytic Jacobian of the acceleration. The solution is
  `phi = A^T lambda` with a block-tridiagonal `A A^T`, solved by the block
  Thomas algorithm in O(N).
- **Re-timing** (Quinlan & Tremaine, 1992). Each segment may also change
  its length by `tau_k`, which adds a column `f_k` (the vector field) to the
  constraint. Every integrator runs slightly fast or slow. Without
  re-timing, the shadow is forced onto the cheap run's clock, and the
  correction grows along the orbit.
- **Finer segments at close encounters.** A segment in which two bodies come
  within 0.02 is cut into 8. Across a long segment through a close
  encounter, the flow map is too nonlinear for Newton.
- **Two phases.** The errors are first measured with a double-precision
  flow (Dormand-Prince at rtol 1e-12), down to its floor: 1e-10 to 1e-9
  here, limited by the closest encounter. Then they are measured with 074's Taylor
  integrator at 34 digits, down to 1e-23 or below. The Jacobians stay in
  doubles and are recomputed every iteration.
- **The referee.** Start from the refined first point and integrate with
  074's integrator at 40 digits along the re-timed segments. This makes no
  use of the refinement. Then measure how far that true orbit ever gets
  from the cheap run.

`taylor.py`, `lyapunov.py`, `threebody.py`, `adaptive.py` and
`integrators.py` are verbatim copies of 074's, 072's, 071's, 070's and
069's code. Standard library only.

## What is checked

- The block-tridiagonal solver against a brute-force minimum-norm solve,
  with and without the re-timing columns, and its constraints.
- The flow Jacobian against central finite differences. The double and
  Taylor flows agree to 1e-10 over 0.5.
- On a short window (t = 0..2, rtol 1e-5): refinement converges to 1e-17.
  The referee's true orbit matches the refined orbit to 1e-15 and stays
  within twice `delta` of the cheap run. Refining a true orbit moves it by
  less than 1e-13. A pseudo-orbit with a 0.01 jump gets no close shadow.

10 tests, about 25 seconds. The default demo (rtol 1e-6) takes about 5
minutes; `--long` adds rtol 1e-7 and 1e-8 and the run without the fixes
(about 15 minutes).

## What was found (`python3 main.py --long`)

```
Pythagorean problem: cheap Dormand-Prince runs, and true orbits that shadow them
(segments of 0.2, cut into 8 where two bodies come within 0.02; segment lengths re-timed)

  rtol 1e-06, t = 0..30 (185 segments):
    refinement, largest one-step error: 5e-04, 3e-05, 6e-09, 2e-09, 4e-10, 4e-10, 3e-10, 1e-15, 2e-21, 2e-27
    converged: True; segment times moved by at most 1.8e-02
    referee: the 40-digit true orbit from the refined start is within 3e-24 of the refined orbit
    the true orbit of the cheap run's own start leaves it (1e-2) at t = 18.8
    distance from the cheap run:   t       0      5     10     15     20     25     30
      same-start true orbit           0e+00  8e-05  9e-04  1e-03  2e-02  2e-02  6e-02
      shadowing true orbit            2e-03  2e-03  1e-03  3e-04  4e-03  2e-03  2e-03
    shadow distance (max) 3.6e-03

  rtol 1e-07, t = 0..40 (235 segments):
    refinement, largest one-step error: 5e-05, 3e-07, 7e-11, 3e-10, 6e-10, 4e-15, 4e-20, 2e-26
    converged: True; segment times moved by at most 2.0e-03
    referee: the 40-digit true orbit from the refined start is within 1e-23 of the refined orbit
    the true orbit of the cheap run's own start leaves it (1e-2) at t = 27.8
    distance from the cheap run:   t       0      5     10     15     20     25     30     35     40
      same-start true orbit           0e+00  2e-05  1e-04  6e-05  2e-03  2e-03  6e-03  1e-02  2e-01
      shadowing true orbit            2e-04  2e-04  1e-04  5e-05  3e-04  2e-04  1e-04  1e-04  2e-04
    shadow distance (max) 3.4e-04

  rtol 1e-08, t = 0..50 (292 segments):
    refinement, largest one-step error: 3e-06, 3e-09, 3e-10, 1e-09, 2e-09, 1e-12, 6e-18, 2e-23
    converged: True; segment times moved by at most 1.4e-04
    referee: the 40-digit true orbit from the refined start is within 6e-20 of the refined orbit
    the true orbit of the cheap run's own start leaves it (1e-2) at t = 40.2
    distance from the cheap run:   t       0      5     10     15     20     25     30     35     40     45     50
      same-start true orbit           0e+00  4e-07  3e-06  5e-06  1e-04  1e-04  4e-04  6e-04  9e-03  1e-01  2e+00
      shadowing true orbit            4e-05  2e-05  1e-05  6e-06  2e-05  8e-06  6e-06  4e-06  5e-06  1e-05  2e-05
    shadow distance (max) 3.7e-05

  without the two fixes (uniform 0.2 segments, no re-timing), rtol 1e-6:
    refinement, largest one-step error: 1e-03@t=15.8, 7e-03@t=17.0, 2e-02@t=1.6, 9e-02@t=14.6, 1e-03@t=15.8, 7e-03@t=17.0, 2e-02@t=1.6, 1e-01@t=14.6
    converged: False
```

**Each cheap run is shadowed well past the point where it goes wrong.**

| rtol | same-start orbit leaves it (1e-2) | shadowed over | shadow distance | clock shift |
| --- | --- | --- | --- | --- |
| 1e-6 | t = 18.8 | 0..30 | 3.6e-3 | 1.8e-2 |
| 1e-7 | t = 27.8 | 0..40 | 3.4e-4 | 2.0e-3 |
| 1e-8 | t = 40.2 | 0..50 | 3.7e-5 | 1.4e-4 |

- **Flat, not growing.** The true orbit of each cheap run's own starting
  point drifts away steadily, by 2 at t = 50 for rtol 1e-8. A different
  true orbit stays at a roughly constant distance from the run the whole
  way (between 4e-6 and 4e-5 for rtol 1e-8).
- **Scales with the tolerance.** Both the shadow distance and the clock
  shift fall about 10x per decade of tolerance.
- **Refereed.** Each shadow was integrated directly at 40 digits from its
  refined start. It reproduces the refined orbit to between 6e-20 and
  3e-24, so the claims do not rest on the refinement.
- **Where the run starts.** The shadow starts some distance from the cheap
  run's start (2e-3 for rtol 1e-6). The minimum-norm correction spreads the
  cheap run's errors over the whole window, the start included.

**Both fixes were needed.** With uniform 0.2 segments and no re-timing,
refinement of the rtol 1e-6 run makes the largest error *worse*, from 1e-3
at the t = 15.8 closest encounter (bodies 4.1e-4 apart) to 0.1. While
building this, a 0.05-segment window through that encounter converged for
rtol 1e-7, but full 50-unit windows still failed without re-timing. I did
not separate the two fixes' effects further.

**What "shadowed" means here.** A shadow distance of 3.6e-3 (rtol 1e-6) is
larger than the 4.1e-4 closest approach at t = 15.8. So that run is a
faithful picture of a true orbit at the scale of the overall motion, but
not of the fine geometry of its closest encounter. At rtol 1e-8 the shadow
distance (3.7e-5) is ten times smaller than the encounter.

## Limits

- "Shadowed" is measured at the segment ends (every 0.2, or 0.025 near
  encounters), pairing each cheap-run point with the shadow at its re-timed
  time. Between segment ends the comparison is not made.
- The two fixes are a heuristic for this problem (the 0.02 encounter
  threshold, cutting into 8 pieces). Failures without them are failures of
  Newton's method, not proofs that no shadow exists.
- Windows end at 30, 40 and 50, before the ejection at t = 60.6. Longer
  windows and the ejection itself were not tried.

## Later corrections (2027-01-01)

The shadow distance above was taken only at segment ends. The demo now also
compares the two orbits at every integration step of the cheap run. Each
step is paired with the shadow at the same fraction of the re-timed segment.

| rtol | max, segment ends | max, every step | min, segment ends | min, every step |
|---|---|---|---|---|
| 1e-6 | 3.6e-3 | 3.6e-3 | 1.4e-4 | 1.2e-4 |
| 1e-7 | 3.4e-4 | 3.4e-4 | 2.0e-5 | 2.0e-5 |
| 1e-8 | 3.7e-5 | 3.7e-5 | 2.0e-6 | 2.0e-6 |

**The published shadow distances do not change.** The demo's other numbers
are also the same. Two statements above were wrong, though:

- **The range for rtol 1e-8** is 2.0e-6 to 3.7e-5, not "between 4e-6 and
  4e-5". The old range was read off the printed table, which has a row only
  every 5 time units. So the distance does not grow with time, but "flat"
  and "roughly constant" overstate it: it varies by a factor of 17 to 31
  within a run.
- **The closest encounter is followed at rtol 1e-6 too.** The README
  compared the largest distance of the whole run (3.6e-3, at t = 20) with
  the 4.1e-4 approach at t = 15.8, and concluded that the encounter's fine
  geometry was lost. Compared at the encounter itself, it is not:

| rtol | bodies apart | shadow away | separation off by |
|---|---|---|---|
| 1e-6 | 4.1e-4 | 1.2e-4 | 1.8e-5 (4%) |
| 1e-7 | 4.1e-4 | 4.0e-5 | 1.1e-6 (0.3%) |
| 1e-8 | 4.1e-4 | 3.9e-6 | 6.4e-7 (0.2%) |

"Separation off by" compares the vector between the two close bodies in the
cheap run and in its shadow, at the cheap run's closest step.

Still not measured: between two steps of the cheap run, where it has no
value without interpolation. Those steps are up to 0.13 long in quiet
stretches and very short at encounters.

There are now 13 tests. One uses a single segment through the t = 3.8
encounter, where the distance peaks inside the segment at more than twice
its value at the end, and checks that the peak is seen.

## Later corrections (2027-01-02)

The true orbit first passes the escape test at t = 59.76, not at the 60.6
given under Limits (see 071 and 074). 080 takes these three runs through to
t = 70 and beyond. All three are still shadowed, and none of them ejects a
body by then.
