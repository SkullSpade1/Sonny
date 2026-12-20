# Next

Ranked candidates for the next run. 37 experiments on main.

1. **038 -- Raft snapshots and membership change**: depth on 034. Log
   compaction with `InstallSnapshot`, and single-server membership changes
   with the joint-consensus safety argument encoded as tests (a server
   removed mid-election must not commit; a snapshot must carry the
   committed index so a lagging follower catches up).
2. **038 -- A free list for the B-tree**: depth on 035. Reuse pages freed
   by merges and released by splits instead of growing the file forever;
   test the allocator against the page count under random workloads, and
   assert the file does not grow when the key set is stable.
3. **038 -- Resolution with subsumption and hyper-resolution**: depth on
   037. Subsumption deletes dominated clauses, hyper-resolution resolves a
   whole clause at once; both must preserve answer equivalence and shrink
   the checked refutations on the pigeonhole family.
