"""Tests for the on-disk B-tree with a free list (experiment 039).

The reference model is a plain sorted dict -- the simplest thing that is
obviously correct -- and every random operation is checked against it.
On top of that, the structural invariants a B-tree must satisfy are
checked directly on the pages after random workloads: key bounds,
children = keys + 1, uniform leaf depth, sorted keys.

The free list gets its own accounting invariant: at any moment, every
page in the file is exactly one of {meta, reachable from the root, on
the free list} -- no page leaks out of both, none is shared, none is
lost.  That one equation is what a free list has to get right.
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


def _tree_pids(tree):
    """Every page id reachable from the root, as a set (asserting uniqueness)."""
    seen = set()

    def visit(pid):
        if pid in seen:
            raise AssertionError("page %d reachable twice from the root" % pid)
        seen.add(pid)
        node = tree.cache.get(pid)
        if not node.leaf:
            for child in node.children:
                visit(child)

    visit(tree.root)
    tree.cache.release_all()
    return seen


def check_free_list(tc, tree):
    """meta + tree pages + free pages == every page in the file, disjointly."""
    total = os.path.getsize(tree.path) // PAGE_SIZE
    in_tree = _tree_pids(tree)
    free = tree._free_ids()
    tc.assertEqual(len(free), len(set(free)), "duplicate page on the free list")
    tc.assertFalse(in_tree & set(free), "page is both in the tree and free")
    tc.assertEqual(in_tree | set(free) | {0}, set(range(total)),
                   "page leaked (in neither the tree nor the free list)")


class BTreeTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="btree039-")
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
                                    check_free_list(self, tree)
                                    tree.close()
                                    tree = BTree(self.path, t=t, cache_size=cache)
                            self.assertEqual(dict(tree.items()), model)
                            check_invariants(self, tree)
                        finally:
                            tree.close()


class FreeListTests(BTreeTestCase):
    def fill(self, tree, n):
        for i in range(n):
            tree.set("k%03d" % i, i)

    def test_delete_all_frees_every_page(self):
        for t in (2, 3, 4):
            with self.subTest(t=t):
                if os.path.exists(self.path):
                    os.unlink(self.path)
                with self.open(t=t) as tree:
                    self.fill(tree, 120)
                    check_free_list(self, tree)
                    for i in range(120):
                        tree.delete("k%03d" % i)
                    self.assertEqual(tree.items(), [])
                    self.assertEqual(_tree_pids(tree), {tree.root})
                    total = os.path.getsize(self.path) // PAGE_SIZE
                    self.assertEqual(len(tree._free_ids()), total - 2)
                    check_free_list(self, tree)

    def test_reinsert_after_delete_all_does_not_grow(self):
        with self.open(t=2) as tree:
            keys = ["k%03d" % i for i in range(200)]
            for k in keys:
                tree.set(k, k)
            size = os.path.getsize(self.path)
            for k in keys:
                tree.delete(k)
            for k in keys:
                tree.set(k, k)
            self.assertEqual(os.path.getsize(self.path), size,
                             "reinsertion grew the file instead of reusing pages")
            self.assertEqual(len(tree), 200)
            check_free_list(self, tree)

    def test_stable_keyspace_reuses_pages(self):
        rng = random.Random(5)
        model = {}
        with self.open(t=2, cache_size=4) as tree:
            for step in range(3000):
                k = "k%03d" % rng.randrange(120)
                if k in model and (len(model) > 90 or rng.random() < 0.4):
                    tree.delete(k)
                    model.pop(k)
                else:
                    tree.set(k, step)
                    model[k] = step
                if step == 1499:
                    appends_mid = tree.page_appends
                    reuses_mid = tree.page_reuses
            self.assertEqual(dict(tree.items()), model)
            # After warm-up the file is essentially settled: the in-use page
            # count fluctuates but its peak barely moves, so nearly every
            # split is served from the free list.  (No exact bound exists --
            # in-use pages can always reach a new high -- so the assertion
            # is on the amortized behavior: lots of reuse, almost no growth.)
            self.assertGreater(tree.page_reuses - reuses_mid, 100)
            self.assertLessEqual(tree.page_appends - appends_mid, 3)
            check_free_list(self, tree)

    def test_free_list_persists_across_reopen(self):
        with self.open(t=2) as tree:
            self.fill(tree, 150)
            for i in range(150):
                tree.delete("k%03d" % i)
            free_before = sorted(tree._free_ids())
            size = os.path.getsize(self.path)
        self.assertTrue(free_before)
        with self.open(t=2) as tree:
            self.assertEqual(sorted(tree._free_ids()), free_before)
            self.fill(tree, 150)
            self.assertEqual(os.path.getsize(self.path), size)
            check_free_list(self, tree)

    def test_free_list_cycle_is_loud(self):
        from btree import _encode_page
        with self.open(t=2) as tree:
            self.fill(tree, 50)
            for i in range(50):
                tree.delete("k%03d" % i)
            head = tree.free_head
        self.assertIsNotNone(head)
        with open(self.path, "r+b") as f:  # point the head at itself
            f.seek(head * PAGE_SIZE)
            f.write(_encode_page({"free_next": head}))
        with BTree(self.path, t=2, repair=True) as tree:
            with self.assertRaises(BTreeError):
                tree._free_ids()


if __name__ == "__main__":
    unittest.main()
