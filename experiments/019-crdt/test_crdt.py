"""Tests for state-based CRDTs.

The heavy lifting is done by random states and the three join laws, not by
long lists of examples: a CRDT is correct exactly when merge is a
semilattice operation, so that is what gets asserted.
"""

import random
import unittest

from crdt import GCounter, LWWRegister, ORSet, PNCounter, converge


class CRDTTest(unittest.TestCase):
    """Base: assert_join_laws checks commutativity, associativity, idempotence."""

    def assert_join_laws(self, a, b, c):
        self.assertEqual(a.merge(b), b.merge(a), "merge is not commutative")
        self.assertEqual(a.merge(b).merge(c), a.merge(b.merge(c)),
                         "merge is not associative")
        self.assertEqual(a.merge(a), a, "merge is not idempotent")


class GCounterTest(CRDTTest):
    def random_state(self, rng):
        return GCounter({r: rng.randrange(5)
                         for r in rng.sample(["a", "b", "c", "d"], rng.randrange(5))})

    def test_increment_accumulates_per_replica(self):
        c = GCounter().increment("a").increment("a", 3).increment("b")
        self.assertEqual(c.value(), 5)
        self.assertEqual(c.counts, {"a": 4, "b": 1})

    def test_negative_increment_rejected(self):
        with self.assertRaises(ValueError):
            GCounter().increment("a", -1)

    def test_merge_takes_pointwise_max(self):
        a = GCounter({"a": 3, "b": 1})
        b = GCounter({"b": 2, "c": 5})
        self.assertEqual(a.merge(b), GCounter({"a": 3, "b": 2, "c": 5}))

    def test_merge_bounds(self):
        # For a join: max(a, b) <= a + b <= a + b as counters.
        rng = random.Random(1234)
        for _ in range(50):
            a, b = self.random_state(rng), self.random_state(rng)
            merged = a.merge(b)
            with self.subTest(a=a, b=b):
                self.assertGreaterEqual(merged.value(), max(a.value(), b.value()))
                self.assertLessEqual(merged.value(), a.value() + b.value())

    def test_join_laws_on_random_states(self):
        rng = random.Random(42)
        for _ in range(50):
            a, b, c = (self.random_state(rng) for _ in range(3))
            with self.subTest(a=a, b=b, c=c):
                self.assert_join_laws(a, b, c)


class PNCounterTest(CRDTTest):
    def random_state(self, rng):
        def g():
            return GCounter({r: rng.randrange(4)
                             for r in rng.sample(["a", "b", "c"], rng.randrange(4))})
        return PNCounter(g(), g())

    def test_increment_and_decrement(self):
        c = PNCounter().increment("a", 5).increment("b", -2)
        self.assertEqual(c.value(), 3)
        self.assertEqual(c.pos.counts, {"a": 5})
        self.assertEqual(c.neg.counts, {"b": 2})

    def test_goes_negative(self):
        self.assertEqual(PNCounter().increment("a", -3).value(), -3)

    def test_join_laws_on_random_states(self):
        rng = random.Random(43)
        for _ in range(50):
            a, b, c = (self.random_state(rng) for _ in range(3))
            with self.subTest(a=a, b=b, c=c):
                self.assert_join_laws(a, b, c)


class LWWRegisterTest(CRDTTest):
    """Stamps are drawn from one shared universe so equal stamps mean equal writes."""

    def universe(self, rng):
        values = {}
        for t in range(4):
            for r in ["a", "b"]:
                values[(t, r)] = rng.choice(["P", "Q", "R", "S"])
        return values

    def random_state(self, rng, universe):
        (t, r), v = rng.choice(sorted(universe.items()))
        return LWWRegister(v, t, r)

    def test_later_write_wins(self):
        reg = LWWRegister("old", 1, "a").assign("new", 2, "a")
        self.assertEqual(reg.value, "new")

    def test_stale_write_ignored(self):
        reg = LWWRegister("new", 2, "a").assign("old", 1, "a")
        self.assertEqual(reg.value, "new")

    def test_tie_broken_by_replica(self):
        a = LWWRegister("from-a", 1, "a")
        b = LWWRegister("from-b", 1, "b")
        self.assertEqual(a.merge(b).value, "from-b")
        self.assertEqual(b.merge(a).value, "from-b")

    def test_join_laws_on_random_states(self):
        rng = random.Random(44)
        universe = self.universe(rng)
        for _ in range(50):
            a, b, c = (self.random_state(rng, universe) for _ in range(3))
            with self.subTest(a=a, b=b, c=c):
                self.assert_join_laws(a, b, c)


