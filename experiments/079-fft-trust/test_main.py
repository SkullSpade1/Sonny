"""Tests for 079-fft-trust.

The a-priori bound is held to the real errors of the very transforms 068
runs, compared exactly with the integer diagonals they should have produced.
"""
import random
import unittest
from fractions import Fraction
from unittest import mock

import fftntt
import fftsplit
from fftntt import magnitude_bound, naive_mul, next_pow2, random_poly
from fftsplit import METHODS, kronecker_mul, outcome, split_parts
from main import (
    FOOLS_068, PIECES, Q, apriori_accepts, apriori_error, corruptions,
    corruption_battery, exact_mul, failure_lines, near_limit, ntt_accepts,
    residue_accepts, twiddle_error, verdicts,
)


def rounded_values(method, a, b):
    """The floats `method` rounds, one list per inverse transform."""
    real_fft, seen = fftntt.fft, []

    def spy(x, invert=False):
        out = real_fft(x, invert)
        if invert:
            seen.append([z.imag if method == 'packed' else z.real for z in out])
        return out
    with mock.patch.object(fftntt, 'fft', spy), mock.patch.object(fftsplit, 'fft', spy):
        METHODS[method](a, b, checked=False)
    return seen


def exact_values(method, a, b):
    """The integers those floats stand for."""
    if method == 'plain':
        return [kronecker_mul(a, b)]
    if method == 'packed':
        return [[2 * c for c in kronecker_mul(a, b)]]
    pieces = PIECES[method]
    width = max(map(abs, a + b)).bit_length() + 1
    s = max(1, -(-width // pieces))
    pa, pb = split_parts(a, s, pieces), split_parts(b, s, pieces)
    return [[sum(cs) for cs in zip(*(kronecker_mul(pa[i], pb[t - i])
                                     for i in range(pieces) if 0 <= t - i < pieces))]
            for t in range(2 * pieces - 1)]


def actual_error(method, a, b):
    floats, ints = rounded_values(method, a, b), exact_values(method, a, b)
    assert len(floats) == len(ints)
    return max(abs(Fraction(v) - c) for vs, cs in zip(floats, ints) for v, c in zip(vs, cs))


class TestOracle(unittest.TestCase):
    def test_exact_mul_matches_naive_and_068(self):
        rng = random.Random(8)
        for _ in range(300):
            a = random_poly(rng, rng.randint(1, 30), 2 ** rng.randint(0, 90), signed=True)
            b = random_poly(rng, rng.randint(1, 30), 2 ** rng.randint(0, 90), signed=True)
            self.assertEqual(exact_mul(a, b), naive_mul(a, b))
            self.assertEqual(exact_mul(a, b), kronecker_mul(a, b))

    def test_exact_mul_at_slot_edges(self):
        for top in (1, 127, 128, 255, 256, 2 ** 64 - 1):
            for x in (top, -top):
                self.assertEqual(exact_mul([x] * 5, [top] * 3), naive_mul([x] * 5, [top] * 3))
        self.assertEqual(exact_mul([], [1]), [])
        self.assertEqual(exact_mul([0, 0], [0]), [0, 0])


class TestApriori(unittest.TestCase):
    def test_bound_holds_for_every_method(self):
        rng = random.Random(1)
        top = 2 ** 20
        shapes = [
            lambda n: random_poly(rng, n, top, signed=True),
            lambda n: [top - 1] * n,
            lambda n: [(-1) ** k * (top - 1) for k in range(n)],
            lambda n: [0] * (n - 1) + [top - 1],
            lambda n: [rng.choice((0, 0, 0, top)) for _ in range(n - 1)] + [1],
        ]
        for method in METHODS:
            for n in (1, 2, 3, 5, 16, 100, 512):
                for shape in shapes:
                    a, b = shape(n), shape(rng.randint(1, n))
                    self.assertLessEqual(actual_error(method, a, b),
                                         apriori_error(method, a, b), (method, n))

    def test_bound_holds_for_wide_coefficients(self):
        # Inputs above 2^53 are themselves rounded on the way in.
        rng = random.Random(2)
        for method in METHODS:
            for bits in (30, 54, 70, 200):
                a = random_poly(rng, 20, 2 ** bits, signed=True)
                b = random_poly(rng, 20, 2 ** bits, signed=True)
                self.assertFalse(apriori_accepts(method, a, b) and
                                 list(METHODS[method](a, b, checked=False)) != naive_mul(a, b))
        self.assertFalse(apriori_accepts('plain', [2 ** 53 + 1], [1]))

    def test_measured_twiddle_error_is_a_few_ulps(self):
        self.assertEqual(twiddle_error(2), 0)
        self.assertGreater(twiddle_error(1024), 0)
        self.assertLess(twiddle_error(1024), Fraction(8, 2 ** 53))

    def test_edges(self):
        for method in METHODS:
            self.assertEqual(apriori_error(method, [], [1]), 0)
            self.assertTrue(apriori_accepts(method, [0, 0], [0]))
            self.assertTrue(apriori_accepts(method, [3], [-4]))


class TestResidue(unittest.TestCase):
    def test_q_is_prime(self):
        # Lucas-Lehmer
        s = 4
        for _ in range(521 - 2):
            s = (s * s - 2) % Q
        self.assertEqual(s, 0)

    def test_right_products_pass(self):
        rng = random.Random(3)
        for _ in range(100):
            a = random_poly(rng, rng.randint(1, 50), 2 ** rng.randint(1, 200), signed=True)
            b = random_poly(rng, rng.randint(1, 50), 2 ** rng.randint(1, 200), signed=True)
            self.assertTrue(residue_accepts(a, b, naive_mul(a, b), rng))
        self.assertTrue(residue_accepts([], [1], [], rng))
        self.assertFalse(residue_accepts([], [1], [0], rng))

    def test_corrupted_products_fail(self):
        for name, (tried, accepted, _) in corruption_battery(random.Random(4), 1).items():
            self.assertGreater(tried, 0)
            self.assertEqual(accepted, 0, name)

    def test_one_prime_ntt_check_is_fooled_by_its_prime(self):
        rng = random.Random(5)
        a, b = random_poly(rng, 30, 1000), random_poly(rng, 30, 1000)
        exact = naive_mul(a, b)
        fooled = {name for name, bad in corruptions(rng, exact) if ntt_accepts(a, b, bad)}
        self.assertEqual(fooled, {'+NTT prime'})

    def test_range_guard(self):
        rng = random.Random(6)
        self.assertFalse(residue_accepts([1], [1], [1 + Q], rng))
        self.assertFalse(residue_accepts([1], [1], [1 - Q], rng))
        self.assertFalse(residue_accepts([2 ** 300], [2 ** 300], [2 ** 600], rng))


class TestRules(unittest.TestCase):
    def test_068_rule_accepts_a_wrong_product_and_the_new_rules_do_not(self):
        a, b = FOOLS_068
        for method, shift in (('plain', 0), ('split2', 27), ('split3', 54)):
            x, y = [v << shift for v in a], [v << shift for v in b]
            exact = kronecker_mul(x, y)
            self.assertEqual(exact, naive_mul(x, y))
            self.assertEqual(outcome(method, x, y, exact), 'WRONG', method)
            accepted, right = verdicts(method, x, y, exact, random.Random(7))
            self.assertFalse(right)
            self.assertFalse(accepted['apriori'] or accepted['residue'], method)

    def test_near_the_magnitude_limit_new_rules_accept_nothing_wrong(self):
        for method in METHODS:
            _, _, totals = near_limit((method, 'test', 500))
            self.assertEqual((totals['apriori'], totals['residue']), (0, 0), method)

    def test_failure_lines(self):
        for method in METHODS:
            _, line, wrong, seen_wrong = failure_lines((method, 64, 1))
            self.assertGreater(seen_wrong, 0)
            self.assertEqual((wrong['apriori'], wrong['residue']), (0, 0))
            self.assertEqual(line['residue'], line['raw'])
            self.assertLess(line['apriori'], line['raw'])


if __name__ == '__main__':
    unittest.main()
