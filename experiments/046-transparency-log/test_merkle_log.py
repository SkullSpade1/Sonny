import contextlib
import hashlib
import io
import unittest

from merkle_log import (EMPTY_ROOT, MerkleTree, Monitor, SignedTreeHead,
                        TransparencyLog, demo, leaf_hash, main, mth, node_hash,
                        split_point, verify_consistency, verify_inclusion)


def build(n):
    tree = MerkleTree()
    for i in range(n):
        tree.append(f"leaf-{i}".encode())
    return tree


def make_log(entries):
    log = TransparencyLog()
    for e in entries:
        log.add(e)
    return log


class TestHashing(unittest.TestCase):
    def test_empty_root(self):
        self.assertEqual(mth([]), hashlib.sha256(b"").hexdigest())
        self.assertEqual(MerkleTree().root(), EMPTY_ROOT)

    def test_domain_separation(self):
        # Leaves and interior nodes hash different prefixes, so a leaf
        # hash can never be reinterpreted as a node hash.
        self.assertEqual(leaf_hash(b"x"), hashlib.sha256(b"\x00x").hexdigest())
        a, b = leaf_hash(b"a"), leaf_hash(b"b")
        self.assertEqual(node_hash(a, b),
                         hashlib.sha256(b"\x01" + bytes.fromhex(a)
                                        + bytes.fromhex(b)).hexdigest())

    def test_split_point(self):
        self.assertEqual([split_point(n) for n in range(2, 10)],
                         [1, 2, 2, 4, 4, 4, 4, 8])


class TestTree(unittest.TestCase):
    def test_incremental_root_matches_recursive(self):
        for n in range(65):
            tree = build(n)
            self.assertEqual(tree.root(), mth(tree.leaves), n)

    def test_append_returns_indices(self):
        tree = MerkleTree()
        self.assertEqual([tree.append(b"a"), tree.append(b"b")], [0, 1])

    def test_audit_path_verifies(self):
        for n in range(1, 34):
            tree = build(n)
            root = tree.root()
            for i in range(n):
                proof = tree.audit_path(i)
                self.assertTrue(
                    verify_inclusion(tree.leaves[i], i, n, proof, root), (n, i))

    def test_audit_path_length(self):
        tree = build(8)
        self.assertEqual([len(tree.audit_path(i)) for i in range(8)], [3] * 8)
        tree = build(9)
        self.assertEqual([len(tree.audit_path(i)) for i in range(8)], [4] * 8)
        self.assertEqual(len(tree.audit_path(8)), 1)

    def test_out_of_range(self):
        tree = build(3)
        self.assertRaises(IndexError, tree.audit_path, 3)
        self.assertRaises(IndexError, tree.audit_path, -1)
        self.assertRaises(ValueError, tree.consistency_proof, 0)
        self.assertRaises(ValueError, tree.consistency_proof, 4)


class TestInclusionVerifier(unittest.TestCase):
    def test_rejects_tampering(self):
        tree = build(11)
        root, leaf, proof = tree.root(), tree.leaves[5], tree.audit_path(5)
        self.assertTrue(verify_inclusion(leaf, 5, 11, proof, root))
        for j in range(len(proof)):
            bad = list(proof)
            bad[j] = "00" * 32
            self.assertFalse(verify_inclusion(leaf, 5, 11, bad, root), j)
        self.assertFalse(verify_inclusion(leaf_hash(b"other"), 5, 11, proof, root))
        self.assertFalse(verify_inclusion(leaf, 4, 11, proof, root))
        self.assertFalse(verify_inclusion(leaf, 5, 11, proof[:-1], root))
        self.assertFalse(verify_inclusion(leaf, 5, 11, proof + [proof[0]], root))
        self.assertFalse(verify_inclusion(leaf, 5, 11, proof, EMPTY_ROOT))

    def test_edge_cases(self):
        tree = build(1)
        self.assertTrue(verify_inclusion(tree.leaves[0], 0, 1, [], tree.root()))
        self.assertFalse(verify_inclusion(tree.leaves[0], 0, 0, [], tree.root()))
        self.assertFalse(verify_inclusion(tree.leaves[0], 1, 1, [], tree.root()))


