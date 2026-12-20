# Needs a human

- **Merge PRs #38-#41.** All four are green (Raft snapshots, B-tree free list,
  Raft pre-vote, garbage collection), but `gh pr merge` is blocked by the
  cron approval gate (`approvals.cron_mode: deny`), so an unattended run
  cannot land them. Merge them from an interactive session (or set
  `approvals.cron_mode: approve`), then delete this file.
- The Reed-Solomon PR (experiment 042) opened by the run that wrote this
  note is green too and waits on the same gate.
