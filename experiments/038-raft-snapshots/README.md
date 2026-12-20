# 037 -- Raft snapshots and membership change

Depth on 034: log compaction with `InstallSnapshot`, and single-server
membership changes, over the same deterministic simulated network.

Two features that look like bookkeeping and are not.

A **snapshot** moves the log's origin: every index is now relative to a
base, so `log[index - 1]` becomes `log[index - 1 - base]` and every
"walk back one entry" path has a floor it did not have before. The
failure mode is silent -- a truncation slice that goes negative
(`log[:-2]`) deletes almost the whole log instead of raising.

A **configuration change** moves the set of servers whose votes count.
A majority is no longer a fixed number, it is computed from the latest
configuration in a server's log -- committed or not -- and a server
that was removed mid-election still believes in the old majority. The
safety argument is that any majority of the old configuration and any
majority of the new one intersect (they differ by one server), so they
cannot elect two leaders in one term.

## Layout

- `raft.py` -- the node state machine and the simulator.
- `test_raft.py` -- the safety invariants, checked on every tick.

The node keeps Raft's three tiers of state honestly separated:

| persistent (survives restart) | volatile (reset on restart) |
|---|---|
| `current_term`, `voted_for`, `log`, `snapshot` | `state`, `commit_index`, `last_applied`, `applied_log` |

One deliberate deviation from the paper's table: a server that restarts
from a snapshot starts its commit index at the snapshot boundary, because
the entries in a snapshot are known committed. The paper lists commit
index as volatile because it is re-learned from the leader; a snapshot
is a second, durable source of the same fact.

## Run it

```sh
python3 raft.py --nodes 5 --loss 0.15 --seed 1 --ticks 600 --snapshot 6
```

Runs a 5-node cluster with 15% packet loss until the log regularly
compacts, adds a sixth server (which catches up from a snapshot), removes
it again, settles the cluster and checks that all members agree on the
history and on the applied commands.

## Test it

```sh
python3 -m unittest discover -v
```

## What is tested

Checked after *every* tick of every run, as in 034, and now also under
snapshot churn and configuration changes:

- **Election safety** -- at most one leader per term.
- **Leader completeness** -- a node that becomes leader in term T holds
  every entry committed before T (compared through its snapshot).
- **Log matching** -- same index + same term implies identical prefixes.
- **State machine safety** -- no two nodes apply different entries at
  the same index, including entries applied from a snapshot.
- **Vote stability** -- never two votes in one term, even across a restart.
- **Snapshot sanity** -- a snapshot never covers uncommitted entries,
  its payload ends exactly at its declared index, and it never
  contradicts an entry that was committed.

Snapshots:

- **Compaction bounds the log** -- the log shrinks below the history's
  length while the history stays contiguous and intact.
- **A lagging follower catches up from a snapshot** -- a crashed
  follower misses 40 entries, the leader compacts past its log, and the
  follower is restored via `InstallSnapshot` (counted, not assumed).
- **A stale snapshot is ignored** -- one that does not go past the
  follower's commit index changes nothing.
- **Restart from a snapshot keeps the state machine** -- the applied
  sequence is rebuilt to exactly what it was.
- **The snapshot carries the configuration** -- a server removed while
  it was down learns from the snapshot that it is not a member, and
  stops campaigning.

Membership:

- **Adding a server** -- it catches up and converges with everyone.
- **Removing a server** -- the change commits with a majority of the
  new configuration, the removed server learns it, and the smaller
  cluster still elects and commits.
- **One change at a time** -- a second change is refused until the
  first commits; a two-server change is refused outright.
- **A removed server cannot commit** -- it is down during the removal,
  comes back still believing it is a member, and is partitioned with
  one other server: under the OLD configuration that pair is a
  majority, yet it commits nothing new and never elects the removed one.
- **A voter refuses an outsider** -- a candidate with a long log is
  denied purely by the membership rule (the up-to-date rule would have
  passed it).
- **A leader that removes itself steps down** once the change commits.

## Lessons the tests taught

1. **The snapshot base shifts every index.** After compaction,
   `del log[entry.index - 1:]` is off by the base -- and when the result
   is negative, Python does not raise: `log[:-2]` silently deletes all
   but the last two entries. Entries below the snapshot have to be
   skipped explicitly.
2. **A follower whose snapshot is ahead of the leader's needs a hint.**
   The leader cannot construct entries below its own base, so without
   the follower answering "I already have up to my commit index" the
   leader walks back one index per round trip and never recovers.
3. **A snapshot must carry the configuration.** A removed server
   restored from a snapshot otherwise resurrects its bootstrap
   configuration -- and campaigns forever in a cluster that no longer
   contains it.
4. **Votes from non-members must not be counted**, and the vote rule
   must use the *latest* configuration in the log, not the committed
   one: a candidate that counts a stray vote can assemble a "majority"
   that does not intersect the real one.
5. **The removed server is the hard case.** It keeps election timers it
   was never told to abandon. The tests pin the safety property (it
   never commits), but it can still bump terms and force re-elections
   while it runs -- the disruption problem that pre-vote exists to
   solve. That is a liveness cost, not a safety one.

Dependency-free.
