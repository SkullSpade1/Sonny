"""059 -- HMM inference: Viterbi, forward-backward, and exact enumeration.

Three ways to ask the same questions of a hidden Markov model:

- ``viterbi``: max-product dynamic programming in log space -- the single
  best state path and its score.
- ``forward_backward``: sum-product in scaled space -- the observation
  likelihood, the per-position posteriors ``gamma``, and the pairwise
  posteriors ``xi``.
- ``exact``: brute-force enumeration of every path with ``Fraction``
  arithmetic -- the oracle, feasible only for tiny models.

The tests hold the dynamic programs to the oracle on random rational
models: the Viterbi score equals the best path's exact probability, the
forward likelihood equals the sum over all paths, and every posterior is
the exact path-mass ratio. The same code is then pushed to lengths where
the naive product underflows, to show what the scaled and log-space
formulations buy.
"""

import itertools
import math
import random
from fractions import Fraction


# ---------------------------------------------------------------------------
# the model
# ---------------------------------------------------------------------------


class HMM:
    """A discrete hidden Markov model.

    States are ``0 .. n_states-1``; observations are column indices into the
    emission rows (any symbol can be mapped to one by the caller).
    ``init[i]`` is P(state_0 = i), ``trans[i][j]`` is P(state_{t+1} = j |
    state_t = i) and ``emit[i][o]`` is P(observation o | state i). Entries may
    be ``Fraction`` or ``float``; the algorithms convert to float internally.
    """

    def __init__(self, init, trans, emit):
        self.init = list(init)
        self.trans = [list(row) for row in trans]
        self.emit = [list(row) for row in emit]
        self.n_states = len(self.init)
        self.n_symbols = len(self.emit[0]) if self.emit else 0
        self._check()

    def _check(self):
        n = self.n_states
        if n == 0 or any(len(row) != n for row in self.trans):
            raise ValueError("trans must be n_states x n_states")
        if len(self.emit) != n or any(len(row) != self.n_symbols for row in self.emit):
            raise ValueError("emit must be n_states x n_symbols")
        named = [("init", self.init)]
        named += [("trans[%d]" % i, self.trans[i]) for i in range(n)]
        named += [("emit[%d]" % i, self.emit[i]) for i in range(n)]
        for name, row in named:
            if any(x < 0 for x in row):
                raise ValueError("%s has a negative entry" % name)
            if abs(float(sum(row)) - 1.0) > 1e-9:
                raise ValueError("%s is not a distribution (sum %r)" % (name, sum(row)))

    def __repr__(self):
        return "HMM(%d states, %d symbols)" % (self.n_states, self.n_symbols)


def random_hmm(rng, n_states=3, n_symbols=3, max_weight=9):
    """A random HMM whose rows are exact rational distributions.

    Each row is a tuple of positive integer weights normalised by their sum,
    so every probability is a ``Fraction`` and the oracle stays exact.
    """
    def row(k):
        weights = [rng.randint(1, max_weight) for _ in range(k)]
        total = sum(weights)
        return [Fraction(w, total) for w in weights]

    return HMM(
        row(n_states),
        [row(n_states) for _ in range(n_states)],
        [row(n_symbols) for _ in range(n_states)],
    )


def _draw(dist, rng):
    r = rng.random()
    acc = 0.0
    for i, p in enumerate(dist):
        acc += float(p)
        if r < acc:
            return i
    return len(dist) - 1


def sample(hmm, rng, length):
    """Draw (path, observations) from the model.

    Used by the demos and by tests that want realistic rather than uniform
    observations.
    """
    if length < 1:
        raise ValueError("length must be positive")
    path = [_draw(hmm.init, rng)]
    obs = [_draw(hmm.emit[path[0]], rng)]
    for _ in range(length - 1):
        path.append(_draw(hmm.trans[path[-1]], rng))
        obs.append(_draw(hmm.emit[path[-1]], rng))
    return path, obs


# ---------------------------------------------------------------------------
# small numeric helpers
# ---------------------------------------------------------------------------

NEG_INF = float("-inf")


def log(x):
    """log for probabilities, extended with log(0) = -inf."""
    return NEG_INF if x <= 0 else math.log(x)


def logsumexp(values):
    """log(sum(exp(v))), computed stably; -inf when every term is -inf."""
    m = max(values, default=NEG_INF)
    if m == NEG_INF:
        return NEG_INF
    return m + math.log(sum(math.exp(v - m) for v in values if v != NEG_INF))


