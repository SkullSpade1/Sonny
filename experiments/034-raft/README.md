# 034 -- Raft core

Leader election and log replication over a deterministic simulated
network with message loss, partitions, crashes and restarts.

Raft is consensus made explicable: a leader is elected by a majority,
every log entry carries the term that created it, and the two rules --
"only vote for a candidate at least as up to date as me" and "only
commit an entry from the current term" -- are what make the log a
single history instead of five stories.

## Layout

- `raft.py` -- the node state machine and the simulator.
- `test_raft.py` -- the safety invariants, checked on every tick.

The node keeps Raft's three tiers of state honestly separated:

| persistent (survives restart) | volatile (reset on restart) |
|---|---|
| `current_term`, `voted_for`, `log` | `state`, `commit_index`, `last_applied`, `applied` |

Restarting a node in the simulator is a real crash test: the vote it
cast in term T must still bind it after it comes back.

## Run it

```sh
python3 raft.py --nodes 5 --loss 0.15 --seed 1 --ticks 600
```

Runs a 5-node cluster with 15% packet loss, proposes a command every 100
ticks, then partitions the leader away with one follower and shows that
the minority commits nothing new. Finally it heals the network and
checks that logs and applied sequences agree everywhere.

## Test it

```sh
python3 -m unittest discover -v
```

## What is tested

Checked after *every* tick of every run, not just at the end:

- **Election safety** -- at most one leader per term.
- **Leader completeness** -- a node that becomes leader in term T holds
  every entry committed before T (checked at the moment of election).
- **Log matching** -- same index + same term implies identical prefixes,
  pairwise across all nodes.
- **State machine safety** -- no two nodes apply different entries at
  the same index.
- **Vote stability** -- a node never votes for two candidates in one
  term, even across a crash and restart.

The scenarios:

- **Liveness under loss** -- with 10% and 25% loss, a leader is still
  elected and the invariants still hold.
- **Minority cannot commit** -- a leader partitioned alone appends an
  entry, but its commit index never reaches it.
- **Committed entries survive** -- entries committed before a partition
  are present on every node after it heals, even though a new leader was
  elected meanwhile.
- **Restart catches up** -- a follower crashed mid-write comes back and
  matches the leader's log and applied sequence.
- **Vote rules** -- the up-to-date check, and a vote that outlives a
  restart.
- **Log merge** -- a conflicting suffix is truncated; a matching prefix
  is not.
- **Fuzz** -- 6 seeds x 40 random operations (propose, crash, restart,
  partition, heal), then full convergence once the dust settles.

## Lessons the tests taught

1. **Uncommitted entries are not garbage.** After a heal, the old
   minority leader can win a later election and its "doomed" entry gets
   committed. Raft guarantees committed entries are never *lost* -- it
   says nothing about uncommitted ones. The first draft of the test
   asserted the stronger, false property.
2. **The leader no-op is load-bearing.** Without it, a freshly elected
   leader sits at its stale local commit index indefinitely: commit
   index is a local hint, not a replicated fact. The demo showed applied
   sequences disagreeing until the no-op was added.
3. **Cap `match_index` at the leader's own last index.** A follower can
   carry a longer uncommitted suffix; trusting its reported last index
   ping-pongs `next_index` between success and failure forever.
4. **Logs only truncate on conflict.** A stale suffix survives until a
   new entry is written past it, so any convergence check has to force
   one entry first.

Dependency-free.
