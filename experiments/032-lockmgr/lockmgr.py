#!/usr/bin/env python3
"""A lock manager -- experiment 032.

Strict two-phase locking over a tiny in-memory database:

- a shared/exclusive lock table with FIFO wait queues,
- a waits-for graph and deadlock detection (a cycle aborts a victim),
- locks held until commit or abort, so no transaction ever reads
  another transaction's uncommitted writes.

The property the tests lean on: every committed history is conflict
serializable.  Its conflict graph must be acyclic, commit order must be a
topological order of it, and replaying the committed transactions in
commit order must reproduce the final database exactly.

Dependency-free.
"""

from __future__ import annotations

import argparse
import random
from dataclasses import dataclass, field

SHARED = "S"
EXCLUSIVE = "X"


# ---------------------------------------------------------------------------
# operations
# ---------------------------------------------------------------------------

def read(key):
    return ("r", key)


def write(key, value):
    return ("w", key, value)


def inc(key):
    """A read-modify-write: add one to ``key`` under an exclusive lock."""
    return ("inc", key)


@dataclass
class Txn:
    id: int
    ops: list
    pc: int = 0
    status: str = "active"          # active | waiting | committed | aborted
    applied: list = field(default_factory=list)
    undo: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# the lock table
# ---------------------------------------------------------------------------

def compatible(mode, held):
    """Can ``mode`` be granted while the modes in ``held`` are held?"""
    if mode == SHARED:
        return all(h == SHARED for h in held)
    return not list(held)


class LockTable:
    """Shared/exclusive locks with FIFO wait queues per item.

    A transaction may hold at most one mode per item; requesting a
    stronger mode while holding a weaker one is an upgrade, granted only
    when nobody else holds the item.
    """

    def __init__(self):
        self.holders = {}   # item -> {txn: mode}
        self.waiters = {}   # item -> [(txn, mode)] FIFO
        self.held_by = {}   # txn -> {item}

    # -- queries -----------------------------------------------------------

    def _holders(self, item):
        return self.holders.get(item, {})

    def can_grant(self, txn, item, mode):
        holders = self._holders(item)
        others = [h for t, h in holders.items() if t != txn]
        held = holders.get(txn)
        if held is not None and (held == EXCLUSIVE or mode == SHARED):
            # the lock already held covers this request (X serves S, S serves S)
            return compatible(mode, others)
        if not compatible(mode, others):
            return False
        # FIFO fairness: do not jump ahead of queued requests
        queue = [t for t, _ in self.waiters.get(item, ())]
        ahead = queue[:queue.index(txn)] if txn in queue else queue
        return not ahead

    def mode_of(self, txn, item):
        return self._holders(item).get(txn)

    def is_waiting(self, txn):
        return any(txn == t for q in self.waiters.values() for t, _ in q)

    def waits_for(self):
        """Waiter -> transaction that must finish before it can proceed.

        Two kinds of edges: every conflicting holder of the item, and
        every earlier waiter in the same FIFO queue -- under a fair queue
        a request is served no earlier than the ones ahead of it, so
        waiting is transitive through the queue.  (Without the second
        edge an upgrade behind a queued writer livelocks: the holder
        waits for the queue, the queue waits for the holder.)
        """
        edges = {}
        for item, queue in self.waiters.items():
            holders = self._holders(item)
            for i, (txn, _mode) in enumerate(queue):
                targets = set(holders) - {txn}
                targets.update(earlier for earlier, _ in queue[:i] if earlier != txn)
                if targets:
                    edges.setdefault(txn, set()).update(targets)
        return edges

    # -- mutations ---------------------------------------------------------

    def acquire(self, txn, item, mode):
        if not self.can_grant(txn, item, mode):
            return False
        self._install(txn, item, mode)
        return True

    def _install(self, txn, item, mode):
        """Record a grant, never downgrading an existing lock."""
        holders = self.holders.setdefault(item, {})
        current = holders.get(txn)
        if current is None or (current == SHARED and mode == EXCLUSIVE):
            holders[txn] = mode
        self.held_by.setdefault(txn, set()).add(item)

    def enqueue(self, txn, item, mode):
        queue = self.waiters.setdefault(item, [])
        if not any(t == txn for t, _ in queue):
            queue.append((txn, mode))

    def release_all(self, txn):
        """Drop every lock and queued request of ``txn``; return the items.

        Items where the transaction was only *queued* are included: a
        request that leaves the queue can unblock the ones behind it.
        """
        items = set(self.held_by.pop(txn, ()))
        for item, queue in list(self.waiters.items()):
            if any(t == txn for t, _ in queue):
                items.add(item)
                queue[:] = [(t, m) for t, m in queue if t != txn]
                if not queue:
                    del self.waiters[item]
        for item in sorted(items):
            holders = self.holders.get(item, {})
            holders.pop(txn, None)
            if not holders:
                self.holders.pop(item, None)
        return sorted(items)

    def wake(self, item):
        """Grant queued requests for ``item`` while they stay compatible.

        Returns the woken transaction ids, in grant order.
        """
        woken = []
        queue = self.waiters.get(item, [])
        while queue:
            txn, mode = queue[0]
            holders = self.holders.setdefault(item, {})
            others = [h for t, h in holders.items() if t != txn]
            if not compatible(mode, others):
                break
            queue.pop(0)
            self._install(txn, item, mode)
            woken.append(txn)
        if item in self.holders and not self.holders[item]:
            del self.holders[item]
        if not queue:
            self.waiters.pop(item, None)
        return woken


