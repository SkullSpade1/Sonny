"""Tests for the text buffers (experiment 030).

The headline test is differential: a random sequence of inserts, deletes
and slices is applied to a plain Python string and to each buffer, and
after every step all of them must agree.  The structural tests pin the
properties that make each data structure what it claims to be -- the rope
stays balanced, the piece table never copies or rewrites its original and
grows by at most two pieces per edit.
"""

import math
import random
import unittest
from typing import Callable, Protocol

from textbuf import PieceTable, Rope, StringBuffer


class Buffer(Protocol):
    """The part of the interface the tests rely on."""

    def __len__(self) -> int: ...
    def __getitem__(self, key): ...
    def insert(self, i: int, s: str) -> None: ...
    def delete(self, i: int, n: int) -> None: ...


def rope(text=""):
    return Rope(text, seed=1)


FACTORIES = {
    "str": StringBuffer,
    "piece-table": PieceTable,
    "rope": rope,
}


class BufferContract(unittest.TestCase):
    """Behaviour every buffer must share; subclasses supply ``make``."""

    make: Callable[[str], Buffer] = StringBuffer

    def setUp(self):
        if type(self) is BufferContract:
            self.skipTest("abstract contract")

    def buf(self, text=""):
        return self.make(text)

    def test_empty(self):
        b = self.buf()
        self.assertEqual(len(b), 0)
        self.assertEqual(str(b), "")
        self.assertEqual(b[0:0], "")
        with self.assertRaises(IndexError):
            b[0]

    def test_insert_positions(self):
        b = self.buf()
        b.insert(0, "world")
        b.insert(0, "hello ")
        b.insert(len(b), "!")
        self.assertEqual(str(b), "hello world!")
        self.assertEqual(len(b), 12)

    def test_delete(self):
        b = self.buf("hello world")
        b.delete(5, 6)
        self.assertEqual(str(b), "hello")
        b.delete(0, 1)
        self.assertEqual(str(b), "ello")
        b.delete(3, 1)
        self.assertEqual(str(b), "ell")

    def test_delete_everything(self):
        b = self.buf("abcdef")
        b.delete(0, 6)
        self.assertEqual(str(b), "")
        self.assertEqual(len(b), 0)
        b.insert(0, "again")
        self.assertEqual(str(b), "again")

    def test_indexing(self):
        b = self.buf("abcdef")
        self.assertEqual(b[0], "a")
        self.assertEqual(b[5], "f")
        self.assertEqual(b[-1], "f")
        self.assertEqual(b[-6], "a")
        for bad in (6, -7, 100):
            with self.assertRaises(IndexError):
                b[bad]

    def test_slices(self):
        b = self.buf("abcdefgh")
        self.assertEqual(b[2:5], "cde")
        self.assertEqual(b[:3], "abc")
        self.assertEqual(b[5:], "fgh")
        self.assertEqual(b[:], "abcdefgh")
        self.assertEqual(b[5:2], "")
        self.assertEqual(b[-3:], "fgh")
        self.assertEqual(b[::2], "aceg")
        self.assertEqual(b[::-1], "hgfedcba")

    def test_slices_across_edits(self):
        b = self.buf()
        text = ""
        for i, s in enumerate(["hello", " ", "big", " ", "world"]):
            b.insert(len(b), s)
            text += s
        self.assertEqual(str(b), text)
        for i in range(len(text) + 1):
            for j in range(i, len(text) + 1):
                self.assertEqual(b[i:j], text[i:j], (i, j))

    def test_empty_edits_are_noops(self):
        b = self.buf("abc")
        b.insert(1, "")
        b.delete(1, 0)
        self.assertEqual(str(b), "abc")

    def test_invalid_ranges(self):
        b = self.buf("abc")
        for i in (-1, 4):
            with self.assertRaises(IndexError):
                b.insert(i, "x")
        for i, n in ((-1, 1), (0, -1), (2, 2)):
            with self.assertRaises(IndexError):
                b.delete(i, n)

    def test_unicode(self):
        b = self.buf("héllo")
        b.insert(5, " 😀")
        b.delete(1, 1)
        self.assertEqual(str(b), "hllo 😀")
        self.assertEqual(b[-1], "😀")


