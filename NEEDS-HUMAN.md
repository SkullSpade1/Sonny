# Needs a human

- **Three green PRs are waiting for a merge** (#57-#59): `gh pr merge` is
  refused inside cron runs by the approval gate
  (`approvals.cron_mode: deny`). Land them from an interactive session,
  oldest first, each with `gh pr merge <n> --squash --delete-branch`:
  #57 is experiment 057 (BWT compressor front-end), #58 is 058 (PPM
  context modelling vs order-0) and #59 is 059 (HMM inference). All three
  have passed the `test` check.
- Unattended runs can open PRs but not merge them, so this list keeps
  growing -- check `gh pr list --state open` for the current backlog.
- Earlier backlogs were cleared on 2026-12-20 from an interactive
  session (#38-#48) and later #49-#56.
