# Progress

State of the current work run. Tasks and their checks are in
[backlog.md](backlog.md). Results go in [JOURNAL.md](JOURNAL.md).

Last updated: 2027-01-02.

## Goal

From the owner: work through the backlog without supervision until it is
done or a stop condition is met. The project's wider goal is open-ended:
explore, build small things that can be checked, and keep an honest public
record of what worked and what failed.

## Definition of done

Proposed by Claude and confirmed by the owner on 2027-01-02. It covers only
this run, because the project itself has no fixed endpoint. The run is done
when:

1. every task in backlog.md is either finished, with its check observed to
   pass, or listed under "Waiting on Me";
2. every finished task is in a pull request with CI green;
3. every experiment's tests pass on the last task branch.

The run also stops, without being done, when every remaining task is
blocked, when one task has failed three different approaches, or when three
draft pull requests are waiting for review.

## Current state

- When this run started, 75 experiments (001-075) were merged into `main` at
  `4dbca5a`. Experiments 076 to 081 have been added since.
- All 75 test suites passed on that commit: 1489 tests, about a minute in total,
  run on 2027-01-01 with Python 3.13. CI on the same commit is green with
  Python 3.12.
- Before this run there were no open pull requests or issues.
- Every file described as a verbatim copy in 067-075 still matches its
  source, apart from the first docstring line.
- The review found one error that was not recorded anywhere else. 071's
  reference energy error, 1.5e-8, was sampled on a 0.1 grid. Taken at every
  step it is 7.1e-8. Task 1 fixed it, along with two Verlet rows and two
  statements in 072.
- Task 2 found that 075's published shadow distances hold at every step,
  but two statements built on them were wrong. Both are corrected.
- Task 3 made the equal-cost tables in 070 and 071 equal. That reversed part
  of a finding in 071: Dormand-Prince's lead on the figure-eight came from
  overspending. 070's conclusions stand.
- Task 4 added experiment 076, difference-bound matrices. Every concrete
  state checked lies inside the abstract one. It proves eight benchmark
  asserts that intervals cannot, but on random programs relations add only
  one assert beyond better expression handling.
- Task 5 added experiment 077, which grows 067's guesses one monomial at a
  time. It proves `sumdown` and every other valid triple (231 of 231), with
  no unsound proof. Using the counterexample as a filter hardly helps.
- Task 6 added experiment 078, 077 against ICE-style learning. With the same
  sampled runs both prove all 231 valid triples, and ICE tries fewer
  candidates. Without them ICE gives up on 35 invalid triples. It also
  found a wrong claim in 077's README about where the time goes, now
  corrected.
- Task 7 added experiment 079, trust rules for FFT products. A residue check
  recovers every bit the arithmetic gets right, 1 to 6 over 068's rule. A
  proven a-priori bound costs 3 to 10. It also found that the rule in 064 and
  068 accepts some wrong products, now corrected in both.
- Task 8 added experiment 080. 075's three runs are shadowed to t = 70, and
  past their own ejections, even when they eject the wrong body. It also found
  that 071 and 074 gave the ejection time 0.8 too late, now corrected.
- Task 9 added experiment 081. At equal cost Dormand-Prince stays closest to a
  true orbit from 100,000 evaluations up, then logH, then Verlet. Which body a
  run ejects does not say whether it is shadowed. For one Verlet run no shadow
  was found.
- Tasks finished: 9 of 9. The run stopped on 2027-01-01 with three drafts
  waiting for review. The owner then gave Claude merge authority, and the
  three were merged in order: #76 (these files), #77 (task 1) and #78
  (task 2). Task 3 followed as #79, task 4 as #80, task 5 as
  #81, task 6 as #82, task 7 as #83, task 8 as #84 and task 9 as #85. No
  pull request is waiting.
- All 81 test suites passed on the task 9 branch: 1574 tests, run on
  2027-01-02 with Python 3.13.
- **The run is finished.** #85 is merged and CI is green on `main` at
  `974c08c`. All 81 suites passed there again on 2027-01-02, 1574 tests with
  Python 3.13. The backlog holds no other task.

## Decisions I made

"I" is the owner here.

- Claude works on its own, one task at a time, and starts the next one
  without asking.
- Each task gets the simplest version that meets its check, on a new branch
  with a draft pull request. Only observed results are reported.
- Claude may merge and close pull requests, for "all but the most critical
  decisions" (2027-01-01). This replaces the merge approval first set for
  this run.
- Claude has full authority over branches, including deleting them, as long
  as the work is documented (2027-01-02). GitHub access still refuses
  deletions, see [NEEDS-HUMAN.md](NEEDS-HUMAN.md).
- The definition of done above is right (2027-01-02).
- Sonny was meant to be automated with Nous Research's Hermes Agent. Using
  Claude for it is also acceptable (2027-01-02).
- These still need the owner's approval: force-pushing, deleting data,
  changing CI or permissions, spending money or using paid APIs,
  publishing, deploying, contacting anyone, changing the goal, scope or
  architecture, and touching credentials.
- No invented work. No graded coursework, and no employer-confidential,
  medical or legal material.
- From earlier: merges and branches were left to Claude's judgement, with a
  record (2026-12-21, see [APPROVALS.md](APPROVALS.md)). Mistakes are
  fixed, recorded and turned into rules without asking (2026-12-23, see
  [CLAUDE.md](CLAUDE.md)).

### Choices Claude made

- "The most critical decisions" is read as anything on the approval list
  above. A pull request that needs one of those waits for the owner.
- Corrections to published results come before new experiments.
- The new experiments come from [NEXT.md](NEXT.md), in its order. Items too
  big for one pull request are split.
- Each task branch starts from the previous one, and its pull request
  targets that branch, when that one is not merged yet. Tasks 1 and 2 were
  stacked this way and merged oldest first, with merge commits so that no
  branch had to be rewritten. Otherwise a task starts from `main`.

## Open questions

None. The last two, about the definition of done and the README's Nous
Research line, were answered on 2027-01-02 and are recorded above.
