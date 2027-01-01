# 070 -- Adaptive steps vs symplectic steps

069 found that symplectic integrators (Verlet, Yoshida) keep a planet's
energy bounded for ever, while RK4 at a fixed step drifts and eventually
loses the planet. But nobody runs RK4 at a fixed step on an eccentric orbit.
They let the step adapt: small at periapsis, large far out. And adapting the
step naively breaks the very property that made Verlet good. This experiment
puts the two ideas head to head on Kepler orbits with eccentricity **0.9 and
0.99**, where a fixed step is hopeless:

| method | adaptive? | symplectic? | reversible? | idea |
|---|---|---|---|---|
| `verlet` | no | yes | yes | 069's velocity Verlet, fixed step (baseline) |
| `dopri5` | yes | no | no | Dormand-Prince 5(4): two embedded answers, their difference drives the step size |
| `naive_av` | yes | no | no | Verlet with `h = eta * r^(3/2)` recomputed every step |
| `logh` | yes | yes (extended phase space) | yes | the logarithmic-Hamiltonian leapfrog: leapfrog in a fictitious time `s`, with `dt/ds = 1/(T - E0)` while drifting and `1/U(q)` while kicking |

`integrators.py` is a verbatim copy of 069's `main.py`, so 069's exact Kepler
solution is the referee. Every method is scored **at equal cost**: its
tolerance or step parameter is tuned by bisection to the same number of force
evaluations per orbit.

## What is checked

