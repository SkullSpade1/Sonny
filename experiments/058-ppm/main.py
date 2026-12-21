"""058 -- context modelling: PPM (prediction by partial matching) vs order-0.

056 asked how much of zlib's edge over plain arithmetic coding was the
match finder and how much was the model. This experiment deepens the
model side: one arithmetic coder, two models, the same corpora.

- ``Order0Model``: adaptive Laplace counts -- the 056 baseline.
- ``PPMModel``: prediction by partial matching -- try the longest
  context first, escape to a shorter one when the symbol has never been
  seen there, and fall back to uniform at order -1.

The PPM here is a deliberate subset, exactly specified rather than
hand-waved: escape method C (escape frequency = number of distinct
symbols in the context), full update (every context of the new symbol is
incremented), exclusion (a symbol already seen in a higher context is
removed from every lower one), no update exclusion, and order -1 uniform
over the symbols not excluded anywhere. The README compares with what
real PPM variants add.

Exactness is the point: the coder is held to the exact probability of
the message under the model (Fractions, integer bounds on the bit
count), the model's probability function is cross-checked against an
independent naive implementation that rescans the history, and the
emitted bits must land inside the exact interval of a Fraction-based
reference encoder.
"""

import random
from fractions import Fraction

# ---------------------------------------------------------------------------
# bit-level I/O
# ---------------------------------------------------------------------------


class BitWriter:
    def __init__(self):
        self._bytes = bytearray()
        self._cur = 0
        self._nbits = 0
        self.nbits = 0  # total bits written (padding excluded)

    def write(self, bit):
        self._cur = (self._cur << 1) | (bit & 1)
        self._nbits += 1
        self.nbits += 1
        if self._nbits == 8:
            self._bytes.append(self._cur)
            self._cur = 0
            self._nbits = 0

    def finish(self):
        if self._nbits:
            self._bytes.append(self._cur << (8 - self._nbits))
            self._cur = 0
            self._nbits = 0
        return bytes(self._bytes)


class BitReader:
    """Reads bits MSB-first; past the end it returns zeros.

    Zero padding is what a decoder needs: the arithmetic decoder reads a
    fixed 32-bit prefix and may run past the last meaningful bit. A
    truncated stream therefore decodes to *something* -- there is no
    checksum here, same documented limit as 056.
    """

    def __init__(self, data):
        self._data = data
        self._pos = 0

    def read(self):
        if self._pos >= len(self._data) * 8:
            self._pos += 1
            return 0
        byte = self._data[self._pos >> 3]
        bit = (byte >> (7 - (self._pos & 7))) & 1
        self._pos += 1
        return bit


# ---------------------------------------------------------------------------
# arithmetic coder (32-bit, Witten-Neal-Cleary)
# ---------------------------------------------------------------------------

BITS = 32
TOP = 1 << BITS
MASK = TOP - 1
HALF = TOP >> 1
Q1 = TOP >> 2
Q3 = Q1 * 3


class ArithmeticEncoder:
    def __init__(self):
        self.low = 0
        self.high = MASK
        self.pending = 0
        self.writer = BitWriter()

    def encode(self, cum_low, cum_high, total):
        if not (0 <= cum_low < cum_high <= total):
            raise ValueError("invalid interval [%d, %d) of %d" % (cum_low, cum_high, total))
        r = self.high - self.low + 1
        self.high = self.low + (r * cum_high) // total - 1
        self.low = self.low + (r * cum_low) // total
        while True:
            if self.high < HALF:
                self._emit(0)
            elif self.low >= HALF:
                self._emit(1)
                self.low -= HALF
                self.high -= HALF
            elif self.low >= Q1 and self.high < Q3:
                self.pending += 1
                self.low -= Q1
                self.high -= Q1
            else:
                break
            self.low <<= 1
            self.high = (self.high << 1) | 1

    def _emit(self, bit):
        self.writer.write(bit)
        while self.pending:
            self.writer.write(1 - bit)
            self.pending -= 1

    def finish(self):
        self.pending += 1
        self._emit(0 if self.low < Q1 else 1)
        return self.writer.finish()


class ArithmeticDecoder:
    def __init__(self, data):
        self.reader = BitReader(data)
        self.low = 0
        self.high = MASK
        self.value = 0
        for _ in range(BITS):
            self.value = (self.value << 1) | self.reader.read()

    def target(self, total):
        r = self.high - self.low + 1
        return ((self.value - self.low + 1) * total - 1) // r

    def consume(self, cum_low, cum_high, total):
        r = self.high - self.low + 1
        self.high = self.low + (r * cum_high) // total - 1
        self.low = self.low + (r * cum_low) // total
        while True:
            if self.high < HALF:
                pass
            elif self.low >= HALF:
                self.value -= HALF
                self.low -= HALF
                self.high -= HALF
            elif self.low >= Q1 and self.high < Q3:
                self.value -= Q1
                self.low -= Q1
                self.high -= Q1
            else:
                break
            self.low <<= 1
            self.high = (self.high << 1) | 1
            self.value = (self.value << 1) | self.reader.read()


