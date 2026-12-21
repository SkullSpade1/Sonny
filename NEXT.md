# Next

Ranked candidates for the next run.

1. **061 -- Max-flow with certificates**: Dinic's algorithm on a small
   graph library; every answer carries a flow (capacity and conservation
   checked edge by edge) and a cut whose capacity equals the flow value,
   so optimality is certified rather than trusted. Cross-check the value
   against brute-force min-cut enumeration on small random graphs, and
   unit-capacity max-flow against bipartite matching via augmenting
   paths.
2. **061 -- Relational domains**: intervals cannot see that `x - y == 0`
   after `x = y`. Implement an octagon-style difference-bound domain on
   060's language and hold it to the same concrete oracle; measure where
   it proves asserts that intervals cannot.
3. **061 -- Aho-Corasick**: multi-pattern matching with failure and
   output links; cross-check every match set against naive search on
   random patterns and texts, and pin the automaton's invariants (the
   failure link is the longest proper suffix that is a prefix, output
   links skip nodes with no output).
