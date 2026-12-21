"""057 -- BWT as a compressor front-end.

The bzip2 pipeline, built from scratch and each stage kept honest:

    suffix array -> Burrows-Wheeler transform -> move-to-front -> Huffman

Every stage is independently invertible, and every inverse is checked
against the forward stage (exhaustively on all small binary strings, and
against naive oracles for the suffix array and the rotation definition of
the BWT).  The demo compares the whole pipeline against its own no-BWT
baseline and the stdlib's zlib/bz2 on the corpora from experiment 056.

Stdlib only.
"""

# ---------------------------------------------------------------------------
# suffix array
# ---------------------------------------------------------------------------


def suffix_array(seq):
    """Suffix array of a sequence of ints, by prefix doubling.

    Returns the start indices of the suffixes of ``seq`` in sorted order.
    Ranks are refined until all ranks are distinct; ties in the first
    round are broken by extending the compared prefix one doubling at a time.
    """
    n = len(seq)
    if n == 0:
        return []
    rank = list(seq)
    sa = list(range(n))
    k = 1
    while True:
        sa.sort(key=lambda i: (rank[i], rank[i + k] if i + k < n else -1))
        new_rank = [0] * n
        for j in range(1, n):
            a, b = sa[j - 1], sa[j]
            prev = (rank[a], rank[a + k] if a + k < n else -1)
            cur = (rank[b], rank[b + k] if b + k < n else -1)
            new_rank[b] = new_rank[a] + (cur != prev)
        rank = new_rank
        if rank[sa[-1]] == n - 1:
            return sa
        k *= 2


# ---------------------------------------------------------------------------
# Burrows-Wheeler transform
# ---------------------------------------------------------------------------


def bwt_encode(data):
    """BWT of ``data`` (bytes) via the suffix array of data + sentinel.

    The sentinel is 0 and the bytes are shifted to 1..256, so the sentinel
    is the unique smallest symbol -- the condition the inverse's LF walk
    relies on.  Returns (last column as a list of ints, primary index).
    """
    t = [b + 1 for b in data] + [0]
    sa = suffix_array(t)
    last = [t[i - 1] for i in sa]
    primary = sa.index(0)
    return last, primary


def bwt_decode(last, primary):
    """Inverse BWT by the LF mapping.  ``last`` is the last column."""
    n = len(last)
    if n == 0:
        raise ValueError("empty BWT stream")
    counts = [0] * (max(last) + 1)
    for c in last:
        counts[c] += 1
    C = [0] * len(counts)
    total = 0
    for i, cnt in enumerate(counts):
        C[i] = total
        total += cnt
    seen = [0] * len(counts)
    LF = [0] * n
    for i, c in enumerate(last):
        LF[i] = C[c] + seen[c]
        seen[c] += 1
    t = [0] * n
    row = primary
    for j in range(n - 1, -1, -1):
        t[j] = last[row]
        row = LF[row]
    if t[-1] != 0:
        raise ValueError("not a BWT stream: missing sentinel")
    return bytes(v - 1 for v in t[:-1])


# ---------------------------------------------------------------------------
# move-to-front
# ---------------------------------------------------------------------------


def mtf_encode(symbols, size):
    """Move-to-front: emit each symbol's index in the table, then move it up."""
    table = list(range(size))
    out = []
    for s in symbols:
        i = table.index(s)
        out.append(i)
        table.pop(i)
        table.insert(0, s)
    return out


def mtf_decode(indices, size):
    """Inverse MTF: the index names the symbol, which then moves to front."""
    table = list(range(size))
    out = []
    for i in indices:
        s = table.pop(i)
        out.append(s)
        table.insert(0, s)
    return out


def rle_encode(symbols):
    """Run-length encode zero runs as (0, count); other symbols pass through.

    Zero is the dominant MTF output after a BWT, so this is the stage that
    turns long runs into two symbols each.  Runs longer than 255 split.
    """
    out = []
    i = 0
    n = len(symbols)
    while i < n:
        if symbols[i] == 0:
            j = i
            while j < n and symbols[j] == 0 and j - i < 255:
                j += 1
            out.append(0)
            out.append(j - i)
            i = j
        else:
            out.append(symbols[i])
            i += 1
    return out


