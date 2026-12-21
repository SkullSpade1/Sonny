"""Tests for 057 -- BWT compressor front-end.

Style: invariant and cross-check tests.  Every stage is held to an
independent oracle (naive suffix sort, rotation-based BWT, enumeration of
all small strings), and the pipeline to round trips.
"""

import itertools
import random
import unittest
from fractions import Fraction

from main import (
    MTF_ALPHABET,
    bwt_compress,
    bwt_decode,
    bwt_decompress,
    bwt_encode,
    canonical_codes,
    demo_corpora,
    huffman_compress,
    huffman_decode,
    huffman_decompress,
    huffman_encode,
    huffman_lengths,
    mtf_decode,
    mtf_encode,
    pack_lengths,
    rle_decode,
    rle_encode,
    suffix_array,
    unpack_lengths,
)


def random_bytes(rng, n, alphabet):
    return bytes(rng.choice(alphabet) for _ in range(n))


class SuffixArrayTests(unittest.TestCase):
    def test_naive_oracle(self):
        rng = random.Random(1)
        for alphabet in ([0, 1], [0, 1, 2], list(range(256))):
            for n in range(0, 61, 7):
                seq = [rng.choice(alphabet) for _ in range(n)]
                expected = sorted(range(n), key=lambda i: seq[i:])
                self.assertEqual(suffix_array(seq), expected, (alphabet, seq))

    def test_permutation_and_sorted_order(self):
        rng = random.Random(2)
        for _ in range(100):
            n = rng.randrange(1, 80)
            seq = [rng.randrange(4) for _ in range(n)]
            sa = suffix_array(seq)
            self.assertEqual(sorted(sa), list(range(n)))
            for a, b in zip(sa, sa[1:]):
                self.assertLess(seq[a:], seq[b:])

    def test_all_equal(self):
        for n in range(0, 50):
            self.assertEqual(suffix_array([7] * n), list(range(n - 1, -1, -1)))

    def test_empty(self):
        self.assertEqual(suffix_array([]), [])


class BWTTests(unittest.TestCase):
    def test_matches_rotation_oracle(self):
        """Suffix-array BWT equals the textbook sorted-rotations BWT."""
        rng = random.Random(3)
        for alphabet in ([0], [0, 1], [0, 1, 2], list(range(256))):
            for n in range(0, 30):
                data = random_bytes(rng, n, alphabet)
                last, primary = bwt_encode(data)
                t = [b + 1 for b in data] + [0]
                rotations = sorted(range(len(t)), key=lambda i: t[i:] + t[:i])
                expected_last = [t[i - 1] for i in rotations]
                self.assertEqual(last, expected_last)
                self.assertEqual(primary, rotations.index(0))

    def test_last_column_is_permutation_with_one_sentinel(self):
        rng = random.Random(4)
        for _ in range(50):
            data = random_bytes(rng, rng.randrange(0, 100), list(range(256)))
            last, primary = bwt_encode(data)
            t = [b + 1 for b in data] + [0]
            self.assertEqual(sorted(last), sorted(t))
            self.assertEqual(last.count(0), 1)
            self.assertEqual(last[primary], 0)

    def test_exhaustive_inverse_binary(self):
        """Every binary string up to length 12 round trips."""
        for n in range(1, 13):
            for bits in itertools.product([0, 1], repeat=n):
                data = bytes(bits)
                self.assertEqual(bwt_decode(*bwt_encode(data)), data, data)

    def test_exhaustive_inverse_ternary(self):
        for n in range(1, 7):
            for syms in itertools.product([0, 1, 2], repeat=n):
                data = bytes(syms)
                self.assertEqual(bwt_decode(*bwt_encode(data)), data, data)

    def test_random_inverse(self):
        rng = random.Random(5)
        for _ in range(200):
            n = rng.randrange(0, 150)
            data = random_bytes(rng, n, list(range(rng.choice([1, 2, 5, 256]))))
            self.assertEqual(bwt_decode(*bwt_encode(data)), data)

    def test_lf_walk_is_one_cycle(self):
        """LF visits every row once and returns to primary after n steps."""
        rng = random.Random(6)
        for _ in range(30):
            data = random_bytes(rng, rng.randrange(1, 60), [0, 1, 2])
            last, primary = bwt_encode(data)
            n = len(last)
            counts = {}
            for c in last:
                counts[c] = counts.get(c, 0) + 1
            C = {}
            total = 0
            for c in sorted(counts):
                C[c] = total
                total += counts[c]
            seen = {}
            LF = []
            for c in last:
                LF.append(C[c] + seen.get(c, 0))
                seen[c] = seen.get(c, 0) + 1
            row = primary
            visited = set()
            for _ in range(n):
                visited.add(row)
                row = LF[row]
            self.assertEqual(row, primary)
            self.assertEqual(len(visited), n)

    def test_rejects_missing_sentinel(self):
        with self.assertRaises(ValueError):
            # a last column with no 0 cannot be a BWT of shifted bytes
            bwt_decode([1, 2, 3], 0)


