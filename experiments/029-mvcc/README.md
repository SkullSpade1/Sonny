# 029 -- mvcc

Multi-version concurrency control: a key-value store where writes never
overwrite, readers never block, and **snapshot isolation** falls out of a
version chain plus one conflict rule.

## The idea

Every `put` appends a `Version(start, value)` instead of replacing
anything. A transaction pins a snapshot at `begin` -- the latest commit
timestamp -- and reads the newest version at or before it. So a reader sees
a frozen database no matter what commits meanwhile, and a writer only ever
touches its own private write set.

Committing is where the interesting choice lives. Under plain snapshot
isolation the rule is **first committer wins**: if any key you *wrote* was
committed after your snapshot, you abort. That is enough to stop lost
updates, but not enough to be serializable -- see write skew below.

## Run it

```sh
python3 mvcc.py
```

Three scenes: two concurrent increments where one must abort and retry;
write skew committing both transactions and breaking an invariant; and the
same race under read validation, where one aborts.

## Test it

```sh
python3 -m unittest discover -v    # 16 tests
```

## The property the tests lean on

Two independent implementations of the same isolation rule must agree
exactly:

- the real store: version chains, snapshot = commit timestamp;
- a deliberately naive oracle: copy the whole database at `begin`, compare
  per-key version counters at `commit`.

Both are driven by the same random schedules (interleaved begins, gets,
puts and commits over a small key space) and must produce the same
commit/abort decision for every transaction and the same final contents.
Conflicts are not rare in those schedules -- roughly two thirds of them
abort at least one transaction, in both modes.

Then a **serializability checker** brute-forces every serial order of the
committed transactions and asks whether one of them explains every read
result and the final state. Snapshot isolation is *allowed* to fail it
(write skew is the witness); read validation is not.

## Write skew

The invariant is `x + y >= 0`. Each transaction checks that the *other*
key is non-negative, then debits its own:

| step | x | y |
|------|---|---|
| start | 0 | 0 |
| A reads y=0, writes x=-1 | -1 | 0 |
| B reads x=0, writes y=-1 | -1 | -1 |

A and B write disjoint keys, so first-committer-wins lets both through --
yet no serial order produces the final state: whoever ran first would have
seen the other's debit. With `serializable=True` the store also validates
reads at commit, catches that one of them read a key the other overwrote,
and aborts exactly one.

## Vacuum

Versions pile up, so `vacuum()` drops everything older than the oldest
active snapshot (or everything superseded, when nothing is active). A test
pins an old reader, vacuums, and checks the reader still sees its snapshot
while a new transaction sees the latest -- garbage collection without
changing a single observable answer.
