# 019 -- crdt

State-based convergent replicated data types: values you can merge.

A CvRDT is a replicated value where the merge operation is a **join** on a
semilattice, so it must be:

- **commutative** -- `a + b == b + a`
- **associative** -- `(a + b) + c == a + (b + c)`
- **idempotent** -- `a + a == a`

Those three laws are the whole trick: gossip messages may be reordered,
duplicated or delayed arbitrarily, and every replica that has seen the
same set of updates still ends in the same state. No coordination, no
consensus, no locks.

## What is here

| type | state | merge |
|------|-------|-------|
| `GCounter` | per-replica counts | pointwise max |
| `PNCounter` | two G-Counters (positive, negative) | pairwise merge |
| `LWWRegister` | `(value, timestamp, replica)` | max stamp, replica breaks ties |
| `ORSet` | per-element tag sets + a tombstone set | tag union, tombstone union |

`ORSet` is the interesting one. Every add attaches a globally unique tag;
a remove tombstones exactly the tags the remover had **observed**. So:

- remove concurrent with an add -> the fresh tag survives -> **add wins**,
- remove that saw the add -> its tag is tombstoned -> **remove wins**.

`converge(states, rng)` runs anti-entropy (random ordered pairs pulling
from each other) until nothing changes -- the simulator that the tests
use to check order-insensitivity.

## Run it

```sh
python3 crdt.py    # three replicas, random ops and gossip, then converge
```

## Test it

```sh
python3 -m unittest discover -v    # 23 tests
```

## The interesting tests

The tests assert the *laws over random states*, not a list of examples:

- `assert_join_laws` -- commutativity, associativity, idempotence -- is run
  on 50 random states for each of the four types,
- merging never loses an update: `max(a, b) <= a + b <= a + b` for counters,
- replicas doing 50 random operations with random gossip all converge to
  the same state, and that state equals the join of all their states,
- the two OR-Set semantics above are pinned as explicit scenarios,
  not inferred from the implementation.

Dependency-free.
