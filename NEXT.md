# Next

Ranked candidates for the next run.

1. **054 -- Well-founded semantics for tabling**: add negation to 053. A
   negative subgoal is delayed until its table is complete, and answers are
   pruned/completed so that `p :- not p` comes out *undefined* instead of
   looping. Independent oracle: the alternating fixpoint over the ground
   program (no shared code with the tabled engine), and the WFS must agree
   with the perfect model on stratified programs.
2. **054 -- Answer subsumption**: table over a lattice instead of a set --
   keep only the shortest path (min) or a boolean reachability per call --
   so a table stores one answer where 053 stores many. Contract: the query's
   answers are unchanged for the subsumed query, and the table sizes drop;
   measure stored answers per table.
3. **054 -- SLG with suspensions**: replace 053's full re-solves with
   suspended consumers resumed when answers arrive, and count resolution
   steps on the grammar benchmark to show the work drop (same answers,
   fewer steps).
