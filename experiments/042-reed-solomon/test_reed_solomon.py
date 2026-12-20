"""Tests for the Reed-Solomon code.

The decoder is checked against two independent oracles that share no code
with Berlekamp-Massey / Chien / Forney:

- brute-force nearest code word (for the [10, 1] code, where all 255
  non-zero code words can simply be enumerated), and
- a syndrome linear-solve decoder: given a candidate set of error
  positions, Gaussian elimination over GF(256) recovers the error values;
  every subset of size <= t is tried.

Plus the structural properties: the field axioms, g's roots, the code's
true minimum distance by enumeration (MDS: d = n - k + 1), and the
"never lies" contract for uncorrectable words.
"""

import itertools
import random
import unittest

from reed_solomon import (
    ALPHA,
    GF,
    ReedSolomonError,
    berlekamp_massey,
    chien_search,
    decode,
    encode,
    generator,
    poly_divmod,
    poly_eval,
    poly_mul,
    syndromes,
)


def corrupt(word, rng, errors=0, erasures=0):
    """Return (bad word, erasure positions)."""
    bad = bytearray(word)
    positions = rng.sample(range(len(bad)), errors + erasures)
    for j in positions:
        bad[j] ^= rng.randrange(1, 256)
    return bytes(bad), positions[:erasures]


def solve_gf(A, b):
    """Gaussian elimination over GF(256). Returns solution or None if inconsistent."""
    m = len(A)
    M = [list(A[i]) + [b[i]] for i in range(m)]
    for col in range(m):
        piv = next((r for r in range(col, m) if M[r][col]), None)
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = GF.inv(M[col][col])
        M[col] = [GF.mul(x, inv) for x in M[col]]
        for r in range(m):
            if r != col and M[r][col]:
                f = M[r][col]
                M[r] = [x ^ GF.mul(f, y) for x, y in zip(M[r], M[col])]
    return [M[i][m] for i in range(m)]


class TestField(unittest.TestCase):
    def test_alpha_is_primitive(self):
        self.assertEqual(len(set(GF.exp[:255])), 255)  # every nonzero element
        self.assertEqual(GF.pow(ALPHA, 255), 1)
        self.assertEqual(GF.pow(ALPHA, 51), GF.pow(ALPHA, 51))  # sanity

    def test_field_axioms(self):
        rng = random.Random(0)
        vals = [rng.randrange(256) for _ in range(40)] + [0, 1, 2, 255]
        for a, b, c in itertools.product(vals[:20], repeat=3):
            self.assertEqual(GF.mul(a, b), GF.mul(b, a))
            self.assertEqual(GF.mul(a, GF.mul(b, c)), GF.mul(GF.mul(a, b), c))
            self.assertEqual(
                GF.mul(a, GF.add(b, c)), GF.add(GF.mul(a, b), GF.mul(a, c))
            )
            if b:
                self.assertEqual(GF.mul(GF.div(a, b), b), a)
            if a:
                self.assertEqual(GF.mul(a, GF.inv(a)), 1)
        self.assertEqual(GF.add(5, 5), 0)

    def test_poly_divmod_identity(self):
        rng = random.Random(1)
        for _ in range(50):
            p = [rng.randrange(256) for _ in range(rng.randrange(1, 12))]
            q = generator(rng.randrange(1, 6))
            quo, rem = poly_divmod(p, q)
            self.assertLess(len(rem), len(q) + 1)
            # p == quo*q + rem, with rem aligned to the low-order end
            lhs = [0] * len(p)
            for i, c in enumerate(poly_mul(quo, q)):
                if i < len(p):
                    lhs[i] ^= c
            for i, c in enumerate(rem):
                lhs[len(p) - len(rem) + i] ^= c
            self.assertEqual(lhs, p)


