# 080 -- Is a run that ejects the wrong body still shadowed?

075 found true orbits that stay close to cheap Dormand-Prince runs of the
Pythagorean three-body problem, but stopped at t = 30, 40 and 50. The true
orbit ejects mass 3 at about t = 60. NEXT.md asked whether runs that eject the
right body are shadowed there and runs that eject the wrong one are not.

**All of them are shadowed, right or wrong.** 075's three runs eject nobody by
t = 70, and neither do their shadows. Followed until they do eject, each
run and its shadow lose the same body at the same time, even when it is not
the one the true orbit loses.

## How

075's method is unchanged: the same runs, continued with the same segments,
the same smallest-correction Newton refinement with re-timing, and the same
referee. The referee integrates from the refined start at 40 digits and makes
no other use of the refinement. Distances are in position, at every
integration step of the cheap run and at segment ends.

071's escape test is applied at every step of the cheap run, and at every
Taylor step of the shadow. A run ejects a body if the test names it at the end
of the window. The time given is when the test first names that body. Right
after that it can fail again for a while, because it compares the body's
distance with the size of the pair left behind, and that pair moves in and out.

Two things go beyond 075's three runs to t = 70:

- a run at rtol 1e-11, which does eject mass 3 on time;
- longer windows, past the time at which each of the three runs ejects a body.

## What was found (`python3 main.py --long`)

### To t = 70

| rtol | converged | shadow distance | clock shift | cheap run ejects | shadow ejects |
|---|---|---|---|---|---|
| 1e-6 | yes | 8.8e-3 | 2.9e-2 | none | none |
| 1e-7 | yes | 1.0e-3 | 2.6e-3 | none | none |
| 1e-8 | yes | 8.6e-5 | 2.0e-4 | none | none |
| 1e-11 | yes | 9.2e-8 | 5.0e-7 | mass 3 (t = 59.7) | mass 3 (t = 59.7) |

### Through each run's own ejection

| rtol | window | converged | shadow distance | clock shift | cheap run ejects | shadow ejects |
|---|---|---|---|---|---|---|
| 1e-6 | 0..90 | yes | 1.2e-2 | 3.0e-2 | mass 5 (t = 84.6) | mass 5 (t = 84.6) |
| 1e-7 | 0..90 | yes | 1.1e-3 | 2.7e-3 | mass 3 (t = 87.0) | mass 3 (t = 87.0) |
| 1e-8 | 0..100 | yes | 1.1e-4 | 6.4e-4 | mass 5 (t = 91.6) | mass 5 (t = 91.6) |

- **The wrong outcome belongs to a real orbit.** The rtol 1e-6 run loses mass 5
  instead of mass 3, and so does a true orbit that starts 1.2e-2 away. The
  rtol 1e-8 run also loses mass 5, as does an orbit that starts 1.1e-4 away.
  So a wrong ejection is not a sign of an unfaithful run. It shows how much
  the outcome depends on the start.
- **Shadowing says nothing about the right answer.** A shadowed run is a
  faithful picture of *some* orbit near the chosen start. Which body leaves,
  and when, still needs a run accurate enough to follow the chosen start
  itself until then. At 1e-11 a run loses the right body on time, although it
  is already about 0.1 off at t = 60 (074).
- **The distance is largest at the very start**, in every window, and it grows
  with the window. For 075's shorter windows it was 3.6e-3, 3.4e-4 and 3.7e-5.
  Along a run it falls and then levels off. After t = 30 it is never more than
  about 60% of its value at the start. The highest share is at 1e-11, where it
  rises about sevenfold after the ejection.

Largest shadow distance in each 10 time units:

```
                    to 10   to 20   to 30   to 40   to 50   to 60   to 70   to 80   to 90  to 100
  1e-06, 0..70     9e-03   5e-03   3e-03   1e-03   1e-03   1e-03   1e-03
  1e-07, 0..70     1e-03   5e-04   3e-04   9e-05   8e-05   9e-05   9e-05
  1e-08, 0..70     9e-05   4e-05   2e-05   5e-06   1e-05   2e-05   2e-05
  1e-11, 0..70     9e-08   5e-08   2e-08   8e-09   7e-09   7e-09   5e-08
  1e-06, 0..90     1e-02   5e-03   3e-03   8e-04   6e-04   7e-04   7e-04   6e-04   1e-03
  1e-07, 0..90     1e-03   5e-04   3e-04   8e-05   6e-05   4e-05   8e-05   5e-05   3e-05
  1e-08, 0..100    1e-04   5e-05   3e-05   2e-05   2e-05   2e-05   2e-05   3e-05   3e-05   4e-05
```

The referee's orbit stays within 8e-16 of the refined one in every window up
to t = 90, and within 2e-15 in the one to t = 100.

## A correction to 071 and 074

Both said that the true orbit's escape test first passes at t = 60.6. They
looked only every 0.1. At every step it first passes at t = 59.76, for 0.03
time units:

| passes from | until |
|---|---|
| 59.76 | 59.79 |
| 60.58 | 60.70 |
| 61.37 | 61.65 |
| 62.15 | 62.69 |
| 62.83 | 70, the end of the run |

Mass 3 is named every time. Both demos now look at every step, and both
READMEs have a dated correction.

## Limits

- Four tolerances of one integrator on one starting point. Nothing here shows
  that every cheap run is shadowed.
- Convergence is numerical, not a proof. The evidence is the referee's orbit,
  which is a true orbit to far more digits than the distances measured.
- The escape test is 071's rule of thumb. A body it names could in principle
  come back, although for the cheap runs the same body is still named at
  t = 100.
- 075's limit of 4 high-precision iterations was too low for the longest
  window, which needed 5, so the limit here is 8. That window was rerun on its
  own. The other rows come from a run with the old limit. They converged within
  it, and refinement stops on convergence, so the new limit does not affect
  them.

`flow_shadow.py`, `taylor.py`, `lyapunov.py`, `threebody.py`, `adaptive.py`
and `integrators.py` are verbatim copies of 075's, 074's, 072's, 071's, 070's
and 069's `main.py`, apart from the first docstring line. Standard library
only.

## Run it

```sh
python3 main.py          # what each cheap run ejects, under a minute
python3 main.py --long   # the shadows too, about 15 minutes on 4 cores
```

## Test it

```sh
python3 -m unittest discover -v
```

11 tests, about 40 seconds. One shadows a short run through the real ejection,
from t = 59.4, and checks that both lose mass 3. Another checks that the
longer runs start with exactly 075's.
