# 072 -- Lyapunov exponents: measuring chaos directly

071 found that every integrator loses the Pythagorean three-body problem at
some finite time, and that a 1000x tighter tolerance buys only a few more
time units. That is what exponential divergence predicts. An error `e` grows
like `e * exp(lambda t)`, so the time until it reaches a fixed size grows
only like `log(1/e) / lambda`. This experiment measures that growth
directly, and then asks whether it explains the horizons 071 saw.

## How

- **Tangent (variational) equations.** Alongside the orbit `(q, v)`, the
  driver integrates a tangent vector `(dq, dv)` with `dq' = dv` and
  `dv' = J(q) dq`, where `J` is the analytic Jacobian of the acceleration.
  Every 0.1 time units it renormalises the vector to length 1 (Benettin et
  al., 1980) and adds up the logs of the growth. That sum is `G(t)`, and
  `G(t)/t` is the finite-time Lyapunov exponent.
- **A shadow orbit.** A second orbit starts `d0` away, is pulled back to
  `d0` every 0.1 and is scored the same way. It needs no Jacobian, so it
  checks the Jacobian code as well as the method.

Both run inside one Dormand-Prince driver (070's `dp_step`) that lands
exactly on the renormalisation times. Its step-size control looks only at
the base orbit, so the tangent vector or shadow does not change the orbit
being measured. `threebody.py`, `adaptive.py` and `integrators.py` are
verbatim copies of 071's, 070's and 069's `main.py`.

## What is checked

- The Jacobian-vector products (N-body and Kepler) against central finite
  differences, and Newton's third law for the N-body one (the mass-weighted
  sum of the change in acceleration is zero).
- Systems with known answers. The **oscillator** flow is a rotation, so a
  tangent vector keeps its length (`G` stays within 1e-8 of 0). At the
  **saddle** `q'' = q` the exponent is exactly 1. In **Kepler**, growth is
  linear in `t` because the period depends on the energy (100 orbits grow
  5x as much as 20). The **figure-eight**'s growth is linear too (10
  periods grow 2x as much as 5).
- The driver: the base orbit with a tangent vector riding along matches a
  1e-13 reference after one figure-eight period, and the renormalisation
  lands on every mark.
- On the Pythagorean problem, a shadow at `d0 = 1e-6` agrees with the
  tangent run to within 0.2 in `G`, a shadow at `d0 = 1e-2` overestimates
  by more than 5, and finite-time growth can shrink (`G(15) < G(10)`).

15 tests, about 4 seconds. The demo (`python3 main.py`) takes about a minute;
`--long` adds the nudge test below (about 30 seconds more).

## What was found

```
known answers (tangent method, dt = 0.1):
  oscillator, t = 100: G = -8.3e-10   (exactly 0: the flow is a rotation)
  saddle at its fixed point: (G(20) - G(10)) / 10 = 1.000000002   (exactly 1)
  Kepler e = 0.5: growth x800.6 after 10 orbits, x8071.5 after 100: ratio 10.08 (linear growth gives 10)

figure-eight (linearly stable):
    5 periods: growth x  149.1, G/t = 0.1582
   10 periods: growth x  298.5, G/t = 0.0901
   25 periods: growth x  743.3, G/t = 0.0418
   50 periods: growth x 1479.6, G/t = 0.0231
  (growth linear in t, as for Kepler, so G/t -> 0 like log(t)/t)

Pythagorean problem: growth G(t) of a tangent vector, and of a shadow
orbit started d0 away (both renormalised every 0.1)
                 t      5     10     15     20     25     30     35     40     45     50
           tangent   0.84   3.29   2.92   4.22   3.36   4.15   7.74   9.20  11.54  14.95
   shadow d0=1e-02   8.06  16.44  19.14  37.01  40.35  49.15  54.70  55.28  60.89  66.28
   shadow d0=1e-04   0.73   5.13   4.01   4.88   4.92   8.06  13.76  14.91  17.27  20.64
   shadow d0=1e-06   0.83   3.18   2.93   4.11   3.31   4.25   7.44   8.95  11.30  14.71
   shadow d0=1e-08   0.83   3.27   2.90   6.51   6.08   7.82  12.65  13.79  16.09  19.49
   shadow d0=1e-10   3.90   8.79   9.34  17.39  16.18  24.48  30.05  31.21  33.47  38.50
  least-squares slope of the tangent G over [5, 50]: lambda = 0.285 (e-folding time 3.5)
  the same with the first coordinate of the start nudged by 1e-15 (G at t = 50):
    nudge +1e-15: tangent 14.96, shadow 1e-6 15.01, shadow 1e-8 21.59
    nudge -1e-15: tangent 14.95, shadow 1e-6 15.15, shadow 1e-8 20.27
    nudge +2e-15: tangent 14.95, shadow 1e-6 15.28, shadow 1e-8 21.17

referee: plain dopri5 at each rtol against a 1e-13 reference
  1. at a fixed time the error is proportional to rtol: log(error / rtol) by time
              rtol      5     10     15     20     25     30     35     40     45     50
             1e-07    5.1    7.0    6.3   10.0   10.0   10.9   11.5      -      -      -
             1e-09    4.8    6.3    7.0    9.7    9.7   10.6   11.1   13.8      -      -
             1e-11    5.4    7.0    7.3   10.0   10.0   10.9   11.3   14.0   16.6   19.5
              G(t)    0.8    3.3    2.9    4.2    3.4    4.2    7.7    9.2   11.5   15.0
  2. log(error) of the 1e-11 run against G(t), t >= 5: slope 0.90 (1 if the tangent growth is the whole story), correlation 0.965
  3. so the 1e-11 error curve, scaled by rtol, predicts every other run's horizon (threshold 1e-2):
     rtol  observed  predicted
    1e-04       2.5        3.6
    1e-05       3.8        6.8
    1e-06      18.8       18.9
    1e-07      27.8       27.8
    1e-08      40.1       37.6
    1e-09      44.7       44.4
    1e-10      47.4       46.0
  071's "references at 1e-10 and 1e-13 agree to 1e-3 until 44.7": predicted 44.4
```

