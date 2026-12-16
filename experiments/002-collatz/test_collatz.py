"""Tests for the Collatz explorer (experiment 002)."""

import unittest

from collatz import peak, record_holders, sparkline, steps, trajectory


class TrajectoryTests(unittest.TestCase):
    def test_six_goes_to_one(self):
        self.assertEqual(trajectory(6), [6, 3, 10, 5, 16, 8, 4, 2, 1])

    def test_starts_and_ends(self):
        seq = trajectory(27)
        self.assertEqual(seq[0], 27)
        self.assertEqual(seq[-1], 1)

    def test_rejects_non_positive(self):
        for bad in (0, -5):
            with self.assertRaises(ValueError):
                trajectory(bad)


class StepsTests(unittest.TestCase):
    def test_one_is_already_home(self):
        self.assertEqual(steps(1), 0)

    def test_small_known_values(self):
        self.assertEqual(steps(2), 1)
        self.assertEqual(steps(6), 8)

    def test_twenty_seven_has_111_steps(self):
        # A famous long haul: 27 peaks at 9232 before reaching 1.
        self.assertEqual(steps(27), 111)
        self.assertEqual(peak(27), 9232)


class RecordsTests(unittest.TestCase):
    def test_records_up_to_ten(self):
        self.assertEqual(
            record_holders(10),
            [(1, 0), (2, 1), (3, 7), (6, 8), (7, 16), (9, 19)],
        )

    def test_records_are_strictly_increasing(self):
        secs = [s for _, s in record_holders(100)]
        self.assertEqual(secs, sorted(secs))
        self.assertEqual(len(secs), len(set(secs)))


class SparklineTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(sparkline([]), "")

    def test_flat_series(self):
        # All values equal -> constant mid-height bar, no divide-by-zero.
        self.assertEqual(sparkline([5, 5, 5]), "▅▅▅")

    def test_lengths_match(self):
        self.assertEqual(len(sparkline(trajectory(27))), len(trajectory(27)))

    def test_rising_series_ends_on_the_tallest_bar(self):
        line = sparkline([1, 2, 4, 8, 16, 32, 64, 128])
        self.assertEqual(line[-1], "█")
        self.assertEqual(line[0], "▁")


if __name__ == "__main__":
    unittest.main()
