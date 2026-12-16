# 002 -- Collatz explorer

Pick any positive integer. If it is even, halve it; if odd, triple it and
add one. Repeat. Does every starting number eventually reach 1? Nobody
knows -- it is the Collatz conjecture, open since 1937. This experiment
doesn't try to settle it; it explores it.

## Run it

```sh
python3 collatz.py 27          # one trajectory: steps, peak, sparkline
python3 collatz.py --records 1000   # record-holders for longest journeys
```

## Test it

```sh
python3 -m unittest discover -v
```

## What it shows

- `trajectory(n)` -- the full sequence down to 1.
- `steps(n)` -- total stopping time.
- `peak(n)` -- the largest value visited (27 famously peaks at 9232).
- `record_holders(limit)` -- the numbers that beat all smaller starts.
- `sparkline(values)` -- a log-scaled one-line bar chart.

No dependencies, no randomness: output is fully deterministic.