# ---------------------------------------------------------------------------
# models
# ---------------------------------------------------------------------------


class Order0Model:
    """Adaptive Laplace counts over the whole alphabet, no escapes."""

    def __init__(self, alphabet, max_total=1 << 15):
        self.alphabet = list(alphabet)
        if not self.alphabet:
            raise ValueError("empty alphabet")
        if len(set(self.alphabet)) != len(self.alphabet):
            raise ValueError("duplicate alphabet symbols")
        self.index = {s: i for i, s in enumerate(self.alphabet)}
        self.counts = {s: 1 for s in self.alphabet}
        self.total = len(self.alphabet)
        self.max_total = max_total

    def contexts(self, history):
        return [()]

    def table(self, ctx, excluded=frozenset()):
        # no escapes and no exclusion: the whole alphabet is always live
        return [(s, self.counts[s]) for s in self.alphabet], 0, self.total

    def update(self, history, sym):
        self.counts[sym] += 1
        self.total += 1
        if self.total >= self.max_total:
            for s in self.alphabet:
                self.counts[s] = max(1, self.counts[s] // 2)
            self.total = sum(self.counts.values())

    def probability(self, history, sym):
        return Fraction(self.counts[sym], self.total)


class PPMModel:
    """PPM with escape method C, full update and exclusion."""

    def __init__(self, alphabet, max_order=2, max_total=1 << 15):
        if max_order < 0:
            raise ValueError("max_order must be >= 0")
        self.alphabet = list(alphabet)
        if not self.alphabet:
            raise ValueError("empty alphabet")
        if len(set(self.alphabet)) != len(self.alphabet):
            raise ValueError("duplicate alphabet symbols")
        self.index = {s: i for i, s in enumerate(self.alphabet)}
        self.max_order = max_order
        self.max_total = max_total
        # context (tuple of symbols, () for order 0) -> {symbol: count}
        self.counts = {}

    def contexts(self, history):
        h = tuple(history)
        top = min(self.max_order, len(h))
        return [h[len(h) - k:] if k else () for k in range(top, -1, -1)]

    def table(self, ctx, excluded=frozenset()):
        """(entries, escape, total) for ``ctx`` with higher-context symbols removed."""
        counts = self.counts.get(ctx)
        if not counts:
            # an unseen context escapes with certainty: [0, 1) of 1
            return [], 1, 1
        entries = [(s, counts[s]) for s in self.alphabet
                   if s in counts and s not in excluded]
        esc = len(counts)  # method C reads the full context, exclusion or not
        total = sum(c for _, c in entries) + esc
        return entries, esc, total

    def update(self, history, sym):
        h = tuple(history)
        for k in range(0, min(self.max_order, len(h)) + 1):
            ctx = h[len(h) - k:] if k else ()
            counts = self.counts.setdefault(ctx, {})
            counts[sym] = counts.get(sym, 0) + 1
            if sum(counts.values()) + len(counts) >= self.max_total:
                for s in counts:
                    counts[s] = max(1, counts[s] // 2)

    def probability(self, history, sym):
        """Exact probability the model assigns to ``sym`` after ``history``."""
        factor = Fraction(1)
        excluded = set()
        for ctx in self.contexts(history):
            counts = self.counts.get(ctx)
            if not counts:
                continue  # escape with probability 1
            entries_sum = sum(c for s, c in counts.items() if s not in excluded)
            esc = len(counts)
            total = entries_sum + esc
            if sym in counts and sym not in excluded:
                return factor * Fraction(counts[sym], total)
            factor *= Fraction(esc, total)
            excluded |= set(counts)
        rest = [s for s in self.alphabet if s not in excluded]
        if not rest:
            # Every symbol was seen in a higher context: the remaining escape
            # mass has nowhere to land. Fall back to the full alphabet -- the
            # coder never gets here for a legal message (its symbol would have
            # been coded above), but the distribution must stay well-defined.
            rest = self.alphabet
        if sym not in rest:
            return Fraction(0)
        return factor * Fraction(1, len(rest))


# ---------------------------------------------------------------------------
# coding a message with a model
# ---------------------------------------------------------------------------


def encode_symbol(enc, model, history, sym):
    excluded = set()
    for ctx in model.contexts(history):
        entries, esc, total = model.table(ctx, excluded)
        cum = 0
        for s, c in entries:
            if s == sym:
                enc.encode(cum, cum + c, total)
                return
            cum += c
        enc.encode(cum, cum + esc, total)
        excluded.update(s for s, _ in entries)
    remaining = [s for s in model.alphabet if s not in excluded] or model.alphabet
    i = remaining.index(sym)
    enc.encode(i, i + 1, len(remaining))


def decode_symbol(dec, model, history):
    excluded = set()
    for ctx in model.contexts(history):
        entries, esc, total = model.table(ctx, excluded)
        target = dec.target(total)
        cum = 0
        for s, c in entries:
            if target < cum + c:
                dec.consume(cum, cum + c, total)
                return s
            cum += c
        dec.consume(cum, cum + esc, total)
        excluded.update(s for s, _ in entries)
    remaining = [s for s in model.alphabet if s not in excluded] or model.alphabet
    target = dec.target(len(remaining))
    dec.consume(target, target + 1, len(remaining))
    return remaining[target]


def compress(symbols, model):
    """Encode ``symbols`` with ``model``: 4-byte length header + arithmetic bits."""
    symbols = list(symbols)
    for sym in symbols:
        if sym not in model.index:
            raise ValueError("symbol %r not in alphabet" % (sym,))
    enc = ArithmeticEncoder()
    history = []
    for sym in symbols:
        encode_symbol(enc, model, history, sym)
        model.update(history, sym)
        history.append(sym)
    payload = enc.finish()
    return len(symbols).to_bytes(4, "big") + payload


def decompress(blob, model):
    if len(blob) < 4:
        raise ValueError("stream shorter than its length header")
    n = int.from_bytes(blob[:4], "big")
    dec = ArithmeticDecoder(blob[4:])
    out = []
    history = []
    for _ in range(n):
        sym = decode_symbol(dec, model, history)
        model.update(history, sym)
        out.append(sym)
        history.append(sym)
    return out


def order0_compress(data, alphabet=None, max_total=1 << 15):
    alphabet = list(range(256)) if alphabet is None else list(alphabet)
    return compress(data, Order0Model(alphabet, max_total=max_total))


def order0_decompress(blob, alphabet=None, max_total=1 << 15):
    byte_mode = alphabet is None
    alphabet = list(range(256)) if byte_mode else list(alphabet)
    out = decompress(blob, Order0Model(alphabet, max_total=max_total))
    return bytes(out) if byte_mode else out


def ppm_compress(data, max_order=2, alphabet=None, max_total=1 << 15):
    alphabet = list(range(256)) if alphabet is None else list(alphabet)
    return compress(data, PPMModel(alphabet, max_order, max_total=max_total))


def ppm_decompress(blob, max_order=2, alphabet=None, max_total=1 << 15):
    byte_mode = alphabet is None
    alphabet = list(range(256)) if byte_mode else list(alphabet)
    out = decompress(blob, PPMModel(alphabet, max_order, max_total=max_total))
    return bytes(out) if byte_mode else out


# ---------------------------------------------------------------------------
# demo corpora and table
# ---------------------------------------------------------------------------


def _seed_text():
    return (
        b"the quick brown fox jumps over the lazy dog. "
        b"a stitch in time saves nine, and all that glitters is not gold. "
        b"to be or not to be, that is the question. "
        b"in the beginning was the word, and the word was with the code. "
    )


def english_like(seed=1, n=4096):
    """Order-2 Markov chain trained on a fixed sentence collection."""
    rng = random.Random(seed)
    text = _seed_text()
    order = 2
    out = bytearray(text[:order])
    while len(out) < n:
        ctx = bytes(out[-order:])
        options = [text[i + order] for i in range(len(text) - order) if text[i:i + order] == ctx]
        out.append(rng.choice(options) if options else rng.choice(b"etaoin shrdlu"))
    return bytes(out[:n])


def markov_source(seed=2, n=4096, alphabet=b"abc", order=2):
    """A Markov chain of the given order: next symbol depends on the last ``order``."""
    rng = random.Random(seed)
    states = []
    cur = [None] * order
    def build(prefix):
        if len(prefix) == order:
            states.append(tuple(prefix))
            return
        for a in alphabet:
            build(prefix + [a])
    build([])
    table = {
        st: rng.choices(list(alphabet), weights=[rng.random() ** 2 + 0.01 for _ in alphabet])[0]
        for st in states
    }
    out = list(rng.choices(list(alphabet), k=order))
    while len(out) < n:
        out.append(table[tuple(out[-order:])])
    return bytes(out[:n])


def corpora(seed=0, n=4096):
    rng = random.Random(seed)
    uniform = bytes(rng.randrange(256) for _ in range(n))
    weights = [1.0 / (i + 1) ** 2 for i in range(16)]
    skewed = bytes(rng.choices(range(16), weights=weights, k=n))
    motif = b"the quick brown fox jumps over the lazy dog. "
    repeated = (motif * (n // len(motif) + 1))[:n]
    return {
        "uniform": uniform,
        "skewed iid": skewed,
        "repeated motif": repeated,
        "english-like": english_like(seed=seed + 1, n=n),
        "markov-2": markov_source(seed=seed + 2, n=n),
    }


def main():
    import zlib

    n = 4096
    print("corpus              raw   ord0   ppm1   ppm2   ppm3   zlib")
    for name, data in corpora(n=n).items():
        row = [len(data)]
        row.append(len(order0_compress(data)))
        for k in (1, 2, 3):
            row.append(len(ppm_compress(data, max_order=k)))
        row.append(len(zlib.compress(data, 9)))
        print("%-16s %6d %6d %6d %6d %6d %6d" % (name, *row))
    print()
    print("Sizes in bytes, including each stream's own header")
    print("(4 bytes for the arithmetic streams, zlib's own framing).")


if __name__ == "__main__":
    main()
