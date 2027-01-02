# 074 -- A three-body reference you can trust

071 could trust its Pythagorean reference only as far as two
double-precision runs agreed. 072 then showed that every double-precision
run's error grows by about `e^15` by t = 50. 073's shadowing referee needed
orbits computed far more accurately than doubles allow. This experiment
builds such an orbit for the three-body problem and uses it to grade the
earlier claims.

## How

This is the **Taylor series method** (see, for example, Jorba & Zou, 2005)
in Python's `Decimal` arithmetic at 40-60 digits. At each step, recurrences
give the Taylor coefficients of the solution to order 32-48. For each pair
of bodies, the series operations are:

- `dx = x_j - x_i`, `dy = y_j - y_i`
- `s = dx^2 + dy^2` (Cauchy products)
- `w = s^(-3/2)` (the power recurrence
  `k s_0 w_k = sum_{j<k} (-3/2 (k-j) - j) s_{k-j} w_j`)
- `a_i += m_j dx w`

Then `x_{k+1} = v_k / (k+1)` and `v_{k+1} = a_k / (k+1)`. The step size
comes from the last two coefficients, aiming at a per-step error of
`10^-(digits - 8)`. Grid output is read off the same polynomials, so it
lands exactly on the grid times. `threebody.py`, `adaptive.py` and
`integrators.py` are verbatim copies from 072, which took them from 071,
070 and 069. Standard library only.

## What is checked

- The series recurrences: the power recurrence reproduces the binomial
  series of `(1 + 2t)^(-3/2)`.
- The Decimal helpers: `pi` and sine/cosine by series, with
  `sin^2 + cos^2 = 1` to 1e-45 and `sin(pi/6) = 1/2`.
- **Two-body orbits against Kepler's equation**, solved exactly in Decimal:
  the start is at periapsis and the energy is `-m1 m2 / 2a`. The integrator
  matches the exact orbit to 1e-32 at 40 digits.
- Dense output equals stepping to the same time. On the figure-eight,
  energy and angular momentum hold to 1e-24 at 30 digits, and running
  forward and back returns to the start.
- On the Pythagorean start, 30- and 40-digit runs agree to 1e-20, and a
  double-precision Dormand-Prince run agrees to 1e-8.
- `gap_float` converts each double exactly (the double nearest 0.1 is off
  by 5.55e-18).

10 tests, about 2 seconds. The demo takes about 2.5 minutes. `--long` adds
071's logH runs to the regrading (about 10 minutes in all).

## What was found (`python3 main.py --long`)

```
known answers: two-body orbits (masses 1 and 2) against Kepler's equation, 50 digits, order 40
  e = 0.0:    30 steps to t = 20, error 4e-44
  e = 0.6:   426 steps to t = 20, error 6e-45
  e = 0.9:   732 steps to t = 20, error 1e-44

figure-eight, one period (40 digits, order 32):
  126 steps; energy change 1e-35, angular momentum 2e-36
  forward one period and back: defect 9e-28

Pythagorean problem to t = 70, at two precisions:
  40 digits, order 32: 6192 steps, 33 s, closest approach 4.14e-04
  60 digits, order 48: 7541 steps, 92 s, closest approach 4.14e-04
  t = 10: the two agree to 4e-33
  t = 30: the two agree to 6e-31
  t = 50: the two agree to 3e-27
  t = 70: the two agree to 4e-24
  energy drift (60 digits) 3e-52
  escape test first fires at t = 60.6; ejected at t = 70: mass 3.0

grading the double-precision references (071, 072) against it:
    rtol       10       20       30       40       45       50       60       70
   1e-10    9e-08    2e-06    4e-06    1e-04    1e-03    2e-02    2e+00    2e+01
   1e-11    1e-08    2e-07    5e-07    1e-05    1e-04    3e-03    1e-01    2e+00
   1e-13    2e-10    2e-08    4e-08    1e-06    1e-05    2e-04    1e-02    2e-01
   ratio       62       13       12       11       11       11       12        9   (error at 1e-11 / error at 1e-13; 100 if proportional to rtol)
  1e-13 reference first off by 1e-03 at t = 52.1; 1e-10 run at t = 44.7
  1e-13 reference first off by 1e-02 at t = 59.4; 1e-10 run at t = 47.4

071's horizons (within 1e-2 of the reference), regraded against the truth:
  method   setting  vs 1e-13 ref  vs truth
  dopri5     1e-06          18.8      18.8
  dopri5     1e-09          44.7      44.7
  logh       2e-03          46.0      46.0
  logh       6e-04          52.1      52.1
  logh       2e-04          60.6      59.4
```

