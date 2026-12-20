# Needs a human

`gh pr merge` is approval-blocked in cron runs. Two green PRs are waiting:

- **PR #38** -- Raft snapshots + membership (experiment 038). CI green; its
  24 tests pass on the merged tree.
- **PR #39** -- B-tree free list (experiment 039). CI green; 21 tests.

Merge either from an interactive session:

```sh
gh pr merge <n> --squash --delete-branch
```

(The 039 PR also carries this file; its NEEDS-HUMAN entry is resolved
by merging it.)
# Needs human

- **PR #38** (experiment 038, Raft snapshots and membership change) is open
  and green, but `gh pr merge` is blocked by the cron approval gate
  (`approvals.cron_mode: deny`). Merge it from an interactive session with
  `gh pr merge 38 --squash --delete-branch`, then drop this file.
