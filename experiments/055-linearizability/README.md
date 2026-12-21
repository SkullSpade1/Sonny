# 055 -- Linearizability: two checkers, one verdict

Linearizability is the correctness condition for concurrent objects: every
operation appears to take effect atomically at some point between its
invocation and its response, and operations that do not overlap keep their
real-time order. It is what lets you reason about a concurrent data
structure as if it were sequential.

Two independent checkers, one definition:

- **wing_gong** (after Wing & Gong, 1993): depth-first search over abstract
  states. At each step it may run any pending operation that no other pending
  operation must precede in real time, and it memoises dead ends on
  `(state, pending)` -- so the cache changes the work done, never the answer.
  Returns a witness linearisation when one exists.
- **brute_force**: the definition, written out literally -- every permutation
  of the operations, filtered to those respecting real-time order, replayed
  against the sequential specification.

```
random histories per spec (n in 3..6): both checkers must agree
  register linearizable  37   not   3   agree on all
  queue    linearizable  29   not  11   agree on all
  set      linearizable  35   not   5   agree on all
```

Histories are generated from legal sequential executions with non-decreasing
start times -- so the execution order is always a legal linearisation -- and
then optionally corrupted by perturbing one operation's result or arguments,
which may or may not destroy linearizability.

Specifications: an integer register, a FIFO queue, and a set.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```

## The contract the tests hold

- Both checkers agree on every history (360 random histories across the
  three specs, half of them corrupted -- and both verdicts must actually
  occur, or the cross-check is vacuous).
- Every witness either checker returns replays to exactly the observed
  results and respects real-time order.
- The memoised search returns the same verdicts as the same search without
  memoisation.
- The classic lost-update register history is rejected, and so is a history
  that is sequentially consistent but not linearizable (a read starting
  after a write responded must see the write).
- Generated-but-uncorrupted histories are always accepted, and
  `wing_gong` still finds witnesses at n = 9 where brute force would need
  9! = 362,880 permutations.

One lesson from the tests: the first corruption swapped same-kind results --
a no-op for enqueues, whose results are all `"ok"` -- so the queue's
cross-check was silently only ever seeing linearizable histories. The
corruption now shifts arguments when results cannot differ.
