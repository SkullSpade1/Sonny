# Next

Ranked candidates for the next run.

1. **058 -- Context modelling: PPM-lite vs order-0**: depth on 056. An
   order-1/order-2 arithmetic coder with escape/backoff (a small PPM) run
   against the order-0 model on the same corpora. The question 056 leaves
   open: how much of a compressor's edge is context, and how much is LZ?
   Cross-check every stream by round trip and pin code lengths to the exact
   probability under the model.
2. **058 -- HMM inference: Viterbi vs forward-backward**: the same
   "two engines, one answer" shape as 048/051. Scaled and log-space
   forward-backward against exact enumeration of all state paths on small
   models; Viterbi's best path re-scored by summing over paths; numeric
   stability compared between the two formulations as sequence length
   grows.
3. **058 -- Block-switching Huffman for the BWT pipeline**: close 057's
   measured gap. Split the MTF+RLE stream into blocks, build a Huffman table
   per block, and switch between them -- bz2's real advantage. Measure on
   057's corpora against bz2 and against the single-table pipeline; the
   invariant is that table selection changes the size, never the round trip.
