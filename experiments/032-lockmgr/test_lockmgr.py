#!/usr/bin/env python3
"""Tests for experiment 032 -- the lock manager.

The engine-level property: every committed history is conflict
serializable, and no transaction ever reads uncommitted data.  The lock
table gets its own unit tests for compatibility, fairness and upgrades.
"""

import random
import unittest

from lockmgr import (
    EXCLUSIVE,
    SHARED,
    Engine,
    LockTable,
    Txn,
    compatible,
    conflict_graph,
    find_cycle,
    inc,
    random_workload,
    read,
    replay_serial,
    topological_order,
    write,
)


class LockTableTests(unittest.TestCase):
    def test_compatibility_matrix(self):
        self.assertTrue(compatible(SHARED, []))
        self.assertTrue(compatible(EXCLUSIVE, []))
        self.assertTrue(compatible(SHARED, [SHARED, SHARED]))
        self.assertFalse(compatible(SHARED, [EXCLUSIVE]))
        self.assertFalse(compatible(EXCLUSIVE, [SHARED]))
        self.assertFalse(compatible(EXCLUSIVE, [EXCLUSIVE]))

    def test_readers_share_writer_excluded(self):
        lt = LockTable()
        self.assertTrue(lt.acquire(1, "x", SHARED))
        self.assertTrue(lt.acquire(2, "x", SHARED))
        self.assertFalse(lt.acquire(3, "x", EXCLUSIVE))
        lt.enqueue(3, "x", EXCLUSIVE)
        self.assertEqual(lt.waits_for(), {3: {1, 2}})
        self.assertEqual(lt.release_all(1), ["x"])
        self.assertEqual(lt.wake("x"), [])          # 2 still holds S
        self.assertEqual(lt.release_all(2), ["x"])
        self.assertEqual(lt.wake("x"), [3])         # writer finally gets in
        self.assertEqual(lt.mode_of(3, "x"), EXCLUSIVE)

    def test_fifo_writer_is_not_starved(self):
        lt = LockTable()
        lt.acquire(1, "x", SHARED)
        lt.enqueue(3, "x", EXCLUSIVE)
        lt.enqueue(4, "x", SHARED)                   # arrives after the writer
        lt.release_all(1)
        self.assertEqual(lt.wake("x"), [3])          # 4 does not jump the queue
        lt.release_all(3)
        self.assertEqual(lt.wake("x"), [4])

    def test_upgrade_waits_for_other_readers(self):
        lt = LockTable()
        lt.acquire(1, "x", SHARED)
        lt.acquire(2, "x", SHARED)
        self.assertFalse(lt.acquire(1, "x", EXCLUSIVE))
        lt.release_all(2)
        self.assertTrue(lt.acquire(1, "x", EXCLUSIVE))
        self.assertEqual(lt.mode_of(1, "x"), EXCLUSIVE)

    def test_queue_waiting_is_transitive(self):
        # T1 holds S and wants to upgrade; T3 is queued for X ahead of it.
        # T1 waits for T3 (queue order) and T3 waits for T1 (holder):
        # a cycle, even though neither holds what the other wants.
        lt = LockTable()
        lt.acquire(1, "x", SHARED)
        lt.enqueue(3, "x", EXCLUSIVE)
        lt.enqueue(1, "x", EXCLUSIVE)
        edges = lt.waits_for()
        self.assertEqual(edges, {3: {1}, 1: {3}})
        self.assertIsNotNone(find_cycle(edges))

    def test_find_cycle(self):
        self.assertIsNone(find_cycle({1: {2}, 2: {3}}))
        cycle = find_cycle({1: {2}, 2: {3}, 3: {1}})
        self.assertEqual(cycle[0], cycle[-1])
        self.assertEqual(set(cycle), {1, 2, 3})

    def test_topological_order(self):
        self.assertEqual(topological_order([1, 2, 3], [(1, 2), (2, 3)]), [1, 2, 3])
        self.assertIsNone(topological_order([1, 2], [(1, 2), (2, 1)]))


