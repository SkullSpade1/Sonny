"""Tests for Conway's Game of Life (experiment 014).

Besides the usual unit checks, the interesting ones are *mathematical
invariants*: a blinker returns to itself after exactly 2 generations, a
glider translates after 4, and the Gosper gun's population grows by
exactly 5 every 30.
"""

import unittest

from life import PATTERNS, parse, render, run, step


def normalize(cells):
    """Translate a pattern so its bounding box starts at (0, 0)."""
    if not cells:
        return cells
    min_x = min(x for x, _ in cells)
    min_y = min(y for _, y in cells)
    return {(x - min_x, y - min_y) for x, y in cells}


class ParseRenderTests(unittest.TestCase):
    def test_parse_ignores_indent(self):
        self.assertEqual(parse("  O\n O\n"), {(2, 0), (1, 1)})

    def test_round_trip(self):
        cells = run(parse(PATTERNS["glider"]), 4)
        # render() crops to the bounding box, so the pattern survives only
        # up to a translation -- normalise both before comparing.
        self.assertEqual(normalize(parse(render(cells))), normalize(cells))

    def test_empty_render(self):
        self.assertEqual(render(set()), "")


class StepTests(unittest.TestCase):
    def test_empty_stays_empty(self):
        self.assertEqual(step(set()), set())

    def test_lone_cell_dies(self):
        self.assertEqual(step({(0, 0)}), set())

    def test_block_is_a_still_life(self):
        block = parse(PATTERNS["block"])
        self.assertEqual(step(block), block)

    def test_blinker_has_period_two(self):
        blinker = parse(PATTERNS["blinker"])
        once = run(blinker, 1)
        self.assertNotEqual(once, blinker)
        self.assertEqual(run(blinker, 2), blinker)

    def test_glider_translates_after_four_generations(self):
        glider = parse(PATTERNS["glider"])
        moved = run(glider, 4)
        self.assertEqual(len(moved), 5)
        self.assertEqual(moved, {(x + 1, y + 1) for x, y in glider})

    def test_glider_keeps_translating(self):
        glider = parse(PATTERNS["glider"])
        self.assertEqual(run(glider, 8), {(x + 2, y + 2) for x, y in glider})


class GunTests(unittest.TestCase):
    """The Gosper gun: 36 cells, one glider every 30 generations."""

    def test_starts_with_36_cells(self):
        self.assertEqual(len(parse(PATTERNS["gun"])), 36)

    def test_population_grows_by_five_each_period(self):
        gun = parse(PATTERNS["gun"])
        self.assertEqual(len(run(gun, 0)), 36)
        self.assertEqual(len(run(gun, 30)), 41)
        self.assertEqual(len(run(gun, 60)), 46)


if __name__ == "__main__":
    unittest.main()
