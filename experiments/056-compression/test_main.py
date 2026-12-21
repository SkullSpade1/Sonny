"""Tests for 056 -- LZ77 + Huffman vs adaptive arithmetic coding."""

import math
import random
import unittest
from fractions import Fraction
from itertools import product

import main
from main import (
    AdaptiveModel,
    ArithmeticDecoder,
    ArithmeticEncoder,
    BitReader,
    BitWriter,
    DIST_BASE,
    DIST_EXTRA,
    LENGTH_BASE,
    LENGTH_EXTRA,
    _bucket,
    arith_compress,
    arith_decompress,
    arith_encode,
    canonical_codes,
    canonical_decode_table,
    huffman_lengths,
    kraft_sum,
    lz77_decode,
    lz77_tokens,
    lzh_compress,
    lzh_decompress,
)


def exact_probability(data, alphabet, limit):
    """The exact probability the adaptive model assigns to ``data``."""
    model = AdaptiveModel(alphabet, limit=limit)
    p = Fraction(1)
    for sym in data:
        p *= Fraction(model.counts[sym], model.total)
        model.update(sym)
    return p


class BitIOTest(unittest.TestCase):
    def test_round_trip_random_widths(self):
        rng = random.Random(1)
        fields = [(rng.randrange(1 << w), w) for w in (rng.randrange(0, 17) for _ in range(200))]
        w = BitWriter()
        for value, width in fields:
            w.write(value, width)
        blob = w.finish()
        r = BitReader(blob)
        for value, width in fields:
            self.assertEqual(r.read(width), value)
        self.assertEqual(w.nbits_written, sum(width for _, width in fields))

    def test_msb_first_layout(self):
        w = BitWriter()
        w.write(0b101, 3)
        w.write(0b1, 1)
        self.assertEqual(w.finish(), bytes([0b10110000]))

    def test_reader_runs_out(self):
        r = BitReader(b"\xff")
        r.read(8)
        with self.assertRaises(EOFError):
            r.read(1)

    def test_writer_rejects_oversized_value(self):
        w = BitWriter()
        with self.assertRaises(ValueError):
            w.write(4, 2)


class HuffmanTest(unittest.TestCase):
    def random_freqs(self, rng, n, hi=1000):
        return {s: rng.randrange(1, hi) for s in range(n)}

    def test_prefix_free_and_complete(self):
        rng = random.Random(2)
        for _ in range(50):
            freqs = self.random_freqs(rng, rng.randrange(1, 40))
            lengths = huffman_lengths(freqs)
            self.assertEqual(set(lengths), set(freqs))
            # Kraft equality: a full binary tree, exactly
            self.assertEqual(kraft_sum(lengths), 1)
            codes = canonical_codes(lengths)
            words = [format(c, "0%db" % l) for c, l in codes.values()]
            for a in words:
                for b in words:
                    if a is not b and a != b:
                        self.assertFalse(b.startswith(a), (a, b))

    def test_optimal_against_brute_force(self):
        # every length vector satisfying Kraft equality, for small alphabets
        rng = random.Random(3)
        for _ in range(12):
            n = rng.randrange(2, 7)
            weights = [rng.randrange(1, 20) for _ in range(n)]
            lengths = huffman_lengths({i: w for i, w in enumerate(weights)})
            cost = sum(weights[s] * l for s, l in lengths.items())
            best = None
            for lens in product(range(1, n), repeat=n):
                if sum(Fraction(1, 1 << l) for l in lens) != 1:
                    continue
                c = sum(w * l for w, l in zip(weights, lens))
                if best is None or c < best:
                    best = c
            self.assertEqual(cost, best, (weights, lengths))

    def test_single_symbol(self):
        self.assertEqual(huffman_lengths({7: 5}), {7: 1})
        self.assertEqual(huffman_lengths({}), {})

    def test_depth_limit_is_documented(self):
        # Fibonacci counts build the deepest possible tree: these 18
        # force depth 17, past the 15-bit format limit
        fib = {i: f for i, f in enumerate([1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89,
                                          144, 233, 377, 610, 987, 1597, 2584])}
        with self.assertRaises(ValueError):
            huffman_lengths(fib)
        # just under the limit is fine
        small = {i: f for i, f in enumerate([1, 1, 2, 3, 5, 8, 13, 21, 34, 55,
                                            89, 144, 233, 377])}
        lengths = huffman_lengths(small)
        self.assertLessEqual(max(lengths.values()), 15)

    def test_canonical_decode_table_inverts_codes(self):
        rng = random.Random(4)
        for _ in range(20):
            lengths = huffman_lengths(self.random_freqs(rng, rng.randrange(2, 30)))
            codes = canonical_codes(lengths)
            table = canonical_decode_table(lengths)
            for sym, (code, l) in codes.items():
                self.assertEqual(table[(l, code)], sym)


