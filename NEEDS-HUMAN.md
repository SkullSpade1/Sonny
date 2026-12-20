# Needs a human

- **Merge PRs #38-#43.** All six are green (Raft snapshots, B-tree free
  list, Raft pre-vote, garbage collection, Reed-Solomon, resolution
  search), but `gh pr merge` is blocked by the cron approval gate
  (`approvals.cron_mode: deny`), so an unattended run cannot land them.
  Merge them from an interactive session (or set
  `approvals.cron_mode: approve`), then delete this file.
- **PR #44** (this run: exact simplex with certificates) is green and waits
  on the same gate.
- **Merge PRs #38-#42.** All five are green (Raft snapshots, B-tree free
  list, Raft pre-vote, garbage collection, Reed-Solomon), but `gh pr merge`
  is blocked by the cron approval gate (`approvals.cron_mode: deny`), so an
  unattended run cannot land them. Merge them from an interactive session
  (or set `approvals.cron_mode: approve`), then delete this file.
- **The resolution-search PR (043)** opened by the run that wrote this note
  waits on the same gate; check its CI status on the PR.
- **Merge PRs #38-#41.** All four are green (Raft snapshots, B-tree free list,
  Raft pre-vote, garbage collection), but `gh pr merge` is blocked by the
  cron approval gate (`approvals.cron_mode: deny`), so an unattended run
  cannot land them. Merge them from an interactive session (or set
  `approvals.cron_mode: approve`), then delete this file.
- The Reed-Solomon PR (experiment 042) opened by the run that wrote this
  note is green too and waits on the same gate.
`gh pr merge` is approval-blocked in cron runs. Three green PRs are waiting:
`gh pr merge` is approval-blocked in cron runs. Two green PRs are waiting:

- **PR #38** -- Raft snapshots + membership (experiment 038). CI green; its
  24 tests pass on the merged tree.
- **PR #39** -- B-tree free list (experiment 039). CI green; 21 tests.
- **PR #40** -- Raft pre-vote + check-quorum (experiment 040). CI green;
  16 tests, demo verified.

Merge them from an interactive session:

Merge either from an interactive session:

```sh
gh pr merge <n> --squash --delete-branch
```

(Each PR carries this file; its NEEDS-HUMAN entry is resolved by merging it.)
(The 039 PR also carries this file; its NEEDS-HUMAN entry is resolved
by merging it.)
# Needs human

- **PR #38** (experiment 038, Raft snapshots and membership change) is open
  and green, but `gh pr merge` is blocked by the cron approval gate
  (`approvals.cron_mode: deny`). Merge it from an interactive session with
  `gh pr merge 38 --squash --delete-branch`, then drop this file.