**The oracle is solid.** Two-body orbits come out right to 1e-44 at 50
digits, even at e = 0.9. On the Pythagorean problem, the 40- and 60-digit
runs agree to 4e-33 at t = 10 and 4e-24 at t = 70. That gap is the
40-digit run's error, which grows about a billionfold over the run, the
kind of growth 072 measured. The 60-digit run starts 20 digits better, so
its own error should be far smaller still. Energy holds to 3e-52. Over 0 <= t <= 70
this is a reference with more than 20 correct digits, where 071's best had
about 1 by the end.

**The ejection is confirmed.** On the true orbit, 071's escape test first
fires at t = 60.6 and names mass 3, as 071 found.

**Two corrections to 071:**

- **Closest approach.** 071 reported a closest approach of 1.2e-2, but it
  measured only on its 0.1-spaced output grid. Checked at every Taylor
  step, the bodies come within 4.1e-4 of each other, 30 times closer. Step
  endpoints are themselves samples, so the true minimum is at most 4.1e-4.
- **logH horizon.** 071's finest logH run (h = 2e-4) "agrees with the 1e-13
  reference until t = 60.6, extending trust past where the two
  Dormand-Prince references split". Against the truth, it agrees until
  59.4. The 1e-13 reference had itself drifted by 1e-2 at 59.4, so it could
  no longer referee that run. Every other horizon in 071's table survives
  regrading unchanged (18.8, 44.7, 46.0, 52.1).

**How good the double-precision references were.** The 1e-13
Dormand-Prince reference that 071 and 072 leaned on is off by 1e-6 at
t = 40, 1e-5 at 45, 1e-3 by 52 and 1e-2 by 59.4. Errors from 1e-10 to 1e-11
scale with `rtol` (about a factor of 10 per decade, as 072 found). From 1e-11
to 1e-13, though, the error shrinks only about 11-fold instead of 100-fold:
Dormand-Prince in doubles stops paying for tolerance below about 1e-12. So
072's errors for its 1e-11 run, measured against the 1e-13 reference, were
about 10% too high or low. That does not change any of 072's conclusions.

## Limits

- The step-size rule is a heuristic. Trust comes from the checks (known
  answers, two precisions, conservation, reversal), not from a proven
  error bound. Interval Taylor methods could give a rigorous enclosure; this
  does not.
- Pure-Python Decimal is slow: 90 seconds for t = 70 at 60 digits, about
  12 ms per step.
- The closest approach is the minimum over step endpoints, not over the
  continuous orbit.

## Later corrections (2027-01-02)

Two numbers above were taken from grid samples. The demo now takes both at
every Taylor step:

- **Ejection time.** The escape test first passes at t = 59.76, not 60.6. It
  holds for 0.03 time units and then fails until t = 60.58, so a 0.1 grid
  misses it. "Confirming" 071's time only repeated 071's sampling. The ejected
  body, mass 3, is confirmed.
- **Energy drift** at 60 digits is 4e-52, not 3e-52. It had been sampled once
  per time unit.

080 tests the ejection time. The copies in 075 (`taylor.py`) have the same
change, and its results do not use these numbers.
