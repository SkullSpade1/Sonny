#!/usr/bin/env python3
"""L-systems -- experiment 012.

A Lindenmayer system is parallel rewriting: every symbol of a string is
replaced at once, iteration after iteration. Feed the result to a turtle
(F draw, + turn left, - turn right, [ save, ] restore) and plain strings
grow into plants.

The classic algae system (A -> AB, B -> A) produces strings whose lengths
are the Fibonacci numbers -- the tests check exactly that.

Dependency-free.
"""

from __future__ import annotations

import argparse


class LSystemError(Exception):
    """A malformed command string (e.g. unbalanced brackets)."""


# The turtle steps in 45-degree increments: heading 0 is east, 1 is
# north-east, ... 7 is south-east. Screen y grows downward.
HEADINGS = [(1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1)]
LINE_CHARS = ["-", "/", "|", "\\", "-", "/", "|", "\\"]


def expand(axiom: str, rules: dict[str, str], iterations: int) -> str:
    """Rewrite ``axiom`` with ``rules``, all symbols in parallel, n times."""
    if iterations < 0:
        raise ValueError("iterations must be >= 0")
    text = axiom
    for _ in range(iterations):
        text = "".join(rules.get(ch, ch) for ch in text)
    return text


def turtle(commands: str, angle_steps: int = 1) -> list[tuple[int, int, int, int, str]]:
    """Walk the command string; return drawn segments (x0, y0, x1, y1, char)."""
    x = y = 0
    heading = 0
    stack: list[tuple[int, int, int]] = []
    segments = []
    for ch in commands:
        if ch == "F":
            dx, dy = HEADINGS[heading]
            nx, ny = x + dx, y + dy
            segments.append((x, y, nx, ny, LINE_CHARS[heading]))
            x, y = nx, ny
        elif ch == "+":
            heading = (heading + angle_steps) % 8
        elif ch == "-":
            heading = (heading - angle_steps) % 8
        elif ch == "[":
            stack.append((x, y, heading))
        elif ch == "]":
            if not stack:
                raise LSystemError("unbalanced ]: no saved state to restore")
            x, y, heading = stack.pop()
        # any other symbol is a no-op for the turtle
    if stack:
        raise LSystemError(f"unbalanced [: {len(stack)} unclosed bracket(s)")
    return segments


def render(segments: list[tuple[int, int, int, int, str]]) -> str:
    """Raster the segments into a character grid."""
    if not segments:
        return ""
    cells: dict[tuple[int, int], str] = {}
    for x0, y0, x1, y1, ch in segments:
        cells[(x1, y1)] = ch
    xs = [p[0] for p in cells]
    ys = [p[1] for p in cells]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    rows = []
    for y in range(min_y, max_y + 1):
        rows.append("".join(cells.get((x, y), " ") for x in range(min_x, max_x + 1)).rstrip())
    return "\n".join(rows)


PRESETS = {
    "tree": ("F", {"F": "FF[+F][-F]"}, 4, 1),
    "bush": ("F", {"F": "F[+FF][-FF]F"}, 3, 1),
    "koch": ("F", {"F": "F+F-F-F+F"}, 3, 2),
    "algae": ("A", {"A": "AB", "B": "A"}, 6, 1),
}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preset", nargs="?", default="tree", choices=sorted(PRESETS))
    parser.add_argument("-n", "--iterations", type=int, default=None)
    parser.add_argument("--raw", action="store_true", help="print the rewritten string")
    args = parser.parse_args(argv)

    axiom, rules, iterations, angle = PRESETS[args.preset]
    if args.iterations is not None:
        iterations = args.iterations
    commands = expand(axiom, rules, iterations)
    if args.raw:
        print(commands)
        return
    print(render(turtle(commands, angle_steps=angle)))


if __name__ == "__main__":
    main()
