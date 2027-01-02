# 081 -- Integrators compared by shadow distance at equal cost

A run of a chaotic problem soon leaves the true orbit of its own start,
whatever the integrator. 075 and 080 measured something else for
Dormand-Prince: how far the run is from a true orbit that stays close to it,
its shadow. This experiment compares three integrators by that distance on
the Pythagorean three-body problem, over t = 0 to 70 and at equal numbers of
force evaluations.

**Dormand-Prince is closest to a true orbit from 100,000 evaluations up, by
14 to 97 times over logH. At 50,000 the two are level. Verlet is last
everywhere. The body that a run ejects says nothing about whether it is
shadowed.**

## The runs

| Name | Integrator | Setting |
|---|---|---|
| `dopri5` | 070's adaptive Dormand-Prince | tolerance |
| `verlet` | 069's Verlet, with each step a fixed fraction of the shortest pair's orbital time `sqrt(r^3 / (m1 + m2))` | the fraction |
| `logh` | 071's logarithmic-Hamiltonian leapfrog | step in fictitious time |

Refinement and referee are 075's: a smallest-correction Newton method with
re-timing, and then a 40-digit orbit from the refined start. The distance is
in position, at every step of the run. Unlike in 075 and 080, each run is
uninterrupted and is cut into segments afterwards, at steps it took anyway.
It therefore pays only for its own steps, and these `dopri5` runs are not the
same runs as in 075 and 080.

## What was found (`python3 main.py --long`)

| Budget | Method | Setting | Spent | `max\|dE\|` | Shadowed | Shadow distance | Clock shift | Run ejects | Shadow ejects |
|---|---|---|---|---|---|---|---|---|---|
| 50,000 | dopri5 | 3.25e-8 | 48,751 | 5.2e-4 | yes | 2.4e-4 | 5.1e-4 | mass 3 (t = 62.3) | mass 3 (t = 62.3) |
| 50,000 | verlet | 6.30e-3 | 49,957 | 8.8e-1 | **not found** | - | - | none | - |
| 50,000 | logh | 3.75e-2 | 49,778 | 5.2e-2 | yes | 2.8e-4 | 2.0e-4 | mass 3 (t = 54.2) | mass 3 (t = 54.2) |
| 100,000 | dopri5 | 1.45e-10 | 99,901 | 2.5e-6 | yes | 1.2e-6 | 3.6e-6 | none | none |
| 100,000 | verlet | 2.88e-3 | 99,393 | 1.8e-1 | yes | 8.8e-4 | 3.3e-3 | none | none |
| 100,000 | logh | 2.25e-2 | 99,917 | 1.9e-2 | yes | 7.1e-5 | 4.4e-4 | mass 4 (t = 46.5) | mass 4 (t = 46.5) |
| 200,000 | dopri5 | 3.30e-11 | 201,673 | 3.1e-6 | yes | 6.5e-7 | 3.6e-6 | mass 3 (t = 59.6) | mass 3 (t = 59.6) |
| 200,000 | dopri5 | 1.00e-11 | 205,765 | 3.2e-7 | yes | 9.7e-8 | 5.4e-7 | mass 3 (t = 59.7) | mass 3 (t = 59.7) |
| 200,000 | verlet | 1.36e-3 | 197,689 | 4.0e-2 | yes | 1.0e-4 | 2.9e-4 | none | none |
| 200,000 | verlet | 1.38e-3 | 205,619 | 4.1e-2 | yes | 1.1e-4 | 3.7e-4 | none | none |
| 200,000 | logh | 9.11e-3 | 199,622 | 3.1e-3 | yes | 9.4e-6 | 2.0e-5 | none | none |
| 200,000 | logh | 8.90e-3 | 203,402 | 2.9e-3 | yes | 9.1e-6 | 2.5e-5 | none | none |

The true orbit ejects mass 3, first seen at t = 59.76. "Ejects" is 071's test
at the end of the window, and the time is when it first names that body.

- **The runs that eject the right body are not "the ones that are shadowed".**
  All four runs that eject mass 3 are shadowed, but so are seven of the eight
  that do not. One of those ejects mass 4, and its shadow does too, at the
  same time. Ejecting mass 3 is not a sign of accuracy either: the 50,000
  `logh` run does it 5.6 time units early, while the 100,000 `dopri5` run is
  over 200 times closer to a true orbit and ejects nobody by t = 70.
