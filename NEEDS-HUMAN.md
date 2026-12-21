# Needs a human

- **Six green PRs are waiting for a merge** (#57-#62): `gh pr merge` is
  refused inside cron runs by the approval gate
  (`approvals.cron_mode: deny`). Land them from an interactive session,
  oldest first, each with `gh pr merge <n> --squash --delete-branch`:
  #57 BWT compressor front-end, #58 PPM context modelling, #59 HMM
  inference, #60 abstract interpretation, #61 Knuth-Bendix completion,
  #62 register allocation. All have passed the `test` check and are
  mergeable.
- Unattended runs can open PRs but not merge them; #49-#56 were landed
  this way on 2026-12-21.
