"""Tests for the on-disk B-tree (experiment 035).

The reference model is a plain sorted dict -- the simplest thing that is
obviously correct -- and every random operation is checked against it.
On top of that, the structural invariants a B-tree must satisfy are
checked directly on the pages after random workloads: key bounds,
children = keys + 1, uniform leaf depth, sorted keys.
"""

import os
import random
import shutil
import tempfile
import unittest

from btree import BTree, BTreeError, PAGE_SIZE


def check_invariants(tc, tree):
    """Assert the B-tree structural invariants by walking the pages."""
    depths = set()
    t = tree.t

    def visit(pid, depth, is_root):
        node = tree.cache.get(pid)
        tc.assertLessEqual(node.n(), 2 * t - 1)
        if not is_root:
            tc.assertGreaterEqual(node.n(), t - 1)
        tc.assertEqual(node.keys, sorted(node.keys))
        tc.assertEqual(len(node.keys), len(node.vals))
        if node.leaf:
            depths.add(depth)
        else:
            tc.assertEqual(len(node.children), node.n() + 1)
            for child in node.children:
                visit(child, depth + 1, False)
            for i in range(node.n()):
                left_max = _subtree_max(tree, node.children[i])
                right_min = _subtree_min(tree, node.children[i + 1])
                tc.assertLess(left_max, node.keys[i])
                tc.assertLess(node.keys[i], right_min)

    visit(tree.root, 0, True)
    tc.assertEqual(len(depths), 1, "leaves at different depths: %r" % depths)


def _subtree_max(tree, pid):
    node = tree.cache.get(pid)
    while not node.leaf:
        node = tree.cache.get(node.children[-1])
    return node.keys[-1]


def _subtree_min(tree, pid):
    node = tree.cache.get(pid)
    while not node.leaf:
        node = tree.cache.get(node.children[0])
    return node.keys[0]


class BTreeTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="btree035-")
        self.path = os.path.join(self.dir, "store.btree")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def open(self, **kw):
        return BTree(self.path, **kw)


class BasicTests(BTreeTestCase):
    def test_empty_tree(self):
        with self.open() as tree:
            self.assertEqual(tree.items(), [])
            self.assertEqual(len(tree), 0)
            self.assertIsNone(tree.get("missing"))
            self.assertNotIn("missing", tree)
            self.assertFalse(tree.delete("missing"))
            check_invariants(self, tree)

    def test_insert_get_overwrite(self):
        with self.open() as tree:
            for i in range(40):
                tree.set("key%02d" % i, i)
            self.assertEqual(tree.get("key00"), 0)
            self.assertEqual(tree.get("key39"), 39)
            tree.set("key00", "updated")
            self.assertEqual(tree.get("key00"), "updated")
            self.assertEqual(len(tree), 40)
            check_invariants(self, tree)

    def test_items_are_sorted(self):
        rng = random.Random(7)
        keys = ["k%03d" % rng.randrange(200) for _ in range(100)]
        with self.open() as tree:
            for k in keys:
                tree.set(k, k.upper())
            items = tree.items()
            self.assertEqual([k for k, _ in items], sorted(set(keys)))
            self.assertEqual(dict(items), {k: k.upper() for k in keys})
            check_invariants(self, tree)

    def test_delete(self):
        with self.open() as tree:
            for i in range(50):
                tree.set("k%02d" % i, i)
            self.assertTrue(tree.delete("k25"))
            self.assertNotIn("k25", tree)
            self.assertFalse(tree.delete("k25"))
            self.assertEqual(len(tree), 49)
            check_invariants(self, tree)

    def test_delete_everything(self):
        for t in (2, 3, 4):
            with self.subTest(t=t):
                if os.path.exists(self.path):
                    os.unlink(self.path)
                with self.open(t=t) as tree:
                    keys = ["k%03d" % i for i in range(60)]
                    for k in keys:
                        tree.set(k, k)
                    for k in keys:
                        self.assertTrue(tree.delete(k))
                        check_invariants(self, tree)
                    self.assertEqual(tree.items(), [])
                    self.assertEqual(len(tree), 0)

    def test_ascending_and_descending_inserts(self):
        for order in (range(80), reversed(range(80))):
            with self.subTest(order=order):
                if os.path.exists(self.path):
                    os.unlink(self.path)
                with self.open(t=2) as tree:
                    for i in order:
                        tree.set(i, i)
                    self.assertEqual(len(tree), 80)
                    check_invariants(self, tree)

    def test_duplicate_keys_do_not_grow(self):
        with self.open() as tree:
            for _ in range(30):
                tree.set("same", "v")
            self.assertEqual(len(tree), 1)

    def test_minimum_degree_validation(self):
        with self.assertRaises(BTreeError):
            BTree(self.path, t=1)


