"""Tests for 058 -- PPM (context modelling) vs order-0 arithmetic coding.

The style is the repository's: two implementations of one specification.
``main`` keeps PPM as a trie of contexts; here a naive model rescans the
history from scratch for every query. Exact probabilities are compared
as Fractions, never as floats.
"""

import random
import unittest
from fractions import Fraction

import main
from main import (
    ArithmeticDecoder,
    ArithmeticEncoder,
    BitReader,
    BitWriter,
    Order0Model,
    PPMModel,
    compress,
    decompress,
    encode_symbol,
    order0_compress,
    order0_decompress,
    ppm_compress,
    ppm_decompress,
)


# ---------------------------------------------------------------------------
# naive reference model: rescan the history, no shared code with main
# ---------------------------------------------------------------------------


def naive_counts(history, ctx):
    """Counts of symbols following every occurrence of ``ctx`` in ``history``."""
    n = len(ctx)
    counts = {}
    for j in range(n, len(history)):
        if tuple(history[j - n:j]) == ctx:
            counts[history[j]] = counts.get(history[j], 0) + 1
    return counts


def naive_prob(history, sym, alphabet, max_order):
    """PPM escape-method-C probability with exclusion, via plain dicts and scans."""
    factor = Fraction(1)
    excluded = set()
    for k in range(min(max_order, len(history)), -1, -1):
        ctx = tuple(history[len(history) - k:]) if k else ()
        counts = naive_counts(history, ctx)
        if not counts:
            continue
        live = sum(c for s, c in counts.items() if s not in excluded)
        total = live + len(counts)
        if sym in counts and sym not in excluded:
            return factor * Fraction(counts[sym], total)
        factor *= Fraction(len(counts), total)
        excluded |= set(counts)
    rest = [s for s in alphabet if s not in excluded] or alphabet
    if sym not in rest:
        return Fraction(0)
    return factor * Fraction(1, len(rest))


def naive_intervals(history, sym, alphabet, max_order):
    """The (cum_low, cum_high, total) intervals the encoder must use, per context."""
    out = []
    excluded = set()
    for k in range(min(max_order, len(history)), -1, -1):
        ctx = tuple(history[len(history) - k:]) if k else ()
        counts = naive_counts(history, ctx)
        if not counts:
            continue  # escape with probability 1: no bits, no interval
        total = sum(c for s, c in counts.items() if s not in excluded) + len(counts)
        cum = 0
        for s in alphabet:
            if s in excluded or s not in counts:
                continue
            if s == sym:
                out.append((cum, cum + counts[s], total))
                return out
            cum += counts[s]
        out.append((cum, cum + len(counts), total))
        excluded |= set(counts)
    rest = [s for s in alphabet if s not in excluded] or alphabet
    idx = rest.index(sym)
    out.append((idx, idx + 1, len(rest)))
    return out


def reference_interval(intervals):
    """Exact [low, high) after coding ``intervals``, as Fractions."""
    low, high = Fraction(0), Fraction(1)
    for cum_low, cum_high, total in intervals:
        width = high - low
        high = low + width * cum_high / total
        low = low + width * cum_low / total
    return low, high


def encode_collect(data, model):
    """Encode, returning (payload, meaningful bit count, exact message probability)."""
    enc = ArithmeticEncoder()
    history = []
    p = Fraction(1)
    for sym in data:
        p *= model.probability(history, sym)
        encode_symbol(enc, model, history, sym)
        model.update(history, sym)
        history.append(sym)
    payload = enc.finish()
    return payload, enc.writer.nbits, p


def naive_tail(history, alphabet, max_order):
    """Escape mass reaching order -1, and the symbols still available there."""
    excluded = set()
    mass = Fraction(1)
    for k in range(min(max_order, len(history)), -1, -1):
        ctx = tuple(history[len(history) - k:]) if k else ()
        counts = naive_counts(history, ctx)
        if not counts:
            continue
        live = sum(c for s, c in counts.items() if s not in excluded)
        total = live + len(counts)
        mass *= Fraction(len(counts), total)
        excluded |= set(counts)
    return mass, [s for s in alphabet if s not in excluded]


def random_case(rng, max_alpha=5, max_order=3, max_len=40):
    alphabet = list(range(rng.randrange(1, max_alpha + 1)))
    order = rng.randrange(0, max_order + 1)
    n = rng.randrange(0, max_len + 1)
    data = [rng.choice(alphabet) for _ in range(n)]
    return alphabet, order, data


# ---------------------------------------------------------------------------
# bit I/O
# ---------------------------------------------------------------------------


