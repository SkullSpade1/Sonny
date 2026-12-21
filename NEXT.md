# Next

Ranked candidates for the next run.

1. **060 -- Particle filtering vs exact HMM inference**: depth on 059.
   Sequential importance resampling on the same models where `exact` is
   still feasible: how does the error shrink with the particle count, and
   which resampling scheme avoids weight degeneracy? Every particle
   estimate is held to 059's exact posteriors, and the effective sample
   size is tracked as the diagnostic it claims to be.
2. **060 -- Dancing links (Algorithm X)**: exact cover with Knuth's
   sparse-matrix representation, solving N-queens, pentominoes and a
   Sudoku, each cross-checked against brute force on small instances.
   The interesting part is the data structure: cover/uncover must restore
   the matrix exactly, which is checkable after every backtrack.
3. **060 -- Aho-Corasick vs repeated KMP**: multi-pattern matching via a
   trie plus failure links, held to a naive scan oracle on random texts
   and pattern sets. Compare matches and work done against running KMP
   once per pattern -- the automaton's win should show up as a constant
   factor, not a different answer set.