# ---------------------------------------------------------------------------
# Viterbi: max-product in log space
# ---------------------------------------------------------------------------


def viterbi(hmm, obs):
    """The best state path and its log joint probability P(path, obs).

    ``delta[j]`` is the best log score of a path ending in state j that
    explains the observations seen so far; the backpointers record which
    predecessor achieved it.
    """
    if not obs:
        raise ValueError("empty observation sequence")
    n = hmm.n_states
    delta = [
        log(float(hmm.init[i])) + log(float(hmm.emit[i][obs[0]]))
        for i in range(n)
    ]
    back = []  # back[t][j]: predecessor of j on the best path to step t+1
    for o in obs[1:]:
        new_delta = [NEG_INF] * n
        pred = [0] * n
        for j in range(n):
            best, arg = NEG_INF, 0
            for i in range(n):
                v = delta[i] + log(float(hmm.trans[i][j]))
                if v > best:
                    best, arg = v, i
            new_delta[j] = best + log(float(hmm.emit[j][o]))
            pred[j] = arg
        delta = new_delta
        back.append(pred)
    score = max(delta)
    j = delta.index(score)
    path = [j]
    for pred in reversed(back):
        j = pred[j]
        path.append(j)
    path.reverse()
    return score, path


# ---------------------------------------------------------------------------
# forward-backward: sum-product in scaled space
# ---------------------------------------------------------------------------


def forward_backward(hmm, obs):
    """The scaled forward-backward pass.

    Returns a dict:

    - ``loglik`` -- log P(obs), the sum of the log scaling factors
    - ``gamma``  -- ``gamma[t][i] = P(state_t = i | obs)``
    - ``xi``     -- ``xi[t][i][j] = P(state_t = i, state_{t+1} = j | obs)``
    - ``scales`` -- ``c[t]``, the normaliser at step t
      (P(obs_0..t) / P(obs_0..t-1))
    """
    if not obs:
        raise ValueError("empty observation sequence")
    n = hmm.n_states
    T = len(obs)
    A = [[float(p) for p in row] for row in hmm.trans]
    B = [[float(p) for p in row] for row in hmm.emit]
    pi = [float(p) for p in hmm.init]

    alpha = [[0.0] * n for _ in range(T)]
    scales = [0.0] * T
    for i in range(n):
        alpha[0][i] = pi[i] * B[i][obs[0]]
    scales[0] = sum(alpha[0])
    if scales[0] == 0.0:
        raise ValueError("observation sequence has probability zero")
    alpha[0] = [a / scales[0] for a in alpha[0]]
    for t in range(1, T):
        for j in range(n):
            alpha[t][j] = (
                sum(alpha[t - 1][i] * A[i][j] for i in range(n)) * B[j][obs[t]]
            )
        scales[t] = sum(alpha[t])
        if scales[t] == 0.0:
            raise ValueError("observation sequence has probability zero")
        alpha[t] = [a / scales[t] for a in alpha[t]]

    beta = [[1.0] * n for _ in range(T)]
    for t in range(T - 2, -1, -1):
        for i in range(n):
            beta[t][i] = sum(
                A[i][j] * B[j][obs[t + 1]] * beta[t + 1][j] for j in range(n)
            ) / scales[t + 1]

    gamma = [[alpha[t][i] * beta[t][i] for i in range(n)] for t in range(T)]
    xi = []
    for t in range(T - 1):
        mat = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(n):
                mat[i][j] = (
                    alpha[t][i] * A[i][j] * B[j][obs[t + 1]] * beta[t + 1][j]
                ) / scales[t + 1]
        xi.append(mat)
    loglik = sum(math.log(c) for c in scales)
    return {"loglik": loglik, "gamma": gamma, "xi": xi, "scales": scales}


# ---------------------------------------------------------------------------
# two more forward passes: log space, and the naive product
# ---------------------------------------------------------------------------


def forward_log(hmm, obs):
    """Forward recursion in log space. Returns (loglik, log_alpha rows)."""
    if not obs:
        raise ValueError("empty observation sequence")
    n = hmm.n_states
    la = [
        log(float(hmm.init[i])) + log(float(hmm.emit[i][obs[0]]))
        for i in range(n)
    ]
    rows = [la]
    for o in obs[1:]:
        la = [
            logsumexp([la[i] + log(float(hmm.trans[i][j])) for i in range(n)])
            + log(float(hmm.emit[j][o]))
            for j in range(n)
        ]
        rows.append(la)
    return logsumexp(la), rows