class StringBufferTests(BufferContract):
    make = StringBuffer


class PieceTableTests(BufferContract):
    make = PieceTable


class RopeTests(BufferContract):
    make = staticmethod(rope)


class DifferentialTests(unittest.TestCase):
    """Random edits against a plain str -- the oracle is Python itself."""

    def check(self, make, seed, steps=150, base=""):
        rng = random.Random(seed)
        oracle = base
        b = make(base)
        for step in range(steps):
            r = rng.random()
            if r < 0.45 or not oracle:
                i = rng.randint(0, len(oracle))
                s = "".join(rng.choice("abc xyz\n") for _ in range(rng.randint(0, 6)))
                oracle = oracle[:i] + s + oracle[i:]
                b.insert(i, s)
            elif r < 0.9:
                i = rng.randint(0, len(oracle) - 1)
                n = rng.randint(1, min(8, len(oracle) - i))
                oracle = oracle[:i] + oracle[i + n:]
                b.delete(i, n)
            else:
                i = rng.randint(0, len(oracle))
                j = rng.randint(i, len(oracle))
                self.assertEqual(oracle[i:j], b[i:j], f"slice after step {step}")
            self.assertEqual(oracle, str(b), f"contents after step {step}")
            self.assertEqual(len(oracle), len(b), f"length after step {step}")
            if oracle:
                k = rng.randrange(len(oracle))
                self.assertEqual(oracle[k], b[k], f"index {k} after step {step}")

    def test_random_edits_match_string(self):
        for name, make in FACTORIES.items():
            for seed in range(4):
                with self.subTest(name=name, seed=seed):
                    self.check(make, seed)

    def test_random_edits_from_nonempty_base(self):
        for name, make in FACTORIES.items():
            with self.subTest(name=name):
                self.check(make, seed=99, steps=120, base="the quick brown fox")


class RopeStructureTests(unittest.TestCase):
    def test_height_stays_logarithmic(self):
        r = Rope("x" * 4000, seed=7)
        rng = random.Random(7)
        for _ in range(200):
            i = rng.randint(0, len(r))
            s = "".join(rng.choice("ab") for _ in range(rng.randint(0, 40)))
            r.insert(i, s)
        n = r.nodes()
        self.assertLessEqual(r.height(), 4 * math.log2(n + 2) + 8)

    def test_chunks_are_bounded(self):
        r = Rope("y" * 1000, seed=3)
        r.insert(500, "z" * 500)
        self.assertTrue(all(len(c) <= Rope.CHUNK for c in r.chunks()))

    def test_seeded_runs_are_deterministic(self):
        a, b = Rope("hello world", seed=5), Rope("hello world", seed=5)
        for _ in range(20):
            a.insert(3, "xy")
            b.insert(3, "xy")
        self.assertEqual(str(a), str(b))
        self.assertEqual(a.height(), b.height())


class PieceTableStructureTests(unittest.TestCase):
    def test_original_is_never_copied_or_rewritten(self):
        original = "".join(random.Random(0).choice("abcd") for _ in range(200))
        t = PieceTable(original)
        for i in range(0, 200, 7):
            t.insert(i, "XY")
            t.delete(i, 1)
        self.assertIs(t.original(), original)

    def test_piece_count_bounded_by_edits(self):
        t = PieceTable("hello world")
        rng = random.Random(5)
        edits = 0
        for _ in range(100):
            i = rng.randint(0, len(t))
            t.insert(i, "abc")
            edits += 1
        self.assertLessEqual(len(t.pieces()), 1 + 2 * edits)

    def test_pieces_always_describe_the_document(self):
        t = PieceTable("start")
        rng = random.Random(11)
        for _ in range(80):
            if rng.random() < 0.5 or not len(t):
                t.insert(rng.randint(0, len(t)), "wxyz"[: rng.randint(1, 4)])
            else:
                i = rng.randint(0, len(t) - 1)
                t.delete(i, rng.randint(1, min(5, len(t) - i)))
            self.assertEqual(sum(p[2] for p in t.pieces()), len(t))
            self.assertEqual(len(str(t)), len(t))


if __name__ == "__main__":
    unittest.main()