class ORSetTest(CRDTTest):
    def random_state(self, rng):
        s = ORSet()
        tags = [(r, n) for r in "abc" for n in range(4)]
        rng.shuffle(tags)
        for tag in tags[:rng.randrange(len(tags) + 1)]:
            s = s.add(rng.choice("xy"), tag)
        for _ in range(rng.randrange(3)):
            if s.adds:
                s = s.remove(rng.choice(sorted(s.adds)))
        return s

    def test_add_then_contains(self):
        s = ORSet().add("x", ("a", 1))
        self.assertTrue(s.contains("x"))
        self.assertEqual(s.elements(), {"x"})

    def test_remove_wins_when_observed(self):
        s = ORSet().add("x", ("a", 1))
        s2 = s.remove("x")
        self.assertFalse(s2.contains("x"))
        # ... and the removal survives merging with the state it removed.
        self.assertFalse(s2.merge(s).contains("x"))

    def test_add_wins_when_concurrent(self):
        base = ORSet().add("x", ("a", 1))
        remover = base.remove("x")              # saw only ("a", 1)
        adder = base.add("x", ("b", 1))         # concurrent fresh tag
        merged = remover.merge(adder)
        self.assertTrue(merged.contains("x"),
                        "a concurrent add must survive the remove")

    def test_readd_after_remove(self):
        s = ORSet().add("x", ("a", 1)).remove("x").add("x", ("a", 2))
        self.assertTrue(s.contains("x"))

    def test_remove_absent_element_is_noop(self):
        s = ORSet().add("x", ("a", 1))
        self.assertEqual(s.remove("y"), s)

    def test_merge_is_union_of_tags(self):
        a = ORSet().add("x", ("a", 1))
        b = ORSet().add("x", ("b", 1)).add("y", ("b", 2))
        merged = a.merge(b)
        self.assertEqual(merged.elements(), {"x", "y"})
        self.assertEqual(merged.adds["x"], {("a", 1), ("b", 1)})

    def test_join_laws_on_random_states(self):
        rng = random.Random(45)
        for _ in range(50):
            a, b, c = (self.random_state(rng) for _ in range(3))
            with self.subTest(a=a, b=b, c=c):
                self.assert_join_laws(a, b, c)

    def test_gossip_converges_to_the_join_of_all_events(self):
        """Replicas doing random ops with random gossip all end in the same state,
        and that state is the join of everything that happened."""
        rng = random.Random(7)
        for trial in range(10):
            n = 4
            states = [ORSet() for _ in range(n)]
            seq = [0] * n
            for _ in range(50):
                i = rng.randrange(n)
                if rng.random() < 0.65 or not states[i].elements():
                    seq[i] += 1
                    states[i] = states[i].add(rng.choice("xyz"), (i, seq[i]))
                else:
                    states[i] = states[i].remove(rng.choice(sorted(states[i].elements())))
            join = states[0]
            for s in states[1:]:
                join = join.merge(s)
            with self.subTest(trial=trial):
                converge(states, rng)
                self.assertTrue(all(s == join for s in states), "replicas diverged")

    def test_gossip_converges_for_counters(self):
        rng = random.Random(8)
        for trial in range(20):
            states = [GCounter() for _ in range(4)]
            for _ in range(30):
                i = rng.randrange(4)
                states[i] = states[i].increment(i, rng.randrange(3))
            join = states[0]
            for s in states[1:]:
                join = join.merge(s)
            with self.subTest(trial=trial):
                converge(states, rng)
                self.assertTrue(all(s == join for s in states))


class ConvergeTest(unittest.TestCase):
    def test_already_converged_takes_zero_rounds(self):
        states = [GCounter({"a": 1}), GCounter({"a": 1})]
        self.assertEqual(converge(states, random.Random(1)), 0)

    def test_one_round_is_enough_for_full_information(self):
        states = [GCounter({"a": 3}), GCounter({"a": 1})]
        self.assertEqual(converge(states, random.Random(1)), 1)
        self.assertEqual(states, [GCounter({"a": 3}), GCounter({"a": 3})])


if __name__ == "__main__":
    unittest.main()
