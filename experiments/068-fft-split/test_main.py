"""Tests for 068-fft-split.

The exact oracle (Kronecker substitution) is checked against the schoolbook
product and 064's CRT product first; then every method is held to it.  The
central property: a method may refuse, but it must never *return* a wrong
product -- the trust rule is applied to every transform it rounds.
"""
import random
import unittest

from fftntt import UntrustedResult, crt_mul, naive_mul, random_poly
from main import (
    METHODS, join_parts, kronecker_mul, lines, outcome, packed_mul,
    plain_mul, raw_correct, split_mul, split_parts,
)


class TestOracle(unittest.TestCase):
    def test_kronecker_matches_naive_and_crt(self):
        rng = random.Random(1)
        for _ in range(60):
            a = random_poly(rng, rng.randint(1, 40), 2 ** rng.randint(1, 30), signed=True)
            b = random_poly(rng, rng.randint(1, 40), 2 ** rng.randint(1, 30), signed=True)
            ref = naive_mul(a, b)
            self.assertEqual(kronecker_mul(a, b), ref)
            self.assertEqual(crt_mul(a, b), ref)

    def test_kronecker_beyond_crt_range(self):
        rng = random.Random(2)
        a = random_poly(rng, 30, 2 ** 70, signed=True)
        b = random_poly(rng, 30, 2 ** 70, signed=True)
        self.assertEqual(kronecker_mul(a, b), naive_mul(a, b))
        with self.assertRaises(OverflowError):
            crt_mul(a, b)

    def test_kronecker_edge_cases(self):
        self.assertEqual(kronecker_mul([], [1]), [])
        self.assertEqual(kronecker_mul([0, 0], [0]), [0, 0])
        self.assertEqual(kronecker_mul([-1], [-1]), [1])
        self.assertEqual(kronecker_mul([1, -1], [1, 1]), [1, 0, -1])


class TestSplitDigits(unittest.TestCase):
    def test_round_trip_and_balance(self):
        rng = random.Random(3)
        for pieces in (2, 3, 4):
            for s in (3, 8, 13):
                a = [rng.randint(-2 ** 40, 2 ** 40) for _ in range(50)]
                parts = split_parts(a, s, pieces)
                self.assertEqual(join_parts(parts, s), a)
                for p in parts[:-1]:
                    for d in p:
                        self.assertTrue(-(1 << (s - 1)) <= d < (1 << (s - 1)))


class TestMethods(unittest.TestCase):
    def test_all_agree_on_moderate_inputs(self):
        rng = random.Random(4)
        for _ in range(40):
            a = random_poly(rng, rng.randint(1, 120), 2 ** 14, signed=True)
            b = random_poly(rng, rng.randint(1, 120), 2 ** 14, signed=True)
            ref = naive_mul(a, b)
            for name, f in METHODS.items():
                self.assertEqual(list(f(a, b)), ref, name)

    def test_empty(self):
        for name, f in METHODS.items():
            if name == 'plain':
                continue  # 064's fft_mul handles empties; trust check needs one side
            self.assertEqual(list(f([], [1])), [], name)

    def test_split_survives_where_plain_breaks(self):
        rng = random.Random(5)
        a = random_poly(rng, 256, 2 ** 24 - 1, signed=True)
        b = random_poly(rng, 256, 2 ** 24 - 1, signed=True)
        exact = kronecker_mul(a, b)
        self.assertFalse(raw_correct('plain', a, b, exact))
        with self.assertRaises(UntrustedResult):
            plain_mul(a, b)
        self.assertEqual(list(split_mul(a, b, 2)), exact)
        self.assertEqual(list(split_mul(a, b, 3)), exact)

    def test_packed_is_noisier_than_plain(self):
        rng = random.Random(6)
        worse = 0
        for _ in range(10):
            a = random_poly(rng, 512, 2 ** 18, signed=True)
            b = random_poly(rng, 512, 2 ** 18, signed=True)
            p = plain_mul(a, b, checked=False).max_err
            q = packed_mul(a, b, checked=False).max_err
            worse += q > p
        self.assertGreaterEqual(worse, 8)

    def test_transform_counts(self):
        a, b = [1, 2], [3, 4]
        self.assertEqual(plain_mul(a, b).transforms, 3)
        self.assertEqual(packed_mul(a, b).transforms, 2)
        self.assertEqual(split_mul(a, b, 2).transforms, 7)
        self.assertEqual(split_mul(a, b, 3).transforms, 11)


class TestNeverWrong(unittest.TestCase):
    def test_checked_methods_refuse_rather_than_lie(self):
        # Sweep widths straddling every method's failure line at n = 256.
        rng = random.Random(7)
        seen = {m: set() for m in METHODS}
        for bits in (18, 22, 26, 34, 42, 50, 58, 66):
            a = random_poly(rng, 256, 2 ** bits - 1, signed=True)
            b = random_poly(rng, 256, 2 ** bits - 1, signed=True)
            exact = kronecker_mul(a, b)
            for m in METHODS:
                o = outcome(m, a, b, exact)
                self.assertNotEqual(o, 'WRONG', (m, bits))
                seen[m].add(o)
        # every method both succeeds and refuses somewhere in the sweep
        for m in ('plain', 'packed', 'split2'):
            self.assertEqual(seen[m], {'ok', 'refused'}, m)

    def test_lines_ordering(self):
        st = lines(random.Random(8), 256, range(16, 70, 2), trials=1)
        raw = {m: st[m][0] for m in METHODS}
        ok = {m: st[m][1] for m in METHODS}
        self.assertLessEqual(raw['packed'], raw['plain'])
        self.assertGreater(raw['split2'], raw['plain'] + 10)
        self.assertGreater(raw['split3'], raw['split2'])
        for m in METHODS:
            self.assertLessEqual(ok[m], raw[m], m)  # the rule is conservative
            self.assertEqual(st[m][2], 0, m)


if __name__ == '__main__':
    unittest.main()
