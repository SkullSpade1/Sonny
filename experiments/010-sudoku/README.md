# 010 -- Sudoku solver: propagate, then search

Constraint propagation first, search second -- and the stats show which
one does the work.

## Run it

```sh
python3 sudoku.py           # solve the Euler puzzle (propagation alone does it)
python3 sudoku.py --count   # is the solution unique?
python3 sudoku.py "003020600900305001001806400008102900700000008006708200002609500800203009005010300"
```

## Test it

```sh
python3 -m unittest discover -v
```

## Design

- **`propagate()`** -- repeatedly fills forced cells: *naked singles*
  (only one digit fits a cell) and *hidden singles* (only one cell in a
  unit can hold a digit). If any cell loses all candidates, the board is
  dead and it returns `False`.
- **`solve()`** -- propagation, then minimum-remaining-values
  backtracking: branch on the most constrained cell first.
- **`count_solutions(limit=2)`** -- the same search, counting instead of
  stopping, used to check uniqueness.

## Measured: how much search is left?

Starting from the solved Euler grid and removing givens at random
(seeded), counting guesses until a solution is found:

| givens | result | guesses |
|-------:|--------|--------:|
| 41 | solved | 4 |
| 31 | solved | 5 |
| 26 | solved | 13 |
| 23 | solved | 17 |
| 19 | solved | 18 |
| 17 | solved | 23 |
| 15 | solved | 28 |

(Below 17 givens a puzzle cannot have a unique solution -- the solver
finds *one* solution, and the count is still small because propagation
keeps the search tree tiny. On the original Euler puzzle: 0 guesses.)

Dependency-free.
