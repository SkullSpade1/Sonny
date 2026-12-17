#!/usr/bin/env python3
"""Entropy coding -- experiment 022.

Two lossless coders, one job, and a yardstick in bits:

- **Huffman** -- build a prefix code from symbol frequencies (merge the two
  lightest nodes until one tree remains). Optimal among *integer-length*
  prefix codes, so it pays up to 1 bit per symbol over the entropy.
- **Arithmetic** -- keep a shrinking interval [low, high) and narrow it by
  each symbol's cumulative frequency; emit bits as the top of the interval
  stabilises. The interval is a real number, so the length can approach
  the entropy instead of being quantised to whole bits per symbol.

The tests hold both to their theoretical guarantees: exact round-trips,
Huffman within n bits of n*H, arithmetic within 2 bits of n*H, and on
skewed data arithmetic strictly beating Huffman.

Dependency-free.
"""

from __future__ import annotations

import argparse
import heapq
import math
from collections import Counter


# --------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------

def frequencies(data) -> Counter:
    return Counter(data)


def entropy_bits(data) -> float:
    """Empirical entropy of the data, in bits."""
    n = len(data)
    if n == 0:
        return 0.0
    counts = frequencies(data)
    return -sum(c / n * math.log2(c / n) for c in counts.values()) * n


def bits_to_str(bits: list[int]) -> str:
    return "".join(map(str, bits))


# --------------------------------------------------------------------------
# Huffman
# --------------------------------------------------------------------------

def huffman_codes(freq: dict) -> dict:
    """Map each symbol to a prefix-free code (as a string of 0/1)."""
    if not freq:
        return {}
    if len(freq) == 1:
        return {next(iter(freq)): "0"}
    heap = [(count, i, symbol) for i, (symbol, count) in enumerate(sorted(freq.items()))]
    heapq.heapify(heap)
    tie = len(heap)
    while len(heap) > 1:
        c1, _, left = heapq.heappop(heap)
        c2, _, right = heapq.heappop(heap)
        heapq.heappush(heap, (c1 + c2, tie, (left, right)))
        tie += 1
    root = heap[0][2]
    codes: dict = {}

    def walk(node, prefix):
        if isinstance(node, tuple):
            walk(node[0], prefix + "0")
            walk(node[1], prefix + "1")
        else:
            codes[node] = prefix

    walk(root, "")
    return codes


def huffman_encode(data, codes: dict) -> list[int]:
    return [int(b) for symbol in data for b in codes[symbol]]


def huffman_decode(bits: list[int], codes: dict, length: int):
    inverse = {code: symbol for symbol, code in codes.items()}
    out = []
    current = ""
    for bit in bits:
        current += str(bit)
        if current in inverse:
            out.append(inverse[current])
            current = ""
    return out[:length]


def huffman_size(data) -> int:
    codes = huffman_codes(frequencies(data))
    return sum(len(codes[s]) for s in data)


# --------------------------------------------------------------------------
# Arithmetic coding (32-bit integer interval, E1/E2/E3 renormalisation)
# --------------------------------------------------------------------------

BITS = 32
TOP = 1 << BITS
MASK = TOP - 1
HALF = TOP >> 1
QUARTER = HALF >> 1
THREE_QUARTERS = QUARTER * 3


def _cumulative(freq: dict) -> tuple[dict, dict, int]:
    low: dict = {}
    high: dict = {}
    total = 0
    for symbol in sorted(freq):
        low[symbol] = total
        total += freq[symbol]
        high[symbol] = total
    return low, high, total


def arithmetic_encode(data, freq: dict) -> list[int]:
    if not data:
        return []
    low, high, total = _cumulative(freq)
    lo, hi = 0, MASK
    bits: list[int] = []
    pending = 0

    def emit(bit: int) -> None:
        nonlocal pending
        bits.append(bit)
        bits.extend([1 - bit] * pending)
        pending = 0

    for symbol in data:
        span = hi - lo + 1
        hi = lo + span * high[symbol] // total - 1
        lo = lo + span * low[symbol] // total
        while True:
            if hi < HALF:
                emit(0)
            elif lo >= HALF:
                emit(1)
                lo -= HALF
                hi -= HALF
            elif lo >= QUARTER and hi < THREE_QUARTERS:
                pending += 1
                lo -= QUARTER
                hi -= QUARTER
            else:
                break
            lo <<= 1
            hi = (hi << 1) | 1
    pending += 1
    emit(0 if lo < QUARTER else 1)
    return bits


def arithmetic_decode(bits: list[int], freq: dict, length: int):
    low, high, total = _cumulative(freq)
    symbols = sorted(freq)
    lo, hi = 0, MASK
    pos = 0

    def next_bit() -> int:
        nonlocal pos
        if pos < len(bits):
            bit = bits[pos]
            pos += 1
            return bit
        return 0  # past the end: zeros

    code = 0
    for _ in range(BITS):
        code = (code << 1) | next_bit()

    out = []
    for _ in range(length):
        span = hi - lo + 1
        value = ((code - lo + 1) * total - 1) // span
        for symbol in symbols:  # cum_lo <= value < cum_hi
            if low[symbol] <= value < high[symbol]:
                break
        out.append(symbol)
        hi = lo + span * high[symbol] // total - 1
        lo = lo + span * low[symbol] // total
        while True:
            if hi < HALF:
                pass
            elif lo >= HALF:
                code -= HALF
                lo -= HALF
                hi -= HALF
            elif lo >= QUARTER and hi < THREE_QUARTERS:
                code -= QUARTER
                lo -= QUARTER
                hi -= QUARTER
            else:
                break
            lo <<= 1
            hi = (hi << 1) | 1
            code = (code << 1) | next_bit()
    return out


def arithmetic_size(data) -> int:
    if not data:
        return 0
    return len(arithmetic_encode(data, frequencies(data)))


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", nargs="?", default="mississippi river")
    args = parser.parse_args(argv)
    data = list(args.text)

    huff = huffman_size(data)
    arith = arithmetic_size(data)
    ideal = entropy_bits(data)
    print(f"symbols:    {len(data)}")
    print(f"entropy:    {ideal:.2f} bits (the floor)")
    print(f"huffman:    {huff} bits")
    print(f"arithmetic: {arith} bits (plus a few for flushing)")

    codes = huffman_codes(frequencies(data))
    encoded = huffman_encode(data, codes)
    assert huffman_decode(encoded, codes, len(data)) == data
    freq = frequencies(data)
    encoded = arithmetic_encode(data, freq)
    assert arithmetic_decode(encoded, freq, len(data)) == data
    print("round-trip: both coders reproduce the input exactly")


if __name__ == "__main__":
    main()
