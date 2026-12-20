"""A short tour: a B-tree in a file, values surviving close(), deletes
rebalancing.  Run from the experiment directory:  python3 demo.py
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

print("file size: %d bytes" % os.path.getsize(path))
