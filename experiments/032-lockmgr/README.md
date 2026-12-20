# 032 -- A lock manager

Strict two-phase locking over a tiny in-memory database: shared and
exclusive locks with FIFO wait queues, a waits-for graph with deadlock
detection, and undo on abort -- so a transaction never reads another's
uncommitted writes.

## The idea

Every operation must hold a lock: reads take **S** (shared), writes take
**X** (exclusive). S locks coexist, X excludes everything. A conflicting
request joins a per-item FIFO queue; requests are granted from the head as
holders leave. Locks are held until **commit or abort** (strict 2PL) --
that is what rules out dirty reads: nobody can see a write before its
transaction ends.

Deadlock is a cycle in the **waits-for graph**: an edge from a waiting
transaction to whoever must finish first. On a cycle, the youngest
transaction is aborted, its writes are undone from an undo log, and its
locks are released.

## Run it

```sh
python3 lockmgr.py --seed 4
```

Three scenes: readers sharing while a writer waits; a two-transaction
deadlock broken by an abort; and 100 random workloads checked for
serializability.

## Test it

```sh
python3 -m unittest discover -v    # 13 tests
```

## The property the tests lean on

Every committed history is **conflict serializable**:

- the conflict graph (edge A -> B when A and B touch the same key and one
  of them writes, in real execution order) is acyclic;
- the commit order is itself a topological order of that graph (strict 2PL
  guarantees this);
- replaying the committed transactions in commit order reproduces the
  final database exactly.

Separately, the event log is replayed: every read must return the latest
*committed* value (or the reader's own pending write) -- the no-dirty-read
check. Both run on random workloads (3-5 transactions, 5-8 ops, 3-4 keys).

## Design

- `LockTable`: modes S/X, FIFO queue per item, upgrades (S -> X only when
  compatible), fairness (no jumping the queue), `waits_for()` edges.
- `Engine`: random interleaving of transactions over a dict database;
  events (`read`/`write`/`wait`/`commit`/`abort`) form the audit trail.
- Deadlock victim policy: youngest transaction id.
- `random_workload`, `conflict_graph`, `topological_order`,
  `replay_serial`: the generator and the serial oracle.

## Notable

The invariant tests caught three real bugs, each now pinned by a test:

1. `wake()` wrote grants into a detached dict once the holder map had been
   emptied -- locks were reported as granted but never recorded.
2. A shared request from an exclusive holder *downgraded* the lock
   (X -> S), letting a queued reader in on uncommitted data.
3. Queue waiting is transitive. An upgrade queued behind a writer is a
   deadlock even though neither holds what the other wants -- the
   waits-for graph needs queue-order edges, not just holder edges.

Dependency-free.
