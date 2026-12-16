"""Tests for the Sudoku solver (experiment 010)."""

import unittest

from sudoku import (
    EULER,
    EULER_SOLUTION,
    candidates,
    count_solutions,
    parse,
    propagate,
    render,
    solve,
)


def is_complete_valid(board):
    if sorted(board) != sorted(list(range(1, 10)) * 9):
        return False
    from sudoku import PEERS
    return all(not (board[i] and any(board[j] == board[i] for j in PEERS[i])) for i in range(81))


class ParseTests(unittest.TestCase):
    def test_dots_and_zeros_are_empty(self):
        board = parse("." * 40 + "0" * 41)
        self.assertEqual(len(board), 81)
        self.assertTrue(all(v == 0 for v in board))

    def test_whitespace_is_ignored(self):
        text = "0" * 80 + "5"
        spaced = " ".join(text)
        self.assertEqual(parse(spaced), parse(text))

    def test_wrong_length(self):
        with self.assertRaises(ValueError):
            parse("123")

    def test_duplicate_givens_rejected(self):
        with self.assertRaises(ValueError):
            parse("11" + "0" * 79)  # two 1s in the first row

    def test_bad_character(self):
        with self.assertRaises(ValueError):
            parse("x" + "0" * 80)


class CandidateTests(unittest.TestCase):
    def test_peers_eliminate(self):
        board = [0] * 81
        board[0] = 5   # same row
        board[9] = 6   # same column
        board[10] = 7  # same box
        self.assertEqual(candidates(board, 1), frozenset({1, 2, 3, 4, 8, 9}))


class PropagationTests(unittest.TestCase):
    def test_naked_single(self):
        board = [0] * 81
        for i in range(1, 9):
            board[i] = i + 1  # row 0 now holds 2..9
        self.assertTrue(propagate(board))
        self.assertEqual(board[0], 1)

    def test_contradiction_detected(self):
        # Row 0 holds 1..8, and column 8 already holds 9: cell (0, 8) is dead.
        board = parse("123456780" + "0" * 71 + "9")
        self.assertFalse(propagate(board))


class SolveTests(unittest.TestCase):
    def test_euler_puzzle(self):
        solved = solve(parse(EULER))
        assert solved is not None
        self.assertTrue(is_complete_valid(solved))
        self.assertEqual("".join(map(str, solved)), EULER_SOLUTION)

    def test_already_solved(self):
        solved = solve(parse(EULER_SOLUTION))
        assert solved is not None
        self.assertEqual("".join(map(str, solved)), EULER_SOLUTION)

    def test_empty_board_solves(self):
        solved = solve([0] * 81)
        self.assertIsNotNone(solved)
        self.assertTrue(is_complete_valid(solved))

    def test_unsolvable_board(self):
        self.assertIsNone(solve(parse("123456780" + "0" * 71 + "9")))

    def test_propagation_reduces_guessing(self):
        # A nearly-complete board needs no search at all.
        stats = {}
        solve(parse(EULER_SOLUTION), stats)
        self.assertEqual(stats["guesses"], 0)

    def test_solutions_unique_for_euler(self):
        self.assertEqual(count_solutions(parse(EULER)), 1)

    def test_solutions_many_for_empty(self):
        self.assertEqual(count_solutions([0] * 81, limit=2), 2)


class RenderTests(unittest.TestCase):
    def test_shape(self):
        lines = render(parse(EULER)).splitlines()
        self.assertEqual(len(lines), 11)  # 9 rows + 2 separators
        self.assertIn("------+-------+------", lines)


if __name__ == "__main__":
    unittest.main()
