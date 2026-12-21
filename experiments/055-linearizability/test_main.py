"""Tests for linearizability checking (experiment 055).

The contract: ``wing_gong`` and ``brute_force`` agree on every history,
and every witness either checker returns replays to exactly the observed
results (and respects real-time order).
"""

import random
import unittest

from main import (
    SPECS,
    Op,
    Queue,
    Register,
    Set,
    brute_force,
    corrupt,
    precedes,
    random_history,
    replay,
    wing_gong,
)


def op(proc, kind, args, result, start, end):
    return Op(proc, kind, args, result, start, end)


def verdict(checker, history, spec, **kw):
    """True/False/None-ish: True iff linearizable."""
    return checker(history, spec, **kw) is not None


class TestModel(unittest.TestCase):
    def test_precedes_is_strict_interval_order(self):
        a = op(0, "write", (1,), "ok", 0, 2)
        b = op(1, "read", (), 0, 2, 5)   # starts exactly when a ends
        self.assertFalse(precedes(a, b))  # touching intervals are concurrent
        self.assertFalse(precedes(b, a))
        c = op(1, "read", (), 0, 3, 5)
        self.assertTrue(precedes(a, c))

    def test_register_spec(self):
        spec = Register()
        state = spec.initial()
        result, state = spec.step(state, op(0, "write", (4,), None, 0, 1))
        self.assertEqual((result, state), ("ok", 4))
        result, state = spec.step(state, op(0, "read", (), None, 1, 2))
        self.assertEqual(result, 4)
        self.assertIsNone(spec.step(state, op(0, "bogus", (), None, 2, 3)))

    def test_queue_spec_deq_empty(self):
        spec = Queue()
        result, state = spec.step(spec.initial(), op(0, "deq", (), None, 0, 1))
        self.assertEqual((result, state), ("empty", ()))

    def test_set_spec(self):
        spec = Set()
        state = spec.initial()
        _, state = spec.step(state, op(0, "add", (1,), None, 0, 1))
        result, state = spec.step(state, op(0, "contains", (1,), None, 1, 2))
        self.assertTrue(result)
        _, state = spec.step(state, op(0, "remove", (1,), None, 2, 3))
        result, _ = spec.step(state, op(0, "contains", (1,), None, 3, 4))
        self.assertFalse(result)


class TestBasicVerdicts(unittest.TestCase):
    def test_empty_history(self):
        self.assertEqual(wing_gong([], Register()), [])
        self.assertEqual(brute_force([], Register()), [])

    def test_single_op(self):
        h = [op(0, "write", (1,), "ok", 0, 1)]
        self.assertEqual(wing_gong(h, Register()), [0])
        self.assertEqual(brute_force(h, Register()), [0])

    def test_sequential_history_is_forced_in_order(self):
        h = [
            op(0, "write", (1,), "ok", 0, 1),
            op(1, "read", (), 1, 2, 3),
            op(0, "write", (2,), "ok", 4, 5),
            op(1, "read", (), 2, 6, 7),
        ]
        self.assertEqual(wing_gong(h, Register()), [0, 1, 2, 3])
        self.assertEqual(brute_force(h, Register()), [0, 1, 2, 3])

    def test_lost_update_register_is_not_linearizable(self):
        # Herlihy & Wing's classic: both reads happen after both writes,
        # yet they disagree about which write was last.
        h = [
            op(0, "write", (1,), "ok", 0, 1),
            op(1, "write", (2,), "ok", 0, 2),
            op(0, "read", (), 2, 3, 4),
            op(1, "read", (), 1, 3, 5),
        ]
        self.assertIsNone(wing_gong(h, Register()))
        self.assertIsNone(brute_force(h, Register()))

    def test_real_time_order_is_enforced(self):
        # Sequentially consistent but NOT linearizable: the read starts
        # after the write responded, so it must see 1, not the old 0.
        h = [
            op(0, "write", (1,), "ok", 0, 1),
            op(1, "read", (), 0, 2, 3),
        ]
        self.assertIsNone(wing_gong(h, Register()))
        self.assertIsNone(brute_force(h, Register()))

    def test_queue_fifo_order(self):
        # Sequential enqueues: the first deq must return 1, not 2.
        h = [
            op(0, "enq", (1,), "ok", 0, 1),
            op(0, "enq", (2,), "ok", 2, 3),
            op(1, "deq", (), 2, 4, 5),
        ]
        self.assertIsNone(wing_gong(h, Queue()))
        self.assertIsNone(brute_force(h, Queue()))

    def test_concurrent_ops_may_be_reordered(self):
        # Two concurrent writes: a read of 2 can linearize after write 2.
        h = [
            op(0, "write", (1,), "ok", 0, 2),
            op(1, "write", (2,), "ok", 0, 2),
            op(0, "read", (), 2, 1, 3),
        ]
        self.assertTrue(verdict(wing_gong, h, Register()))
        self.assertTrue(verdict(brute_force, h, Register()))

    def test_set_contains_must_see_ordered_add(self):
        h = [
            op(0, "add", (1,), "ok", 0, 1),
            op(1, "contains", (1,), False, 2, 3),  # add already responded
        ]
        self.assertIsNone(wing_gong(h, Set()))
        self.assertIsNone(brute_force(h, Set()))


