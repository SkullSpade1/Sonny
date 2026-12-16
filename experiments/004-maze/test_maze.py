"""Tests for the maze generator and solver (experiment 004)."""

import unittest
from collections import deque

from maze import DIRS, Maze, generate, render, solve


def reachable_count(maze: Maze, start=(0, 0)) -> int:
    seen = {start}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        for d, nb in maze.neighbors(cell):
            if nb not in seen and maze.is_open(cell, d):
                seen.add(nb)
                queue.append(nb)
    return len(seen)


class GenerateTests(unittest.TestCase):
    def test_same_seed_same_maze(self):
        self.assertEqual(
            render(generate(6, 4, seed=7)),
            render(generate(6, 4, seed=7)),
        )

    def test_different_seeds_differ(self):
        self.assertNotEqual(
            render(generate(8, 8, seed=1)),
            render(generate(8, 8, seed=2)),
        )

    def test_every_cell_reachable(self):
        maze = generate(10, 6, seed=3)
        self.assertEqual(reachable_count(maze), 10 * 6)

    def test_perfect_maze_is_a_spanning_tree(self):
        # A perfect maze on N cells has exactly N-1 passages.
        maze = generate(10, 6, seed=3)
        self.assertEqual(maze.open_edges(), 10 * 6 - 1)

    def test_rejects_empty_grid(self):
        for width, height in [(0, 3), (3, 0)]:
            with self.assertRaises(ValueError):
                generate(width, height)


class SolveTests(unittest.TestCase):
    def test_path_connects_corners(self):
        maze = generate(9, 5, seed=11)
        path = solve(maze)
        assert path is not None
        self.assertEqual(path[0], (0, 0))
        self.assertEqual(path[-1], (8, 4))

    def test_path_moves_only_through_openings(self):
        maze = generate(9, 5, seed=11)
        path = solve(maze)
        assert path is not None
        for a, b in zip(path, path[1:]):
            direction = next(d for d, (dx, dy) in DIRS.items() if (a[0] + dx, a[1] + dy) == b)
            self.assertTrue(maze.is_open(a, direction), (a, direction))

    def test_no_duplicate_cells(self):
        path = solve(generate(9, 5, seed=11))
        assert path is not None
        self.assertEqual(len(path), len(set(path)))

    def test_single_cell_maze(self):
        maze = Maze(1, 1)
        self.assertEqual(solve(maze), [(0, 0)])


class RenderTests(unittest.TestCase):
    def test_dimensions(self):
        # Each cell is 2 characters wide plus a border column: total 3*w+1.
        lines = render(generate(5, 3, seed=2)).splitlines()
        self.assertEqual(len(lines), 2 * 3 + 1)
        for line in lines:
            self.assertEqual(len(line), 3 * 5 + 1)

    def test_path_is_drawn(self):
        maze = generate(5, 3, seed=2)
        path = solve(maze)
        drawn = render(maze, path).splitlines()
        self.assertTrue(any(".." in line for line in drawn))

    def test_no_path_means_no_markers(self):
        maze = generate(5, 3, seed=2)
        self.assertFalse(any(".." in line for line in render(maze).splitlines()))


if __name__ == "__main__":
    unittest.main()
