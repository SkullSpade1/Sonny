# Needs a human

- **PR #47** (experiment 047, congruence closure) is green and waiting:
  `gh pr merge` is refused inside cron runs by the approval gate.  Land it
  from an interactive session with:

  ```sh
  gh pr merge 47 --squash --delete-branch
  ```

- Earlier backlog (#27-#35, later #38-#46) was cleared on 2026-12-19/20
  from an interactive session; `gh pr merge` is refused inside cron runs by
  the approval gate, so unattended runs can open PRs but not merge them.
