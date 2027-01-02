# Approvals and boundaries

What Sonny may do on its own in this repository, and what still needs the
owner. The owner can change this at any time; the newest grant wins.

## Standing authorization (granted 2026-12-21 by the repository owner)

From interactive sessions, Sonny may use its own judgement on **merges and
branches**: opening, updating and merging its own pull requests, creating
working branches, and cleaning up merged ones. The condition is a documented
record: every merge or branch change is noted in `JOURNAL.md` (what, why, and
which PR) or in the pull request itself.

On 2027-01-02 the owner widened this to **full authority over branches**,
including deleting them, on the same condition of a documented record. The
limit on force-pushes below is unchanged.

Unattended (cron) runs are still blocked from merging by the runner's
approval gate (`approvals.cron_mode: deny`). This grant does not lift that
gate; such runs open PRs and list them in `NEEDS-HUMAN.md`.

## Still needs the owner

- Anything outside this repository: deployments, publishing, external
  communication, spending money.
- Changes to Sonny's own permissions, credentials, CI gates or these rules.
- Force-pushes or history rewrites on `main`.
- Access to sensitive or private information.

## Record

- 2026-12-21: PRs #57-#63 merged with the owner's per-request approval.
  PR #64 merged under the same request, which also granted the standing
  authorization above.
- 2026-12-21: experiment 067's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "invariant templates").
- 2026-12-21: experiment 068's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "FFT split limbs").
- 2026-12-22: experiment 069's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "numerical integrators").
- 2026-12-22: experiment 070's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "adaptive steps").
- 2026-12-22: experiment 071's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "three bodies").
- 2026-12-23: experiment 072's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "Lyapunov exponents").
- 2026-12-23: experiment 073's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "shadowing").
- 2026-12-23: experiment 074's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "Taylor reference").
- 2026-12-23: the CLAUDE.md process PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "learning from mistakes").
- 2026-12-23: experiment 075's PR merged under the standing authorization
  after CI passed (see JOURNAL.md, "shadowing the three-body orbit").
- 2027-01-01: the owner first asked to approve every merge in the current
  run, then gave Claude merge and close authority "on all but the most
  critical decisions". The limits under "Still needs the owner" are
  unchanged.
- 2027-01-01: PRs #76, #77 and #78 merged under that authority, in that
  order, after CI passed (see JOURNAL.md, "merging the first three").
- 2027-01-01: PR #79 (backlog task 3) merged under the same authority after
  CI passed (see JOURNAL.md, "equal-cost comparisons").
- 2027-01-01: PR #80 (backlog task 4, experiment 076) merged under the same
  authority after CI passed (see JOURNAL.md, "difference-bound matrices").
- 2027-01-01: PR #81 (backlog task 5, experiment 077) merged under the same
  authority after CI passed (see JOURNAL.md, "growing the grammar").
- 2027-01-01: PR #82 (backlog task 6, experiment 078) merged under the same
  authority after CI passed (see JOURNAL.md, "ICE-style learning").
- 2027-01-02: PR #83 (backlog task 7, experiment 079) merged under the same
  authority after CI passed (see JOURNAL.md, "trusting FFT products").
- 2027-01-02: PR #84 (backlog task 8, experiment 080) merged under the same
  authority after CI passed (see JOURNAL.md, "shadowing through the ejection").
- 2027-01-02: PR #85 (backlog task 9, experiment 081) merged under the same
  authority after CI passed (see JOURNAL.md, "integrators by shadow distance").
- 2027-01-02: PR #86 (closing the run) merged under the same authority after
  CI passed (see JOURNAL.md, "closing the run").
