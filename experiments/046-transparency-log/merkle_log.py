"""An RFC 6962-style Merkle transparency log, with monitored consistency.

A transparency log is append-only: entries are only ever added, and the
log's head is a signed commitment to (tree_size, root_hash).  Anyone can
check that an entry is in the log (an inclusion proof), and anyone who
remembers an older head can check that the newer tree still contains it
(a consistency proof).  A monitor does exactly that: it refuses any head
that cannot be proved consistent with the last one it saw, which is how a
log caught rewriting history -- a split view -- gets exposed.

Hashes are SHA-256 hex strings with RFC 6962's domain separation:

    leaf_hash(data)      = SHA256(0x00 || data)
    node_hash(left, right) = SHA256(0x01 || left || right)

The empty tree's root is SHA256() of the empty string.
"""

import argparse
import hashlib
import hmac

EMPTY_ROOT = hashlib.sha256(b"").hexdigest()


# ---------------------------------------------------------------------------
# Hashing primitives
# ---------------------------------------------------------------------------

def leaf_hash(data):
    """Hash one log entry."""
    return hashlib.sha256(b"\x00" + data).hexdigest()


def node_hash(left, right):
    """Hash an interior node from two child hashes (hex in, hex out)."""
    return hashlib.sha256(
        b"\x01" + bytes.fromhex(left) + bytes.fromhex(right)
    ).hexdigest()


def split_point(n):
    """Largest power of two strictly smaller than n (n >= 2).

    The RFC splits every non-leaf tree at this point: the left subtree is
    the largest perfect subtree that leaves a non-empty right subtree.
    """
    return 1 << ((n - 1).bit_length() - 1)


def mth(hashes):
    """Merkle Tree Hash, transcribed from the RFC's recursive definition.

    Kept as the reference implementation: it is obviously correct by
    inspection, and the incremental tree is tested against it.
    """
    n = len(hashes)
    if n == 0:
        return EMPTY_ROOT
    if n == 1:
        return hashes[0]
    k = split_point(n)
    return node_hash(mth(hashes[:k]), mth(hashes[k:]))


# ---------------------------------------------------------------------------
# The tree
# ---------------------------------------------------------------------------

class MerkleTree:
    """Append-only Merkle tree.

    The root is maintained incrementally with a frontier of perfect
    subtrees (the binary decomposition of the leaf count), so appending is
    O(log n) amortised instead of a full recomputation.  Proofs are
    addressed by leaf index and follow the RFC's PATH/SUBPROOF definitions.
    """

    def __init__(self):
        self.leaves = []          # leaf hashes, in order
        self._frontier = []       # perfect subtrees, left to right, decreasing
        self._cache = {}          # (lo, hi) -> subtree hash

    def __len__(self):
        return len(self.leaves)

    def append(self, data):
        """Add an entry; returns its leaf index."""
        index = len(self.leaves)
        self.leaves.append(leaf_hash(data))
        self._frontier.append(self.leaves[-1])
        # Merge equal-sized neighbours: the frontier is the binary
        # decomposition of the leaf count.
        m = len(self.leaves)
        while m % 2 == 0:
            right = self._frontier.pop()
            left = self._frontier.pop()
            self._frontier.append(node_hash(left, right))
            m //= 2
        return index

    def root(self):
        """Root hash from the frontier: fold the rightmost (smallest) up."""
        if not self._frontier:
            return EMPTY_ROOT
        root = self._frontier[-1]
        for h in reversed(self._frontier[:-1]):
            root = node_hash(h, root)
        return root

    def _mth(self, lo, hi):
        """Hash of leaves[lo:hi], memoised."""
        key = (lo, hi)
        if key not in self._cache:
            n = hi - lo
            if n == 1:
                self._cache[key] = self.leaves[lo]
            else:
                k = split_point(n)
                self._cache[key] = node_hash(self._mth(lo, lo + k),
                                             self._mth(lo + k, hi))
        return self._cache[key]

    def audit_path(self, index):
        """PATH(index): the sibling hashes from the leaf up to the root."""
        if not 0 <= index < len(self.leaves):
            raise IndexError(index)
        return self._path(index, 0, len(self.leaves))

    def _path(self, m, lo, hi):
        if hi - lo == 1:
            return []
        k = split_point(hi - lo)
        mid = lo + k
        if m < mid:
            return self._path(m, lo, mid) + [self._mth(mid, hi)]
        return self._path(m, mid, hi) + [self._mth(lo, mid)]

    def consistency_proof(self, old_size):
        """PROOF(old_size): hashes proving tree[0:old_size] is a prefix."""
        n = len(self.leaves)
        if not 0 < old_size <= n:
            raise ValueError(old_size)
        if old_size == n:
            return []
        return self._subproof(old_size, 0, n, True)

    def _subproof(self, m, lo, hi, b):
        # RFC 6962 SUBPROOF, over the segment leaves[lo:hi] with an old
        # tree of m leaves inside it.
        if m == hi - lo:
            return [] if b else [self._mth(lo, hi)]
        k = split_point(hi - lo)
        mid = lo + k
        if m <= k:
            return self._subproof(m, lo, mid, b) + [self._mth(mid, hi)]
        return self._subproof(m - k, mid, hi, False) + [self._mth(lo, mid)]


