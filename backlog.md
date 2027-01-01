# Backlog

In priority order: take the top unblocked task. Each one is meant to fit in
one pull request. Background and decisions are in [progress.md](progress.md).

**Inferred** means the repository shows the gap, but nobody had written it
down as a task. **Recorded** means it was already written down as future
work, in [NEXT.md](NEXT.md) or a README's limits.

Every task also has to pass these:

- `python3 -m unittest discover` passes in each experiment directory it
  touches, and CI is green.
- JOURNAL.md, progress.md and this file are updated. New experiments also
  follow the conventions in [CLAUDE.md](CLAUDE.md).
- If it edits a file that later experiments copied, either the copies are
  updated too or the pull request says why they are not.

A negative result passes a check as long as it is measured and reported.

## To do

### Corrections to published results

1. **Finish correcting 071 and 072.** *(inferred)*
   - 071 takes its reference run's `max|dE|`, and that of its fixed-step
     runs, only on a 0.1 grid. Its dopri5 and logH rows use every step, so
     the column mixes two measures. Measured at every step, the reference
     is 7.1e-8 rather than 1.5e-8, and Verlet at h = 1e-3 is 1.5e3 rather
     than 1.4e3.
   - 072's README still says the closest encounter is "about 0.01 apart".
     074 showed it is at most 4.1e-4. 074 also found 072's errors for its
     1e-11 run about 10% off, and 072 does not mention it.
   - **Check:** a new test in 071 fails on the old code and passes on the
     new, by comparing `max|dE|` with an every-step maximum. Both READMEs
     have a "Later corrections" section with the numbers above, as
     reproduced by the fixed demo, and their original text is unchanged.

2. **Measure 075's shadow distance between segment ends.** *(inferred)*
   - From 075's limits: "Between segment ends the comparison is not made."
     CLAUDE.md says extremes must be taken at every step, so 3.6e-3, 3.4e-4
     and 3.7e-5 may be too small.
   - **Check:** for all three tolerances, the demo prints the distance at
     segment ends and the maximum including points inside segments. A test
     confirms the second is never smaller than the first. 075's README
     records the results under a dated note, whether or not they change.

3. **Make the equal-cost comparisons equal.** *(inferred)*
   - In 071's figure-eight table Dormand-Prince spent 1012 force
     evaluations per period against a budget of 600, which its README calls
     unfair. In 070 at e = 0.99, naive adaptive Verlet spent 834 of 1000.
     CLAUDE.md says to check the cost actually spent.
   - **Check:** both rows are rerun within 5% of budget over the full run,
     a test enforces that on a shorter run, and both READMEs say which
     conclusions changed, if any.

### New experiments

4. **Difference-bound matrices on 060's language.** *(recorded: NEXT.md
   item 1)*
   - **Check:** a new experiment tests that every concrete state from
     060's random programs lies inside the abstract one, with no violations.
     Its README lists which asserts the relational domain proves and
     intervals cannot, including `x - y == 0` after `x = y`.

5. **Grow 067's guessing grammar when Houdini fails.** *(recorded: NEXT.md
   item 2, first half)*
   - **Check:** the new experiment reports whether `sumdown` is proved,
     with the time and number of candidates at each grammar size. Across
     all eight benchmarks, 065's exact referee finds no unsound proof.

6. **Compare that with ICE-style learning.** *(recorded: NEXT.md item 2,
   second half)* Blocked by task 5.
   - **Check:** one table gives triples proved, time and candidates tried
     for both methods on the same eight benchmarks, with no unsound proof.

7. **Tighter trust rules for FFT convolution.** *(recorded: NEXT.md item 3)*
   - **Check:** the new experiment gives the bits recovered over 068's
     rule by the a-priori bound and by the residue check, for each method
     and length in 068's table. Against the exact oracle, no wrong product
     is accepted, including products corrupted on purpose.

8. **Shadow 075's runs through the ejection at t = 60.6.** *(recorded:
   075's limits and NEXT.md item 4)* Blocked by task 2, which settles how
   the distance is measured.
   - **Check:** for each of 075's three tolerances over t = 0..70, the
     output gives converged or not, the shadow distance, and the body
     ejected by the cheap run and by its shadow.

9. **Compare integrators by shadow distance at equal cost.** *(recorded:
   NEXT.md item 4)* Blocked by task 8.
   - **Check:** one table gives the cost actually spent (within 5% of each
     other) and the shadow distance for Dormand-Prince, encounter-adapted
     Verlet and logH, and says whether the runs that eject the right body
     are the ones that are shadowed.

## Waiting on Me

"Me" is the owner. None of these blocks a task above.

- **Review** the draft pull request that adds these two files.
- **Answer** the three open questions in [progress.md](progress.md).
- **Delete merged branches** (optional): `experiment-057-bwt`,
  `experiment-058-ppm`, `experiment-059-hmm`, `experiment-060-absint`,
  `experiment-061-knuth-bendix`, `experiment-062-regalloc`,
  `experiment-063-maxflow` and `claude/project-thread-soa6xr`. Their pull
  requests are merged and nothing has been added to them since. An earlier
  session was refused permission to delete branches (see
  [NEEDS-HUMAN.md](NEEDS-HUMAN.md)).

## Done

Nothing yet.