class TestBitIO(unittest.TestCase):
    def test_writer_reader_roundtrip(self):
        rng = random.Random(1)
        for n in (0, 1, 7, 8, 9, 64, 100):
            bits = [rng.randrange(2) for _ in range(n)]
            w = BitWriter()
            for b in bits:
                w.write(b)
            data = w.finish()
            self.assertEqual(w.nbits, n)
            r = BitReader(data)
            self.assertEqual([r.read() for _ in bits], bits)

    def test_reader_pads_with_zeros_past_end(self):
        r = BitReader(b"\x80")
        self.assertEqual([r.read() for _ in range(9)], [1] + [0] * 8)


# ---------------------------------------------------------------------------
# arithmetic coder
# ---------------------------------------------------------------------------


class TestArithmeticCoder(unittest.TestCase):
    def test_roundtrip_random_messages(self):
        rng = random.Random(2)
        for _ in range(40):
            alphabet, order, data = random_case(rng)
            for factory in (
                lambda: PPMModel(alphabet, order),
                lambda: Order0Model(alphabet),
            ):
                blob = compress(data, factory())
                self.assertEqual(decompress(blob, factory()), data)

    def test_empty_message(self):
        for factory in (lambda: PPMModel([0, 1], 2), lambda: Order0Model([0, 1])):
            blob = compress([], factory())
            self.assertEqual(len(blob), 4 + 1)  # header + at least one payload byte
            self.assertEqual(decompress(blob, factory()), [])

    def test_single_symbol_alphabet(self):
        alphabet = [7]
        for order in (0, 1, 2):
            data = [7] * 30
            blob = compress(data, PPMModel(alphabet, order))
            self.assertEqual(decompress(blob, PPMModel(alphabet, order)), data)

    def test_code_length_is_near_ideal(self):
        """Exact integer bound: P * 2^L <= 4, i.e. the code is at most 2 bits over ideal.

        P is the exact message probability (Fraction). Arithmetic coding
        cannot beat the information content by more than its termination
        slack, so this is a real optimality check, not a sanity check.
        """
        rng = random.Random(3)
        for _ in range(60):
            alphabet, order, data = random_case(rng, max_len=25)
            if not data:
                continue
            for factory in (
                lambda: PPMModel(alphabet, order),
                lambda: Order0Model(alphabet),
            ):
                payload, nbits, p = encode_collect(data, factory())
                self.assertGreater(nbits, 0)
                self.assertLessEqual(p.numerator * (1 << nbits), 4 * p.denominator)

    def test_bits_land_inside_the_reference_interval(self):
        """A Fraction-based encoder computes the exact interval; the bits must be in it."""
        rng = random.Random(4)
        for trial in range(25):
            alphabet = list(range(rng.randrange(2, 5)))
            order = rng.randrange(0, 3)
            data = [rng.choice(alphabet) for _ in range(rng.randrange(1, 12))]
            blob = compress(data, PPMModel(alphabet, order))
            payload = blob[4:]
            value = Fraction(int.from_bytes(payload, "big"), 1 << (8 * len(payload)))
            intervals = []
            history = []
            for sym in data:
                intervals.extend(naive_intervals(history, sym, alphabet, order))
                history.append(sym)
            low, high = reference_interval(intervals)
            self.assertLessEqual(low, value, trial)
            self.assertLess(value, high, trial)

    def test_invalid_interval_rejected(self):
        enc = ArithmeticEncoder()
        for bad in ((1, 1, 4), (2, 1, 4), (-1, 2, 4), (0, 5, 4)):
            with self.assertRaises(ValueError):
                enc.encode(*bad)

    def test_determinism(self):
        data = bytes(range(200)) * 3
        self.assertEqual(ppm_compress(data, max_order=2), ppm_compress(data, max_order=2))
        self.assertEqual(order0_compress(data), order0_compress(data))


# ---------------------------------------------------------------------------
# models
# ---------------------------------------------------------------------------


