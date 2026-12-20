"""039 -- an on-disk B-tree with a free list.

Depth on 035.  The same B-tree, page cache and checksummed file, plus a
free list: pages abandoned by merges and root collapses are pushed onto
a linked list threaded through the pages themselves, and later splits
pop from it instead of appending.  A workload whose peak tree size has
already been seen stops growing the file entirely.

The free list head lives in the meta page.  A free page's body is
{"free_next": <page id or null>}; free pages are never in the node
cache, so a stale cached node can never be written over a reused page.

Crash note: freeing writes the marker first and the meta page (with the
new head) only on close, so a crash loses free pages -- a leak, never a
page shared between the tree and the free list.

The in-memory shape is the classic B-tree of order `t` (minimum degree):

  * every node holds between t-1 and 2t-1 keys (the root may hold fewer),
  * an internal node with k keys has k+1 children,
  * all leaves sit at the same depth,
  * every key has its value beside it, wherever in the tree it lives.

Inserts split full children on the way down (CLRS 18.2).  Deletes are
also top-down (CLRS 18.3): before descending into a child, make sure it
has at least t keys by borrowing from a sibling or merging; then delete
from a leaf and, for a key found in an internal node, swap it with its
predecessor first.  The only fix-up afterwards is collapsing an empty
root.

On disk, page i occupies bytes [i*PAGE_SIZE, (i+1)*PAGE_SIZE):
  * page 0 is the meta page -- magic, t, root id, free-list head, and a
    checksum of all data pages;
  * every other page is one node: a 4-byte big-endian length, JSON, zero
    padding.
The checksum is refreshed on close().  An unclean shutdown leaves a
stale checksum, and open() then refuses the file until repair=True is
passed -- the same explicit choice a real system makes with fsck.
"""

import hashlib
import json
import os

PAGE_SIZE = 256
MAGIC = "sonny-btree-039"


class BTreeError(Exception):
    """Raised for corrupt files and invalid arguments."""


# ---------------------------------------------------------------- nodes

class _Node:
    __slots__ = ("leaf", "keys", "vals", "children")

    def __init__(self, leaf=True):
        self.leaf = leaf
        self.keys = []      # sorted
        self.vals = []      # parallel to keys
        self.children = []  # page ids, internal nodes only

    def n(self):
        return len(self.keys)

    def to_body(self):
        body = {"leaf": self.leaf, "keys": self.keys, "vals": self.vals}
        if not self.leaf:
            body["children"] = self.children
        return body

    @classmethod
    def from_body(cls, body):
        node = cls(leaf=body["leaf"])
        node.keys = list(body["keys"])
        node.vals = list(body["vals"])
        if not node.leaf:
            node.children = list(body["children"])
        return node


def _encode_page(body):
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload = len(raw).to_bytes(4, "big") + raw
    if len(payload) > PAGE_SIZE:
        raise BTreeError("node does not fit in a page (%d > %d bytes)"
                         % (len(payload), PAGE_SIZE))
    return payload.ljust(PAGE_SIZE, b"\0")


