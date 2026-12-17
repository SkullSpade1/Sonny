# 021 -- An Earley parser

The general context-free parser: recognises any CFG -- left-recursive,
ambiguous, nullable -- with no grammar transformation, by keeping a chart of
*dotted items* `(A -> alpha . beta, origin)` at every input position.

## Run it

```sh
python3 earley.py arith "n + n * n"    # accepted
python3 earley.py arith "n +"          # rejected
python3 earley.py parens "( ( ) ) ( )"
```

## Test it

```sh
python3 -m unittest discover -v
```

## How it works

Three moves run to a fixpoint at each chart position:

- **predict** -- `A -> alpha . B beta` adds `B -> . gamma` for every
  production of B,
- **scan** -- `A -> alpha . a beta` consumes terminal `a` and moves the
  item into the next chart,
- **complete** -- `A -> alpha .` (finished, from `origin`) advances every
  item in `chart[origin]` that was waiting for A.

Accepted iff the augmented start item `S' -> S .` with origin 0 reaches the
final chart.

The fixpoint loop (rather than a one-pass worklist) matters for nullable
rules: a rule completing at its own origin can unlock items added to the
same chart later.

## Testing strategy

The reference is deliberately a *different* algorithm: a monotone
fixpoint over `(nonterminal, i, j)` spans -- a span is derivable if some
production's symbols each derive consecutive sub-spans. It is slow but
obviously correct, and it handles left recursion and epsilon by
construction.

- Handwritten grammars: balanced parens, left-recursive arithmetic,
  a deliberately ambiguous `E -> E + E | n`.
- **200 random grammars** with random strings: Earley and the span
  reference must agree on every one -- and the sample is checked to contain
  a healthy number of accepts, so the test can't pass by rejecting
  everything.

Dependency-free.
