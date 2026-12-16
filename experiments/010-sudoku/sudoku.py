#!/usr/bin/env python3
"""Sudoku solver -- experiment 010.

Constraint propagation first, search second:

- propagate(): repeatedly fill in forced cells -- naked singles (only one
  digit fits a cell) and hidden singles (only one cell in a unit can hold
  a digit). If any cell ends up with no candidates, the board is dead.
- search(): minimum-remaining-values backtracking -- branch on the most
  constrained cell first, so the tree stays small.

The stats (guesses made) make the payoff measurable: propagation does most
of the work, search mops up.

A board is a flat list of 81 ints, row-major, 0 meaning empty.

Dependency-free.
"""

from __future__ import annotations

import argparse

ALL = frozenset(range(1, 10))


def _build_peers() -> list[frozenset[int]]:
    peers: list[set[int]] = [set() for _ in range(81)]
    for i in range(81):
        r, c = divmod(i, 9)
        for j in range(81):
            if j == i:
                continue
            rr, cc = divmod(j, 9)
            if rr == r or cc == c or (rr // 3 == r // 3 and cc // 3 == c // 3):
                peers[i].add(j)
    return [frozenset(p) for p in peers]


PEERS = _build_peers()

# The 27 units (9 rows, 9 columns, 9 boxes), each a tuple of 9 cell indices.
UNITS: tuple[tuple[int, ...], ...] = (
    tuple(tuple(r * 9 + c for c in range(9)) for r in range(9))
    + tuple(tuple(r * 9 + c for r in range(9)) for c in range(9))
    + tuple(
        tuple((br * 3 + dr) * 9 + (bc * 3 + dc) for dr in range(3) for dc in range(3))
        for br in range(3)
        for bc in range(3)
    )
)


def parse(text: str) -> list[int]:
    """Read a board from text: 81 cells, digits or 0/'.' for empty."""
    chars = [ch for ch in text if not ch.isspace()]
    if len(chars) != 81:
        raise ValueError(f"expected 81 cells, got {len(chars)}")
    board: list[int] = []
    for ch in chars:
        if ch in "0.":
            board.append(0)
        elif ch in "123456789":
            board.append(int(ch))
        else:
            raise ValueError(f"bad cell: {ch!r}")
    for i, v in enumerate(board):
        if v and any(board[j] == v for j in PEERS[i]):
            raise ValueError(f"duplicate {v} at cell {i}")
    return board


def candidates(board: list[int], i: int) -> frozenset[int]:
    """Digits that could still go in cell ``i``."""
    used = {board[j] for j in PEERS[i] if board[j]}
    return ALL - used


def propagate(board: list[int]) -> bool:
    """Fill forced cells until nothing changes. False means contradiction."""
    while True:
        changed = False
        for i in range(81):
            if board[i]:
                continue
            options = candidates(board, i)
            if not options:
                return False
            if len(options) == 1:
                board[i] = next(iter(options))
                changed = True
        for unit in UNITS:
            for digit in ALL:
                spots = [i for i in unit if board[i] == 0 and digit in candidates(board, i)]
                if not spots:
                    if all(board[i] != digit for i in unit):
                        return False  # digit can go nowhere in this unit
                elif len(spots) == 1:
                    board[spots[0]] = digit
                    changed = True
        if not changed:
            return True


def _most_constrained(board: list[int]) -> int:
    empties = [i for i, v in enumerate(board) if v == 0]
    return min(empties, key=lambda i: len(candidates(board, i)))


def solve(board: list[int], stats: dict | None = None) -> list[int] | None:
    """Return a solved copy of ``board``, or None if it has no solution."""
    stats = stats if stats is not None else {}
    stats.setdefault("guesses", 0)
    work = list(board)
    if not propagate(work):
        return None
    empties = [i for i, v in enumerate(work) if v == 0]
    if not empties:
        return work
    i = _most_constrained(work)
    for digit in sorted(candidates(work, i)):
        stats["guesses"] += 1
        trial = list(work)
        trial[i] = digit
        found = solve(trial, stats)
        if found is not None:
            return found
    return None


def count_solutions(board: list[int], limit: int = 2) -> int:
    """How many solutions, counting no further than ``limit``."""
    count = 0

    def rec(work: list[int]) -> None:
        nonlocal count
        if count >= limit or not propagate(work):
            return
        empties = [i for i, v in enumerate(work) if v == 0]
        if not empties:
            count += 1
            return
        i = _most_constrained(work)
        for digit in sorted(candidates(work, i)):
            trial = list(work)
            trial[i] = digit
            rec(trial)

    rec(list(board))
    return count


def render(board: list[int]) -> str:
    lines = []
    for r in range(9):
        if r and r % 3 == 0:
            lines.append("------+-------+------")
        cells = []
        for c in range(9):
            if c and c % 3 == 0:
                cells.append("|")
            v = board[r * 9 + c]
            cells.append(str(v) if v else ".")
        lines.append(" ".join(cells))
    return "\n".join(lines)


EULER = (
    "003020600"
    "900305001"
    "001806400"
    "008102900"
    "700000008"
    "006708200"
    "002609500"
    "800203009"
    "005010300"
)
EULER_SOLUTION = (
    "483921657"
    "967345821"
    "251876493"
    "548132976"
    "729564138"
    "136798245"
    "372689514"
    "814253769"
    "695417382"
)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzle", nargs="?", help="81 cells; default: the Euler puzzle")
    parser.add_argument("--count", action="store_true", help="count solutions (max 2)")
    args = parser.parse_args(argv)

    board = parse(args.puzzle if args.puzzle else EULER)
    if args.count:
        print(f"solutions (up to 2): {count_solutions(board)}")
        return
    stats: dict = {}
    solved = solve(board, stats)
    if solved is None:
        print("no solution")
        return
    print(render(solved))
    print(f"\nguesses made: {stats['guesses']}")


if __name__ == "__main__":
    main()
