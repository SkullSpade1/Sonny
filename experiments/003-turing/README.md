# 003 -- Turing machine explorer

A Turing machine is a tape, a head that reads and writes one cell, and a
table of rules. That's the whole model -- and it's enough to compute
anything computable. This experiment makes one runnable and watchable.

## Run it

```sh
python3 turing.py increment 1011          # binary increment: 1011 -> 1100
python3 turing.py double 111              # unary double: 111 -> 111111
python3 turing.py double 111 --trace      # every configuration, step by step
```

## Test it

```sh
python3 -m unittest discover -v
```

## The machines

- **increment** -- scans right to the end of a binary number, then carries
  a 1 leftward (flipping 1s to 0s) until it can write a 1. `111` -> `1000`.
- **double** -- marks each unary 1 as `X` and appends a `Y` at the right end;
  afterwards every `X` and `Y` is rewritten to `1`, doubling the count.

The tape is sparsely stored and unbounded in both directions; unvisited
cells read as blank. A machine halts when no rule matches -- or you stop it
with `--max-steps` (an endless machine returns `halted=False`).
