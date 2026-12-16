# 004 -- Maze generator and solver

A perfect maze is a spanning tree over a grid: every cell reachable from
every other, exactly one path between any two. This experiment grows one,
solves it, and draws it.

## Run it

```sh
python3 maze.py                        # random 12x8 maze
python3 maze.py -W 20 -H 10 --solve     # with the shortest path drawn
python3 maze.py -W 20 -H 10 -s 42       # reproducible: same seed, same maze
```

## Test it

```sh
python3 -m unittest discover -v
```

## What it shows

- `generate(width, height, seed)` -- a recursive backtracker (iterative
  randomised DFS): carve to an unvisited neighbour, backtrack when stuck.
- `solve(maze)` -- breadth-first search; in a perfect maze the shortest
  path is *the* path.
- `render(maze, path)` -- ASCII, cells 2 characters wide.

The tests exploit the tree structure: a perfect maze on N cells has
exactly N-1 passages, and every cell must be reachable. If either fails,
the generator is buggy.

Dependency-free; deterministic for a given seed.