def _decode_page(page):
    if len(page) != PAGE_SIZE:
        raise BTreeError("short page: %d bytes" % len(page))
    (length,) = int.from_bytes(page[:4], "big"),
    if length > PAGE_SIZE - 4:
        raise BTreeError("bad page length prefix: %d" % length)
    try:
        return json.loads(page[4:4 + length].decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise BTreeError("unreadable page: %s" % exc) from None


def _lower_bound(keys, key):
    lo, hi = 0, len(keys)
    while lo < hi:
        mid = (lo + hi) // 2
        if keys[mid] < key:
            lo = mid + 1
        else:
            hi = mid
    return lo


# ---------------------------------------------------------------- cache

class _PageCache:
    """Fixed-capacity LRU of page id -> _Node, writing through to disk.

    Pages handed out by get() are *pinned* until release_all(): an
    operation holds a parent and child at once, so evicting one of them
    mid-operation would silently lose its edits.  When every page is
    pinned the cache overflows its capacity temporarily -- a real buffer
    pool behaves the same way, and the pin set is cleared between
    operations.
    """

    def __init__(self, fileobj, capacity=64):
        self.file = fileobj
        self.capacity = capacity
        self._map = {}
        self._order = []  # page ids, least recently used first
        self._pins = {}

    def get(self, pid):
        node = self._map.get(pid)
        if node is None:
            node = self._read(pid)
            self._map[pid] = node
            self._order.append(pid)
        else:
            self._order.remove(pid)
            self._order.append(pid)
        self._pins[pid] = self._pins.get(pid, 0) + 1
        self._evict()
        return node

    def release_all(self):
        self._pins.clear()
        self._evict()

    def _read(self, pid):
        self.file.seek(pid * PAGE_SIZE)
        page = self.file.read(PAGE_SIZE)
        if len(page) != PAGE_SIZE:
            raise BTreeError("page %d is past the end of the file" % pid)
        return _Node.from_body(_decode_page(page))

    def _put(self, pid, node):
        self._map[pid] = node
        self._order = [p for p in self._order if p != pid] + [pid]
        self._evict()

    def _evict(self):
        while len(self._order) > self.capacity:
            for pid in self._order:
                if pid not in self._pins:
                    self._order.remove(pid)
                    self._write(pid, self._map.pop(pid))
                    break
            else:
                return  # everything pinned: soft overflow until release

    def new_page(self, node):
        """Append a fresh page at the end of the file, cache and pin it."""
        self.file.seek(0, os.SEEK_END)
        size = self.file.tell()
        if size % PAGE_SIZE:
            raise BTreeError("file size is not a multiple of the page size")
        pid = size // PAGE_SIZE
        self.install(pid, node)
        return pid

    def install(self, pid, node):
        """Cache and pin `node` under an existing page id, writing it out."""
        self._pins[pid] = self._pins.get(pid, 0) + 1  # pin before _put evicts
        self._put(pid, node)
        self._write(pid, node)

    def discard(self, pid):
        """Drop a page from the cache without writing it (it is being freed).

        Any pin count is left alone: release_all() clears pins between
        operations, and a page nobody references can never be fetched
        again under this id until it is re-allocated.
        """
        self._map.pop(pid, None)
        if pid in self._order:
            self._order.remove(pid)

    def flush(self):
        for pid in list(self._order):
            self._write(pid, self._map[pid])

    def _write(self, pid, node):
        self.file.seek(pid * PAGE_SIZE)
        self.file.write(_encode_page(node.to_body()))
        self.file.flush()


# ---------------------------------------------------------------- tree

class BTree:
    """A file-backed B-tree over string keys and JSON-able values.

    `t` is the minimum degree: nodes hold t-1 .. 2t-1 keys.
    """

    def __init__(self, path, t=4, cache_size=64, repair=False):
        if t < 2:
            raise BTreeError("minimum degree must be >= 2")
        self.path = path
        self.t = t
        self.free_head = None  # page id or None; head of the free list
        self.page_appends = 0  # fresh pages appended (free list was empty)
        self.page_reuses = 0   # pages popped off the free list
        self._file = open(path, "r+b" if os.path.exists(path) else "w+b")
        self.cache = _PageCache(self._file, capacity=cache_size)
        try:
            self._load_or_init(repair)
        except Exception:
            self._file.close()
            raise

    # -- lifecycle ------------------------------------------------

    def _load_or_init(self, repair):
        self._file.seek(0, os.SEEK_END)
        if self._file.tell() == 0:
            self.root = 1                     # page 0 is reserved for meta
            self._write_meta(checksum="")      # placeholder, fixes the size
            self._alloc_node(_Node(leaf=True))
            self._write_meta(checksum=self._tree_checksum())
            return
        meta = _decode_page(self._read_page(0))
        if meta.get("magic") != MAGIC:
            raise BTreeError("not a B-tree file: %r" % self.path)
        if meta["t"] != self.t:
            raise BTreeError("file was written with t=%d, opened with t=%d"
                             % (meta["t"], self.t))
        self.root = meta["root"]
        self.free_head = meta.get("free")
        actual = self._tree_checksum()
        if meta["checksum"] != actual:
            if repair:
                self._write_meta(checksum=actual)
            else:
                raise BTreeError(
                    "checksum mismatch: the file may be corrupt or was not "
                    "closed cleanly (pass repair=True to accept it)")

    def _read_page(self, pid):
        self._file.seek(pid * PAGE_SIZE)
        return self._file.read(PAGE_SIZE)

    def _write_meta(self, checksum):
        payload = _encode_page({"magic": MAGIC, "t": self.t,
                                "root": self.root, "free": self.free_head,
                                "checksum": checksum})
        self._file.seek(0)
        self._file.write(payload)
        self._file.flush()

    # -- page allocation -----------------------------------------

    def _alloc_node(self, node):
        """Put `node` on a free page if one exists, else append a new page."""
        if self.free_head is None:
            self.page_appends += 1
            return self.cache.new_page(node)
        self.page_reuses += 1
        pid = self.free_head
        body = _decode_page(self._read_page(pid))
        self.free_head = body.get("free_next")
        self.cache.install(pid, node)
        return pid

    def _free_page(self, pid):
        """Push `pid` onto the free list: its body becomes the next pointer."""
        self.cache.discard(pid)
        payload = _encode_page({"free_next": self.free_head})
        self._file.seek(pid * PAGE_SIZE)
        self._file.write(payload)
        self._file.flush()
        self.free_head = pid

    def _free_ids(self):
        """Walk the free list (for tests and diagnostics), cycle-safe."""
        limit = os.path.getsize(self.path) // PAGE_SIZE
        out, pid = [], self.free_head
        while pid is not None:
            if len(out) > limit:
                raise BTreeError("free list cycle")
            out.append(pid)
            pid = _decode_page(self._read_page(pid)).get("free_next")
        return out

    def _tree_checksum(self):
        self.cache.flush()
        h = hashlib.sha256()
        self._file.seek(PAGE_SIZE)
        while True:
            chunk = self._file.read(PAGE_SIZE * 64)
            if not chunk:
                break
            h.update(chunk)
        return h.hexdigest()

    def close(self):
        if not self._file.closed:
            self.cache.flush()
            self._write_meta(checksum=self._tree_checksum())
            self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- reads ----------------------------------------------------

    def _find(self, key):
        """(page id, node, index) of the first node on the path holding key,
        or of the leaf where key belongs."""
        pid = self.root
        while True:
            node = self.cache.get(pid)
            i = _lower_bound(node.keys, key)
            if i < node.n() and node.keys[i] == key:
                return pid, node, i
            if node.leaf:
                return pid, node, i
            pid = node.children[i]

    def get(self, key, default=None):
        self.cache.release_all()
        _, node, i = self._find(key)
        if i < node.n() and node.keys[i] == key:
            return node.vals[i]
        return default

    def __contains__(self, key):
        self.cache.release_all()
        _, node, i = self._find(key)
        return i < node.n() and node.keys[i] == key

    def items(self):
        """All (key, value) pairs in key order."""
        self.cache.release_all()
        out = []
        self._walk(self.root, out)
        return out

    def _walk(self, pid, out):
        node = self.cache.get(pid)
        if node.leaf:
            out.extend(zip(node.keys, node.vals))
            return
        for i, child in enumerate(node.children):
            self._walk(child, out)
            if i < node.n():
                out.append((node.keys[i], node.vals[i]))

    def __len__(self):
        return len(self.items())

    # -- writes ---------------------------------------------------

    def set(self, key, value):
        self.cache.release_all()
        _, node, i = self._find(key)
        if i < node.n() and node.keys[i] == key:
            node.vals[i] = value
            return
        self._insert(key, value)

    def _insert(self, key, value):
        root = self.cache.get(self.root)
        if root.n() == 2 * self.t - 1:
            new_root = _Node(leaf=False)
            new_root.children = [self.root]
            self.root = self._alloc_node(new_root)
            self._split_child(new_root, 0)
        self._insert_nonfull(self.root, key, value)

    def _split_child(self, parent, i):
        """Split parent's i-th child (assumed full) into two, lifting its median."""
        t = self.t
        child = self.cache.get(parent.children[i])
        right = _Node(leaf=child.leaf)
        right.keys = child.keys[t:]
        right.vals = child.vals[t:]
        if not child.leaf:
            right.children = child.children[t:]
            child.children = child.children[:t]
        median_key, median_val = child.keys[t - 1], child.vals[t - 1]
        child.keys = child.keys[:t - 1]
        child.vals = child.vals[:t - 1]
        parent.keys.insert(i, median_key)
        parent.vals.insert(i, median_val)
        parent.children.insert(i + 1, self._alloc_node(right))

    def _insert_nonfull(self, pid, key, value):
        while True:
            node = self.cache.get(pid)
            i = _lower_bound(node.keys, key)
            if i < node.n() and node.keys[i] == key:
                node.vals[i] = value
                return
            if node.leaf:
                node.keys.insert(i, key)
                node.vals.insert(i, value)
                return
            child = self.cache.get(node.children[i])
            if child.n() == 2 * self.t - 1:
                self._split_child(node, i)
                if key > node.keys[i]:
                    i += 1
                elif key == node.keys[i]:
                    node.vals[i] = value
                    return
            pid = node.children[i]

    def delete(self, key):
        self.cache.release_all()
        _, node, i = self._find(key)
        if not (i < node.n() and node.keys[i] == key):
            return False
        self._delete(self.root, key)
        root = self.cache.get(self.root)
        if not root.leaf and root.n() == 0:
            old_root = self.root
            self.root = root.children[0]  # collapse an empty root
            self._free_page(old_root)
        return True

    def _delete(self, pid, key):
        node = self.cache.get(pid)
        i = _lower_bound(node.keys, key)
        found = i < node.n() and node.keys[i] == key
        if found and node.leaf:
            node.keys.pop(i)
            node.vals.pop(i)
            return
        if found:
            # Replace with the in-order predecessor, then delete it below.
            pred = self.cache.get(node.children[i])
            while not pred.leaf:
                pred = self.cache.get(pred.children[pred.n()])
            node.keys[i] = pred.keys[-1]
            node.vals[i] = pred.vals[-1]
            pred_key = pred.keys[-1]
            child_i = self._ensure_min(node, i)
            self._delete(self.cache.get(pid).children[child_i], pred_key)
            return
        if node.leaf:
            return  # key is not in the tree
        child_i = self._ensure_min(node, i)
        self._delete(self.cache.get(pid).children[child_i], key)

    def _ensure_min(self, parent, i):
        """Make parent.children[i] hold >= t keys. Returns the index to descend."""
        t = self.t
        child = self.cache.get(parent.children[i])
        if child.n() >= t:
            return i
        has_left = i > 0
        has_right = i + 1 < len(parent.children)
        if has_left and self.cache.get(parent.children[i - 1]).n() >= t:
            self._borrow_from_left(parent, i)
            return i
        if has_right and self.cache.get(parent.children[i + 1]).n() >= t:
            self._borrow_from_right(parent, i)
            return i
        if has_left:
            self._merge(parent, i - 1)
            return i - 1
        if has_right:
            self._merge(parent, i)
        return i  # an empty root's only child: nothing to merge with

    def _borrow_from_left(self, parent, i):
        child = self.cache.get(parent.children[i])
        left = self.cache.get(parent.children[i - 1])
        child.keys.insert(0, parent.keys[i - 1])
        parent.keys[i - 1] = left.keys.pop()
        child.vals.insert(0, parent.vals[i - 1])
        parent.vals[i - 1] = left.vals.pop()
        if not child.leaf:
            child.children.insert(0, left.children.pop())

    def _borrow_from_right(self, parent, i):
        child = self.cache.get(parent.children[i])
        right = self.cache.get(parent.children[i + 1])
        child.keys.append(parent.keys[i])
        parent.keys[i] = right.keys.pop(0)
        child.vals.append(parent.vals[i])
        parent.vals[i] = right.vals.pop(0)
        if not child.leaf:
            child.children.append(right.children.pop(0))

    def _merge(self, parent, i):
        """Merge children i and i+1 of parent, pulling parent key i down."""
        left = self.cache.get(parent.children[i])
        right_pid = parent.children[i + 1]
        right = self.cache.get(right_pid)
        left.keys.append(parent.keys.pop(i))
        left.vals.append(parent.vals.pop(i))
        left.keys.extend(right.keys)
        left.vals.extend(right.vals)
        if not left.leaf:
            left.children.extend(right.children)
        parent.children.pop(i + 1)
        # The merged-away page goes back on the free list: a later split
        # reuses it instead of growing the file.
        self._free_page(right_pid)