class TestConsistencyVerifier(unittest.TestCase):
    def test_all_pairs_verify(self):
        for n in range(1, 34):
            tree = build(n)
            root_n = tree.root()
            for m in range(1, n + 1):
                proof = tree.consistency_proof(m)
                self.assertTrue(
                    verify_consistency(m, n, mth(tree.leaves[:m]), root_n, proof),
                    (m, n, len(proof)))

    def test_power_of_two_old_sizes(self):
        # These take the branch where the old root is prepended to the proof.
        tree = build(32)
        root = tree.root()
        for m in (1, 2, 4, 8, 16):
            proof = tree.consistency_proof(m)
            self.assertTrue(
                verify_consistency(m, 32, mth(tree.leaves[:m]), root, proof), m)

    def test_rejects_tampering(self):
        tree = build(13)
        root, old = tree.root(), mth(tree.leaves[:6])
        proof = tree.consistency_proof(6)
        self.assertTrue(verify_consistency(6, 13, old, root, proof))
        for j in range(len(proof)):
            bad = list(proof)
            bad[j] = "11" * 32
            self.assertFalse(verify_consistency(6, 13, old, root, bad), j)
            self.assertFalse(verify_consistency(6, 13, old, root, proof[:j]), j)
        self.assertFalse(verify_consistency(6, 13, mth(tree.leaves[:5]), root, proof))
        self.assertFalse(verify_consistency(6, 13, old, mth(tree.leaves[:12]), proof))
        self.assertFalse(verify_consistency(6, 13, old, root, proof + [proof[0]]))

    def test_equal_sizes(self):
        tree = build(4)
        root = tree.root()
        self.assertTrue(verify_consistency(4, 4, root, root, []))
        self.assertFalse(verify_consistency(4, 4, root, mth(tree.leaves[:3]), []))
        self.assertFalse(verify_consistency(4, 4, root, root, [root]))

    def test_empty_old_tree(self):
        new = build(5).root()
        self.assertTrue(verify_consistency(0, 5, EMPTY_ROOT, new, []))
        self.assertFalse(verify_consistency(0, 5, "ab" * 32, new, []))

    def test_fork_fails_when_it_rewrites_seen_history(self):
        honest = build(6)
        forked = MerkleTree()
        for i in range(8):
            forked.append(b"forged" if i == 3 else f"leaf-{i}".encode())
        proof = forked.consistency_proof(6)
        self.assertFalse(
            verify_consistency(6, 8, honest.root(), forked.root(), proof))

    def test_fork_after_the_head_is_invisible(self):
        # A log that forks *after* the size a client has seen still passes
        # consistency -- the old tree really is a prefix.  This is the
        # documented limit: catching it needs gossip or an inclusion check.
        honest = build(6)
        forked = MerkleTree()
        for i in range(6):
            forked.append(f"leaf-{i}".encode())
        forked.append(b"different-leaf-6")
        proof = forked.consistency_proof(6)
        self.assertTrue(
            verify_consistency(6, 7, honest.root(), forked.root(), proof))
        self.assertFalse(verify_inclusion(forked.leaves[6], 6, 7,
                                          forked.audit_path(6), honest.root()))


class TestMonitor(unittest.TestCase):
    def test_accepts_honest_growth(self):
        log = make_log([f"entry-{i}".encode() for i in range(4)])
        mon = Monitor(log.key)
        self.assertIsNone(mon.update(log.head(1), log))
        self.assertEqual(mon.head.size, 4)
        for i in range(4, 9):
            log.add(f"entry-{i}".encode())
        self.assertIsNone(mon.update(log.head(2), log))
        self.assertEqual(mon.head.size, 9)
        self.assertEqual(mon.alarms, [])

    def test_repeated_head_is_ok(self):
        log = make_log([b"a", b"b"])
        mon = Monitor(log.key)
        head = log.head(1)
        mon.update(head, log)
        self.assertIsNone(mon.update(head, log))

    def test_detects_same_size_fork(self):
        log = make_log([b"a", b"b", b"c"])
        mon = Monitor(log.key)
        mon.update(log.head(1), log)
        fake = SignedTreeHead(log.size(), "00" * 32, 1).sign(log.key)
        alarm = mon.update(fake, log)
        self.assertIn("split view", alarm)
        self.assertEqual(mon.head.root, log.root())  # the old head is kept

    def test_detects_rewritten_history(self):
        log = make_log([f"entry-{i}".encode() for i in range(6)])
        mon = Monitor(log.key)
        mon.update(log.head(1), log)
        forked = make_log([f"entry-{i}".encode() for i in range(8)])
        forked.entries[2] = b"entry-2 REWRITTEN"
        forked.tree = MerkleTree()
        for e in forked.entries:
            forked.tree.append(e)
        alarm = mon.update(forked.head(2), forked)
        self.assertIn("split view", alarm)

    def test_unseen_fork_is_invisible(self):
        log = make_log([f"entry-{i}".encode() for i in range(6)])
        mon = Monitor(log.key)
        old_head = log.head(1)
        mon.update(old_head, log)
        forked = make_log([f"entry-{i}".encode() for i in range(6)]
                          + [b"entry-6 REWRITTEN", b"entry-7"])
        self.assertIsNone(mon.update(forked.head(2), forked))
        # ... but the forked entry cannot prove into the old head:
        self.assertFalse(verify_inclusion(leaf_hash(b"entry-6 REWRITTEN"), 6, 8,
                                          forked.inclusion_proof(6),
                                          old_head.root))

    def test_rejects_bad_signature(self):
        log = make_log([b"a"])
        mon = Monitor(log.key)
        forged = SignedTreeHead(1, log.root(), 0).sign(b"wrong-key")
        alarm = mon.update(forged, log)
        self.assertIn("signature", alarm)
        self.assertIsNone(mon.head)

    def test_rejects_rollback(self):
        log = make_log([b"a", b"b", b"c"])
        mon = Monitor(log.key)
        old_head = log.head(1)
        mon.update(old_head, log)
        for e in (b"d", b"e"):
            log.add(e)
        mon.update(log.head(2), log)
        alarm = mon.update(old_head, log)
        self.assertIn("rollback", alarm)


class TestDemo(unittest.TestCase):
    def run_demo(self, fork):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            monitor = demo(fork=fork)
        return buf.getvalue(), monitor

    def test_honest_demo(self):
        out, mon = self.run_demo(False)
        self.assertIn("OK", out)
        self.assertNotIn("ALARM", out)
        self.assertEqual(mon.alarms, [])

    def test_fork_demo(self):
        out, mon = self.run_demo(True)
        self.assertIn("REJECTED", out)
        self.assertIn("ALARM", out)
        self.assertTrue(mon.alarms)

    def test_main_exit_status(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main([]), 0)
            self.assertEqual(main(["--fork"]), 1)


if __name__ == "__main__":
    unittest.main()
