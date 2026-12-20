# Needs a human

- **PR #38** (Raft snapshots + membership, experiment 038) is green --
  CI passed and its 24 tests pass on the merged tree -- but
  `gh pr merge` is approval-blocked in cron runs. Merge it from an
  interactive session:
  `gh pr merge 38 --squash --delete-branch`.
- **This run's PR** (039, B-tree free list): same gate for its merge
  once CI is green.
