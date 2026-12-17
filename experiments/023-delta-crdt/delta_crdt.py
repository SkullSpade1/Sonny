#!/usr/bin/env python3
"""Delta-state CRDTs -- experiment 023.

Extends 019's state-based CRDTs: instead of shipping whole states over the
wire, a replica ships *deltas* -- small lattice elements whose join with the
state is exactly the effect of the update.

    state after op   ==  state before op  joined with  delta

Deltas live in the same join-semilattice as states, so they merge with each
other and with states by the same operation. The property this experiment
tests is the one the idea stands on:

    delta-gossip converges to the same join as full-state gossip.

Each type keeps 019's shapes -- G-Counter, PN-Counter, LWW-Register,
OR-Set -- but with a `merge` that accepts both states and deltas, a `size`
(because the point of deltas is traffic), and equality.

Dependency-free.
"""

from __future__ import annotations

import argparse
import random


# --------------------------------------------------------------------------
# Types (state == delta == same class; merge is the lattice join)
# --------------------------------------------------------------------------

class GCounter:
    """Grow-only counter: one slot per replica, merge takes the max slotwise."""

    def __init__(self, counts=None):
        self.counts = dict(counts or {})

    def merge(self, other: "GCounter") -> "GCounter":
        keys = self.counts.keys() | other.counts.keys()
        return GCounter({k: max(self.counts.get(k, 0), other.counts.get(k, 0)) for k in keys})

    def value(self) -> int:
        return sum(self.counts.values())

    def size(self) -> int:
        return len(self.counts)

    def __eq__(self, other):
        return isinstance(other, GCounter) and self.counts == other.counts

    def __repr__(self):
        return f"GCounter({self.counts})"


class PNCounter:
    """A counter that goes both ways: two G-Counters, one per sign."""

    def __init__(self, pos=None, neg=None):
        self.pos = pos or GCounter()
        self.neg = neg or GCounter()

    def merge(self, other: "PNCounter") -> "PNCounter":
        return PNCounter(self.pos.merge(other.pos), self.neg.merge(other.neg))

    def value(self) -> int:
        return self.pos.value() - self.neg.value()

    def size(self) -> int:
        return self.pos.size() + self.neg.size()

    def __eq__(self, other):
        return isinstance(other, PNCounter) and self.pos == other.pos and self.neg == other.neg

    def __repr__(self):
        return f"PNCounter(+{self.pos.counts} -{self.neg.counts})"


class LWWRegister:
    """Last writer wins: the value with the greatest (timestamp, value)."""

    def __init__(self, value=None, timestamp=0):
        self.value = value
        self.timestamp = timestamp

    def _key(self):
        return (self.timestamp, repr(self.value))

    def merge(self, other: "LWWRegister") -> "LWWRegister":
        return LWWRegister(other.value, other.timestamp) if other._key() > self._key() else LWWRegister(self.value, self.timestamp)

    def size(self) -> int:
        return 1

    def __eq__(self, other):
        return isinstance(other, LWWRegister) and (self.value, self.timestamp) == (other.value, other.timestamp)

    def __repr__(self):
        return f"LWW({self.value!r}@{self.timestamp})"


class ORSet:
    """Observed-remove set: unique tags per add, tombstones per remove.

    A remove tombstones only the tags it has observed, so a concurrent add
    survives (add-wins) while an observed one dies (remove-wins).
    """

    def __init__(self, tags=None, tombstones=frozenset()):
        self.tags: dict = {k: set(v) for k, v in (tags or {}).items()}
        self.tombstones = set(tombstones)

    def merge(self, other: "ORSet") -> "ORSet":
        tags = {k: set(v) for k, v in self.tags.items()}
        for key, values in other.tags.items():
            tags.setdefault(key, set()).update(values)
        return ORSet(tags, self.tombstones | other.tombstones)

    def elements(self) -> set:
        return {e for e, ts in self.tags.items() if ts - self.tombstones}

    def size(self) -> int:
        return sum(len(v) for v in self.tags.values()) + len(self.tombstones)

    def __eq__(self, other):
        return (
            isinstance(other, ORSet)
            and {k: frozenset(v) for k, v in self.tags.items()} == {k: frozenset(v) for k, v in other.tags.items()}
            and self.tombstones == other.tombstones
        )

    def __repr__(self):
        return f"ORSet({ {k: sorted(v) for k, v in self.tags.items()} }, tombs={sorted(self.tombstones)})"


# --------------------------------------------------------------------------
# Replica: a state plus an outbox of deltas since the last send
# --------------------------------------------------------------------------

class Replica:
    def __init__(self, state):
        self.state = state
        self.outbox = None

    def apply(self, delta) -> None:
        """Apply a local operation's delta: update the state and the outbox."""
        self.state = self.state.merge(delta)
        self.outbox = delta if self.outbox is None else self.outbox.merge(delta)

    def receive(self, delta) -> None:
        self.state = self.state.merge(delta)

    def take_outbox(self):
        delta, self.outbox = self.outbox, None
        return delta


