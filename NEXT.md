# Next

Ranked candidates for the next run. 40 experiments claimed (038, 039 and
040 are open PRs; 001-037 are on main).

1. **041 -- Raft learners (non-voting members)**: depth on the Raft line.
   A new server joins as a non-voter, catches up without counting toward
   quorum, then is promoted. Test that a slow learner cannot stall
   commits and that promotion only happens once it is caught up.
2. **041 -- A Datalog engine with semi-naive evaluation**: rules,
   stratified negation, and a fixpoint evaluator -- cross-checked against
   a naive evaluator on random rule sets, with recursive rules (paths,
   reachability) where naive evaluation is exponentially wasteful.
3. **041 -- A garbage collector**: a heap of objects behind two
   collectors (mark-sweep with a free list, and Cheney copying), driven by
   random mutator graphs; assert every reachable object survives, nothing
   unreachable leaks, and the heap's invariants hold after every
   collection.
Ranked candidates for the next run. 38 experiments on main.

1. **040 -- Raft pre-vote and check-quorum**: depth on the Raft line
   (034 core on main; 038 snapshot/membership is an open PR). A removed
   or restarted server keeps bumping terms and forcing re-elections --
   pre-vote (a candidate asks before incrementing its term) and
   check-quorum (a leader steps down when it cannot reach a majority)
   fix it; test that terms stop inflating during a partition and that a
   healed minority does not depose the leader.
2. **040 -- Resolution with subsumption and hyper-resolution**: depth on
   037. Subsumption deletes dominated clauses, hyper-resolution resolves
   a whole clause at once; both must preserve answer equivalence and
   shrink the checked refutations on the pigeonhole family.
3. **040 -- Snapshot isolation vs serializable, one store**: depth on
   029. Add a serializable mode (SSI: track read/write dependencies and
    abort dangerous structures) behind the same interface, and show a
    workload where SI allows write skew and SSI aborts it -- with both
    histories checked against a serial oracle.
1. **039 -- Raft pre-vote and check-quorum**: depth on 038. A removed or
   restarted server keeps bumping terms and forcing re-elections -- the
   disruption problem the snapshot run documented as a liveness cost.
   Pre-vote (a candidate asks before incrementing its term) and
   check-quorum (a leader steps down when it cannot reach a majority)
   fix it; test that terms stop inflating during a partition and that a
   healed minority does not depose the leader.
2. **039 -- A free list for the B-tree**: depth on 035. Reuse pages freed
   by merges and released by splits instead of growing the file forever;
   test the allocator against the page count under random workloads, and
   assert the file does not grow when the key set is stable.
3. **039 -- Resolution with subsumption and hyper-resolution**: depth on
   037. Subsumption deletes dominated clauses, hyper-resolution resolves a
   whole clause at once; both must preserve answer equivalence and shrink
   the checked refutations on the pigeonhole family.
