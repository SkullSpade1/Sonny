#!/usr/bin/env python3
"""Maze generator and solver -- experiment 004.

A perfect maze is a spanning tree over a grid: every cell reachable from
every other, with exactly one path between any two cells. This module
grows one with a recursive backtracker (an iterative randomised DFS),
solves it with breadth-first search, and draws the result in ASCII.

Dependency-free; deterministic for a given seed.
"""

from __future__ import annotations

import argparse
import random
from collections import deque

# direction -> (dx, dy)
DIRS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}


class Maze:
    """A grid of cells, each carrying the set of directions still walled off."""

    def __init__(self, width: int, height: int):
        if width < 1 or height < 1:
            raise ValueError("width and height must be >= 1")
        self.width = width
        self.height = height
        self.walls = {
            (x, y): {"N", "S", "E", "W"}
            for y in range(height)
            for x in range(width)
        }

    def contains(self, cell: tuple[int, int]) -> bool:
        x, y = cell
        return 0 <= x < self.width and 0 <= y < self.height

    def neighbors(self, cell: tuple[int, int]):
        """Yield (direction, neighbour) for in-bounds neighbours only."""
        x, y = cell
        for d, (dx, dy) in DIRS.items():
            nb = (x + dx, y + dy)
            if self.contains(nb):
                yield d, nb

    def is_open(self, cell: tuple[int, int], direction: str) -> bool:
        return direction not in self.walls[cell]

    def carve(self, cell: tuple[int, int], direction: str) -> None:
        """Remove the wall between ``cell`` and its neighbour in ``direction``."""
        x, y = cell
        dx, dy = DIRS[direction]
        other = (x + dx, y + dy)
        self.walls[cell].discard(direction)
        self.walls[other].discard(OPPOSITE[direction])

    def open_edges(self) -> int:
        """Number of carved passages (each counted once)."""
        return sum(len({"N", "W"} - self.walls[c]) for c in self.walls)


def generate(width: int, height: int, seed: int | None = None) -> Maze:
    """Grow a perfect maze with a recursive backtracker (iterative DFS)."""
    rng = random.Random(seed)
    maze = Maze(width, height)
    start = (0, 0)
    visited = {start}
    stack = [start]
    while stack:
        cell = stack[-1]
        options = [(d, nb) for d, nb in maze.neighbors(cell) if nb not in visited]
        if not options:
            stack.pop()
            continue
        direction, nb = rng.choice(options)
        maze.carve(cell, direction)
        visited.add(nb)
        stack.append(nb)
    return maze


def solve(
    maze: Maze,
    start: tuple[int, int] = (0, 0),
    end: tuple[int, int] | None = None,
) -> list[tuple[int, int]] | None:
    """Shortest path from ``start`` to ``end`` (default: far corner), or None."""
    end = end if end is not None else (maze.width - 1, maze.height - 1)
    prev: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if cell == end:
            break
        for d, nb in maze.neighbors(cell):
            if nb not in prev and maze.is_open(cell, d):
                prev[nb] = cell
                queue.append(nb)
    if end not in prev:
        return None
    path = [end]
    while path[-1] != start:
        nxt = prev[path[-1]]
        assert nxt is not None
        path.append(nxt)
    return path[::-1]


def render(maze: Maze, path: list[tuple[int, int]] | None = None) -> str:
    """Draw the maze as ASCII: one text line per half-row, cells are 2 wide."""
    on_path = set(path or ())
    lines = []
    for y in range(maze.height):
        top = ["+"]
        for x in range(maze.width):
            top.append(("  " if maze.is_open((x, y), "N") else "--") + "+")
        lines.append("".join(top))
        mid = []
        for x in range(maze.width):
            cell = (x, y)
            mid.append(" " if maze.is_open(cell, "W") else "|")
            mid.append(".." if cell in on_path else "  ")
        mid.append(" " if maze.is_open((maze.width - 1, y), "E") else "|")
        lines.append("".join(mid))
    bottom = ["+"]
    for x in range(maze.width):
        bottom.append(("  " if maze.is_open((x, maze.height - 1), "S") else "--") + "+")
    lines.append("".join(bottom))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-W", "--width", type=int, default=12)
    parser.add_argument("-H", "--height", type=int, default=8)
    parser.add_argument("-s", "--seed", type=int, default=None)
    parser.add_argument("--solve", action="store_true", help="draw the shortest path")
    args = parser.parse_args(argv)

    maze = generate(args.width, args.height, args.seed)
    path = solve(maze) if args.solve else None
    print(render(maze, path))


if __name__ == "__main__":
    main()
