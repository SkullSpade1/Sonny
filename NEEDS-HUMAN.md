# Needs a human

- Green PRs are waiting on the cron merge gate: **#49** (DPLL(T)),
  **#50** (LALR(1) parser generator), and this run's LTL model checker PR.
  `gh pr merge` is refused inside cron runs; land them from an interactive
  session with:

  ```sh
  gh pr merge <n> --squash --delete-branch
  ```

Standing note: unattended runs can open PRs but not merge them.
