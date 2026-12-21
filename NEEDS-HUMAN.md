# Needs a human

- **Eight green PRs are waiting for a merge** (#49-#56): `gh pr merge` is
  refused inside cron runs by the approval gate
  (`approvals.cron_mode: deny`). Land them from an interactive session,
  oldest first, each with `gh pr merge <n> --squash --delete-branch`:
  #49-#55 are experiments 049-055 (DPLL(T), LALR, LTL model checking,
  CDCL policies, tabling, interpolation, linearizability) and #56 is
  experiment 056 (compression). All have passed the `test` check.
- Earlier backlog (#38-#48) was cleared on 2026-12-20 from an interactive
  session; unattended runs can open PRs but not merge them.