- **Dormand-Prince against its own theory:** measured orders 5 and 4 for the
  two embedded answers on fixed steps, tableau row sums, first-same-as-last
  (the 7th stage equals the next step's 1st), exactly `1 + 6 * attempts`
  force evaluations, landing exactly on `t_end`, and smaller tolerances
  giving smaller errors.
- **logH against the exact orbit:** energy and eccentricity conserved to
  1e-11 over 20 orbits at e = 0.5, 0.9 and 0.99; physical time tracking
  Kepler's equation; exactly `2 pi / h` steps per orbit for any
  eccentricity (`ds = U dt`, and the time average of `1/r` is `1/a`); and
  time-reversibility to 1e-10.
- **The comparison's claims on short runs:** dopri5 and naive adaptive
  Verlet drift in energy and are not reversible; logH beats dopri5 at equal
  cost; angular momentum is exact for every Verlet-family method and not for
  Runge-Kutta.

13 tests, under a second. The full demo takes about a minute.

## What was found

```
e = 0.9, ~400 force evaluations per orbit, 300 orbits:
  method    evals/orbit  max|dE| first  max|dE| last  ecc drift   pos err   max|dL|
  verlet            400        3.4e-01       3.4e-01    6.6e-02   3.6e-01   5.7e-14
  dopri5            392        4.3e-04       3.8e-03    1.1e-03   1.7e+00   5.6e-04
  naive_av          383        2.5e-03       1.7e-02    3.6e-03   2.4e-01   1.2e-14
  logh              400        8.2e-14       2.4e-13    5.0e-15   1.5e-01   1.3e-14
  (first / last = the first and last tenth of the run; dopri5 rtol tuned to the budget: 6.0e-06)

e = 0.99, ~1000 force evaluations per orbit, 100 orbits:
  method    evals/orbit  max|dE| first  max|dE| last  ecc drift   pos err   max|dL|
  verlet           1000        5.9e+02       5.9e+02    3.9e+00   2.1e+04   3.9e-09
  dopri5           1026        5.3e-05       3.4e-04    6.5e-06   7.4e-01   3.0e-06
  naive_av          834        6.5e-03       3.2e-02    4.9e-04   1.2e+00   4.5e-15
  logh             1000        1.1e-12       7.4e-13    1.0e-14   2.4e-02   3.3e-15
  (first / last = the first and last tenth of the run; dopri5 rtol tuned to the budget: 3.9e-07)

time reversibility, e = 0.9, two orbits out and back:
  dopri5    distance from start 1.1e-01
  naive_av  distance from start 4.1e-01
  logh      distance from start 5.3e-14
```

1. **Adaptivity rescues RK.** At e = 0.99, fixed-step Verlet at 1000 steps
   per orbit is destroyed: the periapsis pass is under-resolved and the
   energy error is 590. Adaptive Dormand-Prince at the same cost keeps the
   energy error between 5e-5 and 3e-4. Where the local timescale `r^(3/2)` varies
   about 2800-fold between periapsis and apoapsis,
   spending steps where they are needed matters more than structure.
2. **But adaptive RK still drifts.** Its energy error grows 6-9x from the
   first tenth of the run to the last, as in 069. Adapting the step fixes
   resolution, not the slow drift.
3. **Naive adaptive Verlet keeps the worst of both.** It resolves periapsis,
   but recomputing the step from the current state destroys the shadow
   energy. It drifts like RK (7x at e = 0.9), is not reversible (0.4 out and
   back), and still conserves angular momentum exactly, because every kick
   is still radial.
4. **Adapting through time itself gets everything.** The logH leapfrog
   adapts as well as Dormand-Prince and stays symplectic and reversible.
   On Kepler it is far better than either: its energy and eccentricity errors
   sit at **roundoff, 1e-13 to 1e-14**, at both eccentricities, with no
   growth. This is a known special property of this integrator on the
   two-body problem: it traces the exact ellipse and errs only in *when* the
   body is where. That shows in the table: position error 0.02-0.15, the
   smallest of the four, and all of it timing.

## Limits

Kepler is the friendliest possible case for logH, whose exactness there is a
special property of the two-body problem, not a general one. With more
bodies it is "only" a very good regularised symplectic method. Budgets are
matched over a two-orbit calibration, so naive adaptive Verlet ends up
spending 383 and 834 evaluations per orbit over the full runs rather than
400 and 1000. It runs slightly under budget, which handicaps it a little. Planar problem, pure Python.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```

## Later corrections (2027-01-01)

The table above is not at equal cost. Step parameters were tuned on the
first two orbits, but these methods drift in energy, so their cost per orbit
drifts too. Naive adaptive Verlet spent 834 of its 1000 evaluations at
e = 0.99 and 383 of 400 at e = 0.9. The parameters are now tuned over the
whole run, and every row lands within 1% of its budget. The rows that change:

| e | Method | Evals/orbit | `max\|dE\|` first | `max\|dE\|` last | Ecc drift | Pos err | `max\|dL\|` |
|---|---|---|---|---|---|---|---|
| 0.9 | dopri5, was | 392 | 4.3e-4 | 3.8e-3 | 1.1e-3 | 1.7 | 5.6e-4 |
| 0.9 | dopri5, now | 399 | 3.0e-4 | 3.2e-3 | 9.6e-4 | 1.9 | 5.9e-4 |
| 0.9 | naive_av, was | 383 | 2.5e-3 | 1.7e-2 | 3.6e-3 | 0.24 | 1.2e-14 |
| 0.9 | naive_av, now | 400 | 2.2e-3 | 1.5e-2 | 3.0e-3 | 1.3 | 1.3e-14 |
| 0.99 | dopri5, was | 1026 | 5.3e-5 | 3.4e-4 | 6.5e-6 | 0.74 | 3.0e-6 |
| 0.99 | dopri5, now | 999 | 5.9e-5 | 3.8e-4 | 7.0e-6 | 0.79 | 3.5e-6 |
| 0.99 | naive_av, was | 834 | 6.5e-3 | 3.2e-2 | 4.9e-4 | 1.2 | 4.5e-15 |
| 0.99 | naive_av, now | 999 | 4.3e-3 | 2.0e-2 | 3.0e-4 | 1.5 | 5.2e-15 |

**No conclusion changes.** The ranking by energy error is the same at both
eccentricities. Two figures in the findings move a little: Dormand-Prince's
energy error at e = 0.99 is between 6e-5 and 4e-4 (finding 1), and it grows
6-11x over the run rather than 6-9x (finding 2). Naive adaptive Verlet had
been handicapped by about a third in energy error at e = 0.99. At equal cost
it is still about 50 times worse than Dormand-Prince there.

The final position errors of the two drifting methods at e = 0.9 should not
be compared. They are phase errors that have wrapped around the orbit:
changing eta or rtol so that the cost moves by a few percent sends them
anywhere from 0.2 to 2.0. logH's 0.15 is still the smallest.

A new test holds every method within 5% of budget over 30 orbits at
e = 0.99, where the old tuning gives 851 of 1000 (14 tests in all). The
copies of `main.py` in 071, 072, 074 and 075 (`adaptive.py`) have the same
change. They do not use the tuning functions, so their results are not
affected.
