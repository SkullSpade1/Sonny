# Needs a human

- Green PRs are waiting on the cron merge gate: **#49** (DPLL(T)),
  **#50** (LALR(1) parser generator), **#51** (LTL model checking).
  `gh pr merge` is refused inside cron runs; land them from an interactive
  session with:

  ```sh
  gh pr merge <n> --squash --delete-branch
  ```

Standing note: unattended runs can open PRs but not merge them.
