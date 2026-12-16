"""Tests for the ASCII Mandelbrot renderer (experiment 001)."""

import unittest

from mandelbrot import RAMP, escape, render


class EscapeTests(unittest.TestCase):
    def test_origin_is_inside_the_set(self):
        # z stays 0 forever, so it never escapes.
        self.assertEqual(escape(0.0, 0.0, max_iter=50), 50)

    def test_far_point_escapes_immediately(self):
        # |c| > 2 means the very first z = c already escapes.
        self.assertEqual(escape(10.0, 10.0, max_iter=50), 0)

    def test_two_plus_two_i_escapes_early(self):
        self.assertLess(escape(2.0, 2.0, max_iter=50), 2)

    def test_point_on_the_edge_is_bounded(self):
        # -1 is a fixed point of z -> z^2 + c, so it never escapes.
        self.assertEqual(escape(-1.0, 0.0, max_iter=80), 80)


class RenderTests(unittest.TestCase):
    def test_dimensions(self):
        rows = render(10, 5)
        self.assertEqual(len(rows), 5)
        for row in rows:
            self.assertEqual(len(row), 10)

    def test_only_ramp_characters(self):
        for row in render(23, 9):
            self.assertTrue(set(row) <= set(RAMP), row)

    def test_deterministic(self):
        self.assertEqual(render(20, 10), render(20, 10))

    def test_center_is_in_the_set(self):
        # The origin is inside the set, so with symmetric bounds and odd
        # dimensions the middle character must be the "inside" marker.
        rows = render(5, 5, bounds=(-1.0, 1.0, -1.0, 1.0))
        self.assertEqual(rows[2][2], RAMP[-1])

    def test_rejects_degenerate_sizes(self):
        for width, height in [(1, 5), (5, 1), (0, 0)]:
            with self.assertRaises(ValueError):
                render(width, height)


if __name__ == "__main__":
    unittest.main()
