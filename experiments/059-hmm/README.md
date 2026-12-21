# 059 -- HMM inference: Viterbi, forward-backward, and an exact oracle

Three answers to the same hidden-Markov questions, held to each other.

- **viterbi** -- max-product dynamic programming in log space: the single
  best state path and its joint log-probability `log P(path, obs)`.
- **forward-backward** -- sum-product in scaled space: the observation
  likelihood `log P(obs)`, the per-position posteriors `gamma`, and the
  pairwise posteriors `xi` (the quantities EM needs).
- **exact** -- brute-force enumeration of every path in `Fraction`
  arithmetic: the oracle, feasible only for tiny models.
- plus **forward_log** (log-sum-exp) and **forward_naive** (plain
  products), so the stability claim is measured rather than asserted --
  and **baum_welch**, EM driven by the posteriors.

```
4000 observations, each emitted with probability 1/1000
  naive product      0.0
  scaled loglik      -27631.0211
  log-space loglik   -27631.0211
  4000 * log(1/1000) -27631.0211

Baum-Welch, 200 sampled observations, loglik per iteration
  -138.75 -134.95 -134.78 -134.55 -134.25 -133.86 -133.38 -132.82 -132.23
```

What the tests hold it to (22 tests, 40 random rational models):

- **Viterbi = oracle.** The score equals `log` of the best path's exact
  probability, and the returned path re-scored by hand has exactly that
  value -- so a tie can pick a different path but never a wrong one.
- **forward = oracle.** Scaled and log-space forward both equal
  `log P(obs)` from enumeration, and each scaling factor `c_t` equals the
  exact conditional `P(obs_0..t) / P(obs_0..t-1)`.
- **posteriors = oracle.** Every `gamma[t][i]` and `xi[t][i][j]` matches
  the exact path-mass ratio to 1e-9; rows sum to 1 and `xi`'s marginals
  reproduce `gamma`.
- **stability.** At 4000 observations the naive product underflows to
  exactly 0.0 while both scaled formulations agree to 1e-9 with the true
  value -- per-step rescaling is not cosmetic.
- **EM.** Baum-Welch never decreases the likelihood (11 logliks, each
  >= the last) and keeps every row stochastic.

The Viterbi path and the per-step posterior argmax are different answers
to different questions: the joint best path vs. each marginal's best
state. On 500 random small models they disagree 268 times (53.6%) -- the
path that maximises the product is usually not the path built from the
per-step winners. The demo prints one witness where the Viterbi path is
strictly more probable than the argmax path.

## Run it

```sh
python3 main.py                  # the demo
python3 -m unittest discover -v  # the tests
```