- **High order pays when there is budget for it.** From 50,000 to 100,000
  evaluations the distance falls about 200 times for `dopri5` and 4 times for
  `logh`.
- **logH beats Verlet** about 12 times at 100,000 and 11 times at 200,000,
  although both are second order.
- **logH does not clearly need less re-timing.** NEXT.md guessed that it
  might. Its clock shift is 0.7 to 6.2 times its shadow distance, against 2 to
  6 times for `dopri5` and 3 to 4 times for `verlet`.

### The run with no shadow

For `verlet` at 50,000 evaluations no shadow was found to t = 70. Its energy
is off by 0.88 out of 12.8 at the worst encounter. Newton's method stalls
with one-step errors near 1e-4, at an encounter at t = 53.4. These did not help:

- shorter segments;
- accepting only steps that reduce the error;
- growing the window in steps of 10, which the demo does for any run that
  fails at first. It gets to t = 50, where the run has a shadow 4.8e-3 away.

This is a failure to find a shadow, not a proof that there is none.

## What equal cost hides

- **The cost is itself chaotic.** Verlet spends 48,931, 108,081 and 49,957
  evaluations at settings 6.1e-3, 6.2e-3 and 6.3e-3. So the settings were
  picked from a scan, looking only at cost.
- **An ejection is expensive.** It leaves a tight pair that needs short steps
  for the rest of the window. The `dopri5` run at 3.3e-11 takes 49% of its
  steps in the last 10 time units. That is why doubling its budget from
  100,000 hardly helps.
- **Luck matters most for `dopri5`.** Its two settings at 200,000 cost nearly
  the same and differ 7 times in shadow distance. For the other two methods
  the two settings agree within 10%. The ranking holds for either setting.

## What was counted

Spending is the number of calls to the force function, counted outside the
integrators over the whole window. A test holds every row within 5% of its
budget, and the rows of one budget within 5% of each other. Two notes:

- 069's `verlet` evaluates the force at both ends of a step, two calls, and
  069 to 071 count it as one because the second can be reused. Here it really
  is reused, with bit-identical results.
- `logh` also computes the potential once per step, and `verlet` the pair
  distances. Neither is counted.

## Two limits that looked like failures

- 080's limit of 8 high-precision iterations stopped the 50,000 `logh` run
  while it was still converging. It needed 11.
- 075's rule of stopping when one iteration gains less than 2 times stopped
  the 1.38e-3 `verlet` run in the same way.

Both would have been reported as runs without a shadow. Refinement now
resumes for as long as a whole pass at least halves the error, and a run that
hits the iteration limit is reported as "cut off", not as "no".

Eleven rows come from one full run made before the resuming was added. The
ten of them that are shadowed converged in their first pass, so it does not
affect them. The two slow `verlet` runs were rerun on their own with the
final code.

## Limits

- One problem, one window, and one or two settings per cell. Given how much
  `dopri5` moves at one cost, factors below about 10 mean little.
- The distance is to the shadow that was found, not to the nearest true orbit.
- Convergence is numerical. The evidence is the referee's orbit, which stays
  within 5e-13 of the refined one in every shadowed run.

`ejection.py`, `flow_shadow.py`, `taylor.py`, `lyapunov.py`, `threebody.py`,
`adaptive.py` and `integrators.py` are verbatim copies of 080's, 075's, 074's,
072's, 071's, 070's and 069's `main.py`, apart from the first docstring line.
Standard library only.

## Run it

```sh
python3 main.py          # what each run spends and ejects, a few seconds
python3 main.py --long   # the shadows too, over an hour on 4 cores
python3 -c "import main as M; print(M.shadow_case('verlet', 6.3e-3, 50.0)['distance'])"   # the 4.8e-3 above, 12 minutes
```

## Test it

```sh
python3 -m unittest discover -v
```

14 tests, about 35 seconds. They check the spending of every row over the full
window, each integrator against the earlier experiment's, and a shadow through
the first close encounter for each method.
