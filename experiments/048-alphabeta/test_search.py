"""Tests for game-tree search (experiment 048).

The contract: alpha-beta and negamax must return exactly minimax's value,
for any move ordering. Only the node counts may move -- and they must move
down.
"""

import random
import unittest

from search import (
    EMPTY,
    alphabeta,
    good_order,
    minimax,
    moves,
    negamax,
    play,
    random_order,
    random_reachable,
    winner,
)


X_WIN_ROW = (1, 1, 1, 2, 2, 0, 0, 0, 0)
O_WIN_DIAG = (1, 0, 2, 0, 2, 0, 2, 0, 1)
DRAW = (1, 2, 1, 1, 2, 2, 2, 1, 1)


class BoardTests(unittest.TestCase):
    def test_winner(self):
        self.assertEqual(winner(X_WIN_ROW), 1)
        self.assertEqual(winner(O_WIN_DIAG), 2)
        self.assertIsNone(winner(DRAW))
        self.assertIsNone(winner(EMPTY))

    def test_moves(self):
        self.assertEqual(len(moves(EMPTY)), 9)
        self.assertEqual(moves(X_WIN_ROW), [5, 6, 7, 8])

    def test_play_does_not_mutate(self):
        board = EMPTY
        child = play(board, 4, 1)
        self.assertEqual(board, EMPTY)
        self.assertEqual(child[4], 1)


class EquivalenceTests(unittest.TestCase):
    def test_empty_board_is_a_draw(self):
        self.assertEqual(minimax(EMPTY, 1)[0], 0)
        self.assertEqual(alphabeta(EMPTY, 1)[0], 0)
        self.assertEqual(negamax(EMPTY, 1)[0], 0)

    def test_alpha_beta_matches_minimax(self):
        rng = random.Random(1)
        positions = [(EMPTY, 1)] + [random_reachable(rng, rng.randint(1, 8)) for _ in range(50)]
        for board, player in positions:
            expected = minimax(board, player)[0]
            self.assertEqual(alphabeta(board, player)[0], expected, f"{board} {player}")
            self.assertEqual(alphabeta(board, player, order=good_order)[0], expected)

    def test_negamax_matches_minimax(self):
        rng = random.Random(2)
        for _ in range(50):
            board, player = random_reachable(rng, rng.randint(1, 8))
            expected = minimax(board, player)[0]  # X's perspective
            # negamax is the mover's perspective: negated when O moves.
            self.assertEqual(negamax(board, player)[0], expected if player == 1 else -expected,
                             f"{board} {player}")

    def test_any_ordering_is_still_correct(self):
        # Pruning depends on order; the answer must not.
        rng = random.Random(3)
        for seed in range(10):
            order = random_order(random.Random(seed))
            for _ in range(10):
                board, player = random_reachable(rng, rng.randint(1, 8))
                expected = minimax(board, player)[0]
                self.assertEqual(alphabeta(board, player, order=order)[0], expected)


class PruningTests(unittest.TestCase):
    def test_alpha_beta_explores_fewer_nodes(self):
        minimax_nodes = minimax(EMPTY, 1)[1]
        plain_nodes = alphabeta(EMPTY, 1)[1]
        ordered_nodes = alphabeta(EMPTY, 1, order=good_order)[1]
        self.assertLess(plain_nodes, minimax_nodes)
        self.assertLess(ordered_nodes, plain_nodes)

    def test_never_more_nodes_than_minimax(self):
        rng = random.Random(4)
        positions = [(EMPTY, 1)] + [random_reachable(rng, rng.randint(1, 8)) for _ in range(30)]
        for board, player in positions:
            self.assertLessEqual(alphabeta(board, player)[1], minimax(board, player)[1])

    def test_nodes_positive(self):
        value, nodes = alphabeta(EMPTY, 1)
        self.assertGreaterEqual(nodes, 1)


if __name__ == "__main__":
    unittest.main()
