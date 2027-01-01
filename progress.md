# Progress

State of the current work run. Tasks and their checks are in
[backlog.md](backlog.md). Results go in [JOURNAL.md](JOURNAL.md).

Last updated: 2027-01-01.

## Goal

From the owner: work through the backlog without supervision until it is
done or a stop condition is met. The project's wider goal is open-ended:
explore, build small things that can be checked, and keep an honest public
record of what worked and what failed.

## Definition of done

*Inferred. The owner has not set one, and the project itself has no fixed
endpoint, so this covers only this run.* The run is done when:

1. every task in backlog.md is either finished, with its check observed to
   pass, or listed under "Waiting on Me";
2. every finished task is in a pull request with CI green;
3. every experiment's tests pass on the last task branch.

The run also stops, without being done, when every remaining task is
blocked, when one task has failed three different approaches, or when three
draft pull requests are waiting for review.

## Current state

- 75 experiments (001-075) are merged into `main` at `4dbca5a`.
- All 75 test suites pass on `main`: 1489 tests, about a minute in total,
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
- Tasks finished: 2 of 9. Draft pull requests waiting for review: 3 (the
  one that adds these files, task 1 and task 2).
- **Stopped** on 2027-01-01, because three draft pull requests are waiting
  for review. The definition of done is not met.
- Next, once the run resumes: task 3, making the equal-cost comparisons in
  070 and 071 equal. It has not been started.

## Decisions I made

"I" is the owner here.

- Claude works on its own, one task at a time, and starts the next one
  without asking.
- Each task gets the simplest version that meets its check, on a new branch
  with a draft pull request. Only observed results are reported.
- These need the owner's approval: merging, force-pushing, deleting data,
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

- The newer approval list wins over the 2026-12-21 merge grant for this
  run, so nothing is merged. APPROVALS.md is unchanged.
- Corrections to published results come before new experiments.
- The new experiments come from [NEXT.md](NEXT.md), in its order. Items too
  big for one pull request are split.
- Each task branch starts from the previous one, and its pull request
  targets that branch. This is because nothing merges during the run and
  every task edits these two files. Merge them oldest first.

## Open questions

1. Is the definition of done above right?
2. Does the new approval list replace the 2026-12-21 merge grant for good,
   or only for this run? If for good, APPROVALS.md needs updating.
3. The root README says Sonny is built on Nous Research's stack. Is that
   still true? Nothing in the repository confirms or contradicts it.