class TestCode(unittest.TestCase):
    def test_generator_roots(self):
        for nsym in (1, 2, 6, 16, 32):
            g = generator(nsym)
            self.assertEqual(len(g), nsym + 1)
            self.assertEqual(g[0], 1)
            for i in range(nsym):
                self.assertEqual(poly_eval(g, GF.exp[i]), 0, f"nsym={nsym} i={i}")

    def test_encode_is_systematic_and_a_multiple_of_g(self):
        rng = random.Random(2)
        for nsym in (2, 6, 10):
            for _ in range(20):
                msg = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 40)))
                code = encode(msg, nsym)
                self.assertEqual(code[: len(msg)], msg)
                self.assertEqual(len(code), len(msg) + nsym)
                self.assertEqual(syndromes(code, nsym), [0] * nsym)

    def test_encode_is_linear(self):
        rng = random.Random(3)
        nsym = 6
        for _ in range(20):
            m1 = bytes(rng.randrange(256) for _ in range(10))
            m2 = bytes(rng.randrange(256) for _ in range(10))
            xor = bytes(a ^ b for a, b in zip(m1, m2))
            c1, c2, cx = encode(m1, nsym), encode(m2, nsym), encode(xor, nsym)
            self.assertEqual(cx, bytes(a ^ b for a, b in zip(c1, c2)))

    def test_encode_rejects_bad_sizes(self):
        with self.assertRaises(ValueError):
            encode(b"", 4)
        with self.assertRaises(ValueError):
            encode(b"x" * 250, 6)


