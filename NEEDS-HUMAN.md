# Needs a human

- **Two green PRs are waiting for a merge** (#57 BWT compressor
  front-end, #58 PPM context modelling vs order-0): `gh pr merge` is
  refused inside cron runs by the approval gate
  (`approvals.cron_mode: deny`). Land them from an interactive session,
  oldest first, each with `gh pr merge <n> --squash --delete-branch`.
  Both have passed the `test` check. 059's PR will join the queue.
- Earlier backlogs were cleared on 2026-12-20 from an interactive
  session; unattended runs can open PRs but not merge them.
