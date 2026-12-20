"""A short tour: a B-tree in a file, values surviving close(), deletes
rebalancing, and freed pages coming back instead of growing the file.
Run from the experiment directory:  python3 demo.py
"""

import os
import tempfile

from btree import BTree

path = os.path.join(tempfile.mkdtemp(prefix="btree-demo-"), "demo.btree")

with BTree(path, t=3) as tree:
    for word in "delta alpha charlie bravo echo".split():
        tree.set(word, len(word))
    print("after inserts:", tree.items())

with BTree(path, t=3) as tree:  # a fresh object over the same file
    print("after reopen: ", tree.items())
    tree.delete("alpha")
    tree.delete("delta")
    print("after deletes:", tree.items())

# The free list: fill the tree, delete everything, then refill it.  The
# second fill reuses the pages the first one released, so the file does
# not grow at all -- in 035 it would have doubled.
with BTree(path, t=3) as tree:
    keys = ["k%03d" % i for i in range(300)]
    for k in keys:
        tree.set(k, k)
    size_full = os.path.getsize(path)
    for k in keys:
        tree.delete(k)
    print("empty again, free pages: %d of %d"
          % (len(tree._free_ids()), size_full // 256))
    for k in keys:
        tree.set(k, k)
    print("refilled: %d pages, %d appends, %d reuses"
          % (os.path.getsize(path) // 256, tree.page_appends, tree.page_reuses))
    assert os.path.getsize(path) == size_full

print("file size: %d bytes" % os.path.getsize(path))
