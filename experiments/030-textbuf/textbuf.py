"""030 -- text buffers: a rope and a piece table behind one interface.

A text editor that keeps its document as one Python string pays O(n) for
every keystroke in the middle of the file: the whole tail is copied.  Two
classic answers:

- the **piece table**: keep the original text immutable, append every
  insertion to a second buffer, and describe the document as a list of
  (source, start, length) spans into the two.  An edit only splices the
  piece list; no text is ever copied.
- the **rope**: a balanced tree whose nodes hold short string chunks and
  carry subtree sizes.  Indexing descends by size; edits split the tree
  and concatenate the pieces.

Both implement the same small interface:

    len(buf)             number of characters
    buf[i]               one character (negative indices allowed)
    buf[i:j]             a slice, as str
    buf.insert(i, s)     insert s before position i
    buf.delete(i, n)     remove n characters starting at i
    str(buf)             the whole document

Plus ``StringBuffer``, the naive baseline: the document really is one str.
"""

import random


class StringBuffer:
    """The naive baseline -- the document is a single Python str."""

    def __init__(self, text=""):
        self._text = text

    def __len__(self):
        return len(self._text)

    def __getitem__(self, key):
        return self._text[key]

    def __str__(self):
        return self._text

    def insert(self, i, s):
        if not 0 <= i <= len(self._text):
            raise IndexError(i)
        self._text = self._text[:i] + s + self._text[i:]

    def delete(self, i, n):
        if n < 0 or i < 0 or i + n > len(self._text):
            raise IndexError((i, n))
        self._text = self._text[:i] + self._text[i + n:]


# ---------------------------------------------------------------------------
# Piece table
# ---------------------------------------------------------------------------

class PieceTable:
    """A list of (source, start, length) spans over an original and an added buffer.

    The original text is never modified or copied.  Every insertion is
    appended to the added buffer and referenced by one new piece; the
    piece list is the only thing that is rewritten.
    """

    ORIGINAL = 0
    ADDED = 1

    def __init__(self, text=""):
        self._orig = text
        self._pending = []          # chunks appended since the last join
        self._added = ""            # cache of "".join(self._pending)
        self._added_len = 0         # length of the added text so far
        self._pieces = []           # [source, start, length]
        if text:
            self._pieces.append([self.ORIGINAL, 0, len(text)])
        self._len = len(text)

    # -- introspection (used by the tests) --------------------------------

    def original(self):
        return self._orig

    def pieces(self):
        return [tuple(p) for p in self._pieces]

    # -- internals --------------------------------------------------------

    def _added_text(self):
        if self._pending:
            self._added += "".join(self._pending)
            self._pending = []
        return self._added

    def _source(self, code):
        return self._orig if code == self.ORIGINAL else self._added_text()

    def _find(self, i):
        """Piece index and offset of character i (0 <= i < len)."""
        pos = 0
        for pi, (_, _, ln) in enumerate(self._pieces):
            if i < pos + ln:
                return pi, i - pos
            pos += ln
        raise IndexError(i)

    def _locate(self, i):
        """Piece index and offset of the boundary before position i (0 <= i <= len)."""
        pos = 0
        for pi, (_, _, ln) in enumerate(self._pieces):
            if i <= pos + ln:
                return pi, i - pos
            pos += ln
        if self._pieces:
            return len(self._pieces) - 1, self._pieces[-1][2]
        return None, 0

    def _split_at(self, k):
        """Make sure boundary k falls between pieces (0 < k < len)."""
        if k <= 0 or k >= self._len:
            return
        pi, off = self._locate(k)
        src, start, ln = self._pieces[pi]
        if 0 < off < ln:
            self._pieces[pi:pi + 1] = [
                [src, start, off],
                [src, start + off, ln - off],
            ]

    # -- the interface ----------------------------------------------------

    def __len__(self):
        return self._len

    def __str__(self):
        return "".join(self._source(src)[start:start + ln]
                       for src, start, ln in self._pieces)

    def __getitem__(self, key):
        if isinstance(key, slice):
            start, stop, step = key.indices(self._len)
            if step != 1:
                return "".join(self[k] for k in range(start, stop, step))
            out = []
            pos = 0
            for src, st, ln in self._pieces:
                a, b = max(start, pos), min(stop, pos + ln)
                if a < b:
                    out.append(self._source(src)[st + a - pos:st + b - pos])
                pos += ln
                if pos >= stop:
                    break
            return "".join(out)
        if key < 0:
            key += self._len
        if not 0 <= key < self._len:
            raise IndexError(key)
        pi, off = self._find(key)
        src, st, _ = self._pieces[pi]
        return self._source(src)[st + off]

    def insert(self, i, s):
        if not 0 <= i <= self._len:
            raise IndexError(i)
        if not s:
            return
        start = self._added_len
        self._pending.append(s)
        self._added_len += len(s)
        pi, off = self._locate(i)
        if pi is None:
            self._pieces.append([self.ADDED, start, len(s)])
        else:
            if off == self._pieces[pi][2]:
                pi += 1           # boundary is after this piece
            elif off > 0:         # boundary is inside this piece
                src, st, ln = self._pieces[pi]
                self._pieces[pi:pi + 1] = [
                    [src, st, off],
                    [src, st + off, ln - off],
                ]
                pi += 1
            self._pieces.insert(pi, [self.ADDED, start, len(s)])
        self._len += len(s)

    def delete(self, i, n):
        if n < 0 or i < 0 or i + n > self._len:
            raise IndexError((i, n))
        if n == 0:
            return
        self._split_at(i)
        self._split_at(i + n)
        pos = 0
        keep = []
        for piece in self._pieces:
            if not (i <= pos < i + n):
                keep.append(piece)
            pos += piece[2]
        self._pieces = keep
        self._len -= n