class TestDecode(unittest.TestCase):
    def test_roundtrip_no_errors(self):
        rng = random.Random(4)
        for nsym in (4, 8):
            msg = bytes(rng.randrange(256) for _ in range(20))
            self.assertEqual(decode(encode(msg, nsym), nsym), encode(msg, nsym))

    def test_corrects_up_to_t_errors(self):
        rng = random.Random(5)
        for nsym in (4, 6, 8, 16):
            t = nsym // 2
            for _ in range(15):
                msg = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 60)))
                code = encode(msg, nsym)
                nerr = rng.randrange(0, t + 1)
                bad, _ = corrupt(code, rng, errors=nerr)
                self.assertEqual(decode(bad, nsym), code)

    def test_erasures_up_to_nsym(self):
        rng = random.Random(6)
        for nsym in (4, 6, 8):
            for _ in range(10):
                msg = bytes(rng.randrange(256) for _ in range(15))
                code = encode(msg, nsym)
                nera = rng.randrange(0, nsym + 1)
                bad, eras = corrupt(code, rng, erasures=nera)
                self.assertEqual(decode(bad, nsym, eras), code)

    def test_mixed_errata(self):
        rng = random.Random(7)
        for nsym in (6, 8, 12):
            for _ in range(15):
                msg = bytes(rng.randrange(256) for _ in range(20))
                code = encode(msg, nsym)
                nera = rng.randrange(0, nsym + 1)
                nerr = rng.randrange(0, (nsym - nera) // 2 + 1)
                bad, eras = corrupt(code, rng, errors=nerr, erasures=nera)
                self.assertEqual(decode(bad, nsym, eras), code)

    def test_erasure_at_a_good_position(self):
        # declaring a healthy position as an erasure must still work: the
        # solver just finds value 0 there
        rng = random.Random(8)
        nsym = 6
        msg = b"still fine"
        code = encode(msg, nsym)
        bad, _ = corrupt(code, rng, errors=1)
        healed = decode(bad, nsym, erasures=[0])  # position 0 is untouched
        self.assertEqual(healed, code)

    def test_full_length_block(self):
        rng = random.Random(9)
        nsym = 10
        msg = bytes(rng.randrange(256) for _ in range(255 - nsym))
        code = encode(msg, nsym)
        bad, _ = corrupt(code, rng, errors=5)
        self.assertEqual(decode(bad, nsym), code)

    def test_bad_arguments(self):
        code = encode(b"abc", 4)
        with self.assertRaises(ReedSolomonError):
            decode(code, 4, erasures=list(range(5)))
        with self.assertRaises(ValueError):
            decode(code, 4, erasures=[0, 0])
        with self.assertRaises(ValueError):
            decode(code, 4, erasures=[-1])
        with self.assertRaises(ValueError):
            decode(code, 0)

    def test_beyond_capacity_never_lies(self):
        # With t+1 errors the decoder may fail -- or it may "correct" to a
        # different code word.  What it must never do is return a word that
        # is not a code word, or one farther than t from the input.
        rng = random.Random(10)
        nsym = 6
        t = nsym // 2
        returned = refused = 0
        for _ in range(60):
            msg = bytes(rng.randrange(256) for _ in range(12))
            code = encode(msg, nsym)
            bad, _ = corrupt(code, rng, errors=t + 1)
            try:
                out = decode(bad, nsym)
            except ReedSolomonError:
                refused += 1
                continue
            returned += 1
            self.assertEqual(syndromes(out, nsym), [0] * nsym)  # a real code word
            dist = sum(a != b for a, b in zip(out, bad))
            self.assertLessEqual(dist, t)
        self.assertGreater(refused + returned, 0)


class TestIndependentOracles(unittest.TestCase):
    def test_brute_force_nearest_codeword(self):
        # [10, 1] code: only 255 nonzero code words -- enumerate them all.
        n, nsym = 10, 9
        t = nsym // 2
        codewords = [encode([m], nsym) for m in range(1, 256)] + [bytes(n)]
        rng = random.Random(11)
        for _ in range(40):
            msg = bytes([rng.randrange(1, 256)])
            code = encode(msg, nsym)
            nerr = rng.randrange(0, t + 2)
            bad, _ = corrupt(code, rng, errors=nerr)
            dists = [sum(a != b for a, b in zip(cw, bad)) for cw in codewords]
            best = min(dists)
            try:
                out = decode(bad, nsym)
            except ReedSolomonError:
                self.assertGreater(best, t)
                continue
            self.assertLessEqual(best, t)
            self.assertEqual(dists[codewords.index(out)], best)

    def test_minimum_distance_is_mds(self):
        # linear code: minimum distance = minimum weight of a nonzero word.
        # Enumerate all q^2 words of the [6, 2] code as m0*C0 + m1*C1.
        n, nsym = 6, 4
        c0 = encode([1, 0], nsym)
        c1 = encode([0, 1], nsym)
        best = n + 1
        for m0 in range(256):
            for m1 in range(256):
                if m0 == 0 and m1 == 0:
                    continue
                w = bytes(GF.mul(m0, a) ^ GF.mul(m1, b) for a, b in zip(c0, c1))
                best = min(best, sum(1 for x in w if x))
        self.assertEqual(best, n - 2 + 1)  # MDS: d = n - k + 1

    def test_linear_solve_decoder_agrees(self):
        # Independent decoder: for every position subset of size <= t, solve
        # the syndrome equations by Gaussian elimination.  Any consistent
        # solution is a code word within t of the received word, and by the
        # code's minimum distance there can be only one -- the decoder's.
        n, nsym = 10, 6
        t = nsym // 2
        rng = random.Random(12)
        for trial in range(12):
            msg = bytes(rng.randrange(256) for _ in range(n - nsym))
            code = encode(msg, nsym)
            nerr = rng.randrange(1, t + 1)
            bad, _ = corrupt(code, rng, errors=nerr)
            S = syndromes(bad, nsym)
            out = decode(bad, nsym)
            found = 0
            for size in range(1, t + 1):
                for positions in itertools.combinations(range(n), size):
                    X = [GF.pow(ALPHA, n - 1 - j) for j in positions]
                    A = [[GF.pow(x, i) for x in X] for i in range(size)]
                    vals = solve_gf(A, S[:size])
                    if vals is None:
                        continue
                    cand = bytearray(bad)
                    for j, v in zip(positions, vals):
                        cand[j] ^= v
                    if any(syndromes(bytes(cand), nsym)):
                        continue  # consistent with a prefix but not a code word
                    found += 1
                    self.assertEqual(bytes(cand), out, f"trial {trial}")
            self.assertGreaterEqual(found, 1)

    def test_bm_finds_the_true_locator(self):
        # with known injected errors, BM's locator must have exactly those roots
        rng = random.Random(13)
        n, nsym = 20, 8
        msg = bytes(rng.randrange(256) for _ in range(n - nsym))
        code = encode(msg, nsym)
        bad, _ = corrupt(code, rng, errors=3)
        positions = [j for j in range(n) if bad[j] != code[j]]
        loc = berlekamp_massey(syndromes(bad, nsym))
        self.assertEqual(sorted(chien_search(loc, n)), sorted(positions))


if __name__ == "__main__":
    unittest.main()
