# 069 -- Numerical integrators, and what they conserve

A change of subject, from proofs and multiplication to physics. Five ways
to step Newton's equations forward in time, for `H(q, p) = |p|^2/2 + V(q)`:

| method | order | symplectic | idea |
|---|---|---|---|
| `euler` | 1 | no | `q += h p`, `p += h f(q)`, both from the old state |
| `symp_euler` | 1 | yes | kick `p` first, then drift `q` with the *new* `p` |
| `verlet` | 2 | yes | half kick, drift, half kick (leapfrog) |
| `rk4` | 4 | no | classical Runge-Kutta |
| `yoshida4` | 4 | yes | three Verlet steps with weights `w1, w0, w1` (`w0 < 0`: one step runs backwards) |

They run on two systems with exact answers: the harmonic oscillator
(`cos`/`sin`), and the Kepler two-body orbit, whose exact position comes
from Kepler's equation `M = E - e sin E` solved by Newton's method. The
oracle is tested on its own first: energy, angular momentum, period, and
agreement with a 20000-step RK4 run to 1e-10.

**The question:** is "order" the right way to rank integrators for long runs?

## What is checked

- **Measured convergence order** from error ratios as the step halves: 1, 1,
  2, 4, 4, each within 0.1. The Yoshida weights satisfy
  `2 w1 + w0 = 1` and `2 w1^3 + w0^3 = 0`.
- **Exact shadow energies.** On the oscillator, Verlet conserves
  `p^2 + (1 - h^2/4) q^2` and symplectic Euler conserves `q^2 + p^2 - h q p`.
  These are checked in **rational arithmetic** (`Fraction`) for 200 steps at
  three step sizes: one exact value, while the true energy takes a new value
  every step. Explicit Euler instead multiplies `q^2 + p^2` by exactly
  `1 + h^2` every step, so its energy grows geometrically.
- **Long runs on Kepler:** symplectic energy errors stay bounded (the last
  window is no worse than the first), RK4's energy decays monotonically, and
  Euler escapes. Angular momentum is conserved to roundoff by the three
  symplectic methods (each kick is parallel to `q` and each drift to `p`),
  but not by RK4.
- **Geometry:** Verlet and Yoshida are time-reversible to 1e-11. Symplectic
  Euler and RK4 are not. The one-step Jacobian satisfies `M^T J M = J` to
  about 1e-10 for the symplectic methods, and fails for Euler and RK4.

18 tests, about 2 seconds.

## What was found

