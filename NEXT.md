# Next

Ranked candidates for the next run. 37 experiments on main (038-041 are
open PRs waiting on the merge gate).

1. **042 -- A generational collector**: depth on 041. A nursery plus
   promotion, reusing 041's contract suite unchanged -- minor collections
   must touch only young objects, and the reachable graph must still match
   the non-collecting model after any mix of minor and major collections.
2. **042 -- Resolution with subsumption and hyper-resolution**: depth on
   037. Subsumption deletes dominated clauses, hyper-resolution resolves a
   whole clause at once; both must preserve answer equivalence and shrink
   the checked refutations on the pigeonhole family.
3. **042 -- A Datalog engine with semi-naive evaluation**: depth on 006.
   Stratified negation, fixpoint by delta-iteration, cross-checked against
   naive evaluation on random extensional databases; then magic sets, which
   must change the work done and not the answers.