def rle_decode(symbols):
    """Inverse of rle_encode."""
    out = []
    i = 0
    n = len(symbols)
    while i < n:
        s = symbols[i]
        if s == 0:
            if i + 1 >= n:
                raise ValueError("dangling zero-run marker")
            count = symbols[i + 1]
            if count == 0:
                raise ValueError("zero-length run")
            out.extend([0] * count)
            i += 2
        else:
            out.append(s)
            i += 1
    return out


# ---------------------------------------------------------------------------
# Huffman
# ---------------------------------------------------------------------------


def huffman_lengths(freqs):
    """Optimal prefix-code lengths for a symbol -> frequency dict."""
    import heapq

    items = sorted((f, s) for s, f in freqs.items() if f > 0)
    if not items:
        return {}
    if len(items) == 1:
        return {items[0][1]: 1}
    heap = [(f, i, (s,)) for i, (f, s) in enumerate(items)]
    heapq.heapify(heap)
    lengths = {s: 0 for _, s in items}
    tiebreak = len(heap)
    while len(heap) > 1:
        f1, _, n1 = heapq.heappop(heap)
        f2, _, n2 = heapq.heappop(heap)
        for s in n1 + n2:
            lengths[s] += 1
        heapq.heappush(heap, (f1 + f2, tiebreak, n1 + n2))
        tiebreak += 1
    return lengths


def canonical_codes(lengths):
    """Canonical Huffman codes from lengths alone -- the decoder can do this."""
    used = {s: l for s, l in lengths.items() if l > 0}
    if not used:
        return {}
    max_len = max(used.values())
    bl_count = [0] * (max_len + 1)
    for l in used.values():
        bl_count[l] += 1
    next_code = [0] * (max_len + 1)
    code = 0
    for bits in range(1, max_len + 1):
        code = (code + bl_count[bits - 1]) << 1
        next_code[bits] = code
    codes = {}
    for s in sorted(used):
        l = used[s]
        codes[s] = (next_code[l], l)
        next_code[l] += 1
    return codes


def huffman_encode(symbols, lengths):
    """Encode ``symbols`` to bytes with the canonical codes of ``lengths``."""
    codes = canonical_codes(lengths)
    acc = 0
    nbits = 0
    out = bytearray()
    for s in symbols:
        code, l = codes[s]
        acc = (acc << l) | code
        nbits += l
        while nbits >= 8:
            nbits -= 8
            out.append((acc >> nbits) & 0xFF)
    if nbits:
        out.append((acc << (8 - nbits)) & 0xFF)
    return bytes(out)


def huffman_decode(data, lengths, count):
    """Decode exactly ``count`` symbols from ``data`` using ``lengths``."""
    if count == 0:
        return []
    codes = canonical_codes(lengths)
    table = {(l, code): s for s, (code, l) in codes.items()}
    out = []
    code = 0
    length = 0
    for bit in _bit_reader(data):
        code = (code << 1) | bit
        length += 1
        s = table.get((length, code))
        if s is not None:
            out.append(s)
            if len(out) == count:
                return out
            code = 0
            length = 0
    raise ValueError("truncated Huffman stream")


def _bit_reader(data):
    """Yield bits (0/1) from bytes, MSB first."""
    for byte in data:
        for shift in range(7, -1, -1):
            yield (byte >> shift) & 1


# ---------------------------------------------------------------------------
# code-length tables in the stream header
# ---------------------------------------------------------------------------


def pack_lengths(lengths):
    """Serialise a symbol -> length dict, choosing the shorter of two shapes.

    Mode 0: sparse pairs (count, then 2-byte symbol + 1-byte length each).
    Mode 1: dense lengths for symbols 0..max.  Symbols are MTF indices and
    can be 256, so the sparse pair needs two bytes for the symbol.
    """
    used = sorted(s for s, l in lengths.items() if l > 0)
    pairs = len(used).to_bytes(2, "big")
    for s in used:
        pairs += s.to_bytes(2, "big") + bytes([lengths[s]])
    maxsym = used[-1] if used else 0
    dense = maxsym.to_bytes(2, "big") + bytes(lengths.get(s, 0) for s in range(maxsym + 1))
    if len(dense) < len(pairs):
        return b"\x01" + dense
    return b"\x00" + pairs


