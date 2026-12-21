# Needs a human

- **Four green PRs are waiting for a merge** (#57-#60: experiments 057-060 --
  BWT, PPM, HMM, abstract interpretation): `gh pr merge` is refused inside
  cron runs by the approval gate (`approvals.cron_mode: deny`). Land them from
  an interactive session, oldest first, each with
  `gh pr merge <n> --squash --delete-branch`. All have passed the `test` check.
- The 061 PR from this run (Knuth-Bendix completion) is green too and needs
  the same interactive merge.