def find_cycle(edges):
    """Return a cycle (list of nodes, first repeated at the end) or None."""
    color = {}
    stack = []

    def visit(node):
        color[node] = 1
        stack.append(node)
        for nxt in sorted(edges.get(node, ())):
            if color.get(nxt) == 1:
                return stack[stack.index(nxt):] + [nxt]
            if color.get(nxt, 0) == 0:
                found = visit(nxt)
                if found:
                    return found
        stack.pop()
        color[node] = 2
        return None

    for node in sorted(edges):
        if color.get(node, 0) == 0:
            found = visit(node)
            if found:
                return found
    return None


# ---------------------------------------------------------------------------
# the engine
# ---------------------------------------------------------------------------

class Engine:
    """Runs transactions against a dict database under strict 2PL."""

    def __init__(self, data=None):
        self.initial = dict(data or {})
        self.data = dict(self.initial)
        self.locks = LockTable()
        self.txns = {}
        self.history = []    # (txn, "r"|"w", key) in real execution order
        self.events = []     # read/write/wait/commit/abort, in order
        self.committed = []  # txn ids, in commit order
        self.aborted = []    # txn ids, in abort order
        self.log = []

    # -- public ------------------------------------------------------------

    def execute(self, txns, seed=0, max_steps=10_000):
        rng = random.Random(seed)
        self.txns = {t.id: t for t in txns}
        steps = 0
        while any(t.status in ("active", "waiting") for t in txns):
            steps += 1
            if steps > max_steps:
                raise RuntimeError("did not settle within max_steps")
            ready = [t for t in txns if t.status == "active"]
            if not ready:
                # every transaction is waiting: the waits-for graph must
                # contain a cycle, otherwise the wake logic is broken
                if not self._break_deadlock():
                    raise RuntimeError("all transactions wait, no cycle found")
                continue
            self._step(rng.choice(ready))
        return self

    # -- one operation -----------------------------------------------------

    def _step(self, txn):
        op = txn.ops[txn.pc]
        kind, key = op[0], op[1]
        mode = SHARED if kind == "r" else EXCLUSIVE
        if self.locks.acquire(txn.id, key, mode):
            self._apply(txn, op)
            return
        txn.status = "waiting"
        self.locks.enqueue(txn.id, key, mode)
        self.events.append(("wait", txn.id, key, mode))
        self.log.append(f"T{txn.id} waits for {mode} lock on {key}")
        self._wake(key)          # an upgrade may be grantable immediately
        self._break_deadlock()

    def _apply(self, txn, op):
        kind, key = op[0], op[1]
        if kind == "r":
            self._read(txn, key)
        elif kind == "w":
            self._write(txn, key, op[2])
        else:  # inc: read then write, both under the exclusive lock
            value = self._read(txn, key)
            self._write(txn, key, value + 1)
        txn.pc += 1
        if txn.pc == len(txn.ops):
            self._commit(txn)

    def _read(self, txn, key):
        value = self.data.get(key, 0)
        txn.applied.append(("r", key, value))
        self.history.append((txn.id, "r", key))
        self.events.append(("read", txn.id, key, value))
        return value

    def _write(self, txn, key, value):
        txn.undo.append((key, key in self.data, self.data.get(key)))
        self.data[key] = value
        txn.applied.append(("w", key, value))
        self.history.append((txn.id, "w", key))
        self.events.append(("write", txn.id, key, value))

    # -- lifecycle ---------------------------------------------------------

    def _commit(self, txn):
        txn.status = "committed"
        txn.undo.clear()
        self.committed.append(txn.id)
        self.events.append(("commit", txn.id))
        self.log.append(f"T{txn.id} commits")
        self._release(txn)

    def _abort(self, txn):
        txn.status = "aborted"
        for key, present, old in reversed(txn.undo):
            if present:
                self.data[key] = old
            else:
                self.data.pop(key, None)
        txn.undo.clear()
        self.aborted.append(txn.id)
        self.events.append(("abort", txn.id))
        self.log.append(f"T{txn.id} aborts")
        self._release(txn)

    def _release(self, txn):
        for item in self.locks.release_all(txn.id):
            self._wake(item)

    def _wake(self, item):
        for woken in self.locks.wake(item):
            self.txns[woken].status = "active"
            self.log.append(f"T{woken} granted lock on {item}")

    def _break_deadlock(self):
        cycle = find_cycle(self.locks.waits_for())
        if cycle is None:
            return False
        victim = max(set(cycle))  # youngest wins the abort
        self._abort(self.txns[victim])
        return True