class EngineTests(unittest.TestCase):
    def check_serializable(self, eng, txns):
        edges = conflict_graph(eng.history, set(eng.committed))
        order = topological_order(eng.committed, edges)
        self.assertIsNotNone(order, "conflict graph has a cycle")
        pos = {t: i for i, t in enumerate(eng.committed)}
        for a, b in edges:
            self.assertLess(pos[a], pos[b], "commit order is not a serial order")
        self.assertEqual(eng.data, replay_serial(txns, eng.committed, eng.initial))

    def check_events(self, events):
        """Replay the event log; every read must see committed data."""
        committed = {}
        pending = {}
        for ev in events:
            if ev[0] == "read":
                _, txn, key, value = ev
                expected = pending.get(txn, {}).get(key, committed.get(key, 0))
                self.assertEqual(value, expected, f"read of uncommitted data: {ev}")
            elif ev[0] == "write":
                _, txn, key, value = ev
                pending.setdefault(txn, {})[key] = value
            elif ev[0] == "commit":
                for key, value in pending.pop(ev[1], {}).items():
                    committed[key] = value
            elif ev[0] == "abort":
                pending.pop(ev[1], None)

    def test_strictness_locks_held_to_commit(self):
        # Once T1 has read x, T2 cannot write x until T1 commits -- T1's
        # shared lock is held to the end, not released after the read.
        for seed in range(20):
            eng = Engine({"x": 0, "y": 0})
            eng.execute([Txn(1, [read("x"), read("y")]),
                         Txn(2, [write("x", 9)])], seed=seed)
            seq = [(ev[0], ev[1]) for ev in eng.events]
            first_read = seq.index(("read", 1))
            write2 = seq.index(("write", 2))
            commit1 = seq.index(("commit", 1))
            if write2 > first_read:
                self.assertLess(commit1, write2)

    def test_lost_update_prevented(self):
        for seed in range(20):
            eng = Engine({"x": 0})
            eng.execute([Txn(1, [inc("x")]), Txn(2, [inc("x")])], seed=seed)
            self.assertEqual(eng.data, {"x": 2})

    def test_deadlock_is_broken(self):
        saw_abort = saw_both_commit = False
        for seed in range(30):
            txns = [Txn(1, [write("a", 1), write("b", 1)]),
                    Txn(2, [write("b", 2), write("a", 2)])]
            eng = Engine().execute(txns, seed=seed)
            self.assertEqual(sorted(eng.committed + eng.aborted), [1, 2])
            self.check_serializable(eng, txns)
            saw_abort |= bool(eng.aborted)
            saw_both_commit |= len(eng.committed) == 2
        self.assertTrue(saw_abort, "no seed produced a deadlock")
        self.assertTrue(saw_both_commit, "every seed produced a deadlock")

    def test_upgrade_deadlock_is_broken(self):
        saw_abort = False
        for seed in range(30):
            txns = [Txn(1, [read("x"), write("x", 1)]),
                    Txn(2, [read("x"), write("x", 2)])]
            eng = Engine({"x": 0}).execute(txns, seed=seed)
            self.check_serializable(eng, txns)
            saw_abort |= bool(eng.aborted)
        self.assertTrue(saw_abort, "two upgraders never deadlocked")

    def test_abort_undoes_writes(self):
        eng = Engine({"x": 5})
        txn = Txn(1, [write("x", 9), write("new", 1)])
        eng._write(txn, "x", 9)
        eng._write(txn, "new", 1)
        self.assertEqual(eng.data, {"x": 9, "new": 1})
        eng._abort(txn)
        self.assertEqual(eng.data, {"x": 5})

    def test_serializable_random_workloads(self):
        configs = [(3, 5, 3, 5), (4, 6, 4, 5), (5, 8, 3, 3)]
        aborts = 0
        for n_txns, n_ops, n_keys, seeds in configs:
            for seed in range(seeds):
                rng = random.Random(1000 * n_txns + seed)
                txns = random_workload(rng, n_txns, n_ops, n_keys)
                eng = Engine().execute(txns, seed=seed)
                self.check_serializable(eng, txns)
                self.check_events(eng.events)
                self.assertEqual(sorted(eng.committed + eng.aborted),
                                 sorted(t.id for t in txns))
                aborts += len(eng.aborted)
        self.assertGreater(aborts, 0, "the random workloads never deadlocked")


if __name__ == "__main__":
    unittest.main()
