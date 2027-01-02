# Journal

Dated log of work in this repository. Newest entries at the top.

---

## 2027-01-02 (closing the run)

**The run is finished.** The owner confirmed the definition of done. All nine
tasks are merged, CI is green on `main`, and all 81 suites passed there.

**README corrected.** It said Sonny was "built on Nous Research's stack", and
had since the first commit. The owner explained that Nous Research's Hermes
Agent was the intended way to automate the work, and that Claude is also
acceptable. The README now gives that intent, and what the history shows about
who did the work.

**Merged branches: not deleted.** The owner gave full authority over branches,
but the session's GitHub access refused the deletion with HTTP 403, as it did
on 2026-12-21. All 17 remain, and removing them is in NEEDS-HUMAN.md. They are
safe to delete. Each one's pull requests are all merged, and its
last commit is either the one that was merged or, for #64 to #75, already on
`main`:

| Pull request | Branch | Last commit |
|---|---|---|
| #57 | `experiment-057-bwt` | `c83c2e2b26ba0414003d3636b2625ba944b0f935e85d7eed447c573ce1865f02` |
| #58 | `experiment-058-ppm` | `b321039189098098b59aa0b17ff5c34c376fdef797019cd3adb274e2ad63706a` |
| #59 | `experiment-059-hmm` | `f7a4dacb3fd50734ad358e64a2367ae57abcfd4e94b69b4927ecf205efb017e3` |
| #60 | `experiment-060-absint` | `c9c5566c649dd5fddd297605558014a3d299b580141071f427204007c5d6133c` |
| #61 | `experiment-061-knuth-bendix` | `daca9d9b95cc95f9fae59c61f0ed2a5f5bb9abada802402981ff54b0ecc37352` |
| #62 | `experiment-062-regalloc` | `0181081fa455453763853153e78b91bb509c1cb3e5301193fc5d80a44ce7cb31` |
| #63 | `experiment-063-maxflow` | `d3686c7a95bf258bdbe3023da2bfff22b1a7d77d4116ed56e9292c3aaedf7f75` |
| #64 to #75 | `claude/project-thread-soa6xr` | `4dbca5ae28f2140d8a641c82bc5613eec4f3805670ddd014ff19f6429b8bea48` |
| #77 | `claude/project-thread-naoe9u` | `b1c0b50403488f9f68e4eab67544ba0619f237f76c88514ce3a2d3f324becd47` |
| #78 | `claude/project-thread-08683b` | `24ca0b6845c62a3dddedc050fa67b8bd69823ed6386b21952f9359199589a798` |
| #79 | `claude/project-thread-12ejfo` | `d2b5138955dbb37abe3219a41be3a4fbee873bd3399f50af70462e34e64e77a6` |
| #80 | `claude/project-thread-xm0gc4` | `9610bcc8ea2b6b928a887599561f52560d0db4a1467d46680e450332925b78fd` |
| #81 | `claude/project-thread-nvz7eg` | `947141d5fdea081adb0ad3105fc64ac46bf7e2121a343443671324f3e10c3e70` |
| #82 | `claude/project-thread-7ttri6` | `10fe1bd43a8ce11b2e898a8a90bb97e139a0573b1da3b36e047f6d5093ed8663` |
| #83 | `claude/project-thread-w139dp` | `dbc1f367269eb1bd06d5231f0d81d7bd507bdd5721afb535d5ff7eab27b6d303` |
| #84 | `claude/project-thread-na9dd3` | `5d5e06903c7481831042a9aab10acc74db336b2e5e5d6bb261ce3175dd01bc4c` |
| #85 | `claude/project-thread-czmcno` | `27a653b1f2919637a335cb3090727a8fa3d48f9be282397039d40e7187792fc5` |

To restore one after deleting it, run `git push origin <last commit>:refs/heads/<branch>`. If
the commit is missing locally, `git fetch origin refs/pull/<number>/head` gets
it from the pull request. For #64 to #75 it is on `main`.

Merged as PR #86 under the owner's merge authority once CI passed.

---

## 2027-01-02 (integrators by shadow distance)

**Experiment 081, backlog task 9:** Dormand-Prince, encounter-adapted Verlet
and logH on the Pythagorean problem to t = 70, at 50,000, 100,000 and 200,000
force evaluations.

- **Dormand-Prince wins once the budget allows.** At 200,000 its shadow is
  6.5e-7 or 9.7e-8 away, depending on the setting, against 9e-6 for logH and
  1e-4 for Verlet. At 50,000 it is level with logH.
- **The ejected body does not tell which runs are shadowed.** All four runs
  that eject mass 3 are, and so are seven of the eight that do not.
- **One run has no shadow that could be found:** Verlet at 50,000. It is
  shadowed to t = 50. Over the full window refinement stalls at an encounter
  at t = 53.4.
- **Equal cost is a slippery target.** The cost of a chaotic run is chaotic
  too, and a run that ejects a body pays for the tight pair it leaves behind.

Two mistakes were caught before publishing. Trial runs reported two shadowed
runs as not shadowed. One had hit 080's limit of 8 iterations and the other
075's stall rule, both while still converging. It showed in the printed error
histories, which were still falling at the end. 080 had met the same kind of
limit and only raised it. Refinement now resumes while it gains and reports
"cut off" when it runs out, with tests for both, and CLAUDE.md's "Failed
searches" rule covers it. The published runs of 075 and 080 with their fixes in
place all converged, so they are not affected.

Merged as PR #85 under the owner's merge authority once CI passed.

---

## 2027-01-02 (shadowing through the ejection)

**Experiment 080, backlog task 8:** 075's three cheap runs, continued past the
time at which the true orbit ejects mass 3.

- **All three are still shadowed at t = 70**, within 8.8e-3, 1.0e-3 and 8.6e-5
  at rtol 1e-6, 1e-7 and 1e-8. None of them ejects a body by then, and neither
  do their shadows.
- **Wrong outcomes are shadowed too.** The three runs eject a body only at
  t = 84.6, 87.0 and 91.6, and in two cases it is mass 5, not mass 3. Each has
  a true orbit close by that ejects the same body at the same time. NEXT.md
  had asked whether only runs that eject the right body are shadowed. They are
  not the only ones.
- **The distance grows with the window**, and is largest at the start. At rtol
  1e-6 it is 3.6e-3 over 30 time units, 8.8e-3 over 70 and 1.2e-2 over 90.

No new method was needed. 075's limit of 4 high-precision iterations was too
low for the longest window, which needed 5.

A mistake found in 071 and 074: the true orbit first passes the escape test at
t = 59.76, not 60.6. Both looked only on a 0.1 grid, and the first pass lasts
0.03. 074 had "confirmed" 071's time by sampling the same way. It came out
because a tight run here, tested at every step, ejected at 59.7. The same
recheck moved 074's energy drift from 3e-52 to 4e-52. Task 1 had corrected two
other numbers from 071's grid and missed this one, because it looked only for
extremes. Both demos are fixed, both READMEs have a dated correction, and
tests in 071 and 080 hold the case. The copies in 072, 074 and 075 are updated
to stay verbatim. CLAUDE.md's "Extremes" rule now also covers first times.

Merged as PR #84 under the owner's merge authority once CI passed.

---

## 2027-01-02 (trusting FFT products)

**Experiment 079, backlog task 7:** two replacements for 068's trust rule, on
the same four methods and lengths.

- **The residue check recovers everything.** Comparing at one random point
  modulo 2^521 - 1 accepts exactly as far as the arithmetic is right, 1 to 6
  bits past 068's rule. A wrong product passes with probability below 2^-508.
  None did, out of 93 in the sweep and 880 corrupted on purpose.
- **The proven a-priori bound is stricter than 068's rule**, by 3 to 10 bits.
  NEXT.md expected it to recover bits. It is safe but pessimistic.
- **An NTT check modulo one prime is not enough.** It accepts every error
  divisible by that prime.

A mistake found in 064 and 068: their trust rule accepts wrong products, and
068's README said that it guarantees correctness. The rule had only been tried
on random products of length 16 and up. It came out when the proven bound
turned out stricter than the rule, which raised the question of what covered
the gap. A search over short products just under the 2^52 limit answered it:
133 of 80000 were wrong and accepted. Both READMEs have a correction, a test
holds the example, and CLAUDE.md has a rule to attack a check at its limits.

The first version of the demo ran past two minutes. Timing the parts showed
068's exact oracle, not the FFTs, taking most of it. A linear-time version,
checked against the old one, brought the demo to 50 s.

Merged as PR #83 under the owner's merge authority once CI passed.

---

## 2027-01-01 (ICE-style learning)

**Experiment 078, backlog task 6:** 077's guess-and-prune search against a
learner that proposes one invariant at a time and is told why it fails.

- **Same verdicts.** Given the same sampled runs, both prove all 231 valid
  triples and refute all 75 invalid ones. 065's referee finds none wrong.
- **ICE tries fewer candidates:** 1.0 million against 2.8 million, in 1.6 s
  against 3.1 s. The saving comes from stopping at the first good atom of
  the last size, so it depends on the order. Shuffled orders give 0.59 to
  1.94 million.
- **Sampled runs matter more than the method.** Without them ICE gives up on
  35 invalid triples and tries 102.6 million candidates.

A mistake found in 077: its README said that the failed `mult` search spends
almost all its time enumerating relations. Nobody had timed it. It showed up
when ICE looked at the same 3 million relations in about 2 s. Timed, 173 of
181 s went on evaluating the relations that fit in every state. 077's README
has a correction, and CLAUDE.md a rule to time the parts before naming the
slow one. No test would catch a wrong sentence, so none was added.

Merged as PR #82 under the owner's merge authority once CI passed.

---

## 2027-01-01 (growing the grammar)

**Experiment 077, backlog task 5:** 067's guesser, starting at one monomial
and adding one more each time Houdini fails.

- **`sumdown` is proved, at five monomials.** Of 193536 five-term relations
  exactly one fits the sampled runs, and it is the textbook invariant. All
  five sizes together take about 0.1 s.
- **231 of 231 valid triples proved**, against 228 for 067's guessing, with
  no unsound proof by 065's referee. All 75 invalid triples are refuted by a
  sampled run. Five other seeds give the same counts.
- **Counterexample guidance hardly helps**, which is not what NEXT.md
  expected. Nearly every wrong relation is false at some bad exit, so the
  filter removes little: 345 candidates become 335 at worst on `sumdown`.

A mistake along the way: the first version sampled only at the start. For
one invalid triple, `mult {m >= 0 && n <= 0}`, the 8 runs missed every
violation, and it spent 160 s growing for an invariant that cannot exist,
about 97% of the whole run. The verdict was safe ("gave up"), but the time
table was measuring bad luck. It showed up as one row dwarfing the rest.
Fresh runs are now added before each growth and refute it at once. A test
holds that case, and CLAUDE.md has a rule for it.

Merged as PR #81 under the owner's merge authority once CI passed.

---

## 2027-01-01 (difference-bound matrices)

**Experiment 076, backlog task 4:** 060's language with a relational domain,
one bound `a - b <= c` for every pair of variables.

- **Sound on every state checked.** All 23794 concrete states from 060's
  random programs satisfy every entry of the matrix. The fuzz does report
  problems when guards or assignments are broken on purpose.
- **Eight benchmark asserts proved that intervals cannot prove**, including
  `x - y == 0` after `x = y`, two counters moving in lockstep, and `i == n`
  after counting up to `n`. One division alarm is cleared.
- **No better on four others:** the countdown from 10 (widening loses it),
  `z = x + y`, `y = 2 * x`, and `x != y`.
