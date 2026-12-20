"""Tests for the LSM-tree store (experiment 033).

The two load-bearing properties:

- **Model agreement**: any sequence of puts, deletes, reopens and
  compactions must agree with a plain dict -- on every ``get`` and on the
  full sorted ``scan``.
- **No Bloom false negatives**: every written key is reported "maybe
  present"; false positives only cost a wasted disk read.

Recovery is tested through the WAL: a store whose memtable was never
flushed still has every acknowledged write after reopening, and a torn
tail (a crash mid-write) is cut without losing earlier records.
"""

import os
import random
import tempfile
import unittest

from lsm import DB, MISS, BloomFilter, SSTable


class BasicTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = tmp.name
        self.db = DB(self.directory, memtable_limit=8, compaction_threshold=4)
        self.addCleanup(self.db.close)

    def test_put_get(self):
        self.db.put("a", "1")
        self.assertEqual(self.db.get("a"), "1")
        self.assertIsNone(self.db.get("missing"))

    def test_overwrite(self):
        self.db.put("a", "1")
        self.db.put("a", "2")
        self.assertEqual(self.db.get("a"), "2")

    def test_delete(self):
        self.db.put("a", "1")
        self.db.delete("a")
        self.assertIsNone(self.db.get("a"))

    def test_delete_of_missing_key_is_harmless(self):
        self.db.delete("nope")
        self.assertIsNone(self.db.get("nope"))

    def test_non_strings_rejected(self):
        with self.assertRaises(TypeError):
            self.db.put("a", 1)
        with self.assertRaises(TypeError):
            self.db.put(1, "a")

    def test_scan_is_sorted(self):
        for key in ["b", "a", "d", "c"]:
            self.db.put(key, key.upper())
        self.assertEqual(list(self.db.scan()), [("a", "A"), ("b", "B"),
                                                ("c", "C"), ("d", "D")])

    def test_scan_bounds(self):
        for i in range(10):
            self.db.put(f"k{i}", str(i))
        keys = [key for key, _ in self.db.scan(start="k3", end="k6")]
        self.assertEqual(keys, ["k3", "k4", "k5"])


class TombstoneTests(unittest.TestCase):
    def test_tombstone_shadows_older_table(self):
        with tempfile.TemporaryDirectory() as d:
            db = DB(d, memtable_limit=2, compaction_threshold=100)
            db.put("k", "old")
            db.put("x", "1")   # flush: table with k=old
            db.delete("k")
            db.put("y", "2")   # flush: table with k=tombstone
            self.assertIsNone(db.get("k"))
            db.close()
            db = DB(d)         # and it survives a reopen
            self.assertIsNone(db.get("k"))
            self.assertEqual(db.get("x"), "1")
            db.close()


class BloomTests(unittest.TestCase):
    def test_no_false_negatives(self):
        bloom = BloomFilter.for_capacity(500)
        keys = [f"key-{i}" for i in range(500)]
        for key in keys:
            bloom.add(key)
        for key in keys:
            self.assertIn(key, bloom)

    def test_false_positive_rate_is_low(self):
        bloom = BloomFilter.for_capacity(500, fp_rate=0.01)
        for i in range(500):
            bloom.add(f"in-{i}")
        absent = [f"out-{i}" for i in range(2000)]
        false_positives = sum(1 for key in absent if key in bloom)
        self.assertLess(false_positives / len(absent), 0.05)


class SSTableTests(unittest.TestCase):
    def test_roundtrip_and_index_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "000001.sst")
            items = [(f"k{i:04d}", f"v{i}") for i in range(200)]
            SSTable.write(path, items)
            table = SSTable(path)
            self.assertEqual(table.count, 200)
            self.assertEqual(table.min_key, "k0000")
            self.assertEqual(table.max_key, "k0199")
            for key, value in items:
                self.assertEqual(table.get(key), value)
            self.assertEqual(table.get("a"), MISS)         # below min
            self.assertEqual(table.get("k0000x"), MISS)     # inside bounds, absent
            self.assertEqual(table.get("z"), MISS)         # above max
            self.assertEqual(list(table.items()), items)

    def test_rejects_unsorted_input(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(AssertionError):
                SSTable.write(os.path.join(d, "x.sst"), [("b", "1"), ("a", "2")])


class RecoveryTests(unittest.TestCase):
    def test_wal_replayed_on_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            db = DB(d, memtable_limit=1000)
            for i in range(20):
                db.put(f"k{i}", f"v{i}")
            db.delete("k5")
            db.put("k7", "new")
            db.close()  # no flush: everything is only in the WAL
            self.assertFalse(any(name.endswith(".sst") for name in os.listdir(d)))
            db = DB(d, memtable_limit=1000)
            self.assertIsNone(db.get("k5"))
            self.assertEqual(db.get("k7"), "new")
            self.assertEqual(db.get("k19"), "v19")
            db.close()

    def test_torn_wal_tail_is_cut(self):
        with tempfile.TemporaryDirectory() as d:
            db = DB(d, memtable_limit=1000)
            db.put("a", "1")
            db.close()
            with open(os.path.join(d, "wal.log"), "ab") as f:
                f.write(b'{"op": "put", "key": "b", "val')  # crash mid-write
            db = DB(d, memtable_limit=1000)
            self.assertEqual(db.get("a"), "1")
            self.assertIsNone(db.get("b"))
            db.put("c", "3")
            db.close()
            db = DB(d, memtable_limit=1000)  # tail was cut, so c is not lost
            self.assertEqual(db.get("c"), "3")
            db.close()


class CompactionTests(unittest.TestCase):
    def test_table_count_is_bounded(self):
        with tempfile.TemporaryDirectory() as d:
            db = DB(d, memtable_limit=4, compaction_threshold=4)
            for i in range(100):
                db.put(f"k{i:03d}", f"v{i}")
            self.assertLessEqual(len(db.tables), 4)
            db.close()

    def test_tombstones_dropped_by_full_compaction(self):
        with tempfile.TemporaryDirectory() as d:
            db = DB(d, memtable_limit=2, compaction_threshold=100)
            db.put("k", "1")
            db.put("x", "1")   # flush: k is on disk
            db.delete("k")
            db.put("y", "1")   # flush: k is a tombstone on disk
            db.compact()
            on_disk = [key for table in db.tables for key, _ in table.items()]
            self.assertNotIn("k", on_disk)
            self.assertIn("y", on_disk)
            db.close()
            db = DB(d)
            self.assertIsNone(db.get("k"))
            self.assertEqual(db.get("y"), "1")
            db.close()


class ModelTests(unittest.TestCase):
    def test_random_ops_match_dict(self):
        for seed in range(3):
            with tempfile.TemporaryDirectory() as d:
                db = DB(d, memtable_limit=6, compaction_threshold=3)
                model = {}
                rng = random.Random(seed)
                for step in range(300):
                    key = f"k{rng.randrange(40):02d}"
                    roll = rng.random()
                    if roll < 0.6:
                        value = f"v{rng.randrange(1000)}"
                        db.put(key, value)
                        model[key] = value
                    elif roll < 0.85:
                        db.delete(key)
                        model.pop(key, None)
                    else:
                        self.assertEqual(db.get(key), model.get(key),
                                         (seed, step, key))
                    if step % 60 == 59:
                        db.close()
                        db = DB(d, memtable_limit=6, compaction_threshold=3)
                        self.assertEqual(dict(db.scan()), model, (seed, step))
                self.assertEqual(dict(db.scan()), model, seed)
                db.close()


if __name__ == "__main__":
    unittest.main()
