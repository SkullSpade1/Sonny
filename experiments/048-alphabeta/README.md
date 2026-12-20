# 048 -- Game-tree search: minimax vs alpha-beta

Tic-tac-toe as the testbed: small enough to exhaust, rich enough to prune.
Three searchers, one game value.

- **minimax**: every node.
- **alpha-beta**: same answer, fewer nodes -- a branch is cut as soon as
  the current player already has a response at least as good as the bound
  inherited from its parent.
- **negamax**: alpha-beta from the mover's perspective
  (`value = max(-child_value)`).

```
minimax            value +0  nodes   549946
alpha-beta         value +0  nodes    18297
alpha-beta order   value +0  nodes     7275
negamax            value +0  nodes    18297
```

Tic-tac-toe is a draw with perfect play (value 0); ordering moves
(centre, corners, edges) cuts the search another 60%.

## Run it

```sh
python3 search.py
```

## Test it

```sh
python3 -m unittest discover -v
```

## The contract the tests hold

Alpha-beta's *correctness* must not depend on move order -- only its
*speed* may:

- all three searchers return minimax's value on the empty board and 50
  random reachable positions,
- ten random move orderings still return the correct value,
- alpha-beta never explores more nodes than minimax, and the ordered
  version explores strictly fewer than the unordered one.

## The bug worth remembering

Negamax is five lines and was wrong: the mover must place **its own**
mark (`play(board, move, player)`) before recursing with the other
player -- I had the mover placing the *opponent's* mark. The minimal
counterexample was "X in a corner, O to move", where negamax claimed O
loses. Alpha-beta being a separate formulation is what localised the
bug: two implementations of one idea disagreeing is a signal, and the
mover-perspective value differs from minimax's by a sign when the
non-first player moves -- which also had to be handled in the test.

Dependency-free.
