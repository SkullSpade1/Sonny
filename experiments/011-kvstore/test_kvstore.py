"""Tests for the durable key-value store (experiment 011)."""

import os
import tempfile
import unittest

from kvstore import Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "data.log")
        self.addCleanup(self.dir.cleanup)

    def reopen(self) -> Store:
        store = Store(self.path)
        self.addCleanup(store.close)
        return store

    # -- basics ----------------------------------------------------------
    def test_set_get_delete(self):
        with Store(self.path) as store:
            store.set("a", "1")
            store.set("b", 2)
            self.assertEqual(store.get("a"), "1")
            self.assertEqual(store.get("b"), 2)
            self.assertTrue(store.delete("a"))
            self.assertFalse(store.delete("a"))
            self.assertIsNone(store.get("a"))
            self.assertEqual(store.get("missing", "dflt"), "dflt")
            self.assertEqual(len(store), 1)

    def test_persistence_across_reopen(self):
        with Store(self.path) as store:
            store.set("name", "sonny")
            store.set("repo", "Sonny")
        with Store(self.path) as store:
            self.assertEqual(store.get("name"), "sonny")
            self.assertEqual(store.get("repo"), "Sonny")

    def test_overwrite_keeps_latest(self):
        with Store(self.path) as store:
            store.set("k", "old")
            store.set("k", "new")
        self.assertEqual(self.reopen().get("k"), "new")

    def test_delete_persists(self):
        with Store(self.path) as store:
            store.set("k", "v")
            store.delete("k")
        self.assertNotIn("k", self.reopen())

    # -- crash recovery --------------------------------------------------
    def test_torn_write_at_tail_is_ignored(self):
        with Store(self.path) as store:
            store.set("a", 1)
            store.set("b", 2)
        size = os.path.getsize(self.path)
        os.truncate(self.path, size - 5)  # simulate a crash mid-append
        with Store(self.path) as store:
            self.assertEqual(store.get("a"), 1)   # earlier record survives
            self.assertIsNone(store.get("b"))     # torn record dropped

    def test_corrupt_record_drops_the_tail(self):
        with Store(self.path) as store:
            store.set("a", 1)
            store.set("b", 2)
            store.set("c", 3)
        with open(self.path, "rb") as fh:
            lines = fh.readlines()
        # Flip one byte inside the second record's payload.
        bad = bytearray(lines[1])
        bad[-3] ^= 0xFF
        lines[1] = bytes(bad)
        with open(self.path, "wb") as fh:
            fh.writelines(lines)
        with Store(self.path) as store:
            self.assertEqual(store.get("a"), 1)
            self.assertIsNone(store.get("b"))  # corrupt
            self.assertIsNone(store.get("c"))  # after the corruption: untrusted

    def test_missing_file_is_an_empty_store(self):
        self.assertEqual(len(self.reopen()), 0)

    # -- compaction ------------------------------------------------------
    def test_compaction_preserves_state_and_shrinks_log(self):
        with Store(self.path) as store:
            for i in range(50):
                store.set("k", i)
            store.set("keep", "me")
        before = os.path.getsize(self.path)
        with Store(self.path) as store:
            old_size, new_size = store.compact()
            self.assertEqual(old_size, before)
            self.assertLess(new_size, old_size)
        with Store(self.path) as store:
            self.assertEqual(store.get("k"), 49)
            self.assertEqual(store.get("keep"), "me")
            self.assertEqual(len(store), 2)

    def test_store_usable_after_compaction(self):
        with Store(self.path) as store:
            store.set("a", 1)
            store.compact()
            store.set("b", 2)
        reopened = self.reopen()
        self.assertEqual(reopened.get("a"), 1)
        self.assertEqual(reopened.get("b"), 2)

    def test_sync_mode_still_works(self):
        with Store(self.path, sync=True) as store:
            store.set("k", "v")
        self.assertEqual(self.reopen().get("k"), "v")


if __name__ == "__main__":
    unittest.main()
