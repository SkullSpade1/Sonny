# Needs a human

- **Merge PRs #38-#43.** All six are green (Raft snapshots, B-tree free
  list, Raft pre-vote, garbage collection, Reed-Solomon, resolution
  search), but `gh pr merge` is blocked by the cron approval gate
  (`approvals.cron_mode: deny`), so an unattended run cannot land them.
  Merge them from an interactive session (or set
  `approvals.cron_mode: approve`), then delete this file.
- **PR #44** (this run: exact simplex with certificates) is green and waits
  on the same gate.