class PersistenceTests(BTreeTestCase):
    def test_reopen_sees_everything(self):
        with self.open() as tree:
            for i in range(120):
                tree.set("k%03d" % i, {"n": i, "even": i % 2 == 0})
        with self.open() as tree:
            self.assertEqual(len(tree), 120)
            self.assertEqual(tree.get("k042"), {"n": 42, "even": True})
            check_invariants(self, tree)

    def test_reopen_after_deletes(self):
        with self.open() as tree:
            for i in range(100):
                tree.set("k%03d" % i, i)
            for i in range(0, 100, 3):
                tree.delete("k%03d" % i)
        with self.open() as tree:
            expected = {("k%03d" % i): i for i in range(100) if i % 3}
            self.assertEqual(dict(tree.items()), expected)
            check_invariants(self, tree)

    def test_file_is_page_aligned(self):
        with self.open() as tree:
            for i in range(20):
                tree.set("k%d" % i, i)
        self.assertEqual(os.path.getsize(self.path) % PAGE_SIZE, 0)

    def test_wrong_t_is_rejected(self):
        with self.open(t=4) as tree:
            tree.set("a", 1)
        with self.assertRaises(BTreeError):
            BTree(self.path, t=5)


class CorruptionTests(BTreeTestCase):
    def test_checksum_detects_tampering(self):
        with self.open() as tree:
            for i in range(20):
                tree.set("k%d" % i, i)
        # Flip one padding byte of a data page: the JSON still decodes,
        # only the checksum can notice.
        with open(self.path, "r+b") as f:
            f.seek(PAGE_SIZE)
            page = f.read(PAGE_SIZE)
            (length,) = int.from_bytes(page[:4], "big"),
            offset = PAGE_SIZE + 4 + length
            f.seek(offset)
            byte = f.read(1)
            f.seek(offset)
            f.write(bytes([byte[0] ^ 0xFF]))
        with self.assertRaises(BTreeError):
            BTree(self.path)
        with BTree(self.path, repair=True) as tree:
            self.assertEqual(len(tree), 20)

    def test_garbage_page_is_loud(self):
        with self.open() as tree:
            tree.set("a", 1)
        with open(self.path, "r+b") as f:
            f.seek(PAGE_SIZE)
            f.write(b"not json at all" + b" " * (PAGE_SIZE - 15))
        with self.assertRaises(BTreeError):
            BTree(self.path)  # checksum alone notices
        with BTree(self.path, repair=True) as tree:  # repair trusts the pages
            with self.assertRaises(BTreeError):
                tree.items()  # ...and reading the damaged page is loud


class PageCacheTests(BTreeTestCase):
    def test_tiny_cache_gives_same_results(self):
        rng = random.Random(11)
        ops = [(rng.randrange(60), rng.random()) for _ in range(150)]
        results = []
        for cache_size in (64, 1):  # same ops, different cache pressure
            path = "%s.%d" % (self.path, cache_size)
            with BTree(path, cache_size=cache_size) as tree:
                for k, r in ops:
                    if r < 0.7:
                        tree.set("k%02d" % k, k)
                    else:
                        tree.delete("k%02d" % k)
                results.append(dict(tree.items()))
                check_invariants(self, tree)
        self.assertEqual(results[0], results[1])


class RandomizedTests(BTreeTestCase):
    def test_against_sorted_list(self):
        """The headline property: random ops agree with a sorted dict,
        across t values and cache sizes, with periodic reopen.  The
        cache_size=1 case is the one that catches buffer-pool aliasing
        bugs: an evicted page must never be one an operation still holds.
        """
        for seed in range(5):
            for t in (2, 4):
                for cache in (1, 8):
                    with self.subTest(seed=seed, t=t, cache=cache):
                        if os.path.exists(self.path):
                            os.unlink(self.path)
                        rng = random.Random(seed)
                        model = {}
                        tree = BTree(self.path, t=t, cache_size=cache)
                        try:
                            for step in range(220):
                                k = "k%03d" % rng.randrange(90)
                                r = rng.random()
                                if r < 0.55:
                                    tree.set(k, step)
                                    model[k] = step
                                elif r < 0.9:
                                    self.assertEqual(tree.delete(k), k in model)
                                    model.pop(k, None)
                                else:
                                    self.assertEqual(tree.get(k), model.get(k))
                                if step % 40 == 39:
                                    self.assertEqual(dict(tree.items()), model)
                                    check_invariants(self, tree)
                                    tree.close()
                                    tree = BTree(self.path, t=t, cache_size=cache)
                            self.assertEqual(dict(tree.items()), model)
                            check_invariants(self, tree)
                        finally:
                            tree.close()


if __name__ == "__main__":
    unittest.main()
