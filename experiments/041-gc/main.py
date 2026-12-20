"""Two garbage collectors behind one heap interface.

The heap is a graph of objects. A *root* is a named handle the program
can always reach; every other object survives only if it is reachable
from a root through fields. Handles the mutator holds are the program's
pointers -- a handle to an object that no longer exists is a
use-after-free, and the heap is expected to say so loudly.

Two collectors, one object model:

  * MarkSweep -- trace from the roots, sweep everything unmarked onto a
    free list, and reuse those addresses. Non-moving: handles never
    change; the cost of a collection is proportional to the size of the
    heap (mark visits the live set, sweep scans everything).
  * Copying -- Cheney's semispace algorithm: copy the live objects into
    to-space, updating every reference through forwarding pointers, then
    drop the whole from-space at once. Moving: a stale handle is
    redirected by resolve(); the cost is proportional to the live set,
    but half the address space is always idle.

Correctness here is a property, not an example. A reference model -- a
plain dict graph that never collects -- is driven by the same random
mutator as each collector. After every collection the collector's live
graph must be exactly the model's *reachable* graph: same uids, same
fields, no dangling references, and no unreachable object left behind.
"""

from __future__ import annotations


class UseAfterFree(Exception):
    """The mutator touched an object that is no longer live."""


class Stats:
    """What one collection cost.

    visited -- objects traced (the live set, for both collectors)
    scanned -- objects looked at during the collection; this is where the
               two policies differ: mark-sweep sweeps the whole heap,
               copying only ever touches what it copies
    freed   -- objects reclaimed
    """

    __slots__ = ("visited", "scanned", "freed")

    def __init__(self, visited, scanned, freed):
        self.visited = visited
        self.scanned = scanned
        self.freed = freed

    def __repr__(self):
        return (f"Stats(visited={self.visited}, scanned={self.scanned}, "
                f"freed={self.freed})")


class Obj:
    """One heap object: a uid, fields pointing at other objects, an address.

    `forwarded` is the copying collector's forwarding pointer: after a
    collection, the old object becomes a stub that redirects to its new
    copy. Mark-sweep never sets it.
    """

    __slots__ = ("uid", "fields", "addr", "forwarded")

    def __init__(self, uid, addr=None):
        self.uid = uid
        self.fields = {}
        self.addr = addr
        self.forwarded = None

    def __repr__(self):
        return f"Obj({self.uid!r}@{self.addr})"


class Heap:
    """The shared mutator surface. Subclasses decide how memory is managed.

    Both collectors keep `space`: a dict of address -> Obj holding every
    live object. The address *policy* is what differs -- mark-sweep reuses
    integer addresses through a free list, copying hands out fresh
    (generation, index) addresses in a new semispace every collection.
    """

    def __init__(self):
        self.roots = {}
        self.space = {}
        self.collections = 0
        self.allocations = 0

    # -- mutator interface ------------------------------------------------

    def alloc(self, uid, fields=None):
        raise NotImplementedError

    def set_field(self, obj, name, value):
        obj = self.resolve(obj)
        value = self.resolve(value)
        self._check_live(obj)
        self._check_live(value)
        obj.fields[name] = value

    def clear_field(self, obj, name):
        obj = self.resolve(obj)
        self._check_live(obj)
        del obj.fields[name]

    def root(self, name, obj):
        obj = self.resolve(obj)
        self._check_live(obj)
        self.roots[name] = obj

    def unroot(self, name):
        del self.roots[name]

    def collect(self):
        raise NotImplementedError

    # -- handle resolution ------------------------------------------------

    def resolve(self, obj):
        """Follow forwarding pointers to the object's current location."""
        return obj

    # -- queries -----------------------------------------------------------

    def live_objects(self):
        return list(self.space.values())

    def live_count(self):
        return len(self.space)

    def reachable(self):
        """The uids reachable from the roots, following fields."""
        seen = set()
        stack = [self.resolve(o) for o in self.roots.values()]
        while stack:
            o = stack.pop()
            if o.uid in seen:
                continue
            seen.add(o.uid)
            stack.extend(self.resolve(v) for v in o.fields.values())
        return seen

    def fields_of(self, uid):
        for o in self.space.values():
            if o.uid == uid:
                return {k: v.uid for k, v in o.fields.items()}
        raise KeyError(uid)

    # -- debugging ---------------------------------------------------------

    def _check_live(self, obj):
        obj = self.resolve(obj)
        if self.space.get(obj.addr) is not obj:
            raise UseAfterFree(f"object {obj.uid!r} is not live")

    def is_live(self, obj):
        try:
            self._check_live(obj)
        except UseAfterFree:
            return False
        return True

    def check_integrity(self):
        """Every pointer the heap contains points at a live object.

        Identity, not address membership: an address being present is
        not enough -- the object stored there must be *the* object the
        pointer names, or the allocator has handed out an occupied
        address and the pointer silently aliases someone else's memory.
        """
        for name, o in self.roots.items():
            assert self.space.get(o.addr) is o, f"root {name!r} dangles at {o}"
        for o in self.space.values():
            for name, v in o.fields.items():
                assert self.space.get(v.addr) is v, f"{o}.{name} dangles at {v}"


