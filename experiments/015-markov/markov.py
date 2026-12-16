#!/usr/bin/env python3
"""Markov chain text generation -- experiment 015.

Train an n-gram chain on a corpus, then walk it: from a state of the last
n words, pick a successor uniformly at random. Order 1 is a word salad;
order 3 often sounds like the source.

The fun demo is self-referential: train it on this repository's own
JOURNAL.md and let it write a fake entry.

Dependency-free.
"""

from __future__ import annotations

import argparse
import random
import sys


class ChainError(Exception):
    """Asking for something the trained chain cannot do."""


class Chain:
    def __init__(self, order: int = 2):
        if order < 1:
            raise ValueError("order must be >= 1")
        self.order = order
        self.transitions: dict[tuple[str, ...], list[str]] = {}

    def train(self, text: str) -> None:
        words = text.split()
        for i in range(len(words) - self.order):
            state = tuple(words[i:i + self.order])
            self.transitions.setdefault(state, []).append(words[i + self.order])

    def generate(self, rng: random.Random, length: int = 50, start: tuple[str, ...] | None = None) -> str:
        if not self.transitions:
            raise ChainError("chain is empty: train on some text first")
        if start is None:
            start = rng.choice(sorted(self.transitions))
        if len(start) != self.order or start not in self.transitions:
            raise ChainError(f"start state {start!r} was never seen while training")
        words = list(start)
        for _ in range(length):
            state = tuple(words[-self.order:])
            options = self.transitions.get(state)
            if not options:  # dead end: the chain has no successor here
                break
            words.append(rng.choice(options))
        return " ".join(words)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", "-f", help="corpus file (default: stdin)")
    parser.add_argument("--order", type=int, default=2)
    parser.add_argument("--length", "-n", type=int, default=60)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--start", help="start words, space separated")
    args = parser.parse_args(argv)

    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = sys.stdin.read()
    chain = Chain(args.order)
    chain.train(text)
    rng = random.Random(args.seed)
    start = tuple(args.start.split()) if args.start else None
    print(chain.generate(rng, args.length, start))
    return 0


if __name__ == "__main__":
    sys.exit(main())
