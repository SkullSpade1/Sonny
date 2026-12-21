"""Tests for 064-fft-ntt.

The schoolbook product is the oracle.  The NTT must match it exactly modulo
each prime, the CRT recombination must match it exactly as signed integers,
and the complex FFT must match it whenever its own self-check says so.  The
transforms are also checked against their definitions: the O(n^2) DFT, round
trips, linearity, Parseval, and root-of-unity orders.
"""
import cmath
import math
import random
import unittest

from main import (
    CRT_MODULUS, NTT_PRIMES, TRUST_MAGNITUDE, UntrustedResult,
    bigint_mul, bit_reverse_permute, crt, crt_mul, dft_naive, error_row,
    factorize, fft, fft_mul, fft_mul_checked, fft_trustworthy, from_limbs,
    is_prime, is_primitive_root, magnitude_bound, naive_mul, next_pow2, ntt,
    ntt_mul, random_poly, to_limbs, two_adicity,
)

P, G = NTT_PRIMES[0]


def close(xs, ys, tol=1e-9):
    return len(xs) == len(ys) and all(abs(x - y) <= tol for x, y in zip(xs, ys))


class TestOracle(unittest.TestCase):
    def test_naive_small(self):
        self.assertEqual(naive_mul([1, 2, 3], [4, 5, 6]), [4, 13, 28, 27, 18])
        self.assertEqual(naive_mul([1, 1], [1, -1]), [1, 0, -1])
        self.assertEqual(naive_mul([], [1, 2]), [])
        self.assertEqual(naive_mul([7], [3]), [21])

    def test_naive_is_polynomial_evaluation(self):
        rng = random.Random(1)
        for _ in range(50):
            a = random_poly(rng, rng.randint(1, 10), 50, signed=True)
            b = random_poly(rng, rng.randint(1, 10), 50, signed=True)
            c = naive_mul(a, b)
            for x in (-3, -1, 0, 2, 5):
                ev = lambda p: sum(v * x ** i for i, v in enumerate(p))
                self.assertEqual(ev(c), ev(a) * ev(b))

    def test_next_pow2(self):
        self.assertEqual([next_pow2(n) for n in (0, 1, 2, 3, 5, 8, 9)],
                         [1, 1, 2, 4, 8, 8, 16])


class TestBitReverse(unittest.TestCase):
    def test_is_involution_and_matches_definition(self):
        for k in range(0, 9):
            n = 1 << k
            a = list(range(n))
            bit_reverse_permute(a)
            for i in range(n):
                rev = int(format(i, f'0{k}b')[::-1], 2) if k else 0
                self.assertEqual(a[i], rev)
            bit_reverse_permute(a)
            self.assertEqual(a, list(range(n)))

    def test_rejects_non_power_of_two(self):
        with self.assertRaises(ValueError):
            bit_reverse_permute([0, 1, 2])


