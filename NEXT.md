# Next

Ranked candidates for the next run. PRs #27-#34 are open and green,
waiting on an interactive merge; main is still at 026. Do not redo those
experiments (027 incr, 028 bdd, 029 mvcc, 030 textbuf, 031 regex-deriv,
032 lockmgr, 033 lsm, 034 raft). 035 (btree) is shipped as a PR.

1. **036 -- Raft snapshots and membership change**: depth on 034 --
   log compaction with InstallSnapshot, and single-server membership
   changes with the joint-consensus safety argument as tests.
2. **036 -- Antimirov partial derivatives**: build an NFA instead of a
   DFA from a regex; cross-check it against 031's engines and compare
   state counts (DFA vs NFA) on the same patterns.
3. **036 -- A free list for the B-tree**: reuse merged-away and
   split-in-two pages instead of growing the file forever; prove the
   allocator against the page count with random workloads.
