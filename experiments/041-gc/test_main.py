"""Contract tests for the collectors in main.py.

The same suite drives both collectors. The centrepiece is differential:
a plain dict graph that never collects is the oracle, a random mutator
drives both it and the heap, and after every collection the heap's live
graph must equal the model's reachable graph exactly.
"""

import random
import unittest

from main import Copying, MarkSweep, UseAfterFree

COLLECTORS = (MarkSweep, Copying)


class Model:
    """A heap that never collects: the reachability oracle."""

    def __init__(self):
        self.objects = {}   # uid -> {field: uid}
        self.roots = {}     # name -> uid
        self.counter = 0

    def alloc(self, fields=None):
        uid = f"o{self.counter}"
        self.counter += 1
        self.objects[uid] = dict(fields or {})
        return uid

    def set_field(self, uid, name, value):
        self.objects[uid][name] = value

    def clear_field(self, uid, name):
        del self.objects[uid][name]

    def root(self, name, uid):
        self.roots[name] = uid

    def unroot(self, name):
        del self.roots[name]

    def reachable(self):
        seen = set()
        stack = list(self.roots.values())
        while stack:
            uid = stack.pop()
            if uid in seen:
                continue
            seen.add(uid)
            stack.extend(self.objects[uid].values())
        return seen


def check_collection(case, heap, model):
    """Collect, then hold the heap to the model's reachable graph."""
    before = heap.live_count()
    stats = heap.collect()
    heap.check_integrity()

    reach = heap.reachable()
    case.assertEqual(reach, model.reachable(), "reachable sets disagree")
    for uid in reach:
        case.assertEqual(heap.fields_of(uid), model.objects[uid], uid)

    # Tightness: nothing unreachable survived, nothing live is duplicated.
    case.assertEqual(heap.live_count(), len(reach))
    # The stats must describe what actually happened.
    case.assertEqual(stats.visited, len(reach))
    case.assertEqual(stats.freed, before - len(reach))
    return stats


def drive(case, cls, seed, steps):
    """Run the random mutator; return the number of collections performed."""
    rng = random.Random(seed)
    h, m = cls(), Model()
    root_names = ["a", "b", "c"]
    collections = 0
    for _ in range(steps):
        live = h.live_objects()
        r = rng.random()
        if not live or r < 0.40:            # allocate, pointing into the live graph
            targets = rng.sample(live, min(len(live), rng.randint(0, 3)))
            fields = {f"f{i}": t for i, t in enumerate(targets)}
            uid = m.alloc({name: t.uid for name, t in fields.items()})
            h.alloc(uid, fields)
        elif r < 0.55:                     # mutate a field (or delete it)
            o = rng.choice(live)
            if o.fields:
                name = rng.choice(sorted(o.fields))
                if rng.random() < 0.5:
                    h.clear_field(o, name)
                    m.clear_field(o.uid, name)
                else:
                    t = rng.choice(live)
                    h.set_field(o, name, t)
                    m.set_field(o.uid, name, t.uid)
            else:
                t = rng.choice(live)
                h.set_field(o, "x", t)
                m.set_field(o.uid, "x", t.uid)
        elif r < 0.70:                     # install a root
            name = rng.choice(root_names)
            t = rng.choice(live)
            h.root(name, t)
            m.root(name, t.uid)
        elif r < 0.80:                     # drop a root
            name = rng.choice(root_names)
            if name in m.roots:
                h.unroot(name)
                m.unroot(name)
        else:                              # collect and compare
            check_collection(case, h, m)
            collections += 1
    check_collection(case, h, m)
    return collections + 1