# ---------------------------------------------------------------------------
# workload generation and the serial oracle
# ---------------------------------------------------------------------------

def random_workload(rng, n_txns=4, n_ops=6, n_keys=4, prefix="k"):
    keys = [f"{prefix}{i}" for i in range(n_keys)]
    txns = []
    for tid in range(1, n_txns + 1):
        ops = []
        for _ in range(n_ops):
            key = rng.choice(keys)
            roll = rng.random()
            if roll < 0.5:
                ops.append(read(key))
            elif roll < 0.8:
                ops.append(write(key, rng.randrange(100)))
            else:
                ops.append(inc(key))
        txns.append(Txn(tid, ops))
    return txns


def conflict_graph(history, committed):
    """Edges between committed transactions that conflict, in real order."""
    per_key = {}
    for txn, kind, key in history:
        if txn in committed:
            per_key.setdefault(key, []).append((txn, kind))
    edges = set()
    for ops in per_key.values():
        for i, (t1, k1) in enumerate(ops):
            for t2, k2 in ops[i + 1:]:
                if t1 != t2 and (k1 == "w" or k2 == "w"):
                    edges.add((t1, t2))
    return edges


def topological_order(nodes, edges):
    """Kahn's algorithm; None when the graph has a cycle."""
    indeg = {n: 0 for n in nodes}
    adj = {n: [] for n in nodes}
    for a, b in edges:
        if a in indeg and b in indeg:
            adj[a].append(b)
            indeg[b] += 1
    queue = [n for n in nodes if indeg[n] == 0]
    order = []
    while queue:
        node = queue.pop(0)
        order.append(node)
        for nxt in adj[node]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    return order if len(order) == len(nodes) else None


def replay_serial(txns, order, initial=None):
    """Apply ``order``'s transactions one at a time to a fresh database."""
    db = dict(initial or {})
    by_id = {t.id: t for t in txns}
    for tid in order:
        for op in by_id[tid].ops:
            if op[0] == "w":
                db[op[1]] = op[2]
            elif op[0] == "inc":
                db[op[1]] = db.get(op[1], 0) + 1
    return db


# ---------------------------------------------------------------------------
# demo
# ---------------------------------------------------------------------------

def describe(events):
    for ev in events:
        kind = ev[0]
        if kind == "read":
            print(f"  T{ev[1]} reads {ev[2]} = {ev[3]}")
        elif kind == "write":
            print(f"  T{ev[1]} writes {ev[2]} = {ev[3]}")
        elif kind == "wait":
            print(f"  T{ev[1]} waits for {ev[3]} lock on {ev[2]}")
        elif kind == "commit":
            print(f"  T{ev[1]} commits")
        elif kind == "abort":
            print(f"  T{ev[1]} aborts (deadlock victim)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=4)
    args = parser.parse_args(argv)

    print("== two readers share, a writer waits ==")
    eng = Engine({"x": 0})
    eng.execute([Txn(1, [read("x"), read("x")]),
                 Txn(2, [read("x")]),
                 Txn(3, [write("x", 5)])], seed=args.seed)
    describe(eng.events)
    print(f"  final: {eng.data}")

    print("\n== deadlock: T1 locks a then b, T2 locks b then a ==")
    eng = Engine()
    eng.execute([Txn(1, [write("a", 1), write("b", 1)]),
                 Txn(2, [write("b", 2), write("a", 2)])], seed=args.seed)
    describe(eng.events)
    print(f"  final: {eng.data}  committed={eng.committed} aborted={eng.aborted}")

    print("\n== 100 random workloads: serializability check ==")
    rng = random.Random(args.seed)
    aborts = 0
    for n in range(100):
        txns = random_workload(rng)
        eng = Engine().execute(txns, seed=n)
        aborts += len(eng.aborted)
        edges = conflict_graph(eng.history, set(eng.committed))
        order = topological_order(eng.committed, edges)
        assert order is not None, "conflict graph has a cycle!"
        assert eng.data == replay_serial(txns, eng.committed, eng.initial), "not serializable!"
        pos = {t: i for i, t in enumerate(eng.committed)}
        assert all(pos[a] < pos[b] for a, b in edges), "commit order not serial!"
    print(f"  all 100 serializable; {aborts} aborts (deadlocks broken)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
