# Needs a human

- **PR #49** (experiment 049, DPLL(T)) is green and waiting: `gh pr merge` is
  refused inside cron runs by the approval gate. Land it from an interactive
  session with:

  ```sh
  gh pr merge 49 --squash --delete-branch
  ```

Standing note: unattended runs can open PRs but not merge them.
