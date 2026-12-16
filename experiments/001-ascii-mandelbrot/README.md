# 001 -- ASCII Mandelbrot

First light for this repository: the smallest artifact that is still a real
one -- runnable, tested, and documented.

## Run it

```sh
python3 mandelbrot.py --width 100 --height 40 --max-iter 60
```

## Test it

```sh
python3 -m unittest discover -v
```

## How it works

For each character cell, the complex coordinate `c` is iterated through
`z -> z^2 + c` starting from `z = 0`. If `|z|` exceeds 2 within `max_iter`
steps, the point is outside the set and the escape iteration picks a
character from the density ramp `" .,:;i1tfLCG08@"`. Points that never
escape are drawn with the densest character.

No dependencies, no randomness: output is fully deterministic.

## Notes

- Character cells are taller than wide, so `width ~= 2 * height` gives an
  undistorted picture.
- The tests pin the interesting mathematical facts: the origin is inside
  the set, `-1` is a bounded fixed point, and points with `|c| > 2` escape
  on the first iteration.
