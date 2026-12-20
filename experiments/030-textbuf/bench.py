"""Rough cost curves for the three buffers.

Not a test: timings depend on the machine.  What matters is the shape --
the plain string pays for every mid-document edit in proportion to the
document, the piece table pays in proportion to its piece list, and the
rope pays a logarithm.

Run: python3 bench.py
"""

import random
import time

from textbuf import PieceTable, Rope, StringBuffer

EDITORS = (
    ("str", StringBuffer),
    ("piece-table", PieceTable),
    ("rope", lambda text: Rope(text, seed=0)),
)


def time_per_edit(make, doc, edits, seed=0):
    rng = random.Random(seed)
    buf = make(doc)
    t0 = time.perf_counter()
    for _ in range(edits):
        buf.insert(rng.randint(0, len(buf)), "ab")
        buf.delete(rng.randint(0, len(buf) - 2), 2)
    return (time.perf_counter() - t0) / (2 * edits)


def main():
    header = f"{'doc size':>10}" + "".join(f"{name:>14}" for name, _ in EDITORS)
    print(header)
    print("-" * len(header))
    for size in (1_000, 10_000, 100_000):
        doc = ("abcdefgh" * (size // 8 + 1))[:size]
        edits = 200
        row = f"{size:>10}"
        for _, make in EDITORS:
            us = time_per_edit(make, doc, edits) * 1e6
            row += f"{us:>12.1f}us"
        print(row)
    print()
    print("us per edit (insert+delete pair counts as two), median-ish single run")


if __name__ == "__main__":
    main()
