"""Tests for the L-system generator (experiment 012)."""

import unittest

from lsystem import LSystemError, expand, render, turtle


def fib(n: int) -> int:
    a, b = 1, 1
    for _ in range(n):
        a, b = b, a + b
    return a


class ExpandTests(unittest.TestCase):
    def test_parallel_rewriting(self):
        # Every symbol is rewritten at once, not one at a time.
        self.assertEqual(expand("A", {"A": "AB"}, 1), "AB")
        self.assertEqual(expand("A", {"A": "AB"}, 2), "ABB")

    def test_unknown_symbols_pass_through(self):
        self.assertEqual(expand("AX", {"A": "B"}, 1), "BX")
        self.assertEqual(expand("XYZ", {}, 5), "XYZ")

    def test_zero_iterations(self):
        self.assertEqual(expand("A", {"A": "B"}, 0), "A")

    def test_negative_iterations(self):
        with self.assertRaises(ValueError):
            expand("A", {}, -1)

    def test_algae_lengths_are_fibonacci(self):
        # The classic algae system: A -> AB, B -> A.
        rules = {"A": "AB", "B": "A"}
        lengths = [len(expand("A", rules, n)) for n in range(8)]
        self.assertEqual(lengths, [fib(n + 1) for n in range(8)])
        self.assertEqual(lengths, [1, 2, 3, 5, 8, 13, 21, 34])


class TurtleTests(unittest.TestCase):
    def test_draw_forward(self):
        segments = turtle("F")
        self.assertEqual(segments, [(0, 0, 1, 0, "-")])

    def test_turn_changes_heading(self):
        segments = turtle("+F", angle_steps=2)  # turn 90 degrees, then draw
        self.assertEqual(segments, [(0, 0, 0, -1, "|")])

    def test_brackets_restore_position(self):
        # Draw, branch up (90 degrees), come back, draw again from the same spot.
        segments = turtle("F[+F]F", angle_steps=2)
        self.assertEqual(segments[0], (0, 0, 1, 0, "-"))
        self.assertEqual(segments[1], (1, 0, 1, -1, "|"))
        self.assertEqual(segments[2], (1, 0, 2, 0, "-"))

    def test_non_drawing_symbols_are_ignored(self):
        self.assertEqual(turtle("XFY"), turtle("F"))

    def test_unbalanced_close(self):
        with self.assertRaises(LSystemError):
            turtle("F]")


class RenderTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(render([]), "")

    def test_deterministic(self):
        commands = expand("F", {"F": "F[+F][-F]"}, 3)
        self.assertEqual(render(turtle(commands)), render(turtle(commands)))

    def test_only_expected_chars(self):
        commands = expand("F", {"F": "FF[+F][-F]"}, 4)
        text = render(turtle(commands))
        self.assertTrue(set(text) <= set(" -/|\\\n"))


if __name__ == "__main__":
    unittest.main()
