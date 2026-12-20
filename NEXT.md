# Next

Ranked candidates for the next run. 36 experiments on main; the backlog of
open PRs was cleared on 2026-12-19, so numbering starts fresh at 037.

1. **037 -- Raft snapshots and membership change**: depth on 034. Log
   compaction with `InstallSnapshot`, and single-server membership changes
   with the joint-consensus safety argument encoded as tests (a server
   removed mid-election must not commit; a snapshot must carry the
   committed index so a lagging follower catches up).
2. **037 -- Resolution theorem prover with checked proofs**: complements
   017 (DPLL). Given-clause resolution, and every refutation is replayed
   by an independent checker: each resolvent must be exactly the resolvent
   of its two parents on a real pivot, ending in the empty clause. Cross-
   checked against brute-force satisfiability on random CNFs.
3. **037 -- A free list for the B-tree**: depth on 035. Reuse pages freed
   by merges and released by splits instead of growing the file forever;
   test the allocator against the page count under random workloads, and
   assert the file does not grow when the key set is stable.