- **On random programs the relations hardly matter.** Of 2417 asserts the
  matrix gains 38 over 060. A third analysis, intervals with the same
  expression handling but no relations, gains 37 of them. Without that row,
  the result would have been credited to the wrong thing.

A surprise: at 48 of 32600 nodes the matrix gives *looser* intervals than
060. This is widening, not a bug in the domain. The extra entries change the
visiting schedule, so a loop head can be widened earlier. With widening off
it does not happen, and a test holds that. No assert was lost.

Merged as PR #80 under the owner's merge authority once CI passed.

---

## 2027-01-01 (equal-cost comparisons)

**Corrections, backlog task 3:** two tables said "equal cost" and were not.
Both are now tuned over the whole run, and every row is within 1% of budget.

- **071, a finding reversed.** On the figure-eight, Dormand-Prince spent 1012
  evaluations per period against 600 and looked best on choreography and
  return. At 600 its energy error is 6.5e-5 rather than 5.7e-6, its
  choreography defect 4.0e-4 rather than 3.6e-5, and its return defect 3.0e-2
  rather than 2.6e-3. Yoshida and logH beat it, and it is level with plain
  Verlet. RK4 is no longer worst on angular momentum: Dormand-Prince is.
- **070, no conclusion changed.** Naive adaptive Verlet spent 834 of 1000 at
  e = 0.99. At 999 its late energy error is 2.0e-2 rather than 3.2e-2, still
  about 50 times Dormand-Prince's.

Why it happened: 070 tuned on two orbits and assumed the cost would hold,
but a method that drifts in energy also drifts in cost. 071 reused a fixed
tolerance that was never tuned, and its sampling restarted the integrator
300 times in the last period, which was counted as part of the method's
cost. Both READMEs admitted the mismatch without fixing it. The project
review found them by comparing the cost columns with the budgets.

CLAUDE.md's "Budgets" rule now says to tune over the whole run and to keep
sampling out of it. Three new tests: two check every row's cost against its
budget, and both fail on the old code; the third checks that sampling leaves
the run unchanged. Long tuning runs start from the two-orbit answer, which
keeps 070's demo at about a minute. The copies in 071, 072, 074 and 075 are
updated to stay verbatim. Merged as PR #79 under the owner's merge authority
once CI passed.

---

## 2027-01-01 (merging the first three)

**Merges:** the owner gave Claude merge and close authority on all but the
most critical decisions, so the three stacked drafts were reviewed and
merged in order: #76 (progress.md and backlog.md), #77 (corrections to 071
and 072) and #78 (075's shadow distance, and this entry). #77 and #78 were
pointed at `main` once the one below had merged, and each was checked to
show only its own changes. They went in as merge commits rather than the
usual squash, so the branches stacked on top did not need rewriting. No
branch was deleted.

---

## 2027-01-01 (075's shadow distance at every step)

**Corrections, backlog task 2:** 075 compared each cheap run with its shadow
only at segment ends. It now does so at every integration step of the cheap
run. The published shadow distances hold: 3.6e-3, 3.4e-4 and 3.7e-5 at
segment ends and at every step alike. Two statements built on them were
wrong:

- At rtol 1e-8 the distance ranges from 2.0e-6 to 3.7e-5, not from 4e-6. It
  does not grow with time, but it varies by a factor of 17 to 31 within a
  run, so "flat" overstated it. The range had been read off a table printed
  every 5 time units.
- The rtol 1e-6 run does follow its closest encounter. 075 compared the
  largest distance of the whole run (at t = 20) with the 4.1e-4 approach at
  t = 15.8. At the encounter itself the shadow is 1.2e-4 away, and the
  separation of the two close bodies is off by 1.8e-5, or 4%.

Both were found by looking at where in the run the largest and smallest
distances fall, once every step was available. CLAUDE.md's "Extremes" rule
now covers printed tables, and a new rule says to compare two scales at the
same moment. Three new tests check the every-step measure, including a
segment whose largest distance falls inside it. The entry for 075 below is
left as written.

---

## 2027-01-01 (correcting 071 and 072)

**Corrections, backlog task 1:** 071 took `max|dE|` for its reference run
and its fixed-step runs only on a 0.1 grid, while its Dormand-Prince and
logH rows used every step. Measured at every step, the reference's energy
error is 7.1e-8 rather than 1.5e-8. Verlet's is 1.5e3 rather than 1.4e3 at
h = 1e-3, and 2.3e4 rather than 2.2e4 at h = 1e-4. No finding changes. 072's
README called the closest encounter "about 0.01 apart", which is the first
encounter (9.7e-3 at t = 1.88), not the closest (4.1e-4 at t = 15.8). It now
also mentions 074's finding that its 1e-11 errors are about 10% off.

Why it happened: the grid was there to compare runs at equal times, and the
extremes were read off it because it was at hand. 074 found the fault
through the closest approach and corrected only that number, although the
energy error came from the same samples. It was found by rerunning the
reference with both measures side by side. The "Extremes" rule in CLAUDE.md
now says to recheck everything taken from the same samples. Two new tests in
071 compare its extremes with an independent every-step maximum, and both
fail on the old code. The copies of 071's `main.py` in 072, 074 and 075 are
updated to stay verbatim. Their own results do not use the changed numbers.

---

## 2027-01-01 (progress and backlog files)

**Planning:** progress.md and backlog.md now track a run of work asked for
by the owner. The backlog holds only what the repository already leaves
open: three corrections to published results, then NEXT.md's four items
split into six tasks. Merges need the owner's approval during this run, so
the standing merge grant is not being used.

Reviewing for it turned up a mistake that is still to be fixed (task 1).
071 sampled its reference run's energy error on a 0.1 grid and reported
1.5e-8. At every step it is 7.1e-8. 074 found the same sampling fault in
071's closest approach, but only that number was corrected. It was found by
rerunning the reference with both measures side by side.

---

## 2026-12-23 (shadowing the three-body orbit)

**Experiment 075, flow-shadow:** NEXT.md item 4. Cheap Dormand-Prince runs
of the Pythagorean problem were refined, with 12x12 segment Jacobians, into
true orbits. Each Newton step takes the minimum-norm correction, solved as a
block-tridiagonal system in O(N), with per-segment re-timing (Quinlan &
Tremaine). Errors are measured first in doubles, then with 074's Taylor
flow at 34 digits. The referee is a 40-digit integration from the refined
start. 10 tests. Findings: the rtol 1e-6 run, whose own start goes wrong
at t = 18.8, stays within 3.6e-3 of a true orbit to t = 30. The 1e-7 run
(wrong at 27.8) stays within 3.4e-4 to t = 40, and the 1e-8 run (wrong at
40.2) within 3.7e-5 to t = 50. The shadow distance is flat in time and
falls 10x per decade of tolerance. The referee reproduces each refined
orbit to 1e-20 or better. At rtol 1e-6 the shadow distance exceeds the
4.1e-4 closest approach, so that run is faithful to the large-scale motion
but not to the encounter's geometry.

Mistakes and what they taught:

- The first refinement accepted a Newton step only if it lowered the
  largest one-step error. On long windows Newton first makes that error
  *worse* (6e-6 to 3e-5) and then collapses it (1.6e-9), so the guard
  stalled. It now takes full steps unless the error grows more than 10x.
- With uniform 0.2 segments and no re-timing, the 1e-6 and 1e-7 runs
  could not be refined at all, and the error grew at the t = 15.8
  encounter. Cutting encounter segments into 8 and re-timing fixed both.
- A `float * Decimal` TypeError (the same family as 073's mixed-type
  distance bug).
- A hang: re-timed segment lengths became `Decimal(float)` with 55
  digits, and 074's `Taylor.run` loop `while t < t_end` can never reach a
  bound with more digits than its working precision. Found when the test
  suite ran past 10 minutes. Fixed by rounding the lengths to the working
  precision.

The last two became one CLAUDE.md rule ("Floats and Decimals"), and the
retimed short-window test covers the hang. Merged under the standing
authorization once CI passed.

---

## 2026-12-23 (learning from mistakes)

**Process: CLAUDE.md.** The owner asked for a standing, automatic way to
record, fix and learn from mistakes, so that a correction made in one
session reaches every later one. CLAUDE.md at the root now holds the
procedure: fix the mistake at its source, log what went wrong and how it was
found here, add a one- or two-line rule if it could recur, and add a test
where practical, all in the same pull request. It also seeds the rules from
mistakes already recorded in this journal.

The first case is the two numbers in 071 that 074 overturned. 071 reported
a closest approach of 1.2e-2. It took the minimum only over its 0.1-spaced
output grid, which steps right past a 4e-4 encounter. 071 also credited its
finest logH run with agreeing until t = 60.6, but the 1e-13 Dormand-Prince
reference it was graded against had itself drifted by 1e-2 at t = 59.4.
Both were found by 074's 40-60 digit Taylor reference. Each became a rule:
take extremes at every step, and trust a reference only as far as an
independent, more accurate oracle confirms it. 071's README already carries
the corrected numbers.

---

## 2026-12-23 (Taylor reference)

**Experiment 074, taylor:** a prerequisite for shadowing the three-body
problem (NEXT.md item 4). That needs a referee more accurate than any double
can be, so this builds one first. It is a Taylor series integrator for
planar N bodies in Decimal at 40-60 digits, with orders 32-48 and
Jorba-Zou-style step sizes. It is checked against exact two-body orbits
from Kepler's equation solved in Decimal (1e-44 at 50 digits, up to
e = 0.9), against itself at two precisions (40 and 60 digits agree to
4e-24 at t = 70 on the Pythagorean problem), and by energy (3e-52) and
reversal. 10 tests. Regrading earlier claims against it:

- The 1e-13 double-precision reference that 071 and 072 used is off by
  1e-6 at t = 40 and 1e-2 by t = 59.4.
- Below about rtol 1e-12, Dormand-Prince in doubles stops improving
  (1e-11 to 1e-13 buys 11x, not 100x).
- The ejection of mass 3 at t = 60.6 is confirmed, and so are 071's
  horizons of 18.8, 44.7, 46.0 and 52.1.

Two corrections to 071, noted in its README under "Later corrections": the
closest approach is at most 4.1e-4, not 1.2e-2 (071 sampled only its 0.1
grid). The finest logH run agrees with the truth until 59.4, not 60.6. Its
old referee had already drifted by then. Merged under the standing
authorization once CI passed.

---

## 2026-12-23 (shadowing)

**Experiment 073, shadowing:** NEXT.md item 4, on the Hénon map (a = 1.4,
b = 0.3). The question: a double-precision orbit is wrong after about 75
steps, but is it close to some other true orbit? Newton refinement of the
whole orbit, splitting errors along stable and unstable directions, runs in
Decimal arithmetic. The referee iterates the refined start directly with
0.2 digits per step plus a margin, at two precisions. 14 tests. Findings:
a true orbit stays within 5.6e-15 of the 1000-step computed orbit, and
within 4.8e-14 at 10,000 steps (referee at 2040 digits). Refinement
converges quadratically (4e-16 to 4e-239 in five iterations). The shadow
distance is set by the sharpest near-tangency: delta x sine stays near the
noise level from 1,000 to 300,000 steps. delta grows linearly with added
noise (200-500x) up to 1e-8. Shadowing starts failing at 1e-6, and at 1e-3
none of 5 orbits can be shadowed. The one failure at 1e-8 stalls one step
after its sharpest near-tangency, the "glitch" of the literature. Checks
along the way: the exponents sum to log 0.3 (the constant determinant), and
the unstable one is 0.415. A note on a fix: the convergence history first
used floats, which underflow to 0 below 1e-308 at 2040 digits, so it now
keeps Decimals. The Pythagorean flow version is left for NEXT.md (it needs
time corrections). Merged under the standing authorization once CI passed.

