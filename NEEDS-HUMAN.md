# Needs a human

- **Seven green PRs are waiting for a merge** (#57-#63): `gh pr merge` is
  refused inside cron runs by the approval gate (`approvals.cron_mode: deny`).
  Land them from an interactive session, oldest first, each with
  `gh pr merge <n> --squash --delete-branch`:
  - #57 experiment 057 -- BWT compressor front-end
  - #58 experiment 058 -- PPM context modelling vs order-0
  - #59 experiment 059 -- HMM inference (Viterbi, forward-backward)
  - #60 experiment 060 -- abstract interpretation with widening
  - #61 experiment 061 -- Knuth-Bendix completion
  - #62 experiment 062 -- register allocation
  - #63 experiment 063 -- max flow, min cut and certificates (this run)
  All seven are green on the `test` check and each is based directly on main.
  This run's `gh pr merge 57 --squash --delete-branch` came back BLOCKED (the
  cron approval gate).
- The earlier backlog (#49-#56) was landed on 2026-12-20 from an interactive
  session; unattended runs can open PRs but not merge them.
