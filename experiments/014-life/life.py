#!/usr/bin/env python3
"""Conway's Game of Life -- experiment 014.

A cellular automaton on an infinite grid: a live cell survives with 2 or 3
live neighbours, a dead cell is born with exactly 3. Everything else is
emergent.

A world is a set of live (x, y) cells; dead cells cost nothing and the
grid has no borders.

Dependency-free.
"""

from __future__ import annotations

import argparse

NEIGHBOURS = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]


def parse(text: str) -> set[tuple[int, int]]:
    """Read a picture: 'O' (or '#'/'*') alive, everything else dead."""
    cells = set()
    for y, line in enumerate(text.splitlines()):
        for x, ch in enumerate(line):
            if ch in "O#*":
                cells.add((x, y))
    return cells


def step(cells: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """One generation."""
    counts: dict[tuple[int, int], int] = {}
    for x, y in cells:
        for dx, dy in NEIGHBOURS:
            counts[(x + dx, y + dy)] = counts.get((x + dx, y + dy), 0) + 1
    return {
        cell
        for cell, n in counts.items()
        if n == 3 or (n == 2 and cell in cells)
    }


def run(cells: set[tuple[int, int]], generations: int) -> set[tuple[int, int]]:
    for _ in range(generations):
        cells = step(cells)
    return cells


def render(cells: set[tuple[int, int]]) -> str:
    if not cells:
        return ""
    xs = [x for x, _ in cells]
    ys = [y for _, y in cells]
    return "\n".join(
        "".join("O" if (x, y) in cells else "." for x in range(min(xs), max(xs) + 1))
        for y in range(min(ys), max(ys) + 1)
    )


PATTERNS = {
    "block": """
        OO
        OO
    """,
    "blinker": """
        OOO
    """,
    "glider": """
        .O.
        ..O
        OOO
    """,
    # The Gosper glider gun: 36 cells that emit a glider every 30
    # generations, so the population grows by 5 each period.
    "gun": """
        ........................O...........
        ......................O.O...........
        ............OO......OO............OO
        ...........O...O....OO............OO
        OO........O.....O...OO..............
        OO........O...O.OO....O.O...........
        ..........O.....O.......O...........
        ...........O...O....................
        ............OO......................
    """,
}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pattern", nargs="?", default="glider", choices=sorted(PATTERNS))
    parser.add_argument("-n", "--generations", type=int, default=8)
    args = parser.parse_args(argv)

    cells = parse(PATTERNS[args.pattern])
    for generation in range(args.generations + 1):
        print(f"gen {generation}  (population {len(cells)})")
        print(render(cells))
        print()
        cells = step(cells)


if __name__ == "__main__":
    main()
