# 041 -- Garbage collection: mark-sweep vs. copying

Two collectors, one object model, one contract.

The heap is a graph of objects; a *root* is a named handle the program can
always reach, and everything else survives only if it is reachable from a
root through fields. The mutator only ever holds handles the heap gave it --
a handle to a collected object is a use-after-free, and this heap says so
loudly instead of corrupting memory quietly.

| Collector | Policy | Handles | Cost of a collection | Space |
|---|---|---|---|---|
| `MarkSweep` | trace, sweep to a free list, reuse addresses | never move | proportional to the **heap** | the high-water mark, forever |
| `Copying` | Cheney semispace: copy live objects, forward pointers | redirected by `resolve()` | proportional to the **live set** | half the address space is idle |

Both keep `space`: a dict of address -> object holding every live object.
Only the address policy differs -- mark-sweep reuses integer addresses off a
free list, copying hands out `(generation, index)` addresses in a fresh
semispace each collection.

## Run

```
python3 main.py                               # churn a heap, print what each collector paid
python3 -m unittest discover -v                # the contract suite
```

## What the tests establish

Correctness is a property, not an example. A reference model -- a plain dict
graph that never collects -- is driven by the same random mutator as the
heap (allocation pointing into the live graph, field mutation and deletion,
roots installed and dropped, collections interleaved). After every
collection the heap must match the model exactly:

- same reachable uids, and for each, the same fields;
- no unreachable object survives (tightness), no live object is duplicated;
- the reported stats describe what actually happened (`visited` == live set,
  `freed` == objects lost since the last collection).

On top of the differential driver, the contract suite covers the classic
obligations: a cyclic garbage island is freed (reference counting can't),
a 5000-object chain is collected without recursion, identity and edges
survive repeated moving collections, collecting twice is idempotent,
garbage can be resurrected by a handle *before* it is collected, and
use-after-free raises.

Policy-specific: mark-sweep reuses addresses (the high-water mark does not
grow when the key set is stable) and its sweep scans the whole heap;
copying always compacts, and its collection touches only the live set.

## What went wrong (the interesting part)

Three real bugs, each found by a different mechanism:

1. **Double-copying on a cycle** (the cycle test hung). `forward()` resolved
   the reference *before* checking the forwarding pointer, so a reference to
   an already-copied object resolved to its copy, which was then copied
   again -- forever. Inside the heap every reference is current-generation,
   so `forward()` must test the raw object. The test caught it by not
   terminating, which is the honest failure mode of an infinite copy loop.
2. **The allocation pointer restarted at 0** after a collection, handing out
   addresses that the copied objects already owned -- a live object was
   silently overwritten and a root dangled. Found by the *demo*, not the
   suite. The fix is to continue allocation after the copied region.
3. **`check_integrity` was too weak**: it asserted that a pointer's address
   was present in the heap, not that the object stored there *is* the object
   the pointer names. With the aliasing bug above, the address existed and
   the check passed. Identity, not membership.

Lesson worth keeping: bug 2 survived the random driver because the model
comparison only notices aliasing when the clobbered object is still
reachable at the next checkpoint -- so the regression test is now
deterministic: collect, allocate, and assert the live set grew instead of
changing. A test that can't fail is worthless, so it was verified to fail
against the buggy version.