class MTFTests(unittest.TestCase):
    def test_round_trip(self):
        rng = random.Random(7)
        for size in (1, 2, 5, 257):
            for _ in range(50):
                syms = [rng.randrange(size) for _ in range(rng.randrange(0, 80))]
                self.assertEqual(mtf_decode(mtf_encode(syms, size), size), syms)

    def test_output_range(self):
        rng = random.Random(8)
        syms = [rng.randrange(257) for _ in range(300)]
        out = mtf_encode(syms, 257)
        self.assertTrue(all(0 <= i < 257 for i in out))

    def test_run_of_same_symbol_is_zeros_after_the_first(self):
        out = mtf_encode([4, 4, 4, 4], 5)
        self.assertEqual(out[0], 4)  # first index in the initial table
        self.assertEqual(out[1:], [0, 0, 0])

    def test_immediate_repeat_is_zero(self):
        # only an immediate repeat is at the front of the table
        out = mtf_encode([3, 3, 1, 1, 3, 3], 5)
        self.assertEqual(out[1], 0)
        self.assertEqual(out[3], 0)
        self.assertEqual(out[5], 0)


class HuffmanTests(unittest.TestCase):
    def test_kraft_equality(self):
        """Huffman lengths satisfy Kraft with equality (a complete code)."""
        rng = random.Random(9)
        for _ in range(50):
            k = rng.randrange(1, 30)
            freqs = {s: rng.randrange(1, 100) for s in range(k)}
            lengths = huffman_lengths(freqs)
            if k == 1:
                self.assertEqual(list(lengths.values()), [1])
                continue
            self.assertEqual(sum(Fraction(1, 2 ** l) for l in lengths.values()), 1)

    def test_prefix_free(self):
        rng = random.Random(10)
        for _ in range(30):
            freqs = {s: rng.randrange(1, 1000) for s in range(rng.randrange(1, 20))}
            codes = canonical_codes(huffman_lengths(freqs))
            words = [(format(c, "0%db" % l), s) for s, (c, l) in codes.items()]
            for w1, s1 in words:
                for w2, s2 in words:
                    if s1 != s2:
                        self.assertFalse(w2.startswith(w1), (s1, s2, w1, w2))

    def test_round_trip(self):
        rng = random.Random(11)
        for _ in range(50):
            k = rng.randrange(1, 20)
            lengths = huffman_lengths({s: rng.randrange(1, 50) for s in range(k)})
            msg = [rng.choice(sorted(lengths)) for _ in range(rng.randrange(0, 200))]
            blob = huffman_encode(msg, lengths)
            self.assertEqual(huffman_decode(blob, lengths, len(msg)), msg)

    def test_decode_from_lengths_alone(self):
        """The decoder rebuilds the codes from lengths, never from the encoder."""
        rng = random.Random(12)
        freqs = {s: rng.randrange(1, 100) for s in range(10)}
        lengths = huffman_lengths(freqs)
        msg = [rng.choice(sorted(lengths)) for _ in range(300)]
        blob = huffman_encode(msg, lengths)
        rebuilt = {s: l for s, l in lengths.items()}
        self.assertEqual(huffman_decode(blob, rebuilt, len(msg)), msg)

    def test_single_symbol(self):
        lengths = huffman_lengths({5: 42})
        self.assertEqual(lengths, {5: 1})
        blob = huffman_encode([5, 5, 5], lengths)
        self.assertEqual(huffman_decode(blob, lengths, 3), [5, 5, 5])

    def test_canonical_codes_depend_only_on_lengths(self):
        rng = random.Random(13)
        for _ in range(20):
            freqs = {s: rng.randrange(1, 100) for s in range(rng.randrange(1, 15))}
            lengths = huffman_lengths(freqs)
            a = canonical_codes(lengths)
            b = canonical_codes(dict(reversed(list(lengths.items()))))
            self.assertEqual(a, b)

    def test_empty(self):
        self.assertEqual(huffman_lengths({}), {})
        self.assertEqual(huffman_decode(b"", {}, 0), [])
        self.assertEqual(huffman_encode([], {}), b"")


