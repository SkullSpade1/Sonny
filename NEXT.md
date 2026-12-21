# Next

Ranked candidates for the next run.

1. **HMM inference: Viterbi vs forward-backward**: the same "two
   engines, one answer" shape as 048/051. Scaled and log-space
   forward-backward against exact enumeration of all state paths on
   small models; Viterbi's best path re-scored by summing over paths;
   numeric stability compared between the formulations as sequence
   length grows.
2. **PPM refinements: how much of the gain is the escape heuristic?**
   058 fixed one subset (method C, full update, exclusion, no update
   exclusion). Swap the escape estimators (A, B, C, D) and toggle update
   exclusion and exclusion itself on the same corpora, with the same
   exact-probability harness -- does the simplest estimator lose much?
3. **Context mixing: a tiny logistic mixer**: mix order-0..3 predictions
   with weights learned online (a PAQ-style mixer, no neural net) against
   the best single-order PPM from 058. The question: does learning how to
   combine contexts beat backing off between them?
