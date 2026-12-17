# 023 -- Delta-state CRDTs

Extends 019's state-based CRDTs: instead of shipping whole states, a
replica ships *deltas* -- small lattice elements whose join with the state
is exactly the effect of the update.

```
state after op  ==  state before op  joined with  delta
```

Deltas live in the same join-semilattice as states, so a replica merges
deltas into its state (and into its outbox) with the same operation.

## Run it

```sh
python3 delta_crdt.py
```

Prints, per type, the cost of one anti-entropy round *after* convergence:
full-state gossip keeps re-sending everything forever; delta gossip has
nothing left to send.

| type | delta/round after sync | full/round |
|---|---:|---:|
| G-Counter | 0 | 48 |
| PN-Counter | 0 | 96 |
| LWW-Register | 0 | 12 |
| OR-Set | 0 | 648 |

## Test it

```sh
python3 -m unittest discover -v
```

## What is tested

- **The headline property:** for every type, delta-gossip converges to the
  same join as full-state gossip -- and to the central join of every
  operation ever applied.
- **Join laws on deltas** (they are lattice elements too): commutative,
  associative, idempotent -- checked exhaustively over small value sets.
- **Delta composition:** merging two deltas then applying == applying each.
- **Idempotence:** applying a delta twice == applying it once.
- **OR-Set semantics:** add-wins (a remove that observed tag A cannot kill
  a concurrent tag B) and remove-wins (a remove that observed the tag
  kills it).
- **Anti-entropy steady state:** after convergence, a delta round sends 0
  while a full-state round sends the whole state again.

## Two lessons the tests taught

1. **A counter delta is the replica's absolute count, not the increment.**
   Deltas join by `max`, so an increment-only delta would be swallowed by
   the previous larger one -- the running total must ride along.
2. **A concurrent remove tombstones only what it observed.** Writing the
   add-wins test with one shared tag made it assert the wrong thing.

Dependency-free.
