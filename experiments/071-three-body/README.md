# 071 -- Three bodies: integrators without an exact answer to lean on

069 and 070 had Kepler's equation as the referee. The three-body problem has
no closed form, so this experiment has to **build its oracle before it can
use it**, from things that do not come from any one integrator:

- **Conserved quantities:** energy, linear momentum, angular momentum.
- **Symmetry:** the figure-eight orbit (Chenciner & Montgomery, 2000) is a
  *choreography*. All three bodies chase each other along one curve, a third
  of a period apart, so `x1(t) = x2(t + T/3) = x3(t + 2T/3)` can be checked
  against the run itself, with no reference run at all.
- **Convergence:** a reference run is trusted only as far as two
  references at very different tolerances, or two different algorithms,
  agree with each other.

There are two problems. The **figure-eight** is smooth, periodic and stable.
The **Pythagorean problem** (Burrau 1913; Szebehely & Peters 1967) releases
masses 3, 4 and 5 at rest at the corners of a 3-4-5 triangle. It is chaotic,
has very close encounters, and ends when one body is thrown out. The
integrators are 069's Verlet, Yoshida-4 and RK4, 070's adaptive
Dormand-Prince, and 070's logH leapfrog generalised to N bodies (Mikkola &
Tanikawa's algorithmic regularisation). `integrators.py` and `adaptive.py`
are verbatim copies of 069's and 070's `main.py`.

## What is checked

The oracle comes first:
- The force law against a numerical gradient of the potential, and
  Newton's third law (the total force is zero).
- The initial conditions: the figure-eight has zero momentum and angular
  momentum, and the Pythagorean sides 3, 4 and 5 lie opposite masses 3, 4
  and 5, with the centre of mass at the origin.
- The choreography check scores a synthetic exact choreography at 1e-12 and
  a wrongly ordered one above 0.5. It accepts the real figure-eight (< 1e-6)
  and rejects it when one velocity is nudged by 1% (> 1e-3).
- The escape test: a far, outbound body next to a bound pair is ejected,
  while the same body falling back is not.

Then the integrators:
- Verlet and Yoshida conserve angular momentum to roundoff on the
  figure-eight, and RK4 does not.
- logH conserves energy and is reversible to 1e-10 on the Pythagorean start.
- Fixed steps fail at the first close encounter (t < 3, with energy errors
  above 1) while adaptive Dormand-Prince stays within 1e-2.

12 tests, about a second. The full demo, `python3 main.py --long`, takes
about 15 minutes; leave out `--long` to skip the costliest run.

## What was found

```
figure-eight: E = -1.2871419918, P = (0.0e+00, 0.0e+00), L = 0.0e+00

the oracle without an integrator: choreography and return after one period
  dopri5 rtol=1e-08: choreography defect 2.6e-08, return defect 4.1e-08
  dopri5 rtol=1e-11: choreography defect 2.4e-08, return defect 3.9e-08
  (the return defect bottoms out at the 8-digit precision of the published initial conditions and period)

figure-eight, 100 periods, ~600 force evaluations per period:
  method     evals/T   max|dE|   max|dL|   max|dP|  choreo @end  return @end
  verlet         600   8.5e-05   1.6e-14   3.8e-14      5.3e-04      3.8e-02
  yoshida4       594   9.2e-07   1.2e-14   2.1e-14      1.2e-04      1.6e-02
  rk4            600   4.5e-04   2.7e-07   2.0e-14      2.8e-03      2.2e-01
  dopri5        1012   5.7e-06   4.8e-08   1.0e-14      3.6e-05      2.6e-03
  logh           600   2.0e-06   2.7e-14   2.2e-14          nan      1.5e-02
  (choreography defect over the last period; logh lands on its own time grid, so only its return is scored)

Pythagorean problem (masses 3, 4, 5 at rest), to t = 70:
  E = -12.816667
  references at rtol 1e-10 and 1e-13 agree to 1e-3 until t = 44.7
  reference (1e-13): first unbound at t = 60.6
  reference (1e-13): ejected body = mass 3.0, closest approach 1.2e-02, max|dE| 1.5e-08

  each method vs the reference: how long it stays within 1e-2, and the final outcome
  method           setting     evals  agrees until   max|dE|  ejected
  verlet             1e-03     70000           1.9   1.4e+03     none
  verlet             1e-04    700000           2.0   2.2e+04     none
  rk4                1e-03    280000           1.9   5.4e+03     none
  yoshida4           1e-03    210000           1.9   4.6e+03     none
  dopri5             1e-06     30281          18.8   2.1e-02     none
  dopri5             1e-09     73513          44.7   1.8e-05     none
  logh               2e-03    888030          46.0   1.5e-04     none
  logh               6e-04   3194245          52.1   1.3e-05      m=3
  logh               2e-04   9693156          60.6   1.5e-06      m=3
```

