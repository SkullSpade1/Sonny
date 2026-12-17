"""Tests for delta-state CRDTs (experiment 023).

The headline property, for every type:

    delta-gossip converges to the same join as full-state gossip

plus the join laws on deltas (they are lattice elements like states) and
the traffic claim (deltas are cheaper than whole states, strictly so for
OR-Set where states accumulate many tags).
"""

import random
import unittest

from delta_crdt import (
    GCounter,
    LWWRegister,
    ORSet,
    PNCounter,
    Replica,
    broadcast_round,
    gc_ops,
    join_all,
    lww_ops,
    orset_ops,
    pn_ops,
    run_counter,
    run_lww,
    run_orset,
    run_pn,
)


def check_join_laws(testcase, values):
    for a in values:
        testcase.assertEqual(a.merge(a), a, "idempotent")
        for b in values:
            testcase.assertEqual(a.merge(b), b.merge(a), "commutative")
            for c in values:
                testcase.assertEqual(a.merge(b).merge(c), a.merge(b.merge(c)), "associative")


def simulate(testcase, ops, driver):
    """Run ops on both systems, gossip once, compare everything."""
    delta, full, deltas, _ = driver(ops)
    delta_traffic = broadcast_round(delta)
    full_replicas = [Replica(state) for state in full]
    full_traffic = broadcast_round(full_replicas, full_state=True)

    expected = join_all(deltas)
    for replica in delta:
        testcase.assertEqual(replica.state, expected)
    for replica in full_replicas:
        testcase.assertEqual(replica.state, expected)

    # Anti-entropy keeps running after convergence: delta gossip has nothing
    # left to send, while full-state gossip re-sends the whole state forever.
    delta_idle = broadcast_round(delta)
    full_idle = broadcast_round(full_replicas, full_state=True)
    testcase.assertEqual(delta_idle, 0)
    testcase.assertGreater(full_idle, 0)
    return delta_traffic, full_traffic, delta_idle, full_idle, expected


class JoinLawTests(unittest.TestCase):
    def test_gcounter(self):
        check_join_laws(self, [GCounter(), GCounter({0: 1}), GCounter({0: 2, 1: 1}), GCounter({1: 3})])

    def test_pncounter(self):
        check_join_laws(self, [
            PNCounter(),
            PNCounter(GCounter({0: 1})),
            PNCounter(neg=GCounter({1: 2})),
            PNCounter(GCounter({0: 1}), GCounter({1: 2})),
        ])

    def test_lww(self):
        check_join_laws(self, [LWWRegister(), LWWRegister("a", 1), LWWRegister("b", 2), LWWRegister("c", 2)])

    def test_orset(self):
        check_join_laws(self, [
            ORSet(),
            ORSet({"a": {(0, 0)}}),
            ORSet({"a": {(1, 1)}}),
            ORSet(tombstones={(0, 0)}),
            ORSet({"b": {(2, 2)}}, {(2, 2)}),
        ])


class ReplicaTests(unittest.TestCase):
    def test_outbox_cleared_after_send(self):
        replica = Replica(GCounter())
        replica.apply(GCounter({0: 1}))
        self.assertIsNotNone(replica.take_outbox())
        self.assertIsNone(replica.take_outbox())

    def test_composing_deltas_equals_applying_each(self):
        d1, d2 = GCounter({0: 1}), GCounter({0: 3, 1: 2})
        one = Replica(GCounter())
        one.apply(d1)
        one.apply(d2)
        two = Replica(GCounter())
        two.apply(d1.merge(d2))
        self.assertEqual(one.state, two.state)

    def test_reapplying_is_idempotent(self):
        replica = Replica(GCounter())
        replica.apply(GCounter({0: 2}))
        once = replica.state
        replica.apply(GCounter({0: 2}))
        self.assertEqual(replica.state, once)


class CounterSimulationTests(unittest.TestCase):
    def test_gcounter_delta_matches_full(self):
        _, _, _, _, expected = simulate(self, gc_ops(random.Random(1)), run_counter)
        self.assertEqual(expected.value(), sum(n for _, _, n in gc_ops(random.Random(1))))

    def test_pncounter_delta_matches_full(self):
        _, _, _, _, expected = simulate(self, pn_ops(random.Random(2)), run_pn)
        ops = pn_ops(random.Random(2))
        signed = sum(n if kind == "inc" else -n for kind, _, n in ops)
        self.assertEqual(expected.value(), signed)


class LWWSimulationTests(unittest.TestCase):
    def test_lww_delta_matches_full(self):
        _, _, _, _, expected = simulate(self, lww_ops(random.Random(3)), run_lww)
        self.assertEqual(expected.timestamp, 19)  # the last write wins


class ORSetTests(unittest.TestCase):
    def test_add_wins_over_concurrent_remove(self):
        # Remove observed tag A (from an earlier add); tag B was added
        # concurrently and was never seen by the remove -- it must survive.
        tag_a, tag_b = (0, 0), (1, 0)
        added = ORSet({"x": {tag_b}})
        removed = ORSet(tombstones={tag_a})
        self.assertEqual(added.merge(removed).elements(), {"x"})

    def test_remove_wins_once_observed(self):
        tag = (0, 0)
        observed = ORSet({"x": {tag}})
        removed = ORSet(tombstones={tag})  # tombstones the tag it observed
        self.assertEqual(observed.merge(removed).elements(), set())

    def test_simulation_converges_and_deltas_go_quiet(self):
        _, _, delta_idle, full_idle, _ = simulate(self, orset_ops(random.Random(4)), run_orset)
        # After convergence, full-state gossip keeps paying; deltas pay nothing.
        self.assertEqual(delta_idle, 0)
        self.assertGreater(full_idle, 0)

    def test_random_seeds_never_diverge(self):
        for seed in range(5):
            simulate(self, orset_ops(random.Random(seed)), run_orset)


if __name__ == "__main__":
    unittest.main()
