#!/usr/bin/env python3
"""Game-tree search: minimax vs alpha-beta -- experiment 048.

Tic-tac-toe as the testbed, because it is small enough to exhaust and rich
enough to prune. Three searchers, one game value:

- **minimax**: every node, no exceptions.
- **alpha-beta**: same answer, fewer nodes -- a branch is cut as soon as
  the current player already has a response at least as good as the bound
  inherited from its parent.
- **negamax**: alpha-beta written from the mover's perspective
  (``value = max(-child_value)``), which is the usual formulation.

Alpha-beta's *correctness* must not depend on move order -- only its
*speed* may. The tests hold that line: random orderings still return the
minimax value, while the node counts move.

Dependency-free.
"""

from __future__ import annotations

import argparse
import random

LINES = (
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
)

EMPTY: tuple = (0,) * 9


def winner(board) -> int | None:
    for a, b, c in LINES:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    return None


def moves(board) -> list[int]:
    return [i for i, v in enumerate(board) if v == 0]


def play(board, move, player) -> tuple:
    return board[:move] + (player,) + board[move + 1:]


# --------------------------------------------------------------------------
# Searchers: each returns (value, nodes); value is for X (+1/-1/0)
# --------------------------------------------------------------------------

def minimax(board, player):
    w = winner(board)
    if w == 1:
        return 1, 1
    if w == 2:
        return -1, 1
    if not moves(board):
        return 0, 1
    nodes = 1
    values = []
    for move in moves(board):
        value, sub = minimax(play(board, move, player), 3 - player)
        nodes += sub
        values.append(value)
    return (max(values) if player == 1 else min(values)), nodes


def alphabeta(board, player, alpha=-2, beta=2, order=None):
    w = winner(board)
    if w == 1:
        return 1, 1
    if w == 2:
        return -1, 1
    available = moves(board)
    if not available:
        return 0, 1
    if order is not None:
        available = order(available)
    nodes = 1
    if player == 1:
        value = -2
        for move in available:
            child, sub = alphabeta(play(board, move, 1), 2, alpha, beta, order)
            nodes += sub
            value = max(value, child)
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return value, nodes
    value = 2
    for move in available:
        child, sub = alphabeta(play(board, move, 2), 1, alpha, beta, order)
        nodes += sub
        value = min(value, child)
        beta = min(beta, value)
        if alpha >= beta:
            break
    return value, nodes


def negamax(board, player, alpha=-2, beta=2):
    """Alpha-beta from the mover's perspective: value = max(-child)."""
    w = winner(board)
    if w is not None:
        return (1 if w == player else -1), 1
    if not moves(board):
        return 0, 1
    nodes = 1
    value = -2
    for move in moves(board):
        # The MOVER places its own mark; the child asks the other player.
        sub_value, sub = negamax(play(board, move, player), 3 - player, -beta, -alpha)
        nodes += sub
        value = max(value, -sub_value)
        alpha = max(alpha, value)
        if alpha >= beta:
            break
    return value, nodes


# --------------------------------------------------------------------------
# Move orderings (affect speed, never the value)
# --------------------------------------------------------------------------

CENTRE, CORNERS, EDGES = (4,), (0, 2, 6, 8), (1, 3, 5, 7)


def good_order(available):
    """Centre first, then corners, then edges."""
    return [m for m in (*CENTRE, *CORNERS, *EDGES) if m in available]


def random_order(rng):
    def order(available):
        shuffled = list(available)
        rng.shuffle(shuffled)
        return shuffled
    return order


def random_reachable(rng, plies):
    board, player = EMPTY, 1
    for _ in range(plies):
        available = moves(board)
        if not available or winner(board):
            break
        board = play(board, rng.choice(available), player)
        player = 3 - player
    return board, player


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    value, nodes = minimax(EMPTY, 1)
    print(f"minimax          value {value:+d}  nodes {nodes:>8}")
    for label, order in [("alpha-beta", None), ("alpha-beta order", good_order)]:
        value, nodes = alphabeta(EMPTY, 1, order=order)
        print(f"{label:<16} value {value:+d}  nodes {nodes:>8}")
    value, nodes = negamax(EMPTY, 1)
    print(f"{'negamax':<16} value {value:+d}  nodes {nodes:>8}")
    print("(tic-tac-toe is a draw with perfect play: value 0)")


if __name__ == "__main__":
    main()