1. **The figure-eight's oracle is limited by its own data.** Tightening the
   reference tolerance from 1e-8 to 1e-11 leaves both the choreography and
   the return defect at about 3e-8. That is the 8-digit precision of the
   published initial conditions and period, not integration error. Every
   method below is judged against that floor.
2. **On the smooth orbit, structure wins at equal cost.** At about 600
   force evaluations per period for 100 periods, Yoshida beats Verlet by
   about 100x in energy, and RK4 is worst on every measure, including a
   7-orders-larger angular momentum drift. Adaptive Dormand-Prince comes out
   ahead on choreography and return, but it spent 1012 evaluations per
   period, not 600: its rtol (1e-7) was not tuned to the budget here. That
   comparison is unfair in its favour.
3. **Fixed steps cannot survive the Pythagorean problem.** The first close
   encounter (bodies about 0.01 apart) comes before t = 2. Every fixed-step
   method fails there, even Verlet at 700,000 steps, and its energy error
   jumps to 1e3-1e4.
4. **Chaos turns accuracy into a prediction horizon.** The two Dormand-Prince
   references (1e-10 and 1e-13) agree only until t = 44.7. At 1e-6 the
   method stays within 1e-2 of the 1e-13 reference until t = 18.8, and at
   1e-9 until 44.7. A thousandfold tighter tolerance bought about 26 time
   units, roughly 9 per factor of ten. That fits exponential error growth,
   though two points are not a measurement of the Lyapunov exponent.
5. **Two different algorithms extend the trusted horizon.** The logH leapfrog
   at its finest setting agrees with the 1e-13 Dormand-Prince run until
   t = 60.6, past where the 1e-10 reference split off. Both say the same
   thing: the mass-3 body is ejected at about t = 60.6, leaving masses 4 and
   5 as a binary. That matches the published outcome: Musielak & Quarles'
   review describes Szebehely & Peters' result as the smallest mass being
   expelled.
6. **But logH is not cheap here.** It reached its horizons at 10-130x
   Dormand-Prince's force evaluations (888k for t = 46 against 74k for 44.7).
   Its step is fixed in fictitious time, and with three bodies near each
   other the potential is large *everywhere*, not just at encounters. So it
   takes small physical steps throughout. On Kepler (070) this method was
   exact. On three bodies it is merely robust.

## Limits

Planar problems only, and two of them. The figure-eight comparison is not at
equal cost for Dormand-Prince (see finding 2). "Ejected" uses a heuristic
(bound pair, unbound third body moving away at more than 10x the pair
separation). It was tightened after the first version flagged a momentary
swing-out at t = 1.9. The literature outcome is cited from a review, not
from the 1967 paper itself. Pure Python, which is why the long run takes 15
minutes.

## Run it

```sh
python3 main.py          # several minutes
python3 main.py --long   # adds the finest logH run, ~15 minutes
```

## Test it

```sh
python3 -m unittest discover -v
```

## Later corrections (from 074)

074 integrated the Pythagorean problem with a Taylor series method at 40-60
digits, a reference with more than 20 correct digits to t = 70. Graded
against it, two numbers above change:

- **Closest approach.** The closest approach is at most 4.1e-4, not 1.2e-2.
  This experiment measured only on its 0.1-spaced grid.
- **Finest logH horizon.** The finest logH run (h = 2e-4) agrees with the
  true orbit until t = 59.4, not 60.6. The 1e-13 reference was itself off
  by 1e-2 by t = 59.4.

