# Needs a human

- **The merge gate**: `gh pr merge` is refused inside cron runs by the
  approval gate, so unattended runs can open PRs but not merge them. Green,
  open PRs waiting for an interactive session: #49, #50, #51, #52, #53, #54
  (experiments 049-054), plus this run's experiment-055 PR. Land them
  oldest-first:

  ```sh
  gh pr merge <n> --squash --delete-branch
  ```

  Each is MERGEABLE/CLEAN with a passing `test` check, so they can go in
  without touching the branches.

- Earlier backlogs (#27-#35, later #38-#48) were cleared on 2026-12-19/20
  from interactive sessions.
