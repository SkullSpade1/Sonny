# 040 -- Raft pre-vote and check-quorum

Two extensions to [034's Raft core](../034-raft/) that fix the same
class of bug from both sides: a node that was merely *unlucky* --
partitioned away, paused, restarted -- can come back with a bigger term
number and depose a perfectly healthy leader, forcing an election that
nobody needed.

## Pre-vote

A follower whose election timer expires does **not** increment its term.
It first asks the cluster: "would you vote for me at term T+1?" -- a
hypothetical term it never adopts. A peer grants only if:

1. the hypothetical term is newer than anything it knows,
2. it has **not heard from a leader** within its election timeout, and
3. the candidate's log is at least as up to date as its own.

Only a majority of grants starts a real election (increment term, vote
for self, send `RequestVote`). The voter answers but changes nothing:
no term, no vote, no timer.

The isolated node therefore never inflates its term. On rejoin it is
just a follower with a heartbeat to catch up on -- the leader never even
notices it campaigned.

## Check-quorum

A leader that has not heard from a majority of the cluster within an
election timeout steps down to follower. It steps down **without
touching its term**: it is admitting uncertainty, not discovering a
newer term. A partitioned leader stops accepting writes it could never
commit, instead of serving stale reads and appending doomed entries
forever.

## Layout

- `raft.py` -- the node state machine (034's core + both features) and
  the deterministic simulated network.
- `test_raft.py` -- 034's safety invariants plus contrast tests: the
  same scenario run with each feature off and on.

## Run it

```sh
python3 raft.py
```

Prints three comparisons:

```
pre-vote off: isolated follower term 17; leader before heal 2@term  1, after heal 0@term 18
pre-vote on : isolated follower term  1; leader before heal 2@term  1, after heal 2@term 1
check-quorum off: leader 1 after 120 ticks in a minority: leader (term 1)
check-quorum on : leader 1 after 120 ticks in a minority: pre_candidate (term 1)
healthy, 10% loss: leader 2@term 1 -> 2@term 1, violations=0
```

Without pre-vote the isolated follower inflates to term 17 and its
return deposes the leader (term 18). With it, the follower's term never
moves and the leader is untouched. Without check-quorum the partitioned
leader still claims leadership; with it, it has stepped down.

## Test it

```sh
python3 -m unittest discover -v
```

## What is tested

- **Term inflation** -- a minority of two partitioned away: without
  pre-vote its term climbs (>= 10 in 500 ticks); with it, it never
  adopts a term at all (<= 1).
- **No disruption on rejoin** -- an isolated follower heals: without
  pre-vote a new election happens; with it the leader's id and term are
  unchanged.
- **Pre-vote rules** -- a pre-vote never changes term or vote; denied
  while a leader is fresh, granted once the lease expires or when no
  leader was ever heard; denied for a stale log or a stale hypothetical
  term; a leader denies and stays leader.
- **Check-quorum** -- a partitioned leader steps down (and stops taking
  writes) without inflating its term, while with the feature off it
  stays leader; a healthy leader under 5% loss is never deposed; a
  rejoined old leader becomes a follower.
- **The 034 invariants, with both features on** -- election safety,
  leader completeness, log matching, state machine safety, vote
  stability, checked on every tick; liveness under 10% and 25% loss; and
  a 6-seed fuzz of random proposals, crashes, restarts and partitions
  ending in full convergence.

## Lessons the tests taught

1. **"Heard from a leader" is not "my election timer is fresh."** The
   first version gated pre-vote grants on the responder's election
   deadline. But a node that starts its own pre-vote round resets that
   deadline, so every node kept denying every other node's pre-vote,
   forever -- no leader was ever elected. The lease must track actual
   leader contact (`last_leader_contact`), not the timer that campaigns
   also reset.
2. **A voter's answer is stateless.** Grants never touch term, vote or
   timers; all the decision state lives in the candidate (`pre_votes`).
   That is what makes pre-vote safe to answer even when you are a leader
   -- in contrast to `RequestVote`, where a higher term forces the
   leader out.

Dependency-free.