class CollectorContract(unittest.TestCase):
    """The properties every collector must satisfy, whichever policy it uses."""

    collectors = COLLECTORS

    def test_cyclic_garbage_is_collected(self):
        # Reference counting cannot free this island; tracing must.
        for cls in self.collectors:
            with self.subTest(collector=cls.__name__):
                h = cls()
                a = h.alloc("a")
                b = h.alloc("b")
                h.set_field(a, "next", b)
                h.set_field(b, "next", a)
                h.root("r", a)
                h.collect()
                self.assertEqual(h.live_count(), 2)
                h.unroot("r")
                s = h.collect()
                self.assertEqual(h.live_count(), 0)
                self.assertEqual(s.freed, 2)

    def test_deep_chain_does_not_recurse(self):
        # 5000 objects is far past Python's recursion limit: a recursive
        # mark (or a recursive copy) blows the stack here.
        n = 5000
        for cls in self.collectors:
            with self.subTest(collector=cls.__name__):
                h = cls()
                prev = None
                for i in range(n):
                    prev = h.alloc(f"o{i}", {"next": prev} if prev else {})
                h.root("head", prev)
                h.collect()
                self.assertEqual(h.live_count(), n)
                h.unroot("head")
                h.collect()
                self.assertEqual(h.live_count(), 0)

    def test_identity_survives_repeated_collections(self):
        # A moving collector renames addresses, never objects: the same
        # uid and the same edges must come back after every collection,
        # with no duplicates.
        for cls in self.collectors:
            with self.subTest(collector=cls.__name__):
                h = cls()
                a = h.alloc("a")
                b = h.alloc("b", {"to": a})
                h.root("r", b)
                for _ in range(5):
                    h.collect()
                    a, b = h.resolve(a), h.resolve(b)
                    self.assertEqual({o.uid for o in h.live_objects()},
                                     {"a", "b"})
                    self.assertEqual(h.fields_of("b"), {"to": "a"})

    def test_collecting_twice_changes_nothing(self):
        for cls in self.collectors:
            with self.subTest(collector=cls.__name__):
                h = cls()
                a = h.alloc("a")
                b = h.alloc("b", {"to": a})
                h.root("r", b)
                h.collect()
                first = h.live_count()
                s = h.collect()
                self.assertEqual(h.live_count(), first)
                self.assertEqual(s.freed, 0)
                self.assertEqual(s.visited, 2)
                self.assertEqual(h.fields_of("b"), {"to": "a"})

    def test_resurrection_before_collection(self):
        # An unrooted object is garbage but still allocated: a handle can
        # store it back into the live graph, and then it must survive.
        for cls in self.collectors:
            with self.subTest(collector=cls.__name__):
                h = cls()
                anchor = h.alloc("anchor")
                h.root("r", anchor)
                ghost = h.alloc("ghost")
                h.set_field(anchor, "g", ghost)
                h.collect()
                self.assertEqual(h.live_count(), 2)
                self.assertIn("ghost", h.reachable())

    def test_use_after_free_is_loud(self):
        for cls in self.collectors:
            with self.subTest(collector=cls.__name__):
                h = cls()
                live = h.alloc("live")
                h.root("r", live)
                dead = h.alloc("dead")
                h.collect()
                with self.assertRaises(UseAfterFree):
                    h.set_field(dead, "x", live)
                with self.assertRaises(UseAfterFree):
                    h.root("r2", dead)

    def test_random_mutator_matches_model(self):
        for cls in self.collectors:
            for seed in range(5):
                with self.subTest(collector=cls.__name__, seed=seed):
                    collections = drive(self, cls, seed, steps=300)
                    self.assertGreaterEqual(
                        collections, 10,
                        "the run did not exercise the collector enough")


class MarkSweepPolicy(unittest.TestCase):
    """Non-moving: addresses are reused; the high-water mark never shrinks."""

    def test_addresses_are_reused(self):
        h = MarkSweep()
        h.root("r", h.alloc("keep"))
        for i in range(99):
            h.alloc(f"x{i}")
        h.collect()
        self.assertEqual(h.next_addr, 100)
        self.assertEqual(len(h.free), 99)
        for i in range(99):
            h.alloc(f"y{i}")
        # Everything came off the free list: the heap did not grow.
        self.assertEqual(h.next_addr, 100)
        self.assertEqual(h.free, [])
        h.check_integrity()

    def test_scan_cost_follows_the_heap(self):
        h = MarkSweep()
        h.root("r", h.alloc("live"))
        for i in range(999):
            h.alloc(f"g{i}")
        s = h.collect()
        self.assertEqual(s.visited, 1)
        self.assertEqual(s.scanned, 1000)   # the sweep sees the whole heap
        self.assertEqual(h.live_count(), 1)


class CopyingPolicy(unittest.TestCase):
    """Moving: semispace always compacts, at the price of half the space."""

    def test_always_compacts(self):
        h = Copying()
        h.root("r", h.alloc("keep"))
        for i in range(1000):
            h.alloc(f"g{i}")
        h.collect()
        self.assertEqual(h.live_count(), 1)

    def test_scan_cost_follows_the_live_set(self):
        h = Copying()
        h.root("r", h.alloc("live"))
        for i in range(999):
            h.alloc(f"g{i}")
        s = h.collect()
        self.assertEqual(s.visited, 1)
        self.assertEqual(s.scanned, 1)      # only what is copied is touched


    def test_allocation_after_collection_does_not_overwrite_live_objects(self):
        # The allocation pointer must continue after the copied region:
        # restarting it at 0 hands out addresses that are already
        # occupied, silently overwriting live objects.
        h = Copying()
        a = h.alloc("a")
        h.root("r", a)
        h.collect()
        before = {o.uid for o in h.live_objects()}
        h.alloc("b")
        self.assertEqual({o.uid for o in h.live_objects()}, before | {"b"})
        h.check_integrity()


if __name__ == "__main__":
    unittest.main()
