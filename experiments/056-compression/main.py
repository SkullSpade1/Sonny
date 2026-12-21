"""056 -- compression: LZ77 + canonical Huffman vs adaptive arithmetic coding.

Two coders, one corpus, one question: which one wins, and where?

- ``lzh``: a miniature deflate -- greedy lazy LZ77 over a sliding window
  (32 KiB window, minimum match 3), then canonical Huffman over a
  literal/length alphabet, a distance alphabet and an end marker. The
  decoder rebuilds the codes from the lengths alone, the way a real
  deflate decoder does.
- ``arith``: an adaptive order-0 arithmetic coder -- a Fenwick-counted
  frequency model updated after every symbol, rescaled when the total
  gets too large for the coder's precision.

Everything is stdlib and bit-exact: the tests hold every stream to a
round trip, the LZ tokens to the window invariant, Huffman to its
optimality claim, and the arithmetic coder to the exact probability of
the message under its own model.

Format limits (documented, not hidden): the LZ+Huffman stream stores the
input length in 24 bits and code lengths in 4 bits, so it handles inputs
below 16 MiB whose Huffman tree is at most 15 deep.
"""

import heapq
import math
from bisect import bisect_right
from fractions import Fraction

# ---------------------------------------------------------------------------
# bit-level I/O
# ---------------------------------------------------------------------------


class BitWriter:
    def __init__(self):
        self._bytes = bytearray()
        self._cur = 0
        self._nbits = 0  # bits already in _cur (filled from the top)
        self.nbits_written = 0

    def write(self, value, n):
        """Write the low ``n`` bits of ``value``, most significant first."""
        if n < 0 or value < 0 or value >= (1 << n):
            raise ValueError("value does not fit in n bits")
        while n:
            take = min(8 - self._nbits, n)
            shift_v = n - take
            shift_n = 8 - self._nbits - take
            self._cur |= ((value >> shift_v) & ((1 << take) - 1)) << shift_n
            self._nbits += take
            self.nbits_written += take
            n -= take
            if self._nbits == 8:
                self._bytes.append(self._cur)
                self._cur = 0
                self._nbits = 0

    def finish(self):
        if self._nbits:
            self._bytes.append(self._cur)
            self._cur = 0
            self._nbits = 0
        return bytes(self._bytes)


class BitReader:
    def __init__(self, data):
        self._data = data
        self._pos = 0  # bits consumed
        self.nbits_total = len(data) * 8

    def read(self, n):
        if self._pos + n > self.nbits_total:
            raise EOFError("bit stream exhausted")
        value = 0
        for _ in range(n):
            byte = self._data[self._pos >> 3]
            bit = (byte >> (7 - (self._pos & 7))) & 1
            value = (value << 1) | bit
            self._pos += 1
        return value

    def bits_left(self):
        return self.nbits_total - self._pos


# ---------------------------------------------------------------------------
# Huffman
# ---------------------------------------------------------------------------


def huffman_lengths(freqs, max_bits=15):
    """Code lengths for symbols with freq > 0 (plain Huffman).

    Raises ValueError if the tree is deeper than ``max_bits`` -- the stream
    format stores lengths in 4 bits. Fibonacci-like frequency skew is the
    way to get there; ordinary data never does.
    """
    items = [(w, s) for s, w in freqs.items() if w > 0]
    if not items:
        return {}
    if len(items) == 1:
        return {items[0][1]: 1}
    order = 0
    heap = []
    for w, s in sorted(items):
        heap.append((w, order, s))
        order += 1
    heapq.heapify(heap)
    # merged nodes are tuples (left, right); symbols are plain ints
    while len(heap) > 1:
        w1, _, a = heapq.heappop(heap)
        w2, _, b = heapq.heappop(heap)
        heapq.heappush(heap, (w1 + w2, order, (a, b)))
        order += 1
    lengths = {}

    def walk(node, depth):
        if isinstance(node, tuple):
            walk(node[0], depth + 1)
            walk(node[1], depth + 1)
        else:
            lengths[node] = depth

    walk(heap[0][2], 0)
    if any(l > max_bits for l in lengths.values()):
        raise ValueError("Huffman tree deeper than %d bits" % max_bits)
    return lengths


def canonical_codes(lengths):
    """Map symbol -> (code, length) in canonical (deflate) order."""
    max_len = max(lengths.values(), default=0)
    count = [0] * (max_len + 1)
    for l in lengths.values():
        count[l] += 1
    code = 0
    next_code = [0] * (max_len + 1)
    for bits in range(1, max_len + 1):
        code = (code + count[bits - 1]) << 1
        next_code[bits] = code
    codes = {}
    for sym in sorted(lengths):
        l = lengths[sym]
        codes[sym] = (next_code[l], l)
        next_code[l] += 1
    return codes