class LengthTableTests(unittest.TestCase):
    def test_round_trip_sparse_and_dense(self):
        tables = [
            {},
            {0: 1},
            {256: 3},
            {0: 2, 5: 7, 256: 4},
            {s: (s % 15) + 1 for s in range(0, 257, 9)},
            {s: 8 for s in range(257)},
        ]
        for lengths in tables:
            blob = pack_lengths(lengths)
            got, offset = unpack_lengths(blob, 0)
            self.assertEqual(got, lengths)
            self.assertEqual(offset, len(blob))

    def test_picks_the_shorter_mode(self):
        dense = pack_lengths({s: 8 for s in range(257)})
        self.assertEqual(dense[0], 1)  # dense mode wins for a full alphabet
        sparse = pack_lengths({3: 2, 200: 5})
        self.assertEqual(sparse[0], 0)  # sparse mode wins for two symbols


class RLETests(unittest.TestCase):
    def test_round_trip(self):
        rng = random.Random(15)
        cases = [
            [],
            [0],
            [0, 0, 0],
            [1],
            [7, 0, 0, 3, 0, 5],
            [0] * 300,
            [0] * 255,
            [0] * 256,
            [0] * 255 + [1] + [0] * 255,
        ]
        for _ in range(50):
            cases.append([rng.choice([0, 0, 0, 1, 2, 256]) for _ in range(rng.randrange(0, 120))])
        for syms in cases:
            self.assertEqual(rle_decode(rle_encode(syms)), syms)

    def test_long_runs_split(self):
        self.assertEqual(rle_encode([0] * 300), [0, 255, 0, 45])

    def test_no_zeros_passes_through(self):
        self.assertEqual(rle_encode([3, 1, 2]), [3, 1, 2])

    def test_never_emits_a_lone_zero(self):
        rng = random.Random(16)
        for _ in range(100):
            syms = [rng.choice([0, 0, 1, 2, 3]) for _ in range(rng.randrange(0, 60))]
            enc = rle_encode(syms)
            for i, s in enumerate(enc):
                if s == 0:
                    self.assertLess(i + 1, len(enc))
                    self.assertGreater(enc[i + 1], 0)

    def test_rejects_malformed(self):
        with self.assertRaises(ValueError):
            rle_decode([1, 0])  # dangling marker
        with self.assertRaises(ValueError):
            rle_decode([0, 0])  # zero-length run


class PipelineTests(unittest.TestCase):
    def test_round_trip_edge_cases(self):
        cases = [
            b"",
            b"a",
            b"\x00",
            b"\xff",
            bytes(range(256)),
            b"\x00" * 1000,
            b"\xff" * 1000,
            b"ab" * 500,
            bytes(range(256)) * 4,
        ]
        for data in cases:
            for rle in (False, True):
                self.assertEqual(bwt_decompress(bwt_compress(data, rle=rle)), data)
            self.assertEqual(huffman_decompress(huffman_compress(data)), data)

    def test_round_trip_random(self):
        rng = random.Random(14)
        for _ in range(120):
            n = rng.randrange(0, 300)
            alphabet = list(range(rng.choice([1, 2, 3, 16, 256])))
            data = random_bytes(rng, n, alphabet)
            for rle in (False, True):
                self.assertEqual(bwt_decompress(bwt_compress(data, rle=rle)), data)
            self.assertEqual(huffman_decompress(huffman_compress(data)), data)

    def test_round_trip_corpora(self):
        for name, data in demo_corpora().items():
            for rle in (False, True):
                self.assertEqual(bwt_decompress(bwt_compress(data, rle=rle)), data, name)

    def test_bwt_beats_plain_huffman_on_repetitive_corpora(self):
        corpora = demo_corpora()
        for name in ("repeated motif", "english-like"):
            data = corpora[name]
            for rle in (False, True):
                self.assertLess(len(bwt_compress(data, rle=rle)), len(huffman_compress(data)), name)

    def test_rle_helps_when_bwt_concentrates(self):
        corpora = demo_corpora()
        for name in ("repeated motif", "english-like"):
            data = corpora[name]
            self.assertLessEqual(len(bwt_compress(data, rle=True)), len(bwt_compress(data, rle=False)), name)

    def test_bwt_does_not_explode_noise(self):
        data = demo_corpora()["uniform"]
        for rle in (False, True):
            self.assertLessEqual(len(bwt_compress(data, rle=rle)), len(data) + 700)

    def test_bwt_makes_mtf_skewed(self):
        """BWT + MTF concentrates the english corpus far more than MTF alone."""
        data = demo_corpora()["english-like"]

        def zeros(seq):
            return seq.count(0) / len(seq)

        last, _ = bwt_encode(data)
        after_bwt = mtf_encode(last, MTF_ALPHABET)
        after_raw = mtf_encode(list(data), 256)
        self.assertGreater(zeros(after_bwt), zeros(after_raw))

    def test_header_states_the_original_length(self):
        for data in (b"", b"x", b"hello world"):
            blob = bwt_compress(data)
            self.assertEqual(int.from_bytes(blob[:4], "big"), len(data))


if __name__ == "__main__":
    unittest.main()
