# Needs a human

`gh pr merge` is approval-blocked in cron runs. Three green PRs are waiting:

- **PR #38** -- Raft snapshots + membership (experiment 038). CI green; its
  24 tests pass on the merged tree.
- **PR #39** -- B-tree free list (experiment 039). CI green; 21 tests.
- **PR #40** -- Raft pre-vote + check-quorum (experiment 040). CI green;
  16 tests, demo verified.

Merge them from an interactive session:

```sh
gh pr merge <n> --squash --delete-branch
```

(Each PR carries this file; its NEEDS-HUMAN entry is resolved by merging it.)
