"""Tests for entropy coding (experiment 022).

Both coders are held to their theoretical guarantees, not just to
round-tripping:

- Huffman: prefix-free, exact round-trip, length < n*H + n.
- Arithmetic: exact round-trip, length within 2 bits of n*H.
- On skewed data arithmetic coding strictly beats Huffman.
"""

import random
import unittest

from entropy import (
    arithmetic_decode,
    arithmetic_encode,
    entropy_bits,
    frequencies,
    huffman_codes,
    huffman_decode,
    huffman_encode,
)


def roundtrip_huffman(testcase, data):
    codes = huffman_codes(frequencies(data))
    bits = huffman_encode(data, codes)
    testcase.assertEqual(huffman_decode(bits, codes, len(data)), data)
    return len(bits)


def roundtrip_arithmetic(testcase, data):
    freq = frequencies(data)
    bits = arithmetic_encode(data, freq)
    testcase.assertEqual(arithmetic_decode(bits, freq, len(data)), data)
    return len(bits)


class HuffmanTests(unittest.TestCase):
    def test_prefix_free(self):
        rng = random.Random(1)
        for _ in range(20):
            data = [rng.choice("abcde") for _ in range(50)]
            codes = huffman_codes(frequencies(data))
            words = list(codes.values())
            for a in words:
                for b in words:
                    if a is not b and a != b:
                        self.assertFalse(b.startswith(a), f"{a!r} is a prefix of {b!r}")

    def test_roundtrip(self):
        roundtrip_huffman(self, list("mississippi river"))

    def test_within_one_bit_per_symbol_of_entropy(self):
        rng = random.Random(2)
        for _ in range(10):
            data = [rng.choice("abcd") for _ in range(200)]
            n = len(data)
            self.assertLess(roundtrip_huffman(self, data), entropy_bits(data) + n)

    def test_single_symbol_alphabet(self):
        data = ["x"] * 10
        roundtrip_huffman(self, data)
        roundtrip_arithmetic(self, data)

    def test_empty(self):
        self.assertEqual(arithmetic_encode([], {}), [])
        self.assertEqual(arithmetic_decode([], {}, 0), [])

    def test_uniform_alphabet_is_log2_k_bits(self):
        data = list("abcd") * 25
        self.assertEqual(roundtrip_huffman(self, data), 200)  # 100 symbols * 2 bits


class ArithmeticTests(unittest.TestCase):
    def test_roundtrip(self):
        roundtrip_arithmetic(self, list("mississippi river"))

    def test_within_two_bits_of_entropy(self):
        rng = random.Random(3)
        for _ in range(10):
            data = [rng.choice("abcd") for _ in range(200)]
            self.assertLessEqual(roundtrip_arithmetic(self, data), entropy_bits(data) + 2)

    def test_skewed_data(self):
        data = ["a"] * 99 + ["b"]
        bits = roundtrip_arithmetic(self, data)
        self.assertLess(bits, entropy_bits(data) + 2)

    def test_empty(self):
        self.assertEqual(arithmetic_encode([], {}), [])

    def test_uniform_matches_entropy(self):
        data = list("abcd") * 25
        bits = roundtrip_arithmetic(self, data)
        self.assertAlmostEqual(bits, 200, delta=2)  # 100 symbols * 2 bits


class ComparisonTests(unittest.TestCase):
    def test_arithmetic_beats_huffman_on_skewed_data(self):
        data = ["a"] * 90 + ["b"] * 5 + ["c"] * 3 + ["d"] * 2
        huff = roundtrip_huffman(self, data)
        arith = roundtrip_arithmetic(self, data)
        self.assertLess(arith, huff)

    def test_entropy_of_uniform_is_log2(self):
        self.assertAlmostEqual(entropy_bits(list("abcd")), 8.0)


if __name__ == "__main__":
    unittest.main()