```
convergence order on the oscillator (T = 1, h = 1/16 .. 1/256):
  euler       expected 1  measured 1.01 1.01 1.00 1.00   error at h=1/256: 2.0e-03
  symp_euler  expected 1  measured 1.00 1.00 1.00 1.00   error at h=1/256: 1.6e-03
  verlet      expected 2  measured 2.00 2.00 2.00 2.00   error at h=1/256: 1.4e-06
  rk4         expected 4  measured 4.00 4.00 4.00 4.00   error at h=1/256: 1.9e-12
  yoshida4    expected 4  measured 4.00 4.00 4.00 4.00   error at h=1/256: 1.3e-11

exact shadow energies (rational arithmetic, h = 1/3, 1000 steps):
  verlet      modified energy takes 1 distinct value(s): 35/36; the true energy takes 50 in 50 steps
  symp_euler  modified energy takes 1 distinct value(s): 1; the true energy takes 50 in 50 steps

Kepler orbit, e = 0.5, 200 steps per orbit, 1000 orbits (exact oracle: Kepler's equation):
  method       max|dE| 1-100  max|dE| 901-1000      |dL|   pos err  precession  escaped
  euler              5.4e-01           5.4e-01   5.4e-01  1.64e+03    2.07e-01  orbit 78
  symp_euler         2.6e-02           2.6e-02   4.9e-15  1.18e+00    2.54e+00  -
  verlet             1.3e-03           1.3e-03   2.0e-14  1.16e+00    2.40e+00  -
  rk4                4.7e-05           4.6e-04   1.2e-04  1.78e+00    5.04e-03  -
  yoshida4           1.0e-05           1.0e-05   1.5e-14  3.26e-01    1.44e-01  -
  (|dL|, position error and periapsis precession after orbit 1000)

equal cost: rk4 at 50 steps per orbit vs verlet at 200 (4 force evaluations per rk4 step, 1 per verlet step):
  orbit   100: rk4 dE -4.84e-02   verlet dE +1.32e-03
  orbit   200: rk4 dE -1.01e-01   verlet dE +1.33e-03
  orbit   300: rk4 dE -1.60e-01   verlet dE +1.34e-03
  orbit   400: rk4 dE -2.29e-01   verlet dE +1.32e-03
  orbit   500: rk4 dE -3.18e-01   verlet dE +1.03e-03
  orbit   600: rk4 dE -4.85e-01   verlet dE +1.32e-03
  orbit   700: rk4 dE +7.42e-01   verlet dE +1.32e-03
  orbit   800: rk4 dE +7.42e-01   verlet dE +1.34e-03
  orbit   900: rk4 dE +7.42e-01   verlet dE +1.32e-03
  orbit  1000: rk4 dE +7.42e-01   verlet dE +1.34e-03
  rk4 escaped at orbit 640; verlet max |dE| over the last 100 orbits 1.3e-03

time reversibility (2000 steps forward, flip p, 2000 back):
  euler       distance from start 1.8e+01
  symp_euler  distance from start 6.2e-01
  verlet      distance from start 6.7e-12
  rk4         distance from start 1.2e-01
  yoshida4    distance from start 8.0e-12

one step's Jacobian at periapsis (h = 0.05):
  euler       det = 0.9791999999   |M^T J M - J| = 4.0e-02
  symp_euler  det = 0.9999999999   |M^T J M - J| = 8.2e-11
  verlet      det = 1.0000000000   |M^T J M - J| = 4.0e-11
  rk4         det = 0.9999983757   |M^T J M - J| = 5.6e-06
  yoshida4    det = 0.9999999998   |M^T J M - J| = 1.5e-10
```

1. **Order predicts short-run accuracy and nothing else.** On the
   oscillator the measured orders are textbook-exact. On Kepler at 200
   steps per orbit, RK4's energy error starts close to Yoshida's (4.7e-5
   vs 1.0e-5) but *grows*, by 10x over 1000 orbits. Verlet's and Yoshida's are the same in orbit 1000 as in orbit 1.
2. **At equal cost, RK4 collapses.** With the same number of force
   evaluations (RK4 at 50 steps per orbit, Verlet at 200), RK4's energy falls
   steadily, so the orbit shrinks and periapsis tightens. At orbit 640 a
   close pass flings the body out on an unbound orbit. Verlet's energy error
   stays at 1.3e-3 for all 1000 orbits.
3. **Symplectic methods conserve the wrong energy exactly.** On the
   oscillator, the bounded error is explained exactly: Verlet conserves a
   *modified* energy, and a rational-arithmetic run shows it takes a single
   value (35/36 for h = 1/3) for 1000 steps. The true energy just wobbles
   around it.
4. **Symplectic is not symmetric.** Symplectic Euler preserves phase-space
   area (det = 1, `M^T J M = J`) but is not time-reversible: running back
   misses the start by 0.6. Verlet and Yoshida are both symplectic and
   reversible, and they are also the methods with the cleanest long-run
   behaviour.
5. **What none of them fixes is phase.** Every method's position error after
   1000 orbits is order 1: the numerical orbit precesses (`precession` is the
   angle the periapsis has turned) and drifts along the ellipse. Bounded
   energy keeps the *shape* right, not the *timing*. Yoshida's fourth order
   shows here: it is about 3.5x more accurate in position than Verlet.

## Limits

Two-dimensional, two systems, fixed step sizes. No adaptive stepping, which
is how RK methods are normally used and which would change the RK4 story.
No regularisation for close encounters, and no chaotic systems, where
"error" means something different. Pure-Python floats, and the timings are
not the point.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```