def canonical_decode_table(lengths):
    """Decode table for canonical codes: dict (length, code) -> symbol."""
    return {(l, c): s for s, (c, l) in canonical_codes(lengths).items()}


def kraft_sum(lengths):
    """Exact Kraft sum of a length assignment (Fraction, so 1 means 1)."""
    return sum(Fraction(1, 1 << l) for l in lengths.values())


# ---------------------------------------------------------------------------
# LZ77
# ---------------------------------------------------------------------------

WINDOW = 1 << 15  # 32 KiB, like deflate
MIN_MATCH = 3
MAX_MATCH = 258
END = 256  # end-of-stream marker in the literal/length alphabet
LIT_SYMBOLS = 286  # 0..255 literals, 256 end, 257..285 length buckets
LENGTH_BASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
               35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258]
LENGTH_EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2,
                3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0]
DIST_SYMBOLS = 30
DIST_BASE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193,
             257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145,
             8193, 12289, 16385, 24577]
DIST_EXTRA = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6,
              7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13]


def _bucket(value, base, extra):
    """(bucket index, offset within it, extra bits) for ``value``."""
    i = bisect_right(base, value) - 1
    return i, value - base[i], extra[i]


def lz77_tokens(data, window=WINDOW, lazy=True):
    """Greedy (optionally lazy) LZ77 parse.

    Returns a list of tokens: ``("lit", byte)`` for literals and
    ``(length, distance)`` for matches of at least MIN_MATCH.
    """
    n = len(data)
    tokens = []
    head = {}  # 3-byte prefix -> most recent position
    prev = [-1] * n  # position -> previous position with the same prefix
    i = 0

    def insert(pos):
        if pos + MIN_MATCH <= n:
            key = data[pos:pos + MIN_MATCH]
            prev[pos] = head.get(key, -1)
            head[key] = pos

    def longest(pos):
        if pos + MIN_MATCH > n:
            return 0, 0
        cand = head.get(data[pos:pos + MIN_MATCH], -1)
        best_len, best_dist = 0, 0
        limit = min(MAX_MATCH, n - pos)
        while cand >= 0 and pos - cand <= window:
            l = MIN_MATCH
            while l < limit and data[cand + l] == data[pos + l]:
                l += 1
            if l > best_len:
                best_len, best_dist = l, pos - cand
                if l == limit:
                    break
            cand = prev[cand]
        return best_len, best_dist

    while i < n:
        l, d = longest(i)
        if lazy and MIN_MATCH <= l < MAX_MATCH and i + 1 < n:
            insert(i)
            l2, _ = longest(i + 1)
            if l2 > l:  # a longer match starts one byte later
                tokens.append(("lit", data[i]))
                i += 1
                continue
            tokens.append((l, d))
            for k in range(1, l):
                insert(i + k)
            i += l
            continue
        if l >= MIN_MATCH:
            tokens.append((l, d))
            for k in range(l):
                insert(i + k)
            i += l
        else:
            tokens.append(("lit", data[i]))
            insert(i)
            i += 1
    return tokens


def lz77_decode(tokens):
    out = bytearray()
    for tok in tokens:
        if tok[0] == "lit":
            out.append(tok[1])
        else:
            length, dist = tok
            if dist <= 0 or dist > len(out):
                raise ValueError("distance points outside the output")
            for _ in range(length):
                out.append(out[-dist])
    return bytes(out)


# ---------------------------------------------------------------------------
# the LZ77 + Huffman format
# ---------------------------------------------------------------------------


def _write_lengths(w, lengths, symbols):
    """Fixed-width length table: 4 bits per symbol (0 = unused)."""
    for s in symbols:
        w.write(lengths.get(s, 0), 4)


def _read_lengths(r, symbols):
    lengths = {}
    for s in symbols:
        l = r.read(4)
        if l:
            lengths[s] = l
    return lengths


def _decode_symbol(r, table, max_len):
    code = 0
    for length in range(1, max_len + 1):
        code = (code << 1) | r.read(1)
        sym = table.get((length, code))
        if sym is not None:
            return sym
    raise ValueError("invalid Huffman code")