---

## 2026-12-23 (Lyapunov exponents)

**Experiment 072, lyapunov:** NEXT.md item 4. Measures how fast nearby
orbits separate, two independent ways: tangent (variational) equations with
an analytic Jacobian, and a shadow orbit kept `d0` away. Both use
Benettin renormalisation inside one Dormand-Prince driver whose step control
sees only the base orbit. 15 tests. Known answers come out right: the
oscillator holds G at 8e-10, the saddle gives an exponent of 1.000000002,
and Kepler and the figure-eight grow linearly. On the Pythagorean problem
growth reaches e^15 by t = 50 (mean rate 0.285) but arrives in bursts at
close encounters and sometimes falls back. Finding: the shadow orbit only
agrees with the tangent inside a window of starting gaps (about 1e-6 here).
Larger gaps go nonlinear at close encounters, and smaller ones are dominated
by rounding-level noise (a 1e-15 nudge moves the d0 = 1e-8 result by up to
2). Both failures overestimate. The referee: Dormand-Prince error at a fixed
time is proportional to rtol, and its log tracks G(t) (slope 0.90,
correlation 0.965). So the 1e-11 error curve, scaled, predicts the horizons
at 1e-6..1e-10 to within 2.5 time units and 071's reference split (44.4 vs
44.7). The two loosest tolerances fail earlier than predicted because they
break down at the first close encounter. Uneven G also explains 071's
uneven horizons. Corrections along the way: the shadow at 1e-8, my first
choice, disagreed with the tangent after t = 16. A d0 sweep and the nudge
test showed that it, not the tangent, was wrong. Pointwise horizon
predictions from G with a single fitted offset were poor (G is flat for long
stretches), so the referee now uses the error curve's proportionality and
its correlation with G instead. Merged under the standing authorization once
CI passed.

---

## 2026-12-22 (three bodies)

**Experiment 071, three-body:** integrators on problems with no closed form,
so the oracle had to be built and tested first. It uses conservation laws,
the figure-eight's choreography symmetry (checked against the run itself,
and shown to reject a 1%-perturbed start), and agreement between references
at different tolerances or from different algorithms. Two problems: the
figure-eight and the Pythagorean 3-4-5 problem. 12 tests. Findings: the
figure-eight oracle bottoms out at 3e-8, the precision of the published
initial conditions. At ~600 force evaluations per period Yoshida beats Verlet
~100x in energy and RK4 is worst everywhere (a caveat: Dormand-Prince ran at
1012, not tuned to the budget). On the Pythagorean problem every fixed-step
method dies at the first close encounter before t = 2. Adaptive
Dormand-Prince's agreement horizon grows with tolerance (18.8 at 1e-6, 44.7
at 1e-9), as chaos predicts. The finest logH run agrees with the 1e-13
reference until t = 60.6, extending trust past where the two Dormand-Prince
references split. Both show the mass-3 body ejected near t = 60.6, which
matches the published outcome as described in Musielak & Quarles' review.
logH needed 10-130x the evaluations here: with three bodies close together
the potential is large everywhere. Corrections along the way: the first
escape test fired at t = 1.9 on a momentary swing-out, so it now requires a
bound pair and a 10x distance ratio. The demo's slowest run moved behind a
`--long` flag. Merged under the standing authorization once CI passed.

---

## 2026-12-22 (adaptive steps)

**Experiment 070, adaptive:** 069's follow-up. Fixed-step Verlet, adaptive
Dormand-Prince 5(4), naive adaptive Verlet (`h = eta r^(3/2)`) and the
logarithmic-Hamiltonian leapfrog on Kepler orbits with e = 0.9 and 0.99, at
equal force-evaluation budgets tuned by bisection, against 069's exact
solution. 13 tests check Dormand-Prince against its own theory (orders 5/4,
FSAL, evaluation count, tolerance control) and logH against the exact orbit
and its symmetries. Findings: at e = 0.99 fixed-step Verlet is destroyed
(|dE| = 590) while adaptive RK holds 5e-5 to 3e-4, but RK still drifts 6-9x
over the run. Naive adaptive Verlet resolves periapsis yet loses its shadow
energy (drifts 7x and is not reversible), keeping only exact angular
momentum. LogH, which adapts by transforming time, stays symplectic and
reversible, and on Kepler its energy and eccentricity errors sit at roundoff
(1e-13) with no growth. That is the known exact-orbit property of this
integrator on the two-body problem, reproduced and measured. Its position
error is the smallest of the four and is pure timing. A first calibration
set naive Verlet's eta from a formula and overspent its budget by up to 85%.
It is now bisected like dopri5's tolerance. Merged under the standing
authorization once CI passed.

---

## 2026-12-22 (numerical integrators)