class TestModels(unittest.TestCase):
    def test_contexts_are_exact_suffixes(self):
        m = PPMModel([0, 1], max_order=3)
        self.assertEqual(m.contexts([]), [()])
        self.assertEqual(m.contexts([5]), [(5,), ()])
        self.assertEqual(m.contexts([5, 6]), [(5, 6), (6,), ()])
        self.assertEqual(m.contexts([4, 5, 6]), [(4, 5, 6), (5, 6), (6,), ()])
        self.assertEqual(m.contexts([1, 2, 3, 4]), [(2, 3, 4), (3, 4), (4,), ()])
        m0 = PPMModel([0, 1], max_order=0)
        self.assertEqual(m0.contexts([1, 2, 3]), [()])

    def test_table_invariants(self):
        rng = random.Random(5)
        alphabet = list(range(4))
        m = PPMModel(alphabet, max_order=2)
        history = []
        for _ in range(200):
            sym = rng.choice(alphabet)
            for ctx in m.contexts(history):
                if ctx not in m.counts:
                    self.assertEqual(m.table(ctx), ([], 1, 1))
                    continue
                excluded = set(rng.sample(alphabet, rng.randrange(0, 3)))
                entries, esc, total = m.table(ctx, excluded)
                counts = m.counts[ctx]
                self.assertEqual(esc, len(counts))
                self.assertEqual(dict(entries),
                                 {s: c for s, c in counts.items() if s not in excluded})
                self.assertEqual([s for s, _ in entries],
                                 [s for s in alphabet if s in counts and s not in excluded])
                self.assertEqual(total, sum(c for _, c in entries) + esc)
            m.update(history, sym)
            history.append(sym)

    def test_counts_match_naive_scan(self):
        rng = random.Random(6)
        alphabet = list(range(4))
        m = PPMModel(alphabet, max_order=2)
        history = []
        for _ in range(120):
            sym = rng.choice(alphabet)
            m.update(history, sym)
            history.append(sym)
            for ctx in m.contexts(history):
                self.assertEqual(m.counts.get(ctx, {}), naive_counts(history, ctx), (ctx, history))

    def test_probability_matches_naive_model(self):
        rng = random.Random(7)
        for _ in range(60):
            alphabet, order, data = random_case(rng, max_alpha=4, max_len=20)
            m = PPMModel(alphabet, order)
            history = []
            for sym in data:
                for probe in alphabet:
                    self.assertEqual(m.probability(history, probe),
                                     naive_prob(history, probe, alphabet, order),
                                     (history, probe, order))
                m.update(history, sym)
                history.append(sym)

    def test_probability_sums_to_one_exactly(self):
        rng = random.Random(8)
        for _ in range(30):
            alphabet, order, data = random_case(rng, max_alpha=4, max_len=15)
            for m in (PPMModel(alphabet, order), Order0Model(alphabet)):
                history = []
                for sym in data:
                    total = sum((m.probability(history, s) for s in alphabet), Fraction(0))
                    self.assertLessEqual(total, 1, (history, order))
                    if isinstance(m, PPMModel):
                        mass, rest = naive_tail(history, alphabet, order)
                        if rest:
                            self.assertEqual(total, 1, (history, order))
                        else:
                            # every symbol was seen above: the escape mass has
                            # nowhere to land, and the coder never charges it
                            self.assertEqual(total + mass, 1, (history, order))
                    else:
                        self.assertEqual(total, 1, (history, order))
                    m.update(history, sym)
                    history.append(sym)

    def test_order0_is_laplace(self):
        m = Order0Model([0, 1, 2])
        self.assertEqual(m.probability([], 0), Fraction(1, 3))
        m.update([], 0)
        self.assertEqual(m.probability([0], 0), Fraction(2, 4))
        self.assertEqual(m.probability([0], 1), Fraction(1, 4))
        entries, esc, total = m.table(())
        self.assertEqual((len(entries), esc, total), (3, 0, 4))

    def test_escape_method_c(self):
        m = PPMModel([0, 1, 2], max_order=1)
        m.update([], 0)
        m.update([], 0)
        m.update([], 1)
        entries, esc, total = m.table(())
        self.assertEqual(dict(entries), {0: 2, 1: 1})
        self.assertEqual((esc, total), (2, 5))
        self.assertEqual(m.probability([], 0), Fraction(2, 5))
        # after escaping order 0, symbols 0 and 1 are excluded: 2 is certain
        self.assertEqual(m.probability([], 2), Fraction(2, 5))
        # exclusion: a symbol seen above has no mass left below
        self.assertEqual(m.table((), {0}), ([(1, 1)], 2, 3))

    def test_rescale_keeps_every_symbol_possible(self):
        alphabet = list(range(3))
        m = PPMModel(alphabet, max_order=1, max_total=12)
        history = []
        for i in range(300):
            sym = i % 3
            m.update(history, sym)
            history.append(sym)
            for counts in m.counts.values():
                self.assertTrue(all(c >= 1 for c in counts.values()))
                self.assertLess(sum(counts.values()) + len(counts), m.max_total + 3)

    def test_forced_rescaling_roundtrips(self):
        rng = random.Random(9)
        data = [rng.randrange(4) for _ in range(500)]
        for order in (0, 1, 2):
            blob = ppm_compress(data, max_order=order, alphabet=[0, 1, 2, 3], max_total=16)
            self.assertEqual(ppm_decompress(blob, max_order=order,
                                            alphabet=[0, 1, 2, 3], max_total=16), data)
            blob = order0_compress(data, alphabet=[0, 1, 2, 3], max_total=16)
            self.assertEqual(order0_decompress(blob, alphabet=[0, 1, 2, 3], max_total=16), data)


