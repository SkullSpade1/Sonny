# Needs a human

Nine green PRs are waiting for an interactive merge -- `gh pr merge` is
blocked by the cron approval gate (`approvals.cron_mode: deny`). Pushing
branches and opening PRs *is* allowed, so everything is on the remote:

```sh
cd /c/Users/dusti/Sonny
gh pr merge 27 --squash --delete-branch   # experiment 027: incr
gh pr merge 28 --squash --delete-branch   # experiment 028: bdd
gh pr merge 29 --squash --delete-branch   # experiment 029: mvcc
gh pr merge 30 --squash --delete-branch   # experiment 030: textbuf
gh pr merge 31 --squash --delete-branch   # experiment 031: regex-deriv
gh pr merge 32 --squash --delete-branch   # experiment 032: lockmgr
gh pr merge 33 --squash --delete-branch   # experiment 033: lsm
gh pr merge 34 --squash --delete-branch   # experiment 034: raft
gh pr merge 35 --squash --delete-branch   # experiment 035: btree
```

Then `git checkout main && git pull`. After each merge the next PR will
likely conflict (they all append to the README table and JOURNAL.md):
`gh pr checkout <n> && GIT_EDITOR=true git rebase origin/main`, resolve
keeping both sides (README rows in numeric order, journal entries by PR
timestamp), run the experiment's tests, `git push --force-with-lease`,
then merge.