def forward_naive(hmm, obs):
    """Unscaled forward products: exactly right, and exactly what underflows."""
    if not obs:
        raise ValueError("empty observation sequence")
    n = hmm.n_states
    a = [float(hmm.init[i]) * float(hmm.emit[i][obs[0]]) for i in range(n)]
    for o in obs[1:]:
        a = [
            sum(a[i] * float(hmm.trans[i][j]) for i in range(n))
            * float(hmm.emit[j][o])
            for j in range(n)
        ]
    return sum(a)


# ---------------------------------------------------------------------------
# the oracle: every path, exact rational arithmetic
# ---------------------------------------------------------------------------


def exact(hmm, obs):
    """Brute-force enumeration over every path, in exact rational arithmetic.

    Returns a dict: ``prob`` = P(obs), ``best_path``/``best_prob`` = the
    argmax path and its joint probability, ``gamma[t][i]`` = the exact
    posterior marginal, ``xi[t][i][j]`` = the exact pairwise posterior.
    Feasible only for tiny state spaces and short sequences -- that is the
    point of being an oracle.
    """
    if not obs:
        raise ValueError("empty observation sequence")
    n = hmm.n_states
    T = len(obs)
    prob = Fraction(0)
    best_path, best_prob = None, Fraction(-1)
    gamma = [[Fraction(0)] * n for _ in range(T)]
    xi = [[[Fraction(0)] * n for _ in range(n)] for _ in range(T - 1)]
    for path in itertools.product(range(n), repeat=T):
        w = hmm.init[path[0]] * hmm.emit[path[0]][obs[0]]
        for t in range(1, T):
            w *= hmm.trans[path[t - 1]][path[t]] * hmm.emit[path[t]][obs[t]]
        prob += w
        if w > best_prob:
            best_prob, best_path = w, path
        for t in range(T):
            gamma[t][path[t]] += w
        for t in range(T - 1):
            xi[t][path[t]][path[t + 1]] += w
    if prob == 0:
        raise ValueError("observation sequence has probability zero")
    gamma = [[g / prob for g in row] for row in gamma]
    xi = [[[x / prob for x in row] for row in mat] for mat in xi]
    return {
        "prob": prob,
        "best_path": best_path,
        "best_prob": best_prob,
        "gamma": gamma,
        "xi": xi,
    }


# ---------------------------------------------------------------------------
# Baum-Welch: the posteriors drive EM
# ---------------------------------------------------------------------------


def baum_welch(hmm, obs, iterations=10):
    """EM re-estimation of every parameter from one observation sequence.

    Uses forward-backward's ``xi`` and ``gamma``. Returns
    ``(model, logliks)`` where ``logliks[k]`` is log P(obs) after k updates
    (``logliks[0]`` is the starting model). The likelihood must never
    decrease -- that is the invariant the tests hold it to.
    """
    logliks = [forward_backward(hmm, obs)["loglik"]]
    model = hmm
    for _ in range(iterations):
        fb = forward_backward(model, obs)
        gamma, xi = fb["gamma"], fb["xi"]
        n = model.n_states
        T = len(obs)
        init = list(gamma[0])
        trans = [[0.0] * n for _ in range(n)]
        for i in range(n):
            denom = sum(gamma[t][i] for t in range(T - 1))
            for j in range(n):
                num = sum(xi[t][i][j] for t in range(T - 1))
                trans[i][j] = num / denom if denom > 0 else float(model.trans[i][j])
        emit = [[0.0] * model.n_symbols for _ in range(n)]
        for i in range(n):
            denom = sum(gamma[t][i] for t in range(T))
            for o in range(model.n_symbols):
                num = sum(gamma[t][i] for t in range(T) if obs[t] == o)
                emit[i][o] = num / denom if denom > 0 else float(model.emit[i][o])
        model = HMM(init, trans, emit)
        logliks.append(forward_backward(model, obs)["loglik"])
    return model, logliks


# ---------------------------------------------------------------------------
# demo
# ---------------------------------------------------------------------------


def _weather_model():
    """A tiny 'what is the weather, given what I did' model, exactly rational."""
    return HMM(
        init=[Fraction(3, 5), Fraction(2, 5)],
        trans=[
            [Fraction(4, 5), Fraction(1, 5)],
            [Fraction(1, 2), Fraction(1, 2)],
        ],
        emit=[
            [Fraction(1, 2), Fraction(1, 4), Fraction(1, 4)],  # sunny: walk, shop, clean
            [Fraction(1, 10), Fraction(3, 10), Fraction(3, 5)],  # rainy
        ],
    )