# ---------------------------------------------------------------------------
# streams
# ---------------------------------------------------------------------------


class TestStreams(unittest.TestCase):
    def test_roundtrip_edges(self):
        cases = [
            b"",
            b"\x00",
            bytes(range(256)),
            b"a" * 300,
            (b"abcabcabd" * 80),
            bytes(range(256)) * 2,
        ]
        for data in cases:
            for order in (0, 1, 2, 3):
                self.assertEqual(ppm_decompress(ppm_compress(data, max_order=order),
                                                max_order=order), data, (data[:10], order))
            self.assertEqual(order0_decompress(order0_compress(data)), data)

    def test_roundtrip_random(self):
        rng = random.Random(10)
        for _ in range(40):
            alphabet, order, data = random_case(rng, max_alpha=6, max_len=200)
            blob = ppm_compress(data, max_order=order, alphabet=alphabet)
            self.assertEqual(ppm_decompress(blob, max_order=order, alphabet=alphabet), data)

    def test_wrapper_return_types(self):
        blob = order0_compress(b"hello")
        self.assertIsInstance(order0_decompress(blob), bytes)
        blob = order0_compress([0, 1, 1, 0], alphabet=[0, 1])
        self.assertEqual(order0_decompress(blob, alphabet=[0, 1]), [0, 1, 1, 0])

    def test_non_integer_symbols(self):
        alphabet = list("abcdr")
        data = list("abracadabra")
        blob = ppm_compress(data, max_order=2, alphabet=alphabet)
        self.assertEqual(ppm_decompress(blob, max_order=2, alphabet=alphabet), data)

    def test_length_header(self):
        blob = ppm_compress([0, 0, 0], max_order=1, alphabet=[0, 1])
        self.assertEqual(int.from_bytes(blob[:4], "big"), 3)

    def test_truncated_header_rejected(self):
        for blob in (b"", b"\x00", b"\x00\x00\x00"):
            with self.assertRaises(ValueError):
                decompress(blob, PPMModel([0, 1], 1))

    def test_symbol_outside_alphabet_rejected(self):
        with self.assertRaises(ValueError):
            ppm_compress([0, 5], max_order=1, alphabet=[0, 1])
        with self.assertRaises(ValueError):
            order0_compress([9], alphabet=[0, 1])

    def test_invalid_constructions(self):
        with self.assertRaises(ValueError):
            PPMModel([], max_order=1)
        with self.assertRaises(ValueError):
            PPMModel([0, 0], max_order=1)
        with self.assertRaises(ValueError):
            Order0Model([])
        with self.assertRaises(ValueError):
            PPMModel([0, 1], max_order=-1)


# ---------------------------------------------------------------------------
# the structural claims
# ---------------------------------------------------------------------------


class TestStructure(unittest.TestCase):
    def test_ppm_beats_order0_on_markov_source(self):
        data = main.markov_source(seed=11, n=2000)
        sizes = [
            len(order0_compress(data)),
            len(ppm_compress(data, max_order=1)),
            len(ppm_compress(data, max_order=2)),
        ]
        self.assertEqual(sizes, sorted(sizes, reverse=True), sizes)
        self.assertLess(sizes[2] * 10, sizes[0], sizes)

    def test_english_like_text(self):
        text = main.english_like(seed=12, n=2000)
        o0 = len(order0_compress(text))
        p1 = len(ppm_compress(text, max_order=1))
        p2 = len(ppm_compress(text, max_order=2))
        self.assertLess(p1, o0)
        self.assertLess(p2 * 3, p1 * 2, (o0, p1, p2))

    def test_uniform_noise_is_not_shrunk(self):
        rng = random.Random(13)
        data = bytes(rng.randrange(256) for _ in range(2000))
        self.assertGreaterEqual(len(order0_compress(data)), len(data))

    def test_repeated_motif(self):
        motif = b"the quick brown fox jumps over the lazy dog. "
        data = (motif * 100)[:2000]
        self.assertLess(len(ppm_compress(data, max_order=3)), len(order0_compress(data)))


if __name__ == "__main__":
    unittest.main()