**The known answers come out right.** The oscillator holds `G` at 8e-10,
the saddle gives 1.000000002, Kepler's growth ratio is 10.08 where linear
growth gives 10, and the figure-eight grows linearly (about 30x per period).
So its finite-time exponent falls like `log(t)/t`, the signature of a stable
orbit and not of chaos.

**The Pythagorean problem is chaotic, but not at a steady rate.** The
tangent vector grows by `e^15` (3 million times) by t = 50. Its least-squares
rate is 0.285 (an e-folding time of 3.5). The growth is far from steady: it
comes in bursts at close encounters, and `G` actually falls between t = 10
and 15 and between 20 and 25. A single exponent hides most of the structure;
`G(t)` is the useful object.

**A shadow orbit only works inside a window of starting gaps.** At
`d0 = 1e-6` it agrees with the tangent to within about 0.3 all the way to
t = 50. Larger gaps (1e-4, 1e-2) are no longer small next to the close
encounters (the closest is about 0.01 apart), so the growth they report is
not the linear one. Smaller gaps (1e-8, 1e-10) also overestimate, badly.
The `--long` nudge test points to the cause: moving the start by 1e-15
changes the `d0 = 1e-8` result at t = 50 by up to 2, while the tangent
result moves by 0.01 and the `d0 = 1e-6` result by up to 0.6. So the small
shadow is dominated by noise near the rounding level, which then gets
stretched in the close encounters. I have not traced the exact mechanism
further than that. Both failures bias the estimate upward, so a shadow run
without a tangent run to check it can easily report too much chaos.

**The tangent growth explains 071's horizons.** Three things, against plain
Dormand-Prince runs from 1e-4 to 1e-11 and a 1e-13 reference:

1. At a fixed time the error is proportional to `rtol`. The three rows of
   `log(error / rtol)` agree to within about 1 at every time, across four
   decades of `rtol`.
2. The shape of the error curve over time is `G(t)`. Against `G`, the log
   error of the 1e-11 run has slope 0.90 (1 would mean the tangent growth
   is the whole story) and correlation 0.965. The offset (about 3.5-7
   e-folds) is the error the integrator has already made by the time it
   starts being amplified.
3. Together, those predict every horizon from one run. The 1e-11 error
   curve scaled by `rtol` predicts the horizons at 1e-6 to 1e-10 to within
   2.5 time units (18.9 vs 18.8, 27.8 vs 27.8, 44.4 vs 44.7). It also
   predicts the point where 071's two references split (44.4 vs 44.7).
   The two loosest runs fail earlier than predicted (2.5 vs 3.6 and 3.8 vs
   6.8), because their error is already large at the first close encounter,
   where the linear picture no longer holds.

The uneven `G` also explains why 071's horizons are uneven. From 1e-6 to
1e-8 each decade buys 9-12 time units, because `G` is nearly flat between
t = 15 and 30. From 1e-9 to 1e-10 a decade buys under 3, because `G` climbs
steeply after t = 45. 071's "9 time units per decade" was a fair average
over a curve that is not a line.

## Limits

- One direction of the tangent vector and one renormalisation interval.
  The largest exponent does not depend on either in the long run, but
  finite-time values do. During development a dt = 0.01 run matched
  dt = 0.1 to two decimals up to t = 30.
- `G` was measured to t = 50. The ejection near t = 60 (071) ends the
  chaotic phase, and after it `G` should grow only linearly.
- The window for the shadow orbit is specific to this problem and these
  tolerances, and its lower edge is diagnosed only as rounding-level noise.

## Later corrections (2027-01-01)

- **Closest encounter.** The text above says the closest encounter is "about
  0.01 apart". That is only the first one, at t = 1.88. At t = 15.8 two
  bodies come within 4.1e-4 of each other, as 074 found and 071's reference
  run now confirms. The conclusion stands: a shadow gap of 1e-4 is a quarter
  of that distance, so it is even less "small next to the close encounters"
  than the text suggests.
- **Errors of the 1e-11 run.** They were measured against a 1e-13 reference
  that has errors of its own. 074 graded both against a 40-60 digit
  reference and found the 1e-11 errors up to about 10% off. Comparing the
  two again, the published way gives 2.83e-3 at t = 50 where the true error
  is 2.59e-3, 9% too high. From t = 5 to 50 it is between 4% too low and 11%
  too high. In the `log(error / rtol)` table that is at most about 0.1, so
  no conclusion here changes.
