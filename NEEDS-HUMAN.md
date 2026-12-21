# Needs a human

- **PRs #49, #50, #51** (experiments 049 DPLL(T), 050 LALR, 051 LTL model
  checking) are green and waiting, and this run's PR joins them:
  `gh pr merge` is refused inside cron runs by the approval gate.  Land them
  oldest-first from an interactive session with:

  ```sh
  for n in 49 50 51; do gh pr merge "$n" --squash --delete-branch; done
  ```

- Earlier backlog (#27-#35, later #38-#48) was cleared on 2026-12-19/20 from
  an interactive session; `gh pr merge` is refused inside cron runs by the
  approval gate (`approvals.cron_mode: deny`), so unattended runs can open
  PRs but not merge them.
