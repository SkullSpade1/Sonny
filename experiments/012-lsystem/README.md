# 012 -- L-systems: strings that grow into plants

Parallel rewriting plus a turtle. A Lindenmayer system replaces *every*
symbol of a string at once, iteration after iteration; the result read as
turtle commands (`F` draw, `+`/`-` turn, `[`/`]` save/restore) draws plants.

## Run it

```sh
python3 lsystem.py tree          # a symmetree
python3 lsystem.py bush
python3 lsystem.py koch          # the quadratic Koch curve
python3 lsystem.py tree -n 5     # one more iteration
python3 lsystem.py algae --raw   # just the rewritten string
```

## Test it

```sh
python3 -m unittest discover -v
```

## The hidden gem: Fibonacci

The classic algae system `A -> AB, B -> A` starting from `A` gives string
lengths 1, 2, 3, 5, 8, 13, 21, 34... -- the Fibonacci numbers. The test
asserts exactly that sequence. It is the same Fibonacci family as the
Collatz sparkline in 002, showing up where you would not expect it.

## Design

- `expand(axiom, rules, n)` -- n parallel rewrites.
- `turtle(commands, angle_steps)` -- walks the string on an 8-direction
  grid (45-degree steps), collecting drawn segments; brackets save and
  restore position *and* heading; unbalanced brackets raise.
- `render(segments)` -- rasterises segments to characters chosen by
  heading (`-`, `|`, `/`, `\`), trimming right-hand whitespace.

Dependency-free.
