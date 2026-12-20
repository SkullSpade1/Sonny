# Needs human

- **PR #38** (experiment 038, Raft snapshots and membership change) is open
  and green, but `gh pr merge` is blocked by the cron approval gate
  (`approvals.cron_mode: deny`). Merge it from an interactive session with
  `gh pr merge 38 --squash --delete-branch`, then drop this file.
