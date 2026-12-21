# Next

Ranked candidates for the next run.

1. **057 -- Context modelling: PPM-lite vs order-0**: depth on 056. An
   order-1/order-2 arithmetic coder with escape/backoff (a small PPM) run
   against the order-0 model and the LZ coder on the same corpora. The
   question 056 leaves open: how much of zlib's edge over plain arithmetic
   is context, and how much is LZ? Cross-check every stream by round trip
   and pin code lengths to the exact probability under the model.
2. **057 -- BWT as a compressor front-end**: suffix array, Burrows-Wheeler
   transform, move-to-front, then Huffman -- the bz2 pipeline, built from
   scratch and compared with bz2 on 056's corpora. The inverse transform
   is exhaustively checkable on all small strings (every string up to
   length ~12 over a 2-letter alphabet), and the suffix array against a
   naive sorted-suffix oracle.
3. **057 -- HMM inference: Viterbi vs forward-backward**: the same
   "two engines, one answer" shape as 048/051. Scaled and log-space
   forward-backward against exact enumeration of all state paths on small
   models; Viterbi's best path re-scored by summing over paths; numeric
   stability compared between the two formulations as sequence length
   grows.