def broadcast_round(replicas: list[Replica], full_state: bool = False) -> int:
    """Every replica sends to every other, once. Returns traffic in components."""
    messages = []
    traffic = 0
    for replica in replicas:
        message = replica.state if full_state else replica.take_outbox()
        if message is not None:
            traffic += message.size() * (len(replicas) - 1)
        messages.append(message)
    for sender, message in enumerate(messages):
        if message is None:
            continue
        for receiver, replica in enumerate(replicas):
            if receiver != sender:
                replica.receive(message)
    return traffic


def join_all(values):
    result = None
    for value in values:
        result = value if result is None else result.merge(value)
    return result


# --------------------------------------------------------------------------
# Scripted workloads: concrete ops replayed identically on both systems
# --------------------------------------------------------------------------

def gc_ops(rng, count=40, replicas=4):
    return [("inc", rng.randrange(replicas), rng.randint(1, 5)) for _ in range(count)]


def pn_ops(rng, count=40, replicas=4):
    return [(rng.choice(("inc", "dec")), rng.randrange(replicas), rng.randint(1, 5)) for _ in range(count)]


def lww_ops(rng, count=20, replicas=4):
    return [("write", rng.randrange(replicas), rng.choice("abcdef"), i) for i in range(count)]


def orset_ops(rng, count=40, replicas=4):
    """Tags are (replica, seq); removes tombstone every tag known so far."""
    ops = []
    history: dict = {}
    seq = 0
    for _ in range(count):
        r = rng.randrange(replicas)
        if rng.random() < 0.6 or not any(history.values()):
            element = rng.choice("abc")
            tag = (r, seq)
            seq += 1
            history.setdefault(element, set()).add(tag)
            ops.append(("add", r, element, tag))
        else:
            element = rng.choice([e for e, ts in history.items() if ts])
            ops.append(("remove", r, frozenset(history[element])))
    return ops


def run_counter(ops, replicas=4):
    """Driver for G-Counter scripts.

    A delta for a G-Counter is the replica's *absolute* new count, not the
    increment: deltas join by max, so an increment-only delta would be
    swallowed by the previous larger one.
    """
    delta = [Replica(GCounter()) for _ in range(replicas)]
    full = [GCounter() for _ in range(replicas)]
    deltas = []
    running: dict = {}
    for kind, r, n in ops:
        running[r] = running.get(r, 0) + n
        d = GCounter({r: running[r]})
        deltas.append(d)
        delta[r].apply(d)
        full[r] = full[r].merge(d)
    return delta, full, deltas, GCounter


def run_pn(ops, replicas=4):
    delta = [Replica(PNCounter()) for _ in range(replicas)]
    full = [PNCounter() for _ in range(replicas)]
    deltas = []
    running_pos: dict = {}
    running_neg: dict = {}
    for kind, r, n in ops:
        if kind == "inc":
            running_pos[r] = running_pos.get(r, 0) + n
            d = PNCounter(GCounter({r: running_pos[r]}))
        else:
            running_neg[r] = running_neg.get(r, 0) + n
            d = PNCounter(neg=GCounter({r: running_neg[r]}))
        deltas.append(d)
        delta[r].apply(d)
        full[r] = full[r].merge(d)
    return delta, full, deltas, PNCounter


def run_lww(ops, replicas=4):
    delta = [Replica(LWWRegister()) for _ in range(replicas)]
    full = [LWWRegister() for _ in range(replicas)]
    deltas = []
    for kind, r, value, ts in ops:
        d = LWWRegister(value, ts)
        deltas.append(d)
        delta[r].apply(d)
        full[r] = full[r].merge(d)
    return delta, full, deltas, LWWRegister


def run_orset(ops, replicas=4):
    delta = [Replica(ORSet()) for _ in range(replicas)]
    full = [ORSet() for _ in range(replicas)]
    deltas = []
    for op in ops:
        if op[0] == "add":
            _, r, element, tag = op
            d = ORSet({element: {tag}})
        else:
            _, r, tags = op
            d = ORSet(tombstones=tags)
        deltas.append(d)
        delta[r].apply(d)
        full[r] = full[r].merge(d)
    return delta, full, deltas, ORSet


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    plan = [
        ("G-Counter", gc_ops(rng), run_counter),
        ("PN-Counter", pn_ops(rng), run_pn),
        ("LWW-Register", lww_ops(rng), run_lww),
        ("OR-Set", orset_ops(rng), run_orset),
    ]
    print(f"{'type':<14} {'delta/round after sync':>22} {'full/round':>10}")
    for name, ops, driver in plan:
        delta, full, deltas, _ = driver(ops)
        broadcast_round(delta)  # converge
        full_replicas = [Replica(state) for state in full]
        broadcast_round(full_replicas, full_state=True)  # converge
        # Anti-entropy keeps running: what does one more round cost?
        idle_delta = broadcast_round(delta)
        idle_full = broadcast_round(full_replicas, full_state=True)
        print(f"{name:<14} {idle_delta:>22} {idle_full:>10}")


if __name__ == "__main__":
    main()
