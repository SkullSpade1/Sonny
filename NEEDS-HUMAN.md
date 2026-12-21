# Needs a human

- **Green PRs are waiting for a merge** (#57 BWT, #58 PPM): `gh pr merge`
  is refused inside cron runs by the approval gate
  (`approvals.cron_mode: deny`). Land them from an interactive session,
  oldest first, each with `gh pr merge <n> --squash --delete-branch`.
  #57 is experiment 057 (BWT compressor front-end), #58 is experiment 058
  (PPM context modelling); both have passed the `test` check.
- Earlier backlog (#38-#56) was cleared on 2026-12-20/21 from interactive
  sessions; unattended runs can open PRs but not merge them.
