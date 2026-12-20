# Next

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