class MarkSweep(Heap):
    """Non-moving collector: mark the live set, sweep the rest to a free list."""

    def __init__(self):
        super().__init__()
        self.free = []
        self.next_addr = 0        # high-water mark; addresses are reused, never shrunk

    def _take_addr(self):
        if self.free:
            return self.free.pop()
        addr = self.next_addr
        self.next_addr += 1
        return addr

    def alloc(self, uid, fields=None):
        for v in (fields or {}).values():
            self._check_live(v)
        addr = self._take_addr()
        o = Obj(uid, addr)
        o.fields.update(fields or {})
        self.space[addr] = o
        self.allocations += 1
        return o

    def collect(self):
        marked = set()
        stack = list(self.roots.values())
        while stack:
            o = stack.pop()
            if o.addr in marked:
                continue
            marked.add(o.addr)
            stack.extend(o.fields.values())

        scanned = len(self.space)
        freed = 0
        for addr in list(self.space):
            if addr not in marked:
                del self.space[addr]
                self.free.append(addr)
                freed += 1
        self.collections += 1
        return Stats(visited=len(marked), scanned=scanned, freed=freed)

    def check_integrity(self):
        super().check_integrity()
        # The allocator's books must balance: every address ever handed
        # out is either occupied or on the free list -- never both, never
        # lost. Reusing an address that is still occupied is the classic
        # allocator bug, and this is the invariant that catches it.
        assert not (set(self.space) & set(self.free))
        assert set(self.space) | set(self.free) == set(range(self.next_addr))
        assert len(self.free) == len(set(self.free))
        for addr, o in self.space.items():
            assert o.addr == addr


class Copying(Heap):
    """Moving collector: Cheney's semispace copy, addresses are (gen, index)."""

    def __init__(self):
        super().__init__()
        self.gen = 0
        self.next_index = 0

    def alloc(self, uid, fields=None):
        for v in (fields or {}).values():
            self._check_live(v)
        o = Obj(uid, (self.gen, self.next_index))
        self.next_index += 1
        o.fields.update(fields or {})
        self.space[o.addr] = o
        self.allocations += 1
        return o

    def resolve(self, obj):
        # Follow the chain of forwarding pointers (an object can be
        # forwarded once per collection it survives).
        while obj.forwarded is not None:
            obj = obj.forwarded
        return obj

    def collect(self):
        new_gen = self.gen + 1
        to_space = {}
        queue = []

        def forward(o):
            # References inside the heap are always current-generation
            # (roots and fields are updated as objects move), so the raw
            # object is the one to test: resolving first would turn an
            # already-copied object into its copy and copy it again --
            # an infinite loop on any cycle.
            if o.forwarded is not None:
                return o.forwarded
            n = Obj(o.uid, (new_gen, len(queue)))
            n.fields = dict(o.fields)
            o.forwarded = n
            to_space[n.addr] = n
            queue.append(n)
            return n

        for name, o in self.roots.items():
            self.roots[name] = forward(o)
        i = 0
        while i < len(queue):
            o = queue[i]
            i += 1
            for name, v in o.fields.items():
                o.fields[name] = forward(v)

        copied = len(queue)
        old = len(self.space)
        self.gen = new_gen
        # The allocation pointer continues after the copied region -- the
        # copied objects own (new_gen, 0..copied-1); handing those
        # addresses out again would overwrite live objects.
        self.next_index = copied
        self.space = to_space          # from-space is dropped wholesale
        self.collections += 1
        return Stats(visited=copied, scanned=copied, freed=old - copied)

    def check_integrity(self):
        super().check_integrity()
        for o in self.space.values():
            assert o.forwarded is None, f"live object {o} is forwarded"


# -- demo -------------------------------------------------------------------

def _demo():
    """Churn a heap, then show what each collector paid."""
    import random

    for cls in (MarkSweep, Copying):
        rng = random.Random(7)
        h = cls()
        keep = []
        for step in range(2000):
            if keep and rng.random() < 0.3:
                # Most of the heap becomes garbage; a few objects stay rooted.
                del keep[rng.randrange(len(keep))]
            else:
                fields = {}
                if keep:
                    fields["next"] = keep[rng.randrange(len(keep))]
                keep.append(h.alloc(f"o{h.allocations}", fields))
            if step % 200 == 199:
                for name in list(h.roots):
                    h.unroot(name)
                for i, o in enumerate(keep[-5:]):
                    h.root(f"r{i}", o)
                s = h.collect()
                h.check_integrity()
                # Handles to collected objects are dangling -- a real
                # mutator drops them, and a moving collector updates the
                # survivors' pointers, so the demo does both.
                keep = [h.resolve(o) for o in keep if h.is_live(o)]
                print(f"{cls.__name__:9s} step {step:4d}: {s} "
                      f"live={h.live_count()}")
        if isinstance(h, MarkSweep):
            print(f"{cls.__name__:9s} high-water addresses: {h.next_addr}, "
                  f"free list: {len(h.free)}")
        else:
            print(f"{cls.__name__:9s} generations: {h.gen}, "
                  f"space: {h.live_count()}")


if __name__ == "__main__":
    _demo()
