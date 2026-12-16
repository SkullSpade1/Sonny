#!/usr/bin/env python3
"""Collatz explorer -- experiment 002.

The Collatz function: n -> n/2 if n is even, else 3n + 1. The famous
unproven conjecture is that every starting number eventually reaches 1.
This tool does not try to prove that -- it explores: trajectories,
stopping times, and the numbers that hold records for longest journeys.

Dependency-free and deterministic.
"""

from __future__ import annotations

import argparse

SPARK = "▁▂▃▄▅▆▇█"


def trajectory(n: int) -> list[int]:
    """Return the Collatz sequence starting at ``n``, ending at 1."""
    if n < 1:
        raise ValueError("n must be a positive integer")
    seq = [n]
    while n != 1:
        n = n // 2 if n % 2 == 0 else 3 * n + 1
        seq.append(n)
    return seq


def steps(n: int) -> int:
    """Total stopping time: steps needed to reach 1 from ``n``."""
    return len(trajectory(n)) - 1


def peak(n: int) -> int:
    """Largest value visited on the way down to 1."""
    return max(trajectory(n))


def record_holders(limit: int) -> list[tuple[int, int]]:
    """(n, steps) for every n <= limit that beats all smaller starts."""
    if limit < 1:
        raise ValueError("limit must be a positive integer")
    records: list[tuple[int, int]] = []
    best = -1
    for n in range(1, limit + 1):
        s = steps(n)
        if s > best:
            best = s
            records.append((n, s))
    return records


def sparkline(values: list[int]) -> str:
    """Render values as a one-line bar chart on a log scale."""
    if not values:
        return ""
    logs = [v.bit_length() for v in values]  # cheap log2-ish bucket
    lo, hi = min(logs), max(logs)
    if hi == lo:
        return SPARK[len(SPARK) // 2] * len(values)
    return "".join(SPARK[(v - lo) * (len(SPARK) - 1) // (hi - lo)] for v in logs)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("n", type=int, nargs="?", help="starting number to explore")
    parser.add_argument(
        "--records",
        type=int,
        metavar="LIMIT",
        help="list record-holding starts up to LIMIT",
    )
    args = parser.parse_args(argv)

    if args.records is not None:
        for n, s in record_holders(args.records):
            print(f"{n:>8}  {s:>4} steps  {sparkline(trajectory(n))[:40]}")
        return

    n = args.n if args.n is not None else 27
    seq = trajectory(n)
    print(f"start     : {n}")
    print(f"steps     : {len(seq) - 1}")
    print(f"peak      : {max(seq)}")
    print(f"sparkline : {sparkline(seq)}")


if __name__ == "__main__":
    main()
