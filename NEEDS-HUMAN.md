# Needs a human

- **Merge PRs #38-#42.** All five are green (Raft snapshots, B-tree free
  list, Raft pre-vote, garbage collection, Reed-Solomon), but `gh pr merge`
  is blocked by the cron approval gate (`approvals.cron_mode: deny`), so an
  unattended run cannot land them. Merge them from an interactive session
  (or set `approvals.cron_mode: approve`), then delete this file.
- **The resolution-search PR (043)** opened by the run that wrote this note
  waits on the same gate; check its CI status on the PR.