def unpack_lengths(blob, offset):
    """Inverse of pack_lengths.  Returns (lengths dict, new offset)."""
    mode = blob[offset]
    offset += 1
    lengths = {}
    if mode == 0:
        count = int.from_bytes(blob[offset:offset + 2], "big")
        offset += 2
        for _ in range(count):
            s = int.from_bytes(blob[offset:offset + 2], "big")
            lengths[s] = blob[offset + 2]
            offset += 3
    elif mode == 1:
        maxsym = int.from_bytes(blob[offset:offset + 2], "big")
        offset += 2
        for s in range(maxsym + 1):
            l = blob[offset]
            offset += 1
            if l:
                lengths[s] = l
    else:
        raise ValueError(f"unknown length-table mode {mode}")
    return lengths, offset


# ---------------------------------------------------------------------------
# the pipelines
# ---------------------------------------------------------------------------

MTF_ALPHABET = 257  # bytes shifted to 1..256 plus the sentinel 0


def bwt_compress(data, rle=True):
    """BWT -> MTF [-> zero-run RLE] -> Huffman, with the header to undo it."""
    last, primary = bwt_encode(data)
    mtf = mtf_encode(last, MTF_ALPHABET)
    if rle:
        mtf = rle_encode(mtf)
    freqs = {}
    for s in mtf:
        freqs[s] = freqs.get(s, 0) + 1
    lengths = huffman_lengths(freqs)
    payload = huffman_encode(mtf, lengths)
    header = (
        len(data).to_bytes(4, "big")
        + primary.to_bytes(4, "big")
        + bytes([1 if rle else 0])
        + len(mtf).to_bytes(4, "big")
        + pack_lengths(lengths)
    )
    return header + payload


def bwt_decompress(blob):
    """Inverse of bwt_compress."""
    n = int.from_bytes(blob[:4], "big")
    primary = int.from_bytes(blob[4:8], "big")
    rle = blob[8] == 1
    nsyms = int.from_bytes(blob[9:13], "big")
    lengths, offset = unpack_lengths(blob, 13)
    mtf = huffman_decode(blob[offset:], lengths, nsyms)
    if rle:
        mtf = rle_decode(mtf)
    last = mtf_decode(mtf, MTF_ALPHABET)
    data = bwt_decode(last, primary)
    if len(data) != n:
        raise ValueError("length mismatch in BWT stream")
    return data


def huffman_compress(data):
    """Order-0 Huffman baseline: the same header machinery, no BWT/MTF."""
    freqs = {}
    for b in data:
        freqs[b] = freqs.get(b, 0) + 1
    lengths = huffman_lengths(freqs)
    payload = huffman_encode(list(data), lengths)
    return len(data).to_bytes(4, "big") + pack_lengths(lengths) + payload


def huffman_decompress(blob):
    """Inverse of huffman_compress."""
    n = int.from_bytes(blob[:4], "big")
    lengths, offset = unpack_lengths(blob, 4)
    return bytes(huffman_decode(blob[offset:], lengths, n))


# ---------------------------------------------------------------------------
# demo
# ---------------------------------------------------------------------------


def demo_corpora(size=4096):
    """The four corpora from experiment 056, regenerated identically."""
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

    print(f"{'corpus':16} {'raw':>6} {'huff':>6} {'bwt+mtf':>8} {'+rle':>6} {'zlib':>6} {'bz2':>6}")
    for name, data in demo_corpora().items():
        hu = len(huffman_compress(data))
        bw = len(bwt_compress(data, rle=False))
        br = len(bwt_compress(data, rle=True))
        zl = len(zlib.compress(data, 9))
        bz = len(bz2.compress(data, 9))
        print(f"{name:16} {len(data):6} {hu:6} {bw:8} {br:6} {zl:6} {bz:6}")


if __name__ == "__main__":
    main()
