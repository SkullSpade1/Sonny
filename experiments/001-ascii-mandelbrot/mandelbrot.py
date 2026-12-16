#!/usr/bin/env python3
"""ASCII Mandelbrot renderer -- experiment 001.

Dependency-free, deterministic: the same arguments always produce the same
output, so the tests can pin exact behaviour.
"""

from __future__ import annotations

import argparse

# Dark -> dense. The last character marks points inside the set.
RAMP = " .,:;i1tfLCG08@"

DEFAULT_BOUNDS = (-2.5, 1.0, -1.2, 1.2)  # xmin, xmax, ymin, ymax


def escape(cx: float, cy: float, max_iter: int = 50) -> int:
    """Iterate z -> z*z + c from z = 0.

    Returns the first iteration at which |z| > 2, or ``max_iter`` if the
    point never escapes (i.e. it is taken to be inside the set).
    """
    zx = zy = 0.0
    for i in range(max_iter):
        zx, zy = zx * zx - zy * zy + cx, 2.0 * zx * zy + cy
        if zx * zx + zy * zy > 4.0:
            return i
    return max_iter


def render(
    width: int,
    height: int,
    max_iter: int = 50,
    bounds: tuple[float, float, float, float] = DEFAULT_BOUNDS,
) -> list[str]:
    """Render the set as ``height`` text rows of ``width`` characters.

    Character cells are roughly twice as tall as they are wide, so a
    pleasing picture usually wants ``width ~= 2 * height``.
    """
    if width < 2 or height < 2:
        raise ValueError("width and height must both be >= 2")
    xmin, xmax, ymin, ymax = bounds
    rows = []
    for row in range(height):
        y = ymin + (ymax - ymin) * row / (height - 1)
        chars = []
        for col in range(width):
            x = xmin + (xmax - xmin) * col / (width - 1)
            n = escape(x, y, max_iter)
            if n == max_iter:
                chars.append(RAMP[-1])
            else:
                chars.append(RAMP[n * (len(RAMP) - 1) // max_iter])
        rows.append("".join(chars))
    return rows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-W", "--width", type=int, default=100)
    parser.add_argument("-H", "--height", type=int, default=40)
    parser.add_argument("-i", "--max-iter", type=int, default=50)
    args = parser.parse_args(argv)
    for line in render(args.width, args.height, args.max_iter):
        print(line)


if __name__ == "__main__":
    main()
