# Next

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