def lzh_compress(data):
    if len(data) >= (1 << 24):
        raise ValueError("input too long for the 24-bit length header")
    tokens = lz77_tokens(data)
    lit_freq = {}
    dist_freq = {}
    for tok in tokens:
        if tok[0] == "lit":
            lit_freq[tok[1]] = lit_freq.get(tok[1], 0) + 1
        else:
            length, dist = tok
            li, _, _ = _bucket(length, LENGTH_BASE, LENGTH_EXTRA)
            lit_freq[257 + li] = lit_freq.get(257 + li, 0) + 1
            di, _, _ = _bucket(dist, DIST_BASE, DIST_EXTRA)
            dist_freq[di] = dist_freq.get(di, 0) + 1
    lit_freq[END] = 1
    lit_lengths = huffman_lengths(lit_freq)
    dist_lengths = huffman_lengths(dist_freq) if dist_freq else {0: 1}
    lit_codes = canonical_codes(lit_lengths)
    dist_codes = canonical_codes(dist_lengths)

    w = BitWriter()
    w.write(len(data), 24)
    _write_lengths(w, lit_lengths, range(LIT_SYMBOLS))
    _write_lengths(w, dist_lengths, range(DIST_SYMBOLS))
    for tok in tokens:
        if tok[0] == "lit":
            c, l = lit_codes[tok[1]]
            w.write(c, l)
        else:
            length, dist = tok
            li, off, extra = _bucket(length, LENGTH_BASE, LENGTH_EXTRA)
            c, l = lit_codes[257 + li]
            w.write(c, l)
            w.write(off, extra)
            di, off, extra = _bucket(dist, DIST_BASE, DIST_EXTRA)
            c, l = dist_codes[di]
            w.write(c, l)
            w.write(off, extra)
    c, l = lit_codes[END]
    w.write(c, l)
    return w.finish()


def lzh_decompress(blob):
    r = BitReader(blob)
    end = r.read(24)
    lit_lengths = _read_lengths(r, range(LIT_SYMBOLS))
    dist_lengths = _read_lengths(r, range(DIST_SYMBOLS))
    lit_table = canonical_decode_table(lit_lengths)
    dist_table = canonical_decode_table(dist_lengths)
    lit_max = max(lit_lengths.values(), default=1)
    dist_max = max(dist_lengths.values(), default=1)
    out = bytearray()
    while True:
        sym = _decode_symbol(r, lit_table, lit_max)
        if sym == END:
            break
        if sym < 256:
            out.append(sym)
            continue
        li = sym - 257
        length = LENGTH_BASE[li] + r.read(LENGTH_EXTRA[li])
        di = _decode_symbol(r, dist_table, dist_max)
        dist = DIST_BASE[di] + r.read(DIST_EXTRA[di])
        if dist > len(out):
            raise ValueError("distance points outside the output")
        for _ in range(length):
            out.append(out[-dist])
    if len(out) != end:
        raise ValueError("decoded length does not match the header")
    return bytes(out)


# ---------------------------------------------------------------------------
# adaptive arithmetic coding (order 0)
# ---------------------------------------------------------------------------