The other horizons and the ejection of mass 3 at t = 60.6 are confirmed.


## Later corrections (2027-01-01)

The same 0.1 grid had also been used for `max|dE|` in the Pythagorean part,
for the reference run and for the fixed-step rows. The Dormand-Prince and
logH rows already used every step, so the column mixed two measures. The
code now takes every extreme at every integration step. Rerunning the demo
changes these numbers:

| Number | Published | At every step |
|---|---|---|
| reference (1e-13), `max\|dE\|` | 1.5e-8 | 7.1e-8 |
| reference (1e-13), closest approach | 1.2e-2 | 4.1e-4 |
| Verlet, h = 1e-3, `max\|dE\|` | 1.4e3 | 1.5e3 |
| Verlet, h = 1e-4, `max\|dE\|` | 2.2e4 | 2.3e4 |

The closest approach now agrees with 074's, which is already noted above.
Every other number in the output is the same, and so are the findings.
Finding 3's "about 0.01 apart" is right for the encounter it describes: the
first one, at t = 1.88, where the 1e-13 reference comes within 9.7e-3. The
4.1e-4 approach is a later one, at t = 15.8.

Two tests now compare these extremes with an independent every-step maximum
(14 tests in all). The copies of `main.py` in 072, 074 and 075
(`threebody.py`) have the same change. None of them prints `max|dE|`, so
their results are not affected.

## Later corrections (2027-01-01, equal cost)

Finding 2 called the figure-eight comparison unfair to the other methods,
because Dormand-Prince spent 1012 force evaluations per period instead of
600. It is now tuned to the budget over all 100 periods. Sampling the last
period for the choreography check had also restarted the integrator 300 times
and cost 5700 evaluations. The samples are now taken inside each step
without touching the run or its count.

| dopri5 | Evals/T | `max\|dE\|` | `max\|dL\|` | Choreo | Return |
|---|---|---|---|---|---|
| published, rtol 1e-7 | 1012 | 5.7e-6 | 4.8e-8 | 3.6e-5 | 2.6e-3 |
| equal cost, rtol 1.2e-6 | 600 | 6.5e-5 | 5.0e-7 | 4.0e-4 | 3.0e-2 |

**This reverses part of finding 2.** Dormand-Prince does not come out ahead
on choreography and return. That lead was bought with the extra evaluations.
At equal cost:

- Yoshida beats it on every measure except linear momentum, which every
  method keeps to roundoff: about 70x in energy, 3x in choreography and 2x
  in return.
- logH beats it about 30x in energy and 2x in return.
- It is level with plain Verlet. Its choreography and return are slightly
  better than Verlet's here (4.0e-4 against 5.3e-4, and 3.0e-2 against
  3.8e-2), but tolerances from 1.1e-6 to 1.3e-6, which spend 600 to 620
  evaluations, put it on either side of Verlet.
- RK4 is still worst on energy, choreography and return. Angular momentum is
  the exception to "worst on every measure": Dormand-Prince's 5.0e-7 is now
  larger than RK4's 2.7e-7.

So the heading of finding 2, that structure wins at equal cost on the smooth
orbit, now holds for Dormand-Prince too. The note under Limits about the
unequal cost no longer applies. Every other number in the output is the same.

Two new tests check that every row is within 5% of budget over 10 periods,
and that sampling does not change the run (16 tests in all). The copies of
`main.py` in 072, 074 and 075 (`threebody.py`) have the same change. They do
not use the figure-eight table, so their results are not affected.

## Later corrections (2027-01-02, ejection time)

The reference is "first unbound" at t = 59.77, not 60.6. That number was the
third one taken from the 0.1-spaced grid. The escape test first passes for
only 0.03 time units, between two grid points, then fails again until about
t = 60.6. It compares the body's distance with the size of the pair it leaves
behind, so it flickers as the pair moves in and out along its own orbit. 074
finds t = 59.76 on the true orbit, and 080 lists the later intervals.

The ejected body, mass 3, is the same. The demo now applies the test at every
integration step, and a test holds the case the grid misses (17 tests in
all). The copies of `main.py` in 072, 074 and 075 have the same change, and
none of their results use it.