class LZ77Test(unittest.TestCase):
    def check_round_trip(self, data, window=main.WINDOW):
        tokens = lz77_tokens(data, window=window)
        self.assertEqual(lz77_decode(tokens), data)

    def test_round_trips(self):
        rng = random.Random(5)
        cases = [
            b"",
            b"x",
            b"ab" * 3,
            b"a" * 1000,
            bytes(rng.randrange(256) for _ in range(1000)),
            (b"the quick brown fox " * 50),
            bytes(rng.choice(b"ab") for _ in range(2000)),
        ]
        for data in cases:
            self.check_round_trip(data)

    def test_window_invariant(self):
        # every match must point back inside the window and reproduce bytes
        rng = random.Random(6)
        data = bytes(rng.choice(b"abcde") for _ in range(1500))
        window = 64
        out = bytearray()
        for tok in lz77_tokens(data, window=window):
            if tok[0] == "lit":
                out.append(tok[1])
            else:
                length, dist = tok
                self.assertGreaterEqual(length, main.MIN_MATCH)
                self.assertLessEqual(dist, window)
                self.assertLessEqual(dist, len(out))
                for _ in range(length):
                    out.append(out[-dist])
        self.assertEqual(bytes(out), data)

    def test_matches_are_not_trivial(self):
        data = b"abcdefgh" * 200
        tokens = lz77_tokens(data)
        matches = [t for t in tokens if t[0] != "lit"]
        self.assertTrue(matches)
        self.assertLess(len(tokens), len(data) // 8)
        # no match is shorter than the minimum
        for tok in tokens:
            if tok[0] != "lit":
                self.assertGreaterEqual(tok[0], main.MIN_MATCH)

    def test_distance_never_exceeds_output_so_far(self):
        rng = random.Random(7)
        data = bytes(rng.choice(b"xy") for _ in range(500))
        produced = 0
        for tok in lz77_tokens(data):
            if tok[0] == "lit":
                produced += 1
            else:
                self.assertLessEqual(tok[1], produced)
                produced += tok[0]
        self.assertEqual(produced, len(data))


class BucketTest(unittest.TestCase):
    def test_length_buckets_cover_3_to_258(self):
        for length in range(3, 259):
            i, off, extra = _bucket(length, LENGTH_BASE, LENGTH_EXTRA)
            self.assertEqual(LENGTH_BASE[i] + off, length)
            self.assertLess(off, 1 << extra if extra else 1)

    def test_distance_buckets_cover_1_to_32768(self):
        for dist in range(1, 32769):
            i, off, extra = _bucket(dist, DIST_BASE, DIST_EXTRA)
            self.assertEqual(DIST_BASE[i] + off, dist)
            self.assertLess(off, 1 << extra if extra else 1)


class LZHTest(unittest.TestCase):
    def round_trip(self, data):
        self.assertEqual(lzh_decompress(lzh_compress(data)), data)

    def test_round_trips(self):
        rng = random.Random(8)
        cases = [
            b"",
            b"q",
            b"\x00" * 300,
            bytes(range(256)),
            bytes(range(256)) * 4,
            bytes(rng.randrange(256) for _ in range(700)),
            b"abcabcabd" * 100,
            bytes(rng.choice(b"ab") for _ in range(1500)),
        ]
        for data in cases:
            self.round_trip(data)

    def test_header_detects_wrong_length(self):
        blob = bytearray(lzh_compress(b"hello hello hello"))
        # 24-bit length header says 17; claim 16 instead
        blob[2] ^= 0x01
        with self.assertRaises(ValueError):
            lzh_decompress(bytes(blob))

    def test_truncated_stream_is_rejected(self):
        blob = lzh_compress(b"the quick brown fox " * 20)
        for cut in (0, 1, len(blob) // 2, len(blob) - 1):
            with self.assertRaises((EOFError, ValueError)):
                lzh_decompress(blob[:cut])

    def test_beats_arithmetic_on_repeated_motif(self):
        data = (b"the quick brown fox jumps over the lazy dog. " * 100)[:3000]
        self.assertLess(len(lzh_compress(data)), len(arith_compress(data)))


class ArithmeticTest(unittest.TestCase):
    def test_round_trips(self):
        rng = random.Random(10)
        cases = [
            b"",
            b"a",
            b"abracadabra" * 30,
            bytes(rng.randrange(256) for _ in range(500)),
            bytes(rng.choice(b"aaaaabc") for _ in range(800)),
            bytes(rng.choice(range(4)) for _ in range(1200)),
        ]
        for data in cases:
            blob = arith_compress(data)
            self.assertEqual(arith_decompress(blob, len(data)), data)

    def test_round_trips_with_rescaling(self):
        # a tiny limit forces the model to rescale many times
        rng = random.Random(11)
        data = bytes(rng.choice(b"abcd") for _ in range(3000))
        for limit in (64, 100, 512):
            blob = arith_compress(data, limit=limit)
            self.assertEqual(arith_decompress(blob, len(data), limit=limit), data)

    def test_code_length_matches_exact_probability(self):
        # the arithmetic coder's bits must lie in [-log2 P, -log2 P + 2]:
        # the interval guarantees no shorter code, and the two-bit flush
        # (plus pending bits) is the only overhead
        rng = random.Random(12)
        for limit in (1 << 15, 64):
            data = bytes(rng.choice(b"abc") for _ in range(120))
            p = exact_probability(data, 256, limit)
            blob, bits = arith_encode(data, limit=limit)
            ideal = -math.log2(p)
            self.assertGreaterEqual(bits, ideal - 1)
            self.assertLessEqual(bits, ideal + 2)
            self.assertEqual(arith_decompress(blob, len(data), limit=limit), data)

    def test_model_cum_and_find_agree(self):
        rng = random.Random(13)
        model = AdaptiveModel(7, limit=100)
        for _ in range(300):
            total = model.total
            self.assertEqual(sum(model.counts), total)
            for t in range(0, total, max(1, total // 5)):
                sym = model.find(t)
                self.assertLessEqual(model.cum(sym), t)
                self.assertLess(t, model.cum(sym) + model.counts[sym])
            model.update(rng.randrange(7))

    def test_rescale_keeps_every_symbol_possible(self):
        model = AdaptiveModel(5, limit=40)
        for _ in range(500):
            model.update(0)
        self.assertLessEqual(model.total, 40)
        self.assertTrue(all(c >= 1 for c in model.counts))
        self.assertEqual(sum(model.counts), model.total)

    def test_beats_lzh_on_skewed_iid(self):
        rng = random.Random(14)
        weights = [1.0 / (i + 1) for i in range(26)]
        data = b"".join(
            rng.choices([bytes([97 + i]) for i in range(26)], weights=weights)[0]
            for _ in range(3000)
        )
        self.assertLess(len(arith_compress(data)), len(lzh_compress(data)))

    def test_uniform_noise_does_not_shrink(self):
        rng = random.Random(15)
        data = bytes(rng.randrange(256) for _ in range(1000))
        # adaptive order-0 pays a model cost on noise: it must not get
        # shorter, and must stay close to the raw size
        self.assertGreaterEqual(len(arith_compress(data)), len(data))
        self.assertLess(len(arith_compress(data)), len(data) + 400)


if __name__ == "__main__":
    unittest.main()
