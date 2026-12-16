"""Tests for the Turing machine explorer (experiment 003)."""

import unittest

from turing import BLANK, HALT, binary_increment, run, unary_double


class IncrementTests(unittest.TestCase):
    def test_zero_becomes_one(self):
        self.assertEqual(run(binary_increment(), "0").tape_string(), "1")

    def test_one_becomes_two(self):
        self.assertEqual(run(binary_increment(), "1").tape_string(), "10")

    def test_eleven_becomes_twelve(self):
        self.assertEqual(run(binary_increment(), "1011").tape_string(), "1100")

    def test_carry_ripples(self):
        # 111 + 1 = 1000: every bit flips and a new digit appears.
        self.assertEqual(run(binary_increment(), "111").tape_string(), "1000")

    def test_halts(self):
        result = run(binary_increment(), "1011")
        self.assertTrue(result.halted)
        self.assertEqual(result.state, HALT)


class DoubleTests(unittest.TestCase):
    def test_doubles_one(self):
        self.assertEqual(run(unary_double(), "1").tape_string(), "11")

    def test_doubles_three(self):
        self.assertEqual(run(unary_double(), "111").tape_string(), "111111")

    def test_doubles_four(self):
        self.assertEqual(run(unary_double(), "1111").tape_string(), "11111111")

    def test_empty_input_stays_empty(self):
        result = run(unary_double(), "")
        self.assertTrue(result.halted)
        self.assertEqual(result.tape_string(), BLANK)


class RunTests(unittest.TestCase):
    def test_step_limit_stops_an_endless_machine(self):
        mover = {"q0": {BLANK: (BLANK, "R", "q0")}}
        result = run(mover, "", max_steps=10)
        self.assertFalse(result.halted)
        self.assertEqual(result.steps, 10)

    def test_trace_has_one_line_per_configuration(self):
        result = run(binary_increment(), "1011")
        self.assertEqual(len(result.trace), result.steps + 1)

    def test_trace_marks_the_head(self):
        result = run(binary_increment(), "1011")
        self.assertIn("[1]", result.trace[0])

    def test_unknown_state_halts_immediately(self):
        result = run({}, "1")
        self.assertTrue(result.halted)
        self.assertEqual(result.steps, 0)


if __name__ == "__main__":
    unittest.main()
