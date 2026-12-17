# 026 -- A spreadsheet engine

Cells hold formulas (`=A1+B2*2`, `=SUM(A1:B3)`), references form a
dependency graph, and values are computed in topological order.

The point is **incremental recomputation**: when one cell changes, only it
and its transitive dependents are re-evaluated -- in dependency order --
while everything else keeps its cached value.

## Run it

```sh
python3 sheet.py "A1 = 5" "B1 = =A1*2" "C1 = =SUM(A1:B1)" "A2 = =C1+1"
```

```
A1=5  B1=10  C1=15  D1=0
A2=16  B2=0  C2=0  D2=0
...
```

## Test it

```sh
python3 -m unittest discover -v
```

## Design

- **Grammar**: `+ - * /`, parentheses, cell refs, `SUM(...)` over ranges
  (`A1:B2`) and comma lists. `/` yields a float.
- **Errors are values** that propagate: `#PARSE!`, `#DIV/0!`, `#CYCLE!`.
- **Cycles** are found with Kahn's algorithm over the affected subgraph;
  cells in or downstream of a cycle hold `#CYCLE!`, and breaking the cycle
  restores real values.
- **Incremental**: `set_cell` re-parses one cell, rebuilds the reversed
  edges, and recomputes exactly the affected closure in topological order.
  Ranges expand row-major, as spreadsheets read them.

## The property the tests lean on

After any sequence of edits, the incremental values equal a from-scratch
evaluation of the same formulas. 150 random edits x 5 seeds, compared
against a fresh sheet every 10 steps -- plus targeted tests for deep
chains (50 cells), deletion, unrelated edits, cycles, and error
propagation.

## Notable

The `set_cell` method is not called `set`: inside a class body a method
named `set` shadows the builtin, and the annotation `set[str]` then
resolves to the method. Renaming sidesteps the trap.

Dependency-free.
