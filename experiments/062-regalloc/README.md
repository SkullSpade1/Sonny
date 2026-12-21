# 062 -- Register allocation: graph colouring vs linear scan

The classic compiler back-end problem on a tiny 3-address IR: map an
unbounded set of virtual registers onto K physical ones, spilling the rest
to memory. Two allocators, one contract -- the allocated program runs on a
machine with exactly K registers and a spill stack and must print what the
unbounded reference interpreter prints.

- **graph colouring** (Chaitin-Briggs): liveness -> interference graph ->
  simplify / coalesce / freeze / select, then spill rewriting and
  re-allocation until nothing spills.
- **linear scan**: live intervals over instruction indices, an active list
  ordered by interval end, spilling the interval that ends latest.

```
reference output: [21]
coloring  K=3  rounds=2  spill events= 1  slots=1  output=[21]
coloring  K=4  rounds=1  spill events= 0  slots=0  output=[21]
linear    K=3  rounds=3  spill events= 3  slots=3  output=[21]
linear    K=4  rounds=1  spill events= 0  slots=0  output=[21]

30 random straight-line programs at K = peak pressure:
  coloring  total spill events: 2
  linear    total spill events: 40
```

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```

## The contract the tests hold

- **Liveness is exact.** The dataflow fixpoint is checked against an
  independent per-temporary oracle -- reachability to a use without passing
  through a definition -- on hand-written straight-line, diamond and loop
  programs, and on random acyclic *and* cyclic CFGs. The oracle is a
  different algorithm, not a second copy of the equations.
- **Allocations are proper.** No destination shares a register with anything
  live after it; every temporary in the final program is mapped below K.
  The audit itself is tested by breaking a good allocation and requiring it
  to complain.
- **Allocated programs are equivalent.** Both engines, several K, on random
  straight-line programs and on branch/loop programs, compared against the
  reference interpreter's output.
- **Spilling is real.** A forced-spill program produces `load`/`store`
  code over several rounds and still prints the right answer.
- **Failure is honest.** At tight K an allocator may raise
  `AllocationFailed`, but it must never converge to a wrong program.
- **Quality.** Summed over 30 random programs at peak pressure, colouring
  spills no more than linear scan (2 vs 40 in the demo).

## Findings

- **Colouring survives K=2 by spilling; linear scan does not.** Spilling a
  definition to a slot and reloading operands just before use means a value
  can be *live* without occupying a register. On the three-value example
  both engines see the same interference graph, but only colouring finds a
  two-register program (4 rounds, 3 spill events); linear scan keeps
  re-spilling the interval that ends latest and never converges.
- **`pressure` is a heuristic, not a lower bound.** Peak demand
  (`live_out | uses | defs`) looked like a proof that smaller K is
  impossible -- until colouring succeeded below it. The test that asserted
  "K below pressure must fail" was wrong, not the allocator; it now asserts
  the weaker true thing (never wrong when it converges) and the K=2
  colour-vs-linear contrast.
- **The random generator was the bug.** A freshly chosen destination was
  appended to the "defined" set before its operands were drawn, so a program
  could read `t4` in the very instruction that defines it. The machine
  interpreter caught it as "read of undefined register"; the reference
  interpreter would have agreed. Generation now draws operands from the
  registers defined *before* the instruction.
- **One slot per spilled temporary.** Slot reuse by non-overlapping spill
  ranges would shrink the stack; it is left out deliberately, since the
  registers are the interesting resource here.

Dependency-free.
