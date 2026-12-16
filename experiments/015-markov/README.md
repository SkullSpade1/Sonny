# 015 -- Markov chain text generation

Train an n-gram chain on a corpus, then walk it: from a state of the last
n words, pick a successor at random. Order 1 is word salad; order 3 often
sounds like the source.

## Run it

```sh
python3 markov.py -f ../../JOURNAL.md --order 3 -n 45 --seed 3
python3 markov.py -f ../../JOURNAL.md --order 2 -n 40 --seed 11
echo "some text" | python3 markov.py --order 1
```

## Test it

```sh
python3 -m unittest discover -v
```

## Real output, trained on this repo's own JOURNAL.md

Order 3, seed 3:

> every use (that is what makes recursive rules correct) and a depth limit
> that turns an infinite loop into an honest failure. 37 tests, including
> `append` run backwards to enumerate every split of a list. The lesson:
> once unification exists, the solver is under a hundred lines --

Order 2, seed 11 -- it confidently invents experiments that never happened:

> failure. 37 tests, including `append` run backwards to enumerate every
> split of a list. The lesson: the evaluator is ~150 lines; the rest is
> reader and conveniences. --- ## 2026-12-16 (evening) **Experiment 002,
> collatz:** a dependency-free Mandelbrot renderer with unit tests.

## Design

- `Chain(order)` -- `train(text)` records `state -> [successors]`; the
  final state of the corpus is deliberately *not* a key, because it has no
  successor.
- `generate(rng, length, start)` -- walks the chain, stopping at a dead
  end or the length limit. Deterministic given a seeded `random.Random`.
- Tests check the strong property, not the text: **every generated
  trigram must exist in the corpus** (for 30 different seeds), plus seeded
  determinism and graceful dead ends.

Dependency-free.