class AdaptiveModel:
    """Order-0 model with Fenwick-tree cumulative counts.

    ``total`` never exceeds ``limit``: rescale (halve every count,
    floor at 1) keeps the coder's arithmetic inside its precision.
    """

    def __init__(self, alphabet, limit=1 << 15, initial=1):
        self.n = alphabet
        self.limit = limit
        self.counts = [initial] * alphabet
        self.tree = [0] * (alphabet + 1)
        for i, c in enumerate(self.counts):
            self._add(i, c)
        self.total = alphabet * initial

    def _add(self, i, delta):
        i += 1
        while i <= self.n:
            self.tree[i] += delta
            i += i & (-i)

    def cum(self, sym):
        """Sum of counts below ``sym``."""
        s, i = 0, sym
        while i > 0:
            s += self.tree[i]
            i -= i & (-i)
        return s

    def find(self, target):
        """Symbol whose cumulative range contains ``target`` (target < total)."""
        pos, rem = 0, target
        bit = 1 << (self.n.bit_length() - 1)
        while bit:
            nxt = pos + bit
            if nxt <= self.n and self.tree[nxt] <= rem:
                pos = nxt
                rem -= self.tree[nxt]
            bit >>= 1
        return pos  # 0-based symbol index

    def update(self, sym):
        self._add(sym, 1)
        self.counts[sym] += 1
        self.total += 1
        if self.total > self.limit:
            self.rescale()

    def rescale(self):
        self.counts = [max(1, c // 2) for c in self.counts]
        self.tree = [0] * (self.n + 1)
        for i, c in enumerate(self.counts):
            self._add(i, c)
        self.total = sum(self.counts)

    def prob(self, sym):
        return Fraction(self.counts[sym], self.total)


class ArithmeticEncoder:
    def __init__(self):
        self.low = 0
        self.high = (1 << 32) - 1
        self.pending = 0
        self.w = BitWriter()
        self.half = 1 << 31
        self.quarter = 1 << 30
        self.three_quarters = 3 << 30

    def encode(self, cum, freq, total):
        rng = self.high - self.low + 1
        self.high = self.low + (rng * (cum + freq)) // total - 1
        self.low = self.low + (rng * cum) // total
        while True:
            if self.high < self.half:
                self._bit_plus_pending(0)
            elif self.low >= self.half:
                self._bit_plus_pending(1)
                self.low -= self.half
                self.high -= self.half
            elif self.low >= self.quarter and self.high < self.three_quarters:
                self.pending += 1
                self.low -= self.quarter
                self.high -= self.quarter
            else:
                break
            self.low <<= 1
            self.high = (self.high << 1) | 1

    def _bit_plus_pending(self, bit):
        self.w.write(bit, 1)
        for _ in range(self.pending):
            self.w.write(1 - bit, 1)
        self.pending = 0

    def finish(self):
        self.pending += 1
        self._bit_plus_pending(0 if self.low < self.quarter else 1)
        return self.w.finish()


class ArithmeticDecoder:
    def __init__(self, blob):
        self.r = BitReader(blob)
        self.low = 0
        self.high = (1 << 32) - 1
        self.code = 0
        for _ in range(32):
            self.code = (self.code << 1) | self._read_bit()
        self.half = 1 << 31
        self.quarter = 1 << 30
        self.three_quarters = 3 << 30

    def _read_bit(self):
        try:
            return self.r.read(1)
        except EOFError:
            return 0  # the encoder's flush may be shorter than 32 bits

    def target(self, total):
        rng = self.high - self.low + 1
        return ((self.code - self.low + 1) * total - 1) // rng

    def consume(self, cum, freq, total):
        rng = self.high - self.low + 1
        self.high = self.low + (rng * (cum + freq)) // total - 1
        self.low = self.low + (rng * cum) // total
        while True:
            if self.high < self.half:
                pass
            elif self.low >= self.half:
                self.low -= self.half
                self.high -= self.half
                self.code -= self.half
            elif self.low >= self.quarter and self.high < self.three_quarters:
                self.low -= self.quarter
                self.high -= self.quarter
                self.code -= self.quarter
            else:
                break
            self.low <<= 1
            self.high = (self.high << 1) | 1
            self.code = (self.code << 1) | self._read_bit()


def arith_encode(data, alphabet=256, limit=1 << 15):
    """Returns (bytes, number of significant bits)."""
    model = AdaptiveModel(alphabet, limit=limit)
    enc = ArithmeticEncoder()
    for sym in data:
        enc.encode(model.cum(sym), model.counts[sym], model.total)
        model.update(sym)
    blob = enc.finish()
    return blob, enc.w.nbits_written


def arith_compress(data, alphabet=256, limit=1 << 15):
    return arith_encode(data, alphabet, limit)[0]


def arith_decompress(blob, n, alphabet=256, limit=1 << 15):
    model = AdaptiveModel(alphabet, limit=limit)
    dec = ArithmeticDecoder(blob)
    out = bytearray()
    for _ in range(n):
        target = dec.target(model.total)
        sym = model.find(target)
        cum = model.cum(sym)
        dec.consume(cum, model.counts[sym], model.total)
        model.update(sym)
        out.append(sym)
    return bytes(out)


def model_log_probability(data, alphabet=256, limit=1 << 15):
    """Exact log2 probability the adaptive model assigns to ``data``."""
    model = AdaptiveModel(alphabet, limit=limit)
    lp = 0.0
    for sym in data:
        lp += math.log2(model.prob(sym))
        model.update(sym)
    return lp


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------


def demo_corpora(size=4096):
    import random

    rng = random.Random(56)
    corpora = {}
    corpora["uniform"] = bytes(rng.randrange(256) for _ in range(size))
    weights = [1.0 / (i + 1) for i in range(26)]
    letters = [bytes([97 + i]) for i in range(26)]
    corpora["skewed iid"] = b"".join(
        rng.choices(letters, weights=weights)[0] for _ in range(size)
    )
    motif = b"the quick brown fox jumps over the lazy dog. "
    corpora["repeated motif"] = (motif * (size // len(motif) + 1))[:size]
    text = (
        "it was the best of times it was the worst of times it was the age "
        "of wisdom it was the age of foolishness it was the epoch of belief "
        "it was the epoch of incredulity it was the season of light it was "
    ).encode()
    corpora["english-like"] = (text * (size // len(text) + 1))[:size]
    return corpora


def main():
    import bz2
    import zlib

    print(f"{'corpus':16} {'raw':>6} {'lzh':>6} {'arith':>6} {'zlib':>6} {'bz2':>6}")
    for name, data in demo_corpora().items():
        lzh = len(lzh_compress(data))
        ar = len(arith_compress(data))
        zl = len(zlib.compress(data, 9))
        bz = len(bz2.compress(data, 9))
        print(f"{name:16} {len(data):6} {lzh:6} {ar:6} {zl:6} {bz:6}")


if __name__ == "__main__":
    main()
