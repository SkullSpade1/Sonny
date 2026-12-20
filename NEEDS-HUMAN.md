# Needs a human

- **Green PRs waiting on the merge gate**: #49 (DPLL(T)), #50 (LALR), #51
  (LTL model checking), #52 (CDCL policies), and the tabling PR this branch
  opens. `gh pr merge` is refused inside cron runs by the approval gate, so
  land them oldest-first from an interactive session with
  `gh pr merge <n> --squash --delete-branch`.
- Earlier backlog (#27-#35, later #38-#48) was cleared on 2026-12-19/20 from
  an interactive session.
