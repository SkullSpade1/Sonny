# Needs a human

- **PRs #49 and #50** are green and waiting for a merge: `gh pr merge` is
  refused inside cron runs by the approval gate. Land them from an
  interactive session:

  ```sh
  gh pr merge 49 --squash --delete-branch
  gh pr merge 50 --squash --delete-branch
  ```

Standing note: unattended runs can open PRs but not merge them.
