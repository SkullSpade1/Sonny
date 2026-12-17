"""State-based CRDTs: replicated values whose merge is a lattice join.

Each type here is a CvRDT (convergent replicated data type): replicas hold
whole states, exchange them whenever they like, and merge with a binary
operation that must satisfy the three join laws:

    commutative   a + b == b + a
    associative   (a + b) + c == a + (b + c)
    idempotent    a + a == a

Those laws are exactly what makes gossip order-insensitive.  Messages may
be reordered, duplicated or delayed arbitrarily; every replica that has
seen the same set of updates ends in the same state.  Merge is a *join*
(least upper bound) in an information order, so merging never forgets an
update either side had.

These are toy implementations -- no compaction, no compression, no
deltas -- but the states and merge functions are the real shapes.
"""


class GCounter:
    """Grow-only counter: one slot per replica; merge takes the max slotwise."""

    def __init__(self, counts=None):
        self.counts = dict(counts or {})

    def increment(self, replica, n=1):
        if n < 0:
            raise ValueError("a G-Counter only grows")
        new = dict(self.counts)
        new[replica] = new.get(replica, 0) + n
        return GCounter(new)

    def value(self):
        return sum(self.counts.values())

    def merge(self, other):
        keys = self.counts.keys() | other.counts.keys()
        return GCounter({k: max(self.counts.get(k, 0), other.counts.get(k, 0))
                         for k in keys})

    def __eq__(self, other):
        return isinstance(other, GCounter) and self.counts == other.counts

    def __repr__(self):
        return f"GCounter({self.counts!r})"

    __hash__ = None  # mutable-ish value semantics: not hashable


class PNCounter:
    """A counter that can also go down: two G-Counters, one per sign."""

    def __init__(self, pos=None, neg=None):
        self.pos = pos if pos is not None else GCounter()
        self.neg = neg if neg is not None else GCounter()

    def increment(self, replica, n=1):
        if n >= 0:
            return PNCounter(self.pos.increment(replica, n), self.neg)
        return PNCounter(self.pos, self.neg.increment(replica, -n))

    def value(self):
        return self.pos.value() - self.neg.value()

    def merge(self, other):
        return PNCounter(self.pos.merge(other.pos), self.neg.merge(other.neg))

    def __eq__(self, other):
        return (isinstance(other, PNCounter)
                and self.pos == other.pos and self.neg == other.neg)

    def __repr__(self):
        return f"PNCounter(+{self.pos.value()}, -{self.neg.value()})"

    __hash__ = None


class LWWRegister:
    """Last-writer-wins register: the write with the largest stamp survives.

    A stamp is a ``(timestamp, replica)`` pair.  The replica name breaks ties
    so merge stays total and deterministic even when two writes share a
    timestamp.  Well-formed use requires one actor per replica name and
    never reusing a stamp for two different values -- merge then simply
    keeps the maximum.
    """

    def __init__(self, value=None, timestamp=0, replica=""):
        self.value = value
        self.timestamp = timestamp
        self.replica = replica

    @property
    def stamp(self):
        return (self.timestamp, self.replica)

    def assign(self, value, timestamp, replica):
        if (timestamp, replica) < self.stamp:
            return self  # a stale write: ignore it
        return LWWRegister(value, timestamp, replica)

    def merge(self, other):
        if self.stamp >= other.stamp:
            return self
        return other

    def __eq__(self, other):
        return (isinstance(other, LWWRegister)
                and self.stamp == other.stamp and self.value == other.value)

    def __repr__(self):
        return f"LWWRegister({self.value!r}, ts={self.timestamp}, by={self.replica!r})"

    __hash__ = None


class ORSet:
    """Observed-remove set: add-wins for concurrent adds, remove-wins for observed ones.

    Every add attaches a globally unique tag.  A remove tombstones exactly
    the tags the removing replica had *observed* for that element.  An
    element is present iff some tag for it is not tombstoned.

    This is what gives OR-Sets their semantics:
      - a remove concurrent with an add does not remove the new tag -> add wins;
      - a remove that saw the add tombstones it -> remove wins.

    Tombstones never shrink (that is the price of convergence without
    coordination).
    """

    def __init__(self, adds=None, removed=frozenset()):
        self.adds = {e: frozenset(ts) for e, ts in (adds or {}).items() if ts}
        self.removed = frozenset(removed)

    def add(self, elem, tag):
        new = dict(self.adds)
        new[elem] = new.get(elem, frozenset()) | {tag}
        return ORSet(new, self.removed)

    def remove(self, elem):
        return ORSet(self.adds, self.removed | self.adds.get(elem, frozenset()))

    def contains(self, elem):
        return bool(self.adds.get(elem, frozenset()) - self.removed)

    def elements(self):
        return frozenset(e for e in self.adds if self.contains(e))

    def merge(self, other):
        adds = {}
        for e in self.adds.keys() | other.adds.keys():
            adds[e] = self.adds.get(e, frozenset()) | other.adds.get(e, frozenset())
        return ORSet(adds, self.removed | other.removed)

    def __eq__(self, other):
        return (isinstance(other, ORSet)
                and self.adds == other.adds and self.removed == other.removed)

    def __repr__(self):
        return f"ORSet({sorted(self.elements())!r})"

    __hash__ = None


def converge(states, rng, max_rounds=100):
    """Run anti-entropy over a list of CRDT states until nothing changes.

    Each round, every ordered pair pulls once, in random order.  Returns the
    number of rounds used (0 if already converged).  Raises if the states do
    not converge -- which for a real join-semilattice can only mean a bug.

    The list is updated in place; the caller sees the converged states.
    """
    for rounds in range(max_rounds):
        changed = False
        pairs = [(i, j) for i in range(len(states))
                 for j in range(len(states)) if i != j]
        rng.shuffle(pairs)
        for i, j in pairs:
            merged = states[i].merge(states[j])
            if merged != states[i]:
                states[i] = merged
                changed = True
        if not changed:
            return rounds
    raise RuntimeError("states did not converge")


if __name__ == "__main__":
    import random

    rng = random.Random(19)
    names = ["alice", "bob", "carol"]
    sets = [ORSet() for _ in names]
    seq = {name: 0 for name in names}

    for step in range(12):
        who = rng.randrange(len(names))
        if rng.random() < 0.7 or not sets[who].elements():
            elem = rng.choice("xyz")
            seq[names[who]] += 1
            sets[who] = sets[who].add(elem, (names[who], seq[names[who]]))
            print(f"{names[who]:>5} adds     {elem}")
        else:
            elem = rng.choice(sorted(sets[who].elements()))
            sets[who] = sets[who].remove(elem)
            print(f"{names[who]:>5} removes  {elem}")
        if rng.random() < 0.5:
            i, j = rng.sample(range(len(names)), 2)
            sets[i] = sets[i].merge(sets[j])
            print(f"      -- {names[j]} gossips to {names[i]}")

    rounds = converge(sets, rng)
    print(f"\nconverged after {rounds} more anti-entropy rounds")
    print("every replica:", sorted(sets[0].elements()))
    assert all(s == sets[0] for s in sets)
