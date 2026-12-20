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
