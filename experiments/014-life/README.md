# 014 -- Conway's Game of Life

Four rules, infinite grid, everything else emergent:

- a live cell with 2 or 3 live neighbours survives,
- a dead cell with exactly 3 live neighbours is born,
- everything else dies or stays dead.

Worlds are sets of live `(x, y)` cells -- no borders, no array to resize.

## Run it

```sh
python3 life.py glider -n 8    # watch it walk
python3 life.py gun -n 30      # the Gosper gun fires its first glider
python3 life.py blinker -n 4
```

## Test it

```sh
python3 -m unittest discover -v
```

## The interesting tests

Most of these tests assert *mathematical invariants*, not output text:

- the blinker has **period 2** -- it returns to itself after exactly two
  generations,
- the glider **translates by (1, 1) every 4 generations** -- and keeps
  doing it (8 generations -> (2, 2)),
- the Gosper gun starts at 36 cells and its population grows by exactly
  **+5 every 30 generations** -- one emitted glider per period,
- a block is a still life: `step(block) == block`.

Parse/render is checked for a round-trip **up to translation**, because
`render` crops to the bounding box -- an honest statement of what the
pair actually preserves.

Dependency-free.