# ---------------------------------------------------------------------------
# Independent verifiers
# ---------------------------------------------------------------------------

def verify_inclusion(leaf, index, tree_size, proof, root):
    """Check that `leaf` (a leaf hash) is entry `index` of a tree of this size.

    Implements RFC 9162 2.1.3.2: walk the proof from the leaf towards the
    root, hashing on the correct side based on the index bits, and require
    the tree's remaining path to be exhausted exactly.
    """
    if tree_size == 0 or not 0 <= index < tree_size:
        return False
    fn, sn = index, tree_size - 1
    r = leaf
    for p in proof:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = node_hash(p, r)
            while fn and not fn & 1:
                fn >>= 1
                sn >>= 1
        else:
            r = node_hash(r, p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root


def verify_consistency(old_size, new_size, old_root, new_root, proof):
    """Check that the old tree is a prefix of the new tree.

    Implements RFC 9162 2.1.4.2 with two running roots: `fr` tracks the
    old tree, `sr` the new one.  The old tree's root has to be rebuilt
    exactly, which is what makes a rewritten history fail.
    """
    if old_size > new_size:
        return False
    if old_size == new_size:
        return proof == [] and old_root == new_root
    if old_size == 0:
        return proof == [] and old_root == EMPTY_ROOT
    nodes = list(proof)
    if old_size & (old_size - 1) == 0:      # power of two: old root is a node
        nodes = [old_root] + nodes
    if not nodes:
        return False
    fn, sn = old_size - 1, new_size - 1
    while fn & 1:
        fn >>= 1
        sn >>= 1
    fr = sr = nodes[0]
    for c in nodes[1:]:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            fr = node_hash(c, fr)
            sr = node_hash(c, sr)
            while fn and not fn & 1:
                fn >>= 1
                sn >>= 1
        else:
            sr = node_hash(sr, c)
        fn >>= 1
        sn >>= 1
    return sn == 0 and fr == old_root and sr == new_root


# ---------------------------------------------------------------------------
# The log and its monitors
# ---------------------------------------------------------------------------

class SignedTreeHead:
    """A log's commitment to its state: (size, root), HMAC-signed."""

    def __init__(self, size, root, timestamp, signature=None):
        self.size = size
        self.root = root
        self.timestamp = timestamp
        self.signature = signature

    def payload(self):
        return f"{self.size}:{self.root}:{self.timestamp}".encode()

    def sign(self, key):
        self.signature = hmac.new(key, self.payload(), hashlib.sha256).hexdigest()
        return self

    def verify(self, key):
        expected = hmac.new(key, self.payload(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(self.signature or "", expected)


class TransparencyLog:
    """An append-only log of entries with signed heads and proofs."""

    def __init__(self, key=b"demo-log-key"):
        self.tree = MerkleTree()
        self.entries = []
        self.key = key

    def add(self, entry):
        index = len(self.entries)
        self.entries.append(entry)
        self.tree.append(entry)
        return index

    def size(self):
        return len(self.entries)

    def root(self):
        return self.tree.root()

    def head(self, timestamp=0):
        return SignedTreeHead(self.size(), self.root(), timestamp).sign(self.key)

    def inclusion_proof(self, index):
        return self.tree.audit_path(index)

    def consistency_proof(self, old_size):
        return self.tree.consistency_proof(old_size)


class Monitor:
    """Remembers the last head it accepted and refuses inconsistent ones.

    This is the client-side half of the transparency guarantee: the log can
    say anything, but it cannot show this monitor two different histories
    that both extend what it already saw.
    """

    def __init__(self, log_key):
        self.log_key = log_key
        self.head = None
        self.alarms = []

    def update(self, head, log=None):
        """Check a new signed head.  Returns None if accepted, else the alarm."""
        if not head.verify(self.log_key):
            return self._alarm("bad signature: head was not signed by the log")
        if self.head is None:
            self.head = head
            return None
        if head.size < self.head.size:
            return self._alarm(f"rollback: {self.head.size} -> {head.size}")
        if head.size == self.head.size:
            if head.root != self.head.root:
                return self._alarm("split view: same size, different root")
            return None
        proof = log.consistency_proof(self.head.size) if log is not None else []
        if not verify_consistency(self.head.size, head.size,
                                  self.head.root, head.root, proof):
            return self._alarm(
                f"split view: no consistency proof {self.head.size} -> {head.size}")
        self.head = head
        return None

    def _alarm(self, message):
        self.alarms.append(message)
        return message


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

def demo(fork=False):
    """Walk through a log's life; optionally let it rewrite history."""
    log = TransparencyLog()
    for i in range(5):
        log.add(f"entry-{i}".encode())
    head = log.head(timestamp=100)
    print(f"log with {log.size()} entries, root {log.root()[:16]}...")

    proof = log.inclusion_proof(3)
    ok = verify_inclusion(leaf_hash(b"entry-3"), 3, log.size(), proof, head.root)
    print(f"  inclusion of entry 3 ({len(proof)} hashes): {'OK' if ok else 'FAIL'}")

    monitor = Monitor(log.key)
    monitor.update(head, log)
    print(f"  monitor accepted head at size {head.size}")

    for i in range(5, 8):
        log.add(f"entry-{i}".encode())
    head2 = log.head(timestamp=200)
    proof = log.consistency_proof(5)
    ok = verify_consistency(5, log.size(), head.root, head2.root, proof)
    print(f"  consistency 5 -> {log.size()} ({len(proof)} hashes): "
          f"{'OK' if ok else 'FAIL'}")
    monitor.update(head2, log)
    print(f"  monitor accepted head at size {head2.size}")

    if fork:
        forked = TransparencyLog()
        for i in range(9):
            entry = f"entry-{i}".encode()
            if i == 1:
                entry = b"entry-1 REWRITTEN"
            forked.add(entry)
        head3 = forked.head(timestamp=300)
        print(f"--fork: entry 1 was rewritten behind the monitor's back")
        ok = verify_inclusion(leaf_hash(b"entry-1 REWRITTEN"), 1, forked.size(),
                              forked.inclusion_proof(1), monitor.head.root)
        print(f"  inclusion in the old head: {'OK' if ok else 'REJECTED'}")
        alarm = monitor.update(head3, forked)
        print(f"  monitor: {'ALARM ' + alarm if alarm else 'accepted (!)'}")
    return monitor


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fork", action="store_true",
                        help="let the log rewrite history and watch the monitor")
    args = parser.parse_args(argv)
    monitor = demo(fork=args.fork)
    return 1 if monitor.alarms else 0


if __name__ == "__main__":
    raise SystemExit(main())
