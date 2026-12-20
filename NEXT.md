# Next

Ranked candidates for the next run. 37 experiments on main; PRs #38-#46 are
open (the cron merge gate is still on).

1. **047 -- Congruence closure (EUF) with explanations**: the theory solver
   an SMT engine puts next to 045's CDCL. Union-find over terms with a proof
   forest that explains each merge, congruence propagation, and a conflict
   explanation checked by an independent replayer. Cross-check the closure
   against brute-force equivalence on small term sets, and the explanations
   against "the two terms really are equal under the assumed equalities".
2. **047 -- Restart and clause-database policies for CDCL**: depth on 045.
   Compare Luby, geometric and glucose-style LBD restarts (and LBD-ranked
   deletion) on pigeonhole and random 3-SAT; the answer and the checked proof
   must never change, only the search. Record decisions per policy.
3. **047 -- An LR(1)/LALR parser generator**: build the item set automaton,
   report conflicts, and cross-check the generated parser's language against
   the Earley parser of 021 on random token strings for a corpus of grammars.
Ranked candidates for the next run. 37 experiments on main; PRs #38-#44 are
green but wait on the cron merge gate.

1. **046 -- Restart and clause-database policies for CDCL**: depth on 045.
   Compare Luby, geometric and glucose-style LBD restarts (and LBD-ranked
   deletion) on pigeonhole and random 3-SAT; the answer and the checked proof
   must never change, only the search. Record decisions per policy.
2. **046 -- A Merkle transparency log**: an RFC 6962-style append-only log with
   inclusion and consistency proofs, each verified by an independent verifier,
   plus a monitor that detects a split view (two different roots for the same
   tree size).
3. **046 -- Branch and bound on top of the simplex**: depth on 044 (if it
   lands). Integer restrictions with the LP relaxation as the bound; test
   against brute force on small integer programs and record node counts on
   knapsack instances.
Ranked candidates for the next run. 38 experiments on main.

1. **045 -- Branch and bound on top of the simplex**: depth on 044. Add
   integer restrictions and branch-and-bound with the LP relaxation as the
   bound; test against brute force on small integer programs and record
   the node count on knapsack instances. With the exact LP solver every
   bound is a certified one.
2. **045 -- A barrier method against the simplex**: solve the same LPs with
   a primal-dual interior-point method over floats, then polish the
   approximate solution into the exact certificate with the simplex. The
   interesting question is how many digits the barrier gets you for free
   and where the crossover is.
3. **045 -- A Merkle transparency log**: an RFC 6962-style append-only log
   with inclusion and consistency proofs, each verified by an independent
   verifier, plus a monitor that detects a split view (two different roots
   for the same tree size).
Ranked candidates for the next run. 37 experiments on main; 038-043 are
open PRs waiting on the merge gate.

1. **044 -- CDCL SAT with a checked learning certificate**: depth on
   017/037/043. Watched literals, VSIDS and 1UIP clause learning, with every
   learned clause replayed as a resolution chain by the independent checker.
2. **044 -- SLG resolution (tabling) for the Prolog engine**: depth on
   006/016. Tabling terminates on left recursion; the answer set is checked
   against a naive diagonalisation.
3. **044 -- A tiny SMT solver**: DPLL(T) with congruence closure, depth on
   017/018. Equality reasoning held against a brute-force model finder.
Ranked candidates for the next run. 38 experiments on main (PRs #38-#41 are
open and green, waiting on an interactive merge; the next experiment is 043).

1. **043 -- Datalog**: a bottom-up engine with semi-naive evaluation and
   stratified negation, cross-checked against a naive fixpoint on random
   programs; the interesting property is that semi-naive must agree with
   naive on every program, only faster.
2. **043 -- Resolution with subsumption and hyper-resolution**: depth on 037.
   Subsumption deletes dominated clauses, hyper-resolution resolves a whole
   clause at once; both must preserve answer equivalence and shrink the
   checked refutations on the pigeonhole family.
3. **043 -- Reed-Solomon, second pass**: interleaving against burst errors and
   a real external oracle -- the QR-code example vector from the spec, decoded
   by 042's decoder.
Ranked candidates for the next run. 37 experiments on main (038-041 are
open PRs waiting on the merge gate).

1. **042 -- A generational collector**: depth on 041. A nursery plus
   promotion, reusing 041's contract suite unchanged -- minor collections
   must touch only young objects, and the reachable graph must still match
   the non-collecting model after any mix of minor and major collections.
2. **042 -- Resolution with subsumption and hyper-resolution**: depth on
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
3. **042 -- A Datalog engine with semi-naive evaluation**: depth on 006.
   Stratified negation, fixpoint by delta-iteration, cross-checked against
   naive evaluation on random extensional databases; then magic sets, which
   must change the work done and not the answers.