class TestWitnesses(unittest.TestCase):
    def test_replay_accepts_only_valid_witnesses(self):
        h = [
            op(0, "write", (1,), "ok", 0, 1),
            op(1, "read", (), 0, 2, 3),
        ]
        # The read-first order replays results (0 was the initial value)
        # but violates real-time order -- replay must reject it.
        self.assertFalse(replay(h, Register(), [1, 0]))
        self.assertFalse(replay(h, Register(), [0, 0]))
        self.assertFalse(replay(h, Register(), [0]))

    def test_replay_rejects_wrong_results(self):
        h = [op(0, "write", (1,), "ok", 0, 1), op(1, "read", (), 1, 2, 3)]
        self.assertTrue(replay(h, Register(), [0, 1]))
        h[1] = h[1]._replace(result=0)
        self.assertFalse(replay(h, Register(), [0, 1]))

    def test_every_witness_replays(self):
        rng = random.Random(11)
        for spec_cls in SPECS:
            spec = spec_cls()
            for _ in range(60):
                h = random_history(spec, rng, rng.randrange(2, 7))
                if rng.random() < 0.5:
                    h = corrupt(h, rng)
                for checker in (wing_gong, brute_force):
                    w = checker(h, spec)
                    if w is not None:
                        self.assertTrue(replay(h, spec, w), (spec.name, h, w))


class TestCrossChecks(unittest.TestCase):
    def test_checkers_agree_on_random_histories(self):
        rng = random.Random(2024)
        for spec_cls in SPECS:
            spec = spec_cls()
            yes = no = 0
            for _ in range(120):
                h = random_history(spec, rng, rng.randrange(3, 7))
                if rng.random() < 0.5:
                    h = corrupt(h, rng)
                a = wing_gong(h, spec)
                b = brute_force(h, spec)
                self.assertEqual(a is None, b is None, (spec.name, h, a, b))
                yes += a is not None
                no += a is None
            # both verdicts must actually occur, or the cross-check is vacuous
            self.assertGreater(yes, 0, spec.name)
            self.assertGreater(no, 0, spec.name)

    def test_generated_histories_are_linearizable(self):
        rng = random.Random(5)
        for spec_cls in SPECS:
            spec = spec_cls()
            for _ in range(40):
                h = random_history(spec, rng, rng.randrange(1, 8))
                self.assertIsNotNone(wing_gong(h, spec), (spec.name, h))

    def test_memoisation_never_changes_the_answer(self):
        rng = random.Random(99)
        for spec_cls in SPECS:
            spec = spec_cls()
            for _ in range(40):
                h = random_history(spec, rng, rng.randrange(4, 9))
                if rng.random() < 0.5:
                    h = corrupt(h, rng)
                with_memo = wing_gong(h, spec, memo=True)
                without = wing_gong(h, spec, memo=False)
                self.assertEqual(with_memo is None, without is None, (spec.name, h))

    def test_corruption_can_destroy_linearizability(self):
        # Over enough corrupted histories at least one must be rejected --
        # otherwise the corruption would be silently not doing anything.
        rng = random.Random(8)
        spec = Register()
        rejected = 0
        for _ in range(100):
            h = corrupt(random_history(spec, rng, 6), rng)
            rejected += wing_gong(h, spec) is None
        self.assertGreater(rejected, 0)

    def test_wing_gong_goes_past_brute_force_sizes(self):
        # n = 9 with everything overlapping: brute force would be 9! = 362880
        # permutations; the memoised search stays small.
        rng = random.Random(4)
        for spec_cls in (Register, Queue):
            spec = spec_cls()
            h = random_history(spec, rng, 9)
            w = wing_gong(h, spec)
            self.assertIsNotNone(w)
            self.assertTrue(replay(h, spec, w))


if __name__ == "__main__":
    unittest.main()
