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

Nothing. All nine tasks are done.

## Waiting on Me

"Me" is the owner. Neither item blocks a task.

- **Answer** the two open questions in [progress.md](progress.md).
- **Delete merged branches** (optional): `experiment-057-bwt`,
  `experiment-058-ppm`, `experiment-059-hmm`, `experiment-060-absint`,
  `experiment-061-knuth-bendix`, `experiment-062-regalloc`,
  `experiment-063-maxflow` and `claude/project-thread-soa6xr`. Their pull
  requests are merged and nothing has been added to them since. An earlier
  session was refused permission to delete branches (see
  [NEEDS-HUMAN.md](NEEDS-HUMAN.md)).

## Done

1. **Finish correcting 071 and 072.** *(inferred)* Finished 2027-01-01.
   071 now takes `max|dE|` and the closest approach at every step: the
   reference is 7.1e-8 rather than 1.5e-8, and Verlet is 1.5e3 rather than
   1.4e3 at h = 1e-3 and 2.3e4 rather than 2.2e4 at h = 1e-4. 072's closest
   encounter and its 1e-11 errors are corrected.
   - **Check passed:** two new tests in 071 fail on the old code and pass on
     the new. Both READMEs have a dated corrections section, with their
     original text unchanged.

2. **Measure 075's shadow distance between segment ends.** *(inferred)*
   Finished 2027-01-01. The largest distance is the same at segment ends
   and at every step: 3.6e-3, 3.4e-4 and 3.7e-5. Two statements in 075's
   README were wrong and are corrected: the range at rtol 1e-8, and the
   claim that the rtol 1e-6 run loses its closest encounter.
   - **Check passed:** the demo prints both for all three tolerances, a
     test confirms that the second is never smaller, and the README has a
     dated corrections section.

3. **Make the equal-cost comparisons equal.** *(inferred)* Finished
   2027-01-01. 071's finding is partly reversed: at 600 evaluations per
   period Dormand-Prince no longer leads on choreography and return, and is
   level with plain Verlet. 070's conclusions stand.
   - **Check passed:** over the full runs 071's Dormand-Prince spends 600 of
     600, and 070's naive adaptive Verlet 999 of 1000 at e = 0.99. Tests hold
     every row within 5% on shorter runs and fail on the old code. Both
     READMEs say what changed.

4. **Difference-bound matrices on 060's language.** *(recorded: NEXT.md)*
   Finished 2027-01-01 as experiment 076. The relational domain proves eight
   benchmark asserts that intervals cannot, and clears one division alarm.
   On 3000 random programs it gains 38 asserts over 060, but 37 of those
   come from better expression handling rather than from relations.
   - **Check passed:** all 23794 concrete states from 060's random programs
     lie inside the abstract ones, with no violations. The README lists the
     asserts, including `x - y == 0` after `x = y`.

5. **Grow 067's guessing grammar when Houdini fails.** *(recorded: NEXT.md)*
   Finished 2027-01-01 as experiment 077. `sumdown` is proved at five
   monomials, and all 231 valid triples are proved against 067's 228.
   Filtering by the counterexample hardly helps.
   - **Check passed:** the README gives the time and number of candidates at
     each size for `sumdown`. Across all eight benchmarks and six seeds the
     referee finds no unsound proof.

6. **Compare that with ICE-style learning.** *(recorded: NEXT.md)* Finished
   2027-01-01 as experiment 078. Given the same sampled runs, both methods
   prove all 231 valid triples and refute all 75 invalid ones. ICE tries 1.0
   million candidates to 077's 2.8 million, and takes 1.6 s to 3.1 s. Without
   sampled runs ICE gives up on 35 invalid triples.
   - **Check passed:** one table in the README gives triples proved, time and
     candidates tried for both methods on the eight benchmarks. The referee
     finds no unsound proof.

7. **Tighter trust rules for FFT convolution.** *(recorded: NEXT.md)*
   Finished 2027-01-02 as experiment 079. The residue check recovers 1 to 6
   bits over 068's rule, which is everything the arithmetic gets right. The
   proven a-priori bound loses 3 to 10. 068's rule itself was found to accept
   wrong products, and 064 and 068 are corrected.
   - **Check passed:** the README gives both gains for each method and length.
     Neither new rule accepted a wrong product. Only the residue check is
     tested on the 880 corrupted ones, because the a-priori bound never sees
     the product.

8. **Shadow 075's runs through the ejection.** *(recorded: 075's limits and
   NEXT.md)* Finished 2027-01-02 as experiment 080. All three runs are
   shadowed to t = 70. None of them ejects a body by then, and neither do
   their shadows. Followed further, each run ejects the same body as its
   shadow, including the two that eject the wrong one. The true ejection is
   first seen at t = 59.76, not 60.6, and 071 and 074 are corrected.
   - **Check passed:** for each tolerance the output gives convergence (yes
     for all three), the shadow distance (8.8e-3, 1.0e-3 and 8.6e-5) and the
     body ejected by the run and by its shadow.

9. **Compare integrators by shadow distance at equal cost.** *(recorded:
   NEXT.md)* Finished 2027-01-02 as experiment 081. Dormand-Prince is closest
   to a true orbit from 100,000 evaluations up, and level with logH at 50,000.
   Verlet is last, and at 50,000 no shadow was found for it past t = 50.
   - **Check passed:** one table in the README gives the cost spent and the
     shadow distance for all three methods. Rows of one budget are within 5%
     of each other, held by a test. The runs that eject the right body are not
     the ones that are shadowed: all four of them are, but so are seven of the
     eight others.