class TestFFT(unittest.TestCase):
    def test_matches_naive_dft(self):
        rng = random.Random(2)
        for k in range(0, 7):
            n = 1 << k
            a = [complex(rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(n)]
            self.assertTrue(close(fft(a), dft_naive(a), 1e-9))
            self.assertTrue(close(fft(a, True), dft_naive(a, True), 1e-9))

    def test_round_trip(self):
        rng = random.Random(3)
        for k in range(0, 11):
            a = [complex(rng.uniform(-9, 9), rng.uniform(-9, 9)) for _ in range(1 << k)]
            self.assertTrue(close(fft(fft(a), invert=True), a, 1e-9))

    def test_linearity(self):
        rng = random.Random(4)
        n = 64
        a = [rng.uniform(-1, 1) for _ in range(n)]
        b = [rng.uniform(-1, 1) for _ in range(n)]
        s, t = 2.5, -1.25
        lhs = fft([s * x + t * y for x, y in zip(a, b)])
        rhs = [s * x + t * y for x, y in zip(fft(a), fft(b))]
        self.assertTrue(close(lhs, rhs, 1e-9))

    def test_parseval(self):
        rng = random.Random(5)
        for k in range(1, 11):
            n = 1 << k
            a = [complex(rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(n)]
            energy = sum(abs(x) ** 2 for x in a)
            spectral = sum(abs(x) ** 2 for x in fft(a)) / n
            self.assertAlmostEqual(energy, spectral, delta=1e-9 * energy * n)

    def test_impulse_and_constant(self):
        n = 16
        self.assertTrue(close(fft([1] + [0] * (n - 1)), [1] * n))
        self.assertTrue(close(fft([1] * n), [n] + [0] * (n - 1)))

    def test_shift_theorem(self):
        # Rotating the input by one multiplies bin k by w^k.
        rng = random.Random(6)
        n = 32
        a = [rng.uniform(-1, 1) for _ in range(n)]
        rotated = a[-1:] + a[:-1]
        fa, fr = fft(a), fft(rotated)
        for k in range(n):
            self.assertAlmostEqual(fr[k], fa[k] * cmath.exp(-2j * math.pi * k / n),
                                   delta=1e-9)


class TestFFTMul(unittest.TestCase):
    def test_agrees_with_naive_small_coefficients(self):
        rng = random.Random(7)
        for _ in range(150):
            a = random_poly(rng, rng.randint(1, 100), 2 ** 15, signed=True)
            b = random_poly(rng, rng.randint(1, 100), 2 ** 15, signed=True)
            r = fft_mul(a, b)
            self.assertEqual(list(r), naive_mul(a, b))
            self.assertTrue(fft_trustworthy(r, a, b))
            self.assertLess(r.max_err, 1e-3)

    def test_empty(self):
        self.assertEqual(list(fft_mul([], [1])), [])

    def test_rounding_error_grows_with_coefficients(self):
        rng = random.Random(8)
        errs = [error_row(rng, 256, bits)[0] for bits in (8, 12, 16, 20)]
        self.assertEqual(errs, sorted(errs))
        # Each 4 extra bits per coefficient is 8 bits of product magnitude:
        # the error should grow by well over an order of magnitude per step.
        for lo, hi in zip(errs, errs[1:]):
            self.assertGreater(hi, 20 * lo)

    def test_fft_breaks_where_crt_does_not(self):
        rng = random.Random(9)
        a = random_poly(rng, 1024, 2 ** 24 - 1)
        b = random_poly(rng, 1024, 2 ** 24 - 1)
        exact = crt_mul(a, b)
        self.assertEqual(exact, naive_mul(a, b))
        self.assertNotEqual(list(fft_mul(a, b)), exact)

    def test_distance_alone_can_lie(self):
        # Past 2^53 every double is an integer: the FFT is wrong yet reports
        # a rounding distance of zero.  The magnitude bound catches it.
        rng = random.Random(10)
        a = random_poly(rng, 1024, 2 ** 26 - 1)
        b = random_poly(rng, 1024, 2 ** 26 - 1)
        r = fft_mul(a, b)
        self.assertEqual(r.max_err, 0.0)
        self.assertNotEqual(list(r), crt_mul(a, b))
        self.assertGreaterEqual(magnitude_bound(a, b), TRUST_MAGNITUDE)
        self.assertFalse(fft_trustworthy(r, a, b))
        with self.assertRaises(UntrustedResult):
            fft_mul_checked(a, b)

    def test_trusted_results_are_right(self):
        # The empirical claim: across a battery straddling the failure
        # boundary, a result that passes the self-check is never wrong.
        rng = random.Random(11)
        trusted = untrusted = 0
        for _ in range(120):
            n = rng.choice([16, 64, 256, 1024])
            bits = rng.randint(14, 26)
            a = random_poly(rng, n, (1 << bits) - 1)
            b = random_poly(rng, n, (1 << bits) - 1)
            r = fft_mul(a, b)
            if fft_trustworthy(r, a, b):
                trusted += 1
                self.assertEqual(list(r), crt_mul(a, b))
            else:
                untrusted += 1
        self.assertGreater(trusted, 20)
        self.assertGreater(untrusted, 20)

    def test_checked_passes_through(self):
        self.assertEqual(list(fft_mul_checked([1, 2], [3, 4])), [3, 10, 8])


class TestPrimes(unittest.TestCase):
    def test_primes_and_roots(self):
        for p, g in NTT_PRIMES:
            self.assertTrue(is_prime(p))
            self.assertTrue(is_primitive_root(g, p))
            self.assertGreaterEqual(two_adicity(p), 23)
            self.assertLess(p, 2 ** 30)

    def test_primitive_root_checker(self):
        # Mod 7: 3 and 5 generate, 2 has order 3, 6 has order 2.
        self.assertEqual([g for g in range(1, 7) if is_primitive_root(g, 7)], [3, 5])
        self.assertEqual(factorize(998244352), [2, 7, 17])
        self.assertFalse(is_prime(1))
        self.assertFalse(is_prime(91))

    def test_root_of_unity_orders(self):
        for p, g in NTT_PRIMES:
            for k in (1, 5, 12, 20):
                n = 1 << k
                w = pow(g, (p - 1) // n, p)
                self.assertEqual(pow(w, n, p), 1)
                self.assertEqual(pow(w, n // 2, p), p - 1)  # order exactly n

    def test_pairwise_coprime(self):
        ps = [p for p, _ in NTT_PRIMES]
        for i in range(3):
            for j in range(i + 1, 3):
                self.assertEqual(math.gcd(ps[i], ps[j]), 1)
        self.assertEqual(CRT_MODULUS, ps[0] * ps[1] * ps[2])


class TestNTT(unittest.TestCase):
    def naive_ntt(self, a, p, g):
        n = len(a)
        w = pow(g, (p - 1) // n, p)
        return [sum(x * pow(w, i * k, p) for i, x in enumerate(a)) % p
                for k in range(n)]

    def test_matches_definition(self):
        rng = random.Random(12)
        for p, g in NTT_PRIMES:
            for k in range(0, 7):
                a = [rng.randrange(p) for _ in range(1 << k)]
                self.assertEqual(ntt(a, p, g), self.naive_ntt(a, p, g))

    def test_round_trip_exact(self):
        rng = random.Random(13)
        for p, g in NTT_PRIMES:
            for k in range(0, 11):
                a = [rng.randrange(p) for _ in range(1 << k)]
                self.assertEqual(ntt(ntt(a, p, g), p, g, invert=True), a)

    def test_rejects_bad_length(self):
        # 7 * 2^26 + 1: lengths 2^27 and odd non-1 lengths are impossible;
        # use a tiny prime to exercise the check cheaply.
        with self.assertRaises(ValueError):
            ntt([1, 2, 3, 4], 7, 3)  # 4 does not divide 6

    def test_mul_matches_naive_mod_p(self):
        rng = random.Random(14)
        for _ in range(100):
            a = random_poly(rng, rng.randint(1, 80), 10 ** 9, signed=True)
            b = random_poly(rng, rng.randint(1, 80), 10 ** 9, signed=True)
            ref = naive_mul(a, b)
            for p, g in NTT_PRIMES:
                self.assertEqual(ntt_mul(a, b, p, g), [x % p for x in ref])

    def test_wraps_mod_p(self):
        # A single NTT is exact only mod p: a coefficient past p wraps.
        a = [P - 1, 1]
        b = [2]
        self.assertEqual(naive_mul(a, b), [2 * P - 2, 2])
        self.assertEqual(ntt_mul(a, b), [P - 2, 2])


class TestCRT(unittest.TestCase):
    def test_crt_small(self):
        self.assertEqual(crt([2, 3, 2], [3, 5, 7]), 23)

    def test_crt_reconstructs(self):
        rng = random.Random(15)
        ps = [p for p, _ in NTT_PRIMES]
        for _ in range(200):
            x = rng.randrange(CRT_MODULUS)
            self.assertEqual(crt([x % p for p in ps], ps), x)

    def test_crt_mul_exact_large_signed(self):
        rng = random.Random(16)
        for _ in range(60):
            n = rng.randint(1, 300)
            m = rng.randint(1, 300)
            a = random_poly(rng, n, 2 ** 30, signed=True)
            b = random_poly(rng, m, 2 ** 30, signed=True)
            self.assertEqual(crt_mul(a, b), naive_mul(a, b))

    def test_crt_mul_near_the_edge(self):
        # Coefficients of 2^40 on length 16: products up to 2^84, inside 2^85.
        big = 2 ** 40
        a = [big] * 16
        b = [-big] * 16
        self.assertEqual(crt_mul(a, b), naive_mul(a, b))

    def test_crt_mul_refuses_overflow(self):
        with self.assertRaises(OverflowError):
            crt_mul([2 ** 43] * 4, [2 ** 43] * 4)


class TestBigInt(unittest.TestCase):
    def test_limbs_round_trip(self):
        rng = random.Random(17)
        for base in (10, 10 ** 4, 2 ** 16):
            for _ in range(50):
                x = rng.getrandbits(rng.randint(0, 500))
                self.assertEqual(from_limbs(to_limbs(x, base), base), x)
        with self.assertRaises(ValueError):
            to_limbs(-1, 10)

    def test_bigint_matches_python(self):
        rng = random.Random(18)
        for _ in range(40):
            x = rng.getrandbits(rng.randint(1, 3000)) * rng.choice((1, -1))
            y = rng.getrandbits(rng.randint(1, 3000)) * rng.choice((1, -1))
            self.assertEqual(bigint_mul(x, y), x * y)
            self.assertEqual(bigint_mul(x, y, engine=fft_mul), x * y)
        self.assertEqual(bigint_mul(0, 12345), 0)

    def test_big_limbs_break_fft_not_crt(self):
        rng = random.Random(19)
        x = rng.getrandbits(20000)
        y = rng.getrandbits(20000)
        self.assertEqual(bigint_mul(x, y, base=2 ** 24), x * y)
        self.assertNotEqual(bigint_mul(x, y, base=2 ** 24, engine=fft_mul), x * y)
        with self.assertRaises(UntrustedResult):
            bigint_mul(x, y, base=2 ** 24, engine=fft_mul_checked)


if __name__ == '__main__':
    unittest.main()