# ---------------------------------------------------------------------------
# Rope (treap)
# ---------------------------------------------------------------------------

class _Node:
    __slots__ = ("text", "left", "right", "prio", "size")

    def __init__(self, text, rng):
        self.text = text
        self.left = None
        self.right = None
        self.prio = rng.random()
        self.size = len(text)


def _size(node):
    return node.size if node is not None else 0


def _update(node):
    node.size = _size(node.left) + len(node.text) + _size(node.right)
    return node


def _merge(a, b):
    """Concatenate two treaps (all of a before all of b)."""
    if a is None:
        return b
    if b is None:
        return a
    if a.prio > b.prio:
        a.right = _merge(a.right, b)
        return _update(a)
    b.left = _merge(a, b.left)
    return _update(b)


def _split(t, i, rng):
    """Split t into (left, right) with len(left) == i; 0 <= i <= len(t)."""
    if t is None:
        return None, None
    lsz = _size(t.left)
    if i < lsz:
        a, b = _split(t.left, i, rng)
        t.left = b
        return a, _update(t)
    if i > lsz + len(t.text):
        a, b = _split(t.right, i - lsz - len(t.text), rng)
        t.right = a
        return _update(t), b
    k = i - lsz
    if k == 0:
        left, right = t.left, t.right
        t.left = t.right = None
        return left, _merge(_update(t), right)
    if k == len(t.text):
        left, right = t.left, t.right
        t.left = t.right = None
        return _merge(left, _update(t)), right
    lnode = _Node(t.text[:k], rng)
    rnode = _Node(t.text[k:], rng)
    return _merge(t.left, lnode), _merge(rnode, t.right)


def _char_at(t, i):
    while True:
        lsz = _size(t.left)
        if i < lsz:
            t = t.left
        elif i < lsz + len(t.text):
            return t.text[i - lsz]
        else:
            i -= lsz + len(t.text)
            t = t.right


def _slice(t, start, stop):
    """t[start:stop] as str, without mutating the tree."""
    if t is None or start >= stop:
        return ""
    lsz = _size(t.left)
    out = []
    if start < lsz:
        out.append(_slice(t.left, start, min(stop, lsz)))
    a, b = max(start, lsz), min(stop, lsz + len(t.text))
    if a < b:
        out.append(t.text[a - lsz:b - lsz])
    if stop > lsz + len(t.text):
        out.append(_slice(t.right, max(0, start - lsz - len(t.text)),
                          stop - lsz - len(t.text)))
    return "".join(out)


def _chunks(s, size):
    return [s[i:i + size] for i in range(0, len(s), size)]


class Rope:
    """A treap of string chunks: expected O(log n) indexing and edits.

    Priorities are random, so the tree is balanced in expectation; the
    seed makes runs reproducible.  Chunks are kept at most CHUNK long so
    that the tree has many small leaves rather than a few huge ones.
    """

    CHUNK = 32

    def __init__(self, text="", seed=None):
        self._rng = random.Random(seed)
        self._root = None
        for chunk in _chunks(text, self.CHUNK):
            self._root = _merge(self._root, _Node(chunk, self._rng))

    # -- introspection (used by the tests) --------------------------------

    def height(self):
        best = 0
        stack = [(self._root, 1)]
        while stack:
            node, depth = stack.pop()
            if node is None:
                continue
            best = max(best, depth)
            stack.append((node.left, depth + 1))
            stack.append((node.right, depth + 1))
        return best

    def chunks(self):
        out = []
        stack = [self._root]
        while stack:
            node = stack.pop()
            if node is None:
                continue
            out.append(node.text)
            stack.append(node.left)
            stack.append(node.right)
        return out

    def nodes(self):
        count = 0
        stack = [self._root]
        while stack:
            node = stack.pop()
            if node is None:
                continue
            count += 1
            stack.append(node.left)
            stack.append(node.right)
        return count

    # -- the interface ----------------------------------------------------

    def __len__(self):
        return _size(self._root)

    def __str__(self):
        out = []
        stack = []
        node = self._root
        while stack or node is not None:
            while node is not None:
                stack.append(node)
                node = node.left
            node = stack.pop()
            out.append(node.text)
            node = node.right
        return "".join(out)

    def __getitem__(self, key):
        if isinstance(key, slice):
            start, stop, step = key.indices(len(self))
            if step != 1:
                return "".join(self[k] for k in range(start, stop, step))
            return _slice(self._root, start, stop)
        if key < 0:
            key += len(self)
        if not 0 <= key < len(self):
            raise IndexError(key)
        return _char_at(self._root, key)

    def insert(self, i, s):
        if not 0 <= i <= len(self):
            raise IndexError(i)
        if not s:
            return
        left, right = _split(self._root, i, self._rng)
        for chunk in _chunks(s, self.CHUNK):
            left = _merge(left, _Node(chunk, self._rng))
        self._root = _merge(left, right)

    def delete(self, i, n):
        if n < 0 or i < 0 or i + n > len(self):
            raise IndexError((i, n))
        if n == 0:
            return
        left, rest = _split(self._root, i, self._rng)
        _, right = _split(rest, n, self._rng)
        self._root = _merge(left, right)