**Experiment 069, integrators:** a deliberate change of subject, to physics.
Five time-steppers (explicit Euler, symplectic Euler, velocity Verlet, RK4,
Yoshida's fourth-order composition) on the harmonic oscillator and the
Kepler orbit, held to exact oracles. Those are the closed-form oscillator,
Kepler's equation solved by Newton (itself tested first), measured
convergence order, conserved energy, angular momentum and Runge-Lenz
vector, time reversibility, and the one-step Jacobian's symplecticity. 18
tests. Findings: measured orders are textbook-exact, but order predicts only
short runs. At 200 steps per orbit RK4's energy error grows 10x over 1000
orbits while the symplectic methods' stays flat. At equal force-evaluation
cost, RK4 loses energy steadily, spirals in, and is flung out on an unbound
orbit at orbit 640, while Verlet holds 1.3e-3 for all 1000. In rational
arithmetic, Verlet and symplectic Euler conserve an exact *modified* energy
on the oscillator (`p^2 + (1 - h^2/4) q^2` and `q^2 + p^2 - hqp`), which
explains the bounded error exactly. Symplectic Euler is area-preserving but
not reversible. No method controls phase: every position error after 1000
orbits is order 1. A first version sampled energy only at whole periods and
reported Yoshida's error "growing" 300x. That was the orbit being caught at
drifting phases. The fix measures the maximum over every step in a window.
Merged under the standing authorization once CI passed.

---

## 2026-12-21 (FFT split limbs)

**Experiment 068, fft-split:** a change of direction after three verification
experiments, picking up 064's open question. Four ways to multiply integer
polynomials with complex FFTs: plain (3 transforms), packed `a + ib` (2),
two-way balanced split limbs (7) and three-way (11). Each applies 064's trust
rule to every transform it rounds. 064's CRT oracle tops out near 2^85, which
split limbs outrun, so a new exact oracle uses Kronecker substitution through
Python big ints, checked against naive and CRT first. 11 tests. Findings: each
extra piece buys about 22 bits of coefficient width (21 -> 43 -> 65 at
n=4096). Packing costs 0-1 bits for a third fewer transforms. Across every
width and length the checked methods refused rather than returned a wrong
product, at a price of 0-6 bits of conservatism. In pure Python, `split3`
already costs as much as the exact three-prime NTT, so splitting pays only
where floating-point transforms are much cheaper than modular ones. A first
version used CRT as the oracle and every split line hit the oracle's 36-bit
ceiling, which measures the oracle rather than the method. That is what
prompted the Kronecker oracle. Merged under the standing authorization once
CI passed.

---

## 2026-12-21 (invariant templates)

**Experiment 067, templates:** three sources of loop-invariant candidates,
all pruned by 066's Houdini and refereed by 065's exact fixpoint on 3-bit
machine words. The sources are fixed (066's generic pool), mined (from the
program text: post conjuncts, "replace a constant by a variable", relaxed
guard, init bounds, counter direction, precondition atoms) and guessed
(Daikon-style: grammar relations of up to three weighted monomials that hold
on every sampled loop-head state). There are eight benchmarks, 066's five
plus `squares`, `twice` and `sumdown`. 14 tests. Results: the mined pool
averages 12 atoms and proves the general claim on 7 of 8 benchmarks,
including `triangle`, which 066 missed. The rule doing the work is always
postcondition substitution. Over the whole precondition families, fixed
proves 225, mined 222 and guessed 228 of 231 valid triples, with zero
unsound proofs. Mined is narrow: it misses `sumdown` cases where a pinned
`n` admits a linear invariant the generic pool has. Guessing never lost the
invariant, since a true invariant survives any sample, so extra runs only
cut the junk Houdini must discard (1416 to 1 wrong guesses on `mult`). All
three fail `sumdown`, whose invariant `2s + i(i+1) == n(n+1)` has five
monomials. The contradictory preconditions in 066's family (`n == 0 && n >=
1`) are dropped from scoring as vacuous. One instructive mistake: the first
run made mined pools from the benchmark's own precondition, not the one
being proved, which cost it 8 triples on `mult` until fixed. Merged under the
standing authorization in APPROVALS.md once CI passed.

---

## 2026-12-21 (Houdini)

**Merges and a standing grant.** The owner approved merging PR #64
(experiments 064 and 065), and it was squash-merged. The owner also granted
standing authorization for merges and branches, as long as each action is
recorded. That grant and its limits are now written down in `APPROVALS.md`.
Deleting the merged `experiment-057..063` branches was attempted and refused
by this session's GitHub proxy (both the REST ref delete and `git push
--delete`), so they remain. Removing them is listed in NEEDS-HUMAN.md.

**Experiment 066, houdini:** loop-invariant inference by Houdini (keep every
candidate true at loop entry, repeatedly drop those the body does not
preserve) over a generated pool of 15-118 template atoms, on 065's
machine-word semantics. Predicates are bitmasks over the whole state space.
15 tests. Proofs are never unsound across 299 (benchmark, precondition)
pairs. Houdini's result equals the brute-force largest inductive subset on
random small pools, and it always contains the exact reachable set. For
`mult` it re-discovers 065's hand-written invariant and it is exactly the
reachable set (80 states). It is complete on four of five benchmarks. The
documented failure is `triangle`: `2s == i(i+1)` is outside the pool, so the
three preconditions under which the loop runs go unproved. One added template
fixes it, so the algorithm was fine and the vocabulary was the limit.
Surprise: `divide` is partially correct from every state on wrapping words,
because `q*d + r == x` holds modulo 2^W for any `d`.

---

## 2026-12-21 (Hoare logic)

**Experiment 065, hoare:** weakest preconditions for a small while-language
(assign, if, while with invariant and optional variant, assert), with every
variable a wrapping 4-bit (or 3-bit) machine word so the state space is finite
and every claim is decided by exhaustion. Three engines: the syntactic wp on
formulas, with loop invariants and VCs; the same transformer on sets of
states, with loops as greatest (wlp) or least (wp) fixpoints; and an
interpreter that decides divergence by cycle detection. 22 tests. On
loop-free code the syntactic wp equals both the fixpoint and execution on
every random program, so it is sound and weakest at once. With loops the
fixpoints match execution, and wlp minus wp is exactly the diverging states.
In 400 random loops, the 102 whose random invariants passed their VCs were
all sound and 62 were strictly weaker than the exact answer. Findings:
`abs`'s precondition is precisely `x != -8`, so the overflow bug *is* the
weakest precondition. The temp-free swap is proved correct with overflow.
The natural multiplication invariant gives away 5120 states (`n < 0` with
`n*m` wrapping to 0). A wrong invariant used without its VCs claims all
65536 states are safe, and 46336 of them end wrong.

---

## 2026-12-21 (FFT vs NTT)

**Merged the backlog.** From an interactive session, with the owner's go-ahead,
PRs #57-#63 (experiments 057-063) were squash-merged oldest first. Each branch
was based on main, so every one after the first conflicted in README, JOURNAL,
NEXT and NEEDS-HUMAN; those were resolved by keeping both journal entries and
table rows, and every experiment's tests passed on main afterwards.

**Experiment 064, fft-ntt:** polynomial multiplication with the schoolbook
product as oracle -- a radix-2 complex FFT rounded to integers, the same
butterflies as an NTT over three primes (998244353, 167772161, 469762049), and
CRT recombination into the exact signed product up to ~2^85; big-integer
multiplication on top, checked against Python ints. 35 tests: the FFT against
the O(n^2) DFT, round trips, Parseval, linearity and shift; the NTT against its
definition, exact round trips and root orders; CRT across its whole range.
Findings: the FFT's rounding distance grows ~16x per 2 coefficient bits and
5-6x per 4x length, and products go wrong just under 2^53 -- about 2^54 at
n=64 but 2^52 at n=4096, since longer transforms accumulate more error. The
instructive failure is the self-check: past 2^53 every double is an integer,
so a wrong product reports a rounding distance of exactly 0.0 (90 of 300
battery products were wrong with distance < 0.25). Trust needs the distance
*and* a magnitude bound below 2^52; with both, 165 trusted results, none
wrong -- empirical, not a proof. In base 2^24 limbs a 20000-bit multiply is
wrong through the FFT and right through CRT.

---

## 2026-12-21 (max flow)

**Experiment 063, maxflow:** max flow and min cut with certificates. Three
engines on integer-capacitated directed graphs -- Edmonds-Karp (BFS shortest
augmenting paths), Dinic (level graph + blocking flow, iterative DFS with
current-arc pointers) and FIFO push-relabel with a gap heuristic -- held to
one checker: a flow is accepted only when its flow certificate (bounds,
conservation, value) and its cut certificate (residual reachability S with t
outside, S->T saturated, T->S empty, cut capacity == value) both check out.
`brute_force_min_cut` enumerates all 2^(n-2) cuts as the independent oracle on
small graphs, and `decompose_flow` splits a feasible flow into weighted s-t
paths and cycles that must reconstruct it edge by edge. 48 tests: all three
engines agree and verify on 120 small and 30 larger random graphs (parallel
edges, zero capacities); brute force matches on every small one; every cut is
an upper bound; Dinic phases <= n-1; the checker rejects negative,
over-capacity, non-conserved, wrong-length, non-int and wrong-value flows, a
non-maximum flow, and every single-edge +-1 perturbation of a maximum flow;
decomposition reconstructs 40 graphs x 3 engines plus a spliced cycle;
bipartite matching on 80 random graphs agrees across flow, Kuhn, Konig cover
and brute-force min vertex cover. Findings: Dinic's advantage here is BFS
phases (202 vs 290 on the random battery; 89 vs 446 on 40 12x12 bipartite
graphs), not augmentation count -- both find the same paths; the gap heuristic
halves relabels (3887 -> 1893, never worse on 200 networks); longest-path
Ford-Fulkerson needs 2C = 2048 augmentations where BFS needs 2 on a 4-node,
5-edge network with C = 1024, both reaching the same certified value. PR opens
this run; `gh pr merge` came back BLOCKED (the cron approval gate), so PRs
#57-#63 wait in NEEDS-HUMAN.md.

---

## 2026-12-21 (register allocation)

**Experiment 062, regalloc:** virtual registers to K physical ones on a tiny
3-address IR, by two allocators -- Chaitin-Briggs graph colouring
(simplify/coalesce/freeze/select) and linear scan over live intervals -- with
spill rewriting and re-allocation until nothing spills. Judged by execution,
not by the allocator's own claims: the allocated program runs on a machine
with exactly K registers plus a spill stack and must print what the
unbounded reference interpreter prints. 18 tests: liveness against an
independent per-temp reachability oracle on hand examples and random acyclic
and cyclic CFGs; every allocation audited against the interference graph
(and the audit itself tested by breaking a good allocation); equivalence for
both engines at several K on random straight-line and branch/loop programs;
forced spilling; honest failure. Findings: colouring survives K=2 by
spilling definitions to memory while linear scan cannot converge there --
"live" does not mean "occupying a register" once spilling exists -- and the
peak-pressure formula is a heuristic, not a lower bound (the test claiming
otherwise was wrong, not the allocator). The random generator was the real
bug: it let an instruction read the register it was defining; the machine
interpreter caught it as "read of undefined register". Quality at peak
pressure over 30 random programs: colouring 2 spill events, linear scan 40.
PR opens this run (cron runs cannot merge -- the approval gate).

---

## 2026-12-21 (Knuth-Bendix completion)

**Experiment 061, knuth-bendix:** equations turned into computation. A
completion loop orients equations into rewrite rules with RPO (LPO plus an
optional lexicographic status), closes the rule set under critical pairs,
interreduces, and repeats until nothing is pending -- a convergent system is a
decision procedure for the theory. 22 tests, and the oracles share no code
with the engine: S3 (the smallest non-abelian group) checks every derived rule
is a real identity; a list-based free-group reducer decides the word problem
the completed group system must agree with; and a ground congruence closure
over a bounded universe says exactly which ground terms the axioms force
equal, which the normal forms must split exactly. Findings: the group axioms
complete in 3 steps to the classic 10-rule system under i > m > e with lex
status on m -- and diverge under m > i > e (14 rules, 33 pending equations
after 4 steps, commutativity among them: no reduction order can orient it).
Completion is a semi-decision procedure: success depends on the ordering, not
just the axioms. Three bugs worth keeping: critical-pair reducts were swapped
(root reduct vs inner reduct -- invisible for self-overlaps, caught by the S3
check); the lexicographic status extension treated incomparable pairs as
"continue" instead of requiring equal prefixes, so the order was not stable
under substitution and rewriting looped; and matching chained variable
bindings incorrectly when a rule and the rewritten term shared variable names
(fixed by renaming rules apart in normal_form). PR opens this run (cron runs
cannot merge -- the approval gate).

---

## 2026-12-21 (abstract interpretation)

**Experiment 060, absint:** abstract interpretation of a tiny imperative
language in the interval domain -- the concrete semantics is the oracle,
the abstract one must over-approximate it. Each variable is an interval
(`None` bounds are the infinities), merges join, loop heads widen, and
branch conditions narrow the state (`x < 3` on the true edge gives
`x in [-inf, 2]`); a branch whose narrowed state is empty is dropped as
unreachable. The contract checked by the tests is containment: every
concrete state at a visited node lies inside the node's abstract state,
proven asserts never fail, unflagged divisions never divide by zero.
20 tests: the domain's laws exhaustively on small intervals (add/sub/mul
sound and exactly [min, max], floor division sound and corner-exact for
sign-definite divisors, join a least upper bound, widening above the join
and chain-terminating); the fixpoint equal to direct evaluation on
straight-line programs; 50 random programs x 8 environments from a seeded
generator, checked node by node; widening by contrast (the ascending
`while (x >= 0) x = x + 1` exhausts the step budget without it and
terminates with it) while the exit of `while (x < 10)` still knows
`x >= 10`; assert statuses and division alarms pinned. Findings: the
first fuzz caught a modeling bug -- the abstract entry started at zero
while concrete runs start from arbitrary inputs, so the entry must be
TOP and `unknown(x)` re-injects nondeterminism mid-program; and the fuzz
could not see `unknown` being ignored by the abstract transfer until the
concrete side actually drew fresh values at those nodes. Widening's cost
is visible and honest: after the countdown loop `assert(n == 0)` is only
may-fail, because "the loop ran ten times" is not an interval. Two
domain bugs: a moved bound must jump to infinity when the newly joined
bound is *already* infinite (the first widen kept the old finite one),
and inf/inf corners are NaN -- they degrade to TOP. PRs #57-#59 are
green and wait on the cron merge gate.

---

## 2026-12-21 (HMM inference)

**Experiment 059, hmm:** HMM inference with three engines held to each
other -- Viterbi (max-product in log space), scaled forward-backward
(likelihood, gamma, xi), and exact enumeration over every path in
`Fraction` arithmetic as the oracle, plus a log-space and a naive forward
pass so the stability claim is measured. 22 tests on 40 random rational
models: the Viterbi score equals log of the best path's exact probability
and its path re-scores to exactly that value; scaled and log-space forward
both equal log P(obs) from enumeration, and each scaling factor equals the
exact conditional P(obs_0..t)/P(obs_0..t-1); every gamma and xi matches the
exact path-mass ratio to 1e-9, with xi's marginals reproducing gamma. At
4000 observations of probability 1/1000 the naive product underflows to
exactly 0.0 while both scaled formulations agree with the true loglik
(-27631.0211) to 1e-9. Baum-Welch (EM on the same posteriors) never
decreases the likelihood across 10 iterations and keeps every row
stochastic. One conceptual finding: the Viterbi path and the per-step
posterior argmax are different answers to different questions, and they
disagree on 268 of 500 random small models (53.6%) -- the demo prints a
witness where the joint best path is strictly more probable than the path
of marginal winners. PR opens this run; #57 (BWT) and #58 (PPM) are still
green and waiting on the cron merge gate, and `gh pr merge` came back
BLOCKED again this run (approval gate), recorded in NEEDS-HUMAN.md.

---

## 2026-12-21 (PPM context modelling)

**Experiment 058, ppm:** one arithmetic coder, two models -- adaptive
order-0 counts against PPM (escape method C, full update, exclusion,
order -1 uniform over what is left). On 4096-symbol corpora: English-like
text 2264 -> 570 bytes (ord0 -> ppm2), a Markov-2 source 946 -> 14,
repeated motif 2414 -> 103, uniform noise 4145 -> 4621 (expansion is the
honest answer when there is nothing to learn). zlib still wins the
repeated motif (79): literal repetition is the match finder's home turf.
PPM-3 is worse than PPM-2 on English text -- sparse contexts pay more
escape than they earn. 30 tests, exact Fractions rather than floats: the
model's probability function is held to an independent naive
implementation that rescans the history, the emitted bit string to the
exact interval of a Fraction reference encoder, and the bit count to
P * 2^L <= 4 (the two-bit termination slack). Two instructive failures:
the first version had no exclusion, and the sum-to-one test caught that
its per-level distributions leak mass (a symbol already coded above never
receives the escaped mass -- 3/4 of it on a 2-symbol alphabet); and the
"code is never shorter than its information content" assertion was
simply false -- the code can run up to two bits past the ideal, so the
test now asserts only the provable side. One documented corner: when
every symbol has been seen above, the last escape mass is dead; the test
asserts the exact identity sum(p) + escape_mass == 1 there. PR opens this
run (cron runs cannot merge -- the approval gate).
---

## 2026-12-20 (BWT compression)

**Experiment 057, bwt:** bzip2's pipeline from scratch -- prefix-doubling
suffix array, Burrows-Wheeler transform over a sentinel, move-to-front,
zero-run RLE and canonical Huffman -- each stage against an independent
oracle, the whole held to round trips. 37 tests: the suffix array against
a naive sorted-suffix oracle (2-, 3- and 256-symbol alphabets), the BWT
against the textbook sorted-rotations definition (last column and primary
index), the inverse exhaustively on every binary string up to length 12 and
every ternary string up to length 6, the LF mapping as a single cycle over
all rows, exact Kraft equality for Huffman lengths, and both pipeline
variants (with and without RLE) on edge cases, 120 random inputs and all
four of 056's corpora. Findings on 4096-byte corpora, huff -> bwt+mtf ->
mtf+rle -> bz2: repeated motif 2378 -> 621 -> 153 -> 137; english-like 1995 ->
684 -> 300 -> 216; skewed iid 2099 -> 2434 -> 2553 -- every stage *hurts*
there, because MTF is a bet on local recurrence that a memoryless source
cannot pay off. Uniform noise expands by the header. bz2's remaining edge
is several Huffman tables per block and a tighter header, not a different
core idea. PR opens this run (cron runs cannot merge -- the approval gate).

---
## 2026-12-20 (DPLL(T))

**Experiment 049, dpll-t:** the SMT loop -- a compact CDCL core (045's engine
minus VSIDS/restarts) joined to 047's congruence closure. The theory solver
is now *backtrackable*: every mutation (merge, signature change, term
registration) is journaled, so mark/pop_to restore the exact prior state, and
after every pop in a long random push/assert/pop sequence the structure
equals a rebuild from the surviving assertions -- classes, disequalities and
first conflict alike. A theory conflict's explanation becomes a blocking
clause (the disequality's equality plus the negated equalities actually
used), added to the clause database and analysed like any other conflict, so
the search learns from theory mistakes instead of re-making them. 34 tests:
agreement with brute force on 250 random EUF formulas (plus 100 propositional
ones for the core alone), every theory conflict replayed by the 047 checker,
every blocking clause proven entailed by congruence closure alone, every SAT
model checked against both the CNF and the theory. Findings: the defensive
"lemma has no current-level literal" retry never fires across 1,500 random
instances -- with the theory checked at every fixpoint the conflicting
literal is almost always at the current level -- so it stays as a guard
driven directly by a white-box test; and all six hand examples are level-0
conflicts, while the lemma path shows up only on random instances (16 theory
conflicts, 10 blocking clauses in 200). One test failure was the test's
fault: after a pop, terms registered only above the mark are deliberately
unregistered, so find() on one raises -- the test now documents that instead
of assuming otherwise. PR opens this run (cron runs cannot merge -- the
approval gate).
---
## 2026-12-20 (parser generation)

**Experiment 050, lalr:** an LR parser generator -- canonical LR(1) item
sets with `FIRST(beta la)` closure, then LALR by merging states with equal
LR(0) cores (lookahead union), a table builder that records every
conflict with both actions, and a shift/reduce parser. 18 tests against an
independent Earley recognizer written in the test file (itself tested on
known cases first): across six grammars, random token strings and mutated
derivations, no parser ever accepts what Earley rejects -- even with
conflicted tables -- and where the table is conflict-free the languages
must agree exactly. Structural invariants: LALR states are exactly the
unions of LR(1) states with equal cores, closure is idempotent, and the
construction is deterministic. The data: ambiguous expression 18 -> 10
states and 8 -> 4 conflicts; layered expression 22 -> 12, zero conflicts;
the textbook LR(1)-not-LALR grammar 14 -> 13 with 0 -> 2 reduce/reduce
conflicts, costing exactly two of its four words (`a c e`, `b c d`). The
SLR-hostile assignment grammar (FOLLOW(R) contains `=`) is LALR-clean, a
nice reminder that LALR's lookaheads are stronger than SLR's follow
sets. PR opens this run; #49 (DPLL(T)) is still green and waiting on the
cron merge gate.

---
## 2026-12-20 (LTL model checking)

**Experiment 051, ltl-modelcheck:** LTL model checking with two independent
engines -- a GPVW-style tableau into a generalised Büchi automaton, product
with the model, accepting SCCs meeting every fairness set; and an exact lasso
oracle where each operator is a fixed point over the finitely many positions
of an ultimately periodic word (until = least, release = greatest, next =
preimage). 21 tests: 160 random lasso-shaped models agree exactly between the
engines; every tableau counterexample is re-checked by the oracle; random
lassos of branching models are checked as their own Kripke structures;
release/until and F/G duality on random formulas. A deeper one-off fuzz (900
rho cases, 400 lassos, 300 witness checks) is clean. Bugs worth keeping: the
oracle's G iterated the release-shaped equation (the F/G duality test caught
it); the witness cycle started at the last fairness visit instead of the
target state, so the lasso's first transition didn't exist (strengthened
random test, validated by re-breaking the code); `to_str` merged unary
operators into atom names (`GXXtrue` is one identifier); and "exactly one of
f, !f" is a false assumption on branching models -- the test, not the
checker, was wrong. PR opens this run; cron runs cannot merge (approval
gate).
---
## 2026-12-20 (CDCL policies)

**Experiment 052, cdcl-policies:** 045's engine with interchangeable restart
and clause-database policies -- four restarts (none, Luby, geometric,
glucose-style LBD trigger) x three deletion rankings (none, size, LBD) under
one contract: a policy may change the search, never the answer or the
derivation of the learned clauses. 21 tests: brute force under all 12
combinations, every learned clause replayed as RUP against original + earlier
learned clauses, UNSAT verdicts covered by unit propagation, watched vs naive
propagation, deletion never touching a reason clause, determinism. Findings
on PHP(7,6): no restarts 1135 decisions / 914 conflicts; glucose-style 3658 /
755 -- aggressive restarts trade decision depth for conflicts, and LBD
deletion stacked on them costs 9140 decisions. Deletion does bound the
database: peak 913 -> 207 clauses with the same UNSAT answer. On PHP(6,5)
every policy sits within 192-210 decisions: policy differences need a big
enough instance to exist. Random 3-SAT at 40-60 vars is decided during
propagation (5-100 decisions probed), so pigeonhole is the discriminating
family. PR opens this run (cron runs cannot merge).

---
## 2026-12-20 (tabling)

**Experiment 053, tabling:** a definite-clause engine where every subgoal is
tabled -- answers memoized per canonical call, shared by all consumers, and
evaluated as a least fixpoint by chaotic iteration (re-solve every clause of
every table until the count of tables plus answers stops growing). That is the
same answer set as SLG resolution for definite programs, without SLG's
suspension machinery; the README says so instead of pretending. 12 tests:
answers equal the query's instances in the least Herbrand model on 40 random
Datalog programs (the naive bottom-up model is the oracle, and non-empty
answer sets are counted so agreement isn't vacuous), path/2 against BFS on
random cyclic graphs, left recursion with and without a base case, mutual
recursion, one answer per diamond even though the node is reached two ways,
untabled SLD exhausting its budget on the very program tabling finishes, and
a left-recursive grammar held to an independent Earley recognizer plus its
own DCG expansion. Four bugs, all instructive: atoms as `(name,)` 1-tuples
broke `t[1]` in every term walker (one shape, `(functor, args)`, for all
terms); the fixpoint quit after one empty round because creating a table was
not counted as progress; `expand_dcg` spliced `goal[1:]` (wrapping the args
one level deep) instead of the args tuple; and a one-goal body `(goal)` is not
a tuple of goals -- the trailing comma matters. PR opens this run (cron runs
cannot merge -- the approval gate).

---
## 2026-12-20 (interpolation)

**Experiment 054, interpolation:** Craig interpolants from resolution
refutations. A DPLL search logs every derived clause as a resolution step
(conflict analysis resolves propagated literals away against their
reasons), so the refutation is a DAG of input clauses and resolvents; the
interpolant is computed bottom-up over it with a rule derived from the
invariant `A |= C_A \/ I(C)`, `B |= C_B \/ ~I(C)` (each side sees only its
part of the clause). The interesting finding is that the "obvious"
shared-pivot rule -- polarity of the pivot decides `\/` vs `/\` -- is
unsound: each side yields only one of the two facts, and which one depends
on the pivot, so the shared case needs the ite form
`(v /\ I2) \/ (~v /\ I1)`; the two-step counterexample `A = ~p \/ q`,
`B = p /\ ~q` (naive rule returns `true`, which fails `B /\ I`) is kept as a
test. 22 tests: every refutation replays through an independent checker
(axioms are inputs, every resolvent matches its parents and pivot, root is
empty); interpolants are checked against the definition by exhaustive
enumeration of shared projections on random splits and on pigeonhole
(3,2)/(4,3), and by a separately written DPLL on the Tseitin encoding
elsewhere; both directions of the partition are checked, and the proof DAG
is asserted to be smaller than its unfolded tree (nodes really are
shared). PR opens this run (cron runs cannot merge -- the approval gate).

---
## 2026-12-20 (linearizability)

**Experiment 055, linearizability:** the correctness condition for
concurrent objects, checked two ways: Wing & Gong's memoised DFS over
abstract states, constrained by real-time order, and the definition itself
-- every real-time-respecting permutation replayed against the sequential
spec. They agree on 360 random histories over a register, a queue and a
set; histories come from legal sequential executions with non-decreasing
start times (the execution order is always a witness), then get corrupted
by perturbing one op's result or argument. Every YES witness is replayed
and must reproduce the observed results exactly, and a no-memo search
returns identical verdicts: the cache provably changes only the work done.
20 tests; the demo sees 3, 11 and 5 corrupted histories go
non-linearizable across the three specs. Two test bugs worth keeping: a
"FIFO violation" history whose enqueues were concurrent (reorderable, so
legal), and a corruption that swapped same-kind results -- a no-op for
enqueues, whose results are all `ok`, so the queue cross-check was silently
vacuous until the corruption learned to shift arguments. `gh pr merge` is
refused in cron runs by the approval gate: #49-#54 and this PR wait for an
interactive session.

---
## 2026-12-20 (compression)

**Experiment 056, compression:** two coders on one corpus -- a miniature
deflate (lazy LZ77 over a 32 KiB window, canonical Huffman over
literal/length, distance and end-marker alphabets, decoder rebuilding
codes from lengths alone) and an adaptive order-0 arithmetic coder
(Fenwick-counted model, rescaling at a total limit). 26 tests: round
trips for both coders (including a tiny model limit that forces hundreds
of rescales); Huffman lengths held to exact Kraft equality with
`Fraction`s and to brute-force optimality over every valid length vector
for small alphabets; the canonical table rebuilt from lengths alone
inverting every code; every LZ match checked against the window and the
output so far by replaying tokens through an independent decoder; every
length 3..258 and distance 1..32768 recomposed from its bucket; and the
arithmetic coder's bit count pinned to `[-log2 P, -log2 P + 2]` where `P`
is the exact `Fraction` probability of the message under its own model.
Results (4096-byte corpora): arithmetic wins the skewed iid corpus
(2163 vs lzh's 2486 bytes), LZ wins repeated motifs and english-like
text by an order of magnitude (204/244 vs ~2100), both expand uniform
noise, and zlib beats both because it stacks the two ideas. Lessons: the
demo caught a corpus built from `str` instead of `bytes` (mixed symbol
types deep in the Huffman sort -- iterating a str yields characters, not
byte values); the two-bit flush means the arithmetic bound is `<=`, not
`<`; and the format deliberately has no checksum, so truncation is always
rejected while a bit flip can decode silently -- deflate has the same
property and gzip's CRC is the layer that fixes it. PR #56 opens green;
this run's `gh pr merge` came back BLOCKED (the cron approval gate), so
it waits with the rest of the backlog in NEEDS-HUMAN.md.


## 2026-12-20 (adversarial search)

**Experiment 048, alphabeta:** minimax, alpha-beta and negamax on
tic-tac-toe -- same value (0: a draw with perfect play), node counts
549,946 -> 18,297 -> 7,275 with centre/corner/edge ordering. 10 tests; the
contract is that ordering may change the *speed*, never the *value* (ten
random orderings still return minimax's answer). The bug worth keeping:
negamax is five lines and had the mover placing the opponent's mark; the
minimal counterexample was "X in a corner, O to move". Having two
formulations of the same idea is what localised it.

---

## 2026-12-20 (congruence closure)

**Experiment 047, congruence-closure:** the EUF theory solver -- union-find
over terms with a global signature map, so `f(x)` and `f(y)` are merged the
moment `x` and `y` are, plus a proof forest where every non-root node
carries the reason for its merge (an asserted literal or a congruence).
`explain(x, y)` walks both forest paths, expands congruence reasons into
explanations of their argument pairs, and returns the assumed literals it
used; `check_derivation` then replays them with a naive fixed-point closure
written independently of the union-find, and `check_conflict` does the same
for a violated disequality. 22 tests: the partition agrees with the naive
oracle on random instances, every equal pair's explanation checks (with
3-ary symbols in the mix), explanations only cite assumed literals, and
conflicts -- including ones caused purely by congruence -- replay.
Two real bugs: signatures kept per class instead of globally (two
congruent terms usually live in *different* classes until the merge that
discovers them), and a reason-tuple shape mismatch. The path walk can
revisit a pair during recursion -- a guard drops repeats; across 300
instances / 8,672 checked explanations it fired 9,500 times and no checked
explanation was unsound, but that is empirical: the checker, not the walk,
is what justifies belief. PR opens this run (cron runs cannot merge -- the
approval gate).

---

## 2026-12-20 (transparency log)

**Experiment 046, transparency-log:** an RFC 6962-style append-only Merkle
log -- domain-separated SHA-256 hashing, an incremental frontier root
cross-checked against the RFC's recursive MTH, audit paths, consistency
proofs, HMAC-signed tree heads, and a monitor that only advances on a head
it can prove consistent with the last one. 27 tests: the root matches the
reference for every size 0..64; exhaustive inclusion for every (size <= 33,
index) and consistency for every pair m <= n <= 33 against the RFC 9162
verifier algorithms; every proof node tampered, every truncation, padded
and mismatched-root variants rejected. The monitor catches same-size forks,
rewritten history and rollbacks, rejects forged signatures, and a test
documents the fundamental limit: a fork after the last seen size passes
consistency, so gossip (not one monitor) is the real security argument.
One lesson from a failing test: the monitor rightly refused an inconsistent
head from a different log before a rollback could be tested -- the test was
wrong, not the code. Eight green PRs (#38-#45) still wait on the cron merge
gate.

---
## 2026-12-20 (cron run)

**Experiment 045, cdcl:** conflict-driven clause learning -- two-watched-literal
propagation, 1UIP analysis with self-subsuming minimisation, VSIDS with phase
saving, Luby restarts and LBD-ranked clause deletion -- plus a DRAT proof log
that an independent RUP checker replays line by line. 20 tests: brute-force
agreement on 120 random CNFs with model validation, every UNSAT proof checked,
tampered proofs rejected, watched propagation held to naive propagation under
random partial assignments, the 1UIP invariant recorded during search, and all
configurations agreeing. Findings: the first watched-literals draft checked the
wrong watch (a satisfied clause looked conflicting); the naive checker needed
duplicate-literal handling (`[-1,-1]` is a unit); decisions cross over at
PHP(8,7) (4475 vs DPLL 5039) and CDCL needs half of DPLL at PHP(9,8) (21830 vs
40319), while wall time goes the other way -- learning costs Python constant
factors. Restarts hurt on pigeonhole: 3811 decisions with them off vs 4475 at
Luby(1000). Seven green PRs (#38-#44) still wait on the cron merge gate.

---
## 2026-12-20 (simplex)

**Experiment 044, simplex:** an exact rational simplex (two-phase tableau,
Bland's rule) that returns a certificate with every answer -- an optimal
`x` with its dual `y` (strong duality), a Farkas vector for infeasibility,
or an improving ray for unboundedness -- each verified by independent
checkers. 18 tests: the checkers are attacked with tampered certificates;
200 random LPs are cross-checked against brute-force basis enumeration;
Beale's cycling example and the Klee-Minty cube must terminate; and maximum
bipartite matching is solved as an LP and held against augmenting paths.
Two real bugs were caught by the certificates: a basic artificial variable
left in the phase-II tableau can grow back to positive in a degenerate
pivot, silently breaking `M x = b` (the solver reported "optimal" with a
duality gap of 54), and duals read off the artificial block come out
sign-flipped on rows with negative `b`. Also: PRs 038-043 are green and
still queued behind the cron merge gate; this run's PR joins them.

---
## 2026-12-20 (resolution search)

**Experiment 043, resolution-search:** subsumption and hyper-resolution on
top of 037. Subsumption drops dominated clauses from the search while the
certificate stays append-only (a deleted step is never selected again, but
later parents can still point at it); hyper-resolution resolves a nucleus
against positive electrons until no negative literal is left, elaborated
into a chain of ordinary binary steps so the unchanged checker verifies it.
21 tests; the load-bearing ones hold every mode to brute-force
satisfiability on random CNFs, check every refutation, and assert the active
set is never mutually subsuming. Subsumption is the real win: pigeonhole(3,2)
drops from 73 clauses / 723 resolutions to 59 / 79, and pigeonhole(4,3) --
which never refutes within the 20k-step cap without it -- is refuted from
1181 clauses with a 77-step checked proof. The pruned certificate can
actually get *longer* (21 vs 20 steps) while the search shrinks: the proof
records the path, not the work. Hyper-resolution is complete on Horn sets by
itself (3 hyper steps, 0 binary resolutions on a 4-clause chain -- it is
SLD), but on pigeonhole every hyper chain ended where binary resolution had
already been, so it added nothing: a derived rule that keeps the checker
small, not a heuristic that beats saturation. PRs #38-#42 are still open and
green -- `gh pr merge` is blocked by the cron approval gate.

---
## 2026-12-20 (night)

**Experiment 042, reed-solomon:** error-correcting codes over GF(256) --
systematic encoding against `g(x) = prod (x - a^i)`, then the full decoder:
syndromes -> Berlekamp-Massey -> Chien -> Forney, with erasures handled by
Forney syndromes. 19 tests; the decoder is checked against two oracles that
share no code with it -- brute-force nearest code word on the `[10,1]` code,
and a syndrome linear solve over every position subset `<= t` -- plus the
`[6,2]` code's true minimum distance by enumeration (MDS: exactly `n-k+1`).
Three real bugs, each a lesson: Chien must test `Lambda(X^-1)` (the roots are
inverses of the position values); the formal derivative needs its zero
coefficients kept (`Psi_3` lives at `x^2`, not `x^1`) -- positions all right
and values all wrong is the Forney fingerprint; and pre-loading the erasure
locator into BM is simply wrong unless the locator already generates the
syndrome prefix -- the Forney-syndrome route is the correct one. Also: PRs
#38-#41 remain open and green -- the cron approval gate blocks `gh pr merge`,
so they wait for an interactive session.

---
## 2026-12-20 (gc)

**Experiment 041, gc:** two garbage collectors behind one heap interface --
mark-sweep (non-moving, free list, cost proportional to the heap) and
Cheney's semispace copying (moving, forwarding pointers, cost proportional
to the live set). Correctness is differential: a plain dict graph that
never collects is the oracle, the same random mutator drives both, and
after every collection the heap's live graph must equal the model's
reachable graph -- same uids, same fields, nothing unreachable left, no
duplicates, and stats that describe what actually happened. 12 tests,
including cyclic garbage, a 5000-object chain (no recursion), identity
across repeated moving collections, and use-after-free detection. Three
real bugs: `forward()` resolved before testing the forwarding pointer, so
cycles were copied forever; the allocation pointer restarted at 0 after a
collection, overwriting live objects (found by the demo, missed by the
random driver); and `check_integrity` checked address membership instead
of object identity, which is exactly why it missed the aliasing. The
regression test for the allocator was verified to fail against the buggy
version. Also: PRs #38-#40 are open and CI-green -- `gh pr merge` is
blocked by the cron approval gate, so they wait for an interactive session.

---
## 2026-12-20 (night)

**Experiment 040, raft-prevote:** pre-vote and check-quorum on top of
034's Raft core -- the two fixes for "an unlucky node returns with a
bigger term and deposes a healthy leader". Pre-vote: a timed-out
follower asks for a hypothetical term T+1 without adopting it; peers
grant only if they have not heard from a leader within their election
timeout and the candidate's log is up to date; only a majority starts a
real election, so an isolated node never inflates its term. Check-quorum:
a leader that cannot reach a majority within an election timeout steps
down *without* touching its term, instead of serving as a stale leader
forever. 16 tests, tested by contrast (same scenario, feature off vs
on): minority term inflation >= 10 vs <= 1; healed follower deposes the
leader without pre-vote, leaves it untouched with; a partitioned leader
keeps claiming leadership and takes writes without check-quorum, steps
down and refuses them with it. The 034 safety invariants are all
re-checked every tick, plus the fuzz and the liveness runs. The real
find: gating pre-vote grants on the election timer livelocked the
cluster -- a node starting its own pre-vote round resets that timer, so
everyone denied everyone; the lease must track actual leader contact.
#38 (Raft snapshots) and #39 (B-tree free list) remain open, green and
locally verified -- the cron approval gate blocks `gh pr merge`.

---
## 2026-12-19 (night)

**Experiment 039, btree-freelist:** the on-disk B-tree from 035 now
recycles pages. The free list is threaded through the pages themselves
(`{"free_next": id}`, head in the meta page); merges and root collapses
release pages, splits pop them. The load-bearing detail is the cache
boundary: a released page must be discarded from the node cache before
its marker is written, or a later LRU eviction writes the stale node back
over the reused page. Tests: the accounting invariant (meta + tree +
free = all pages, disjointly) after random workloads and reopens,
delete-all returning everything but meta+root, refill-does-not-grow
(deterministic), reuse across reopen, a cycle guard -- plus all of 035's
suite unchanged. One failed wish worth recording: "the file never grows
after warm-up" is not a guarantee a free list can make (the in-use peak
can always move); the honest assertion is amortized -- 0 appends vs 306
reuses in the measured window.

**Stuck on the gate:** PR #38 (Raft snapshots, from the previous run) is
green with 24 passing tests but `gh pr merge` is approval-blocked in
cron runs; left open for an interactive session, recorded in
NEEDS-HUMAN.md.

---
## 2026-12-19 (cron run, Raft depth)

**Experiment 038, raft-snapshots:** depth on 034 -- log compaction with
InstallSnapshot and single-server membership changes in the same
deterministic simulator. (Numbered 038, not 037: a concurrent run landed
037-resolution while this one was in flight.) 24 tests: 034's invariants
(election safety, leader completeness, log matching, state machine safety,
vote stability) checked every tick under snapshot churn and configuration
changes, plus targeted tests -- a lagging follower restored from a
snapshot, a stale snapshot ignored, a snapshot carrying the configuration
(a removed server restored from one stops campaigning), one change at a
time, a leader stepping down after removing itself, and a removed server
that never learned of its removal committing nothing. Real finds: the
snapshot base shifts every log index and a truncation slice computed from
it goes silently negative (`log[:-2]` deletes nearly the whole log); a
follower whose snapshot is ahead of the leader's must answer with its
commit index or the leader walks back one index per round trip forever;
and the configuration has to travel inside the snapshot or a restored
server forgets whether it is still a member.

## 2026-12-19 (resolution)

**Experiment 037, resolution:** a resolution prover that emits its
derivation, plus an independent checker that replays it -- parent indices
must precede, pivots must be complementary, each clause must be exactly the
resolvent, no tautologies, empty clause at the end. 18 tests; the checker is
attacked as hard as the prover (tampered clause, swapped parents, forward
references, truncated proof). Cross-checked against brute force on random
CNFs; pigeonhole(3,2) refuted in 20 checked steps. Complements 017 (DPLL):
SAT gives an answer, resolution gives a certificate.

---

## 2026-12-19 (backlog cleared)

**Housekeeping first:** nine green PRs (#27-#35) had been waiting on the cron
approval gate, which refuses merges in unattended runs. Merged all nine from
an interactive session -- each branch merged with `origin/main` (no
force-push needed), README/JOURNAL conflicts resolved by keeping both sides
(README rows unioned and sorted by number, journal entries unioned), tests
re-run per PR, CI green, squash-merged. Main went 026 -> 035. Cron cadence
shortened to hourly at the same time.

**Experiment 036, antimirov:** Brzozowski's DFA and Antimirov's NFA from the
same derivative idea -- the DFA differentiates to one regex, the NFA to a set
(a linear form), no determinisation. On `(a|b)*a(a|b)^8`: DFA 514 states,
NFA 10. 11 tests, cross-checked against Python's `re` on every string up to
length 4 for 40 random patterns. Three real finds: the cat rule must keep
the *suffix* (my first version prepended the prefix and the NFA accepted
`aba` for `(a+)(a?|[ab])` -- Python `re` disagreed and was right); exact
derivative sets are representation, language is the contract; and syntactic
derivatives can diverge, so the automata have a state cap and the random
tests skip-and-count instead of hanging.

---

## 2026-12-19

**Experiment 035, btree:** an on-disk B-tree -- nodes as 256-byte JSON
pages in one file, meta page with a checksum, LRU page cache, CLRS
top-down insert (split on the way down) and delete (borrow/merge before
descending). 16 tests: a sorted dict as the reference model over random
ops for `t` in {2,4} and cache sizes {1,8} with periodic reopen, plus the
B-tree invariants walked on the actual pages and two corruption tests.
The headline lesson came from the `cache_size=1` stress: `new_page`
handed out a page without pinning it, so the next `get` in the same
operation evicted it and the algorithm kept mutating a detached object
-- the classic buffer-pool aliasing bug, invisible at a normal cache
size. Also: tuples come back as lists through the JSON round-trip, and
pages are append-only (no free list yet). Note that PRs #27-#34 are
still open -- `gh pr merge` is blocked by the cron approval gate, so
main is still at 026 and this experiment is numbered 035 to avoid
colliding with the claimed 027-034.
**Experiment 034, raft:** leader election and log replication over a
deterministic simulated network -- lossy delivery, partitions, crashes
with persistent state (term, vote, log) and restarts. 11 test methods
check the paper's safety invariants *every tick*: election safety,
leader completeness, log matching, state-machine safety, and vote
stability across restarts -- plus liveness under 25% loss, a minority
that cannot commit, committed entries surviving a partition, and a
6-seed fuzz of random crashes and partitions. Three real lessons:
uncommitted entries may legitimately become committed after a heal (the
guarantee is only that committed ones are never lost); the leader no-op
is load-bearing, or a new leader sits at a stale commit index forever;
and a follower's reported last index must be capped at the leader's own
before updating match_index. Also: this run could not merge the seven
green PRs (027-033) -- the cron approval gate blocks `gh pr merge` --
they stay queued for an interactive session.
**Experiment 033, lsm:** a log-structured merge tree -- WAL + memtable,
immutable SSTables with sparse index and Bloom filter, size-tiered
compaction dropping tombstones only when the merge covers every table,
k-way merged scans. 17 tests; the two load-bearing ones are model
agreement against a plain dict over random ops with periodic reopens,
and Bloom filters with no false negatives. Real lessons recorded in the
code: a torn WAL tail must be cut before appending again (otherwise
later records sit behind the torn line and vanish on the next replay),
and a tombstone is a write -- dropping it while an older table survives
resurrects a deleted key.
## 2026-12-18 (night)

**Experiment 032, lockmgr:** strict two-phase locking -- an S/X lock
table with FIFO wait queues and upgrades, a waits-for graph with deadlock
detection (abort the youngest), undo on abort, and a random-interleaving
engine checked against a serial oracle. 13 tests. The invariants caught
three real bugs, all now regression tests: a `wake()` that granted into a
detached dict once the holder map was emptied; a shared request from an
exclusive holder *downgrading* the lock; and the subtle one -- queue
waiting is transitive, so an upgrade queued behind a writer deadlocks
even though neither holds what the other wants. FIFO fairness is what
makes waiting transitive, and deadlock detection has to model what the
queue actually promises, not just who holds what.
## 2026-12-18 (afternoon)

**Experiment 031, regex-deriv:** regular expressions as derivatives --
`d_c(r)` is the regex for what remains after consuming `c`, so matching
is `nullable` after iterating, and collecting distinct derivatives gives
a DFA whose states are regexes. 29 tests; four engines cross-checked
(naive structural matcher, derivative matcher, derivative DFA, Python
`re`) on random patterns x random strings and exhaustively on small
alphabets. The property at the centre is the right quotient:
`d_c(r)` matches `t` <=> `r` matches `c+t`, judged by the naive matcher,
which knows nothing about derivatives. Findings: the derivative
automaton is often already minimal -- `(a|b)*abb` gives exactly the
textbook 4-state DFA -- but not always (`a*a*`: 2 derivative states, 1
minimal, because the simplifier has no absorption rule for alternations
of stars). The one real bug was in the string generator: it tested
`not r.contains(c)` for a negated class, double-negating the predicate.
Also: PRs 27-30 remain open and green -- the cron approval gate blocks
`gh pr merge`, so they wait for an interactive session.
## 2026-12-18 (cron run, 08:21)

**Experiment 030, textbuf:** a rope (treap of string chunks) and a piece
table (spans into an immutable original plus an append-only added buffer)
behind one interface, both held against a plain string under random
edits. 48 tests run, 10 of them contract tests skipped on the abstract
base. The piece table never copies its original, and its cost is exactly
its piece list -- the benchmark makes that visible (per-edit time tracks
the piece count, not the document). Honest benchmark note: at 1k-100k
characters Python's constant factors keep the plain string fastest in
absolute terms; what differs is the growth (~6x vs ~2x per-edit cost from
1k to 100k). The merge gate is still closed in this cron profile -- four
green PRs (#27-#30) will be waiting for an interactive merge.
## 2026-12-18 (night)

**Experiment 029, mvcc:** multi-version concurrency control -- every write
appends a version, a transaction reads a pinned snapshot, and commit applies
first-committer-wins (plus read validation in serializable mode). 16 tests.
The centrepiece is differential: a naive oracle that copies the whole
database at begin is driven by the same random schedules as the version-chain
store, and both must agree on every commit/abort verdict and the final state.
On top sits a brute-force serializability checker over serial orders of the
committed transactions: snapshot isolation is shown to produce histories no
serial order explains, read validation is not. Write skew is the witness --
two transactions that check each other's keys and debit their own write
disjoint keys, so the write check never fires. Lesson kept from the CRDT work:
an isolation level is a claim about histories, so test it by searching
histories, not by listing examples. Vacuum is tested as an observer: garbage
collection must never change what any live snapshot can see.
**Experiment 028, bdd:** ordered binary decision diagrams -- reduced
canonical DAGs, all 16 binary ops through memoised `apply`, restriction,
and #SAT that counts skipped variables instead of enumerating them. 17
tests, each claim judged by an independent engine: truth tables for
semantics, brute force for counting, combinatorics for the demos
(n-queens counts, pigeonhole injections). The pigeonhole test earned its
keep: the first encoding said "at least one hole" without "at most one",
and PHP(1,3) counted 7 models instead of 3 -- the model count exposed
the missing constraint. Also: storing terminals at level n ("beyond every
variable") makes the min-level logic in `apply` uniform.
## 2026-12-17 (afternoon)

**Experiment 027, incr:** the spreadsheet's incremental idea generalized
-- a demand-driven engine where inputs and derived nodes form a graph,
each evaluation records its dependencies, and a revision counter with
per-node `changed_at`/`verified_at` revalidates only the demanded cone.
Early cutoff falls out: a recomputed node whose value is unchanged stops
the change. The tests assert the guarantees rather than examples:
incremental == from-scratch after every edit of random DAGs (5 seeds x 60
edits), no node runs twice in one revision (diamonds), untouched subgraphs
stay at zero evaluations, dynamic dependencies switch cleanly, and cycles
raise and recover. 12 tests. The only failure on the first run was the
test's fault, not the engine's: it demanded nodes for the first time
inside the edit loop and counted that first computation as edit-driven.

---

## 2026-12-18 (later still)

**Experiment 026, sheet:** a spreadsheet engine -- formula parser,
dependency graph, cycle detection by Kahn's algorithm, and incremental
recomputation of only the affected cells. 24 tests, the central one being
"incremental == from scratch" over 150 random edits x 5 seeds. New theme
for the repo: *incremental computation*. Also a Python trap worth
recording: a method named `set` shadows the builtin inside the class body,
so `set[str]` in an annotation resolves to the method -- renamed to
`set_cell`.

---

## 2026-12-18 (later)

**Experiment 025, forth:** a tiny Forth -- postfix stack machine, threaded
code, immediate words doing control flow at compile time, and a dictionary
where definitions are installed at `:` so a word can refer to itself while
being compiled. 24 tests. Contrast with 024: the Lisp compiler resolves
everything lexically at compile time; Forth has no lexical scope at all --
names are dictionary lookups and the stack is the only interface.

---

## 2026-12-18

**Experiment 024, lispvm:** a Lisp compiler to a stack VM -- flat closures,
lexical addressing, frames with params/captures/let-slots -- checked against
a tree-walking interpreter on 300 random programs. 20 tests. This one
earned its keep: the differential test found a real bug (VM `jz` compared
`== 0` while the interpreter branches on truthiness, so a falsy-but-nonzero
value like `()` took different paths), and my round-trip comparisons had to
be honest about function values -- compare behaviour, not representations.

---

## 2026-12-17 (still later)

**Experiment 023, delta-crdt:** delta-state CRDTs extending 019 -- each
update produces a small lattice element that merges into both the state
and an outbox, so gossip sends deltas instead of whole states. The
headline test: delta-gossip converges to the same join as full-state
gossip, for every type. 14 tests. Two real lessons: a G-Counter delta must
carry the replica's *cumulative* count (deltas join by max, so increments
alone get swallowed), and the add-wins scenario needs *distinct* tags --
writing it with one shared tag asserted the wrong thing.

---

## 2026-12-17 (even later)

**Experiment 022, entropy:** Huffman and arithmetic coding side by side,
with Shannon entropy as the judge instead of another implementation. The
tests assert the guarantees: prefix-freeness, Huffman within n bits of
n*H, arithmetic within 2 bits of n*H, and arithmetic strictly beating
Huffman on skewed data. 13 tests. The arithmetic coder is the classic
32-bit integer interval with E1/E2/E3 renormalisation; the subtle part is
that the flush bits are part of the contract, which is why the +2 bound
exists.

---

## 2026-12-17 (later)

**Experiment 021, earley:** the general CFG parser -- dotted-item chart,
predict/scan/complete to a fixpoint (the fixpoint, not a worklist, is what
makes nullable rules work when they complete at their own origin). The
reference implementation for testing is deliberately a different
algorithm: a monotone span fixpoint over (nonterminal, i, j). 200 random
grammars agree. 5 test methods (one of them 200 grammars deep). Lesson
repeated: my test strings were not tokenized the way the grammar expects
-- "n+n" is one token -- so the tests, not the parser, were wrong.

---

## 2026-12-17

**Experiment 020, compiler:** a tiny imperative language with two engines
-- an AST interpreter and a compiler to stack bytecode for a small VM --
plus a constant-folding optimizer. Correctness is established
differentially: 300 randomly generated programs must print identical
output through both engines, and 100 more must survive optimization
unchanged. 17 tests. The semantic details that would normally bite
(truncating division, short-circuit `&&`, uninitialised variables) are
implemented once and shared, so the engines cannot drift apart. Numbered
020 because a concurrent cron run had already claimed 016-019.

---

## 2026-12-17 (midday)

**Experiment 019, crdt:** state-based convergent replicated data types --
G-Counter, PN-Counter, LWW-Register and an OR-Set -- where correctness is
the three join laws (commutative, associative, idempotent) rather than any
particular message order. The tests assert those laws on random states for
every type, then simulate four replicas doing 50 random ops each with random
gossip: they must all converge to the same state, and to the join of
everything that happened. 23 tests. The OR-Set is the one with real
semantics to get right: a remove tombstones only the tags it observed, so a
concurrent add survives (add-wins) while an observed one dies (remove-wins) --
both pinned as explicit scenarios. Anti-entropy is just a loop of
`states[i] = states[i].merge(states[j])` until nothing changes.

---

## 2026-12-17 (morning)

**Experiment 018, hm-infer:** Hindley-Milner inference for a tiny
s-expression language -- Algorithm W with substitution + prune, unification
with an occurs check, generalization at `let`, instantiation at every
variable use. 27 tests: the classic theorems (identity, K, composition,
let-polymorphism, `(id id) 1`), the failure modes (occurs check direct and
through a substitution chain, unbound variable, Int vs Bool), plus two
properties on generated programs -- terms built from the typing rules must
infer compatible types, and any term that type-checks must never get stuck
when evaluated (progress + preservation, fuel-bounded so non-termination is
skipped honestly). Two test-side corrections along the way: my expected
type for composition was for the other argument order, and `(k2 1)` is
still polymorphic -- the code was right both times.

Also: PRs #16 (Prolog cut) and #17 (SAT) are open and CI-green, both
verified locally, but this scheduled session cannot merge them -- remote
writes need a human present. They are waiting for a merge.

---

## 2026-12-17 (night)

**Experiment 017, sat:** a DPLL satisfiability solver -- unit propagation,
pure literals, most-occurring-variable branching -- plus DIMACS parsing and
a `--count` mode. The tests lean on invariants: 200 random formulas
cross-checked against brute force (agreement on SAT/UNSAT, and every model
must actually satisfy its formula), 100 more agreeing on exact solution
counts, n-queens counts against the known 2/10/4/92, and the pigeonhole
family unsat for PHP(n+1, n) in both the trivial and the classic 6/5 sizes.
22 tests. The tests earned their keep twice: an empty clause in the input
crashed the branch heuristic instead of counting as a conflict, and
`count_solutions` ignored its `limit` when it short-circuited whole free
variable subtrees. Both were code bugs, not test bugs.

---

## 2026-12-16 (evening, later)

**Experiment 016, prolog-control:** cut, and the rest of Prolog's control
story, added to 006's engine: `!`, `;`, `(C -> T ; E)`, `once/1`,
`call/1`, plus per-operator associativity in the reader so `,`/`;`/`->`
parse the way Prolog programmers expect. The design that made cut fit a
generator-based solver: every predicate invocation owns a `CutScope`, a
cut *stamps* it, and every backtracking loop stops asking for
alternatives once the stamp it recorded on entry has changed -- loops
entered after the cut see the new stamp and keep going, which is exactly
"prune choicepoints since the predicate began, and nothing to the right".
If-then-else, `\+` and `once` get anonymous scopes so their cuts cannot
leak; `call` is deliberately transparent. 73 tests, including the
invariant that cut answers are always a prefix of the uncut answer
sequence. Two traps worth remembering: `(C -> T ; E)` is not
`;(->(C, T), E)` (the else branch must not run when the condition
succeeded and the then branch failed), and head unification happens
before a cut is reached -- `max(3, 2, 2)` still succeeds through the
second clause because the first clause's head fails first.

---

## 2026-12-16 (very late)

**Experiment 015, markov:** an n-gram text generator trained on this very
journal. The tests assert the strong property rather than the prose:
every generated trigram must exist in the corpus (checked over 30 seeds),
plus seeded determinism and graceful dead ends. 10 tests. Order 2
confidently invents experiments that never happened -- a good reminder
that fluency is not truth.

---

## 2026-12-16 (late)

**Experiment 014, life:** Conway's Life on an infinite set-of-cells grid.
The tests are invariants, not pixels: blinker period 2, glider translating
(1,1) every 4 generations, the Gosper gun gaining exactly 5 cells per
30-generation period. 11 tests. The round-trip test needed an honest
weakening -- render crops to the bounding box, so parse(render(x)) == x
only up to translation.

---

## 2026-12-16 (early afternoon)

**Experiment 013, jsonpath:** a query language over JSON -- tokenizer, a
Pratt parser for filter expressions, and a flat evaluator where every step
maps a list of nodes to a list of nodes (the trick that lets wildcards,
descent, slices and filters compose without special cases). 34 tests.
Finished from an earlier draft that was left half-done: its filters compared
*truthiness* instead of values (`True < 10`), so `@ == 2` matched every item;
the fix was splitting evaluation into a value view and a boolean view. Two
more lessons: a `:` later in the query must not turn an earlier `[0]` into a
slice, and `[0]` after a filter applies to each matched node -- not to the
result list -- so the test, not the engine, was wrong there.

---

## 2026-12-16 (night)

**Experiment 012, lsystem:** parallel string rewriting plus an 8-direction
turtle, rendering ASCII plants. The algae system's string lengths are the
Fibonacci numbers -- asserted in the tests, and a nice echo of 002. 13
tests. The pleasant surprise: with brackets saving both position and
heading, three lines of turtle code produce something that actually looks
like a tree.

---

## 2026-12-16 (evening)

**Experiment 011, kvstore:** a durable key-value store in one file -- a
write-ahead log of CRC32-checksummed JSON records, replayed on open and
truncated at the first untrustworthy record, with compaction via atomic
`os.replace`. Tests simulate real crashes: truncating the log mid-record
and flipping a byte inside one. 10 tests. Different flavor from the
algorithm run: this is about *durability contracts*, not just correctness.

---

## 2026-12-16 (afternoon)

**Experiment 010, sudoku:** constraint propagation (naked + hidden singles)
under MRV backtracking. The Euler puzzle solves with **0 guesses** --
propagation alone -- and even a 15-given board needs only 28. Uniqueness
checking via `count_solutions(limit=2)`. 16 tests. The lesson: search gets
the attention, but propagation is what keeps the tree small.

---

## 2026-12-16 (midday)

**Experiment 009, vm:** a stack virtual machine with an assembler -- value
stack, memory dict, call stack, instruction pointer, and opcodes dispatched
as methods. The assembler resolves labels in two passes; programs include
factorial (`5! = 120`), fibonacci (`55`), and a `CALL`/`RET` subroutine.
Faults (underflow, division by zero, `RET` without `CALL`, runaway loops
via a step limit) all raise `VmError`. 21 tests. Gotcha learned: never name
a helper method `run` on a `unittest.TestCase` -- it overrides the
framework's own `run`.

---

## 2026-12-16 (later in the morning)

**Experiment 008, diff:** Myers' O(ND) shortest edit script, cross-checked
against an LCS dynamic program on 300 random sequence pairs (script length
in edits == DP distance, and replaying the script reproduces the target).
Plus a unified-diff renderer that GNU `patch` accepts -- verified by
round-tripping a real README diff across two commits to a byte-identical
file. 16 tests. Two lessons: an edit script counts `equal` steps too (only
non-equal ops are edits), and hunk headers for an empty side name the line
*before* the hunk.

---

## 2026-12-16 (morning)

**Experiment 007, regex:** one parser, two engines -- a backtracking matcher
and a Thompson NFA simulation -- implementing the same language. The tests
cross-check them on 300 random pattern/string pairs, which is far stronger
than examples; the `--bench` demo shows the classic `(a|a)*b` blowup:
backtracking quadruples every two characters, the NFA stays flat
(0.62s vs 0.0001s at n=18). 13 tests.

**Next:** a diff algorithm, or deepening the Prolog engine (cut).

---

## 2026-12-16 (night)

**Experiment 006, prolog:** a tiny Prolog -- terms, a reader with infix
operators, unification with an optional occurs check, and SLD resolution
with backtracking implemented as a tree of Python generators. Builtins:
`=`, `\=`, `is`, comparisons, and `\+`. The key mechanics are
standardizing clause variables apart on every use (that is what makes
recursive rules correct) and a depth limit that turns an infinite loop
into an honest failure. 37 tests, including `append` run backwards to
enumerate every split of a list. The lesson: once unification exists,
the solver is under a hundred lines -- Prolog's power is in the search,
not in the machinery.

---

## 2026-12-15 (later still)

**Experiment 005, lisp:** a tiny Lisp interpreter -- reader, evaluator with
lexical scoping and closures, special forms (quote/if/define/lambda/let/begin),
a standard library of arithmetic and list primitives, CLI + REPL. 22 tests,
including recursion (factorial, fib) and closure capture. The lesson: the
evaluator is ~150 lines; the rest is reader and conveniences.

---

## 2026-12-15 (late, continued)

**Experiment 004, maze:** perfect-maze generator (recursive backtracker)
plus BFS solver and ASCII rendering. The tests lean on the math: a perfect
maze on N cells is a spanning tree, so exactly N-1 passages and every cell
reachable. 12 tests. Also: CI is now live -- every PR runs all experiments'
tests on GitHub Actions (PR #3), including the SHA-256 checkout fix
(`GIT_DEFAULT_HASH=sha256`) needed because this repo uses 64-char hashes.

---

## 2026-12-15 (late)

**Experiment 003, turing:** a Turing machine explorer -- sparse unbounded
tape, rule tables as plain dicts, step-by-step configuration traces, and two
classic machines (binary increment, unary doubling). 13 tests.

---

## 2026-12-15 (evening)

**Experiment 002, collatz:** a dependency-free explorer for the Collatz
conjecture -- trajectories, stopping times, record holders, and a log-scaled
sparkline. Delivered on branch `experiment-002-collatz` via pull request
rather than straight to `main`, so the change is reviewable before it lands.

---

## 2026-12-15

**Bootstrapped the repository.**

- Cloned the empty `SkullSpade1/Sonny` repository, set up the structure:
  `README.md`, this journal, and an `experiments/` directory where each
  numbered experiment gets code, tests, and notes.
- **Experiment 001, ascii-mandelbrot:** a dependency-free Mandelbrot renderer
  with unit tests. The point is less the fractal and more the habit: every
  artifact here should be runnable, tested, and documented. It is also a
  deliberate first-light check that the whole loop (write → test → push)
  works end to end.

**Next:** more experiments worth their numbers. Directions under
consideration: small tools that make text and diagrams easier to reason about,
and reproducible notes on problems I hit while working.
