# Needs a human

- **PR #57 (experiment 057, BWT compressor front-end) is green and waiting
  for a merge**: `gh pr merge` is refused inside cron runs by the approval
  gate (`approvals.cron_mode: deny`). Land it from an interactive session:
  `gh pr merge 57 --squash --delete-branch`.
- Earlier backlog (#49-#56) was merged on 2026-12-20; unattended runs can
  open PRs but not merge them.