def _fmt(x):
    return "%.4f" % x


def path_prob(hmm, path, obs):
    """The joint probability of one path and the observations."""
    w = hmm.init[path[0]] * hmm.emit[path[0]][obs[0]]
    for t in range(1, len(obs)):
        w *= hmm.trans[path[t - 1]][path[t]] * hmm.emit[path[t]][obs[t]]
    return w


def demo():
    names = ["sunny", "rainy"]
    acts = ["walk", "shop", "clean"]
    hmm = _weather_model()
    obs = [1, 0, 2, 0, 1]  # shop, walk, clean, walk, shop
    print("weather/shopping HMM, observations:", [acts[o] for o in obs])

    score, path = viterbi(hmm, obs)
    print("\nViterbi: log P(path, obs) = %s, path = %s"
          % (_fmt(score), [names[s] for s in path]))

    fb = forward_backward(hmm, obs)
    ex = exact(hmm, obs)
    print("forward-backward loglik = %s   exact = %s"
          % (_fmt(fb["loglik"]), _fmt(math.log(float(ex["prob"])))))
    print("best path from the oracle:", [names[s] for s in ex["best_path"]],
          " P =", _fmt(float(ex["best_prob"])))
    print("\nposterior over states (gamma):")
    print("  t  obs     %-8s %-8s" % tuple(names))
    for t, o in enumerate(obs):
        print("  %d  %-6s  %-8s %-8s" % (t, acts[o], _fmt(fb["gamma"][t][0]),
                                         _fmt(fb["gamma"][t][1])))

    # Viterbi vs per-step posterior argmax: find a witness where they differ
    rng = random.Random(11)
    witness = None
    for _ in range(500):
        m = random_hmm(rng, 2, 2)
        o = [rng.randrange(2) for _ in range(4)]
        _, vpath = viterbi(m, o)
        g = forward_backward(m, o)["gamma"]
        amax = [max(range(2), key=lambda i: g[t][i]) for t in range(len(o))]
        if vpath != amax:
            witness = (m, o, vpath, amax)
            break
    if witness is not None:
        m, o, vpath, amax = witness
        print("\non a random 2-state model, observations %s:" % o)
        print("  Viterbi path             %s  P(path, obs) = %s"
              % (vpath, _fmt(float(path_prob(m, vpath, o)))))
        print("  per-step posterior argmax %s  P(path, obs) = %s"
              % (amax, _fmt(float(path_prob(m, amax, o)))))
        print("  (Viterbi maximises the whole path, not each step: the marginal")
        print("   best state at every step can still spell a less likely path)")

    # numeric stability: a rare-emission model over a long sequence
    rare = HMM(
        init=[Fraction(1)],
        trans=[[Fraction(1)]],
        emit=[[Fraction(1, 1000), Fraction(999, 1000)]],
    )
    long_obs = [0] * 4000
    naive = forward_naive(rare, long_obs)
    scaled = forward_backward(rare, long_obs)["loglik"]
    logged, _ = forward_log(rare, long_obs)
    print("\n4000 observations each with probability 1/1000:")
    print("  naive product     = %r" % naive)
    print("  scaled loglik     = %s" % _fmt(scaled))
    print("  log-space loglik  = %s" % _fmt(logged))
    print("  (the true value is 4000 * log(1/1000) = %s)" % _fmt(4000 * math.log(1 / 1000)))

    # Baum-Welch on data sampled from a 2-state model
    rng = random.Random(7)
    truth = HMM(
        init=[Fraction(1, 2), Fraction(1, 2)],
        trans=[[Fraction(9, 10), Fraction(1, 10)],
               [Fraction(1, 5), Fraction(4, 5)]],
        emit=[[Fraction(3, 4), Fraction(1, 4)],
              [Fraction(1, 4), Fraction(3, 4)]],
    )
    _, data = sample(truth, rng, 200)
    model, logliks = baum_welch(random_hmm(rng, 2, 2), data, iterations=8)
    print("\nBaum-Welch on 200 sampled observations, loglik per iteration:")
    print("  " + "  ".join(_fmt(v) for v in logliks))
    print("  (it only goes up: each step is EM's guaranteed improvement)")


if __name__ == "__main__":
    demo()
