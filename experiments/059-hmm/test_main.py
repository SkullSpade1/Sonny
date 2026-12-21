"""Tests for 059 -- HMM inference: Viterbi, forward-backward, exact oracle."""

import math
import random
import unittest
from fractions import Fraction

import main
from main import (
    HMM,
    NEG_INF,
    baum_welch,
    exact,
    forward_backward,
    forward_log,
    forward_naive,
    logsumexp,
    random_hmm,
    sample,
    viterbi,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def cases(count=40, seed=0, max_states=3, max_symbols=3, max_len=7):
    """Deterministic random (model, observations) pairs shared by the tests."""
    rng = random.Random(seed)
    out = []
    for _ in range(count):
        hmm = random_hmm(rng, rng.randint(2, max_states), rng.randint(2, max_symbols))
        obs = [rng.randrange(hmm.n_symbols) for _ in range(rng.randint(1, max_len))]
        out.append((hmm, obs))
    return out


CASES = cases()


def path_weight(hmm, path, obs):
    """The exact joint probability of one path and the observations."""
    w = hmm.init[path[0]] * hmm.emit[path[0]][obs[0]]
    for t in range(1, len(obs)):
        w *= hmm.trans[path[t - 1]][path[t]] * hmm.emit[path[t]][obs[t]]
    return w


class TestModel(unittest.TestCase):
    def test_random_models_are_stochastic(self):
        rng = random.Random(1)
        for _ in range(20):
            hmm = random_hmm(rng, 3, 2)
            self.assertEqual(sum(hmm.init), 1)
            for row in hmm.trans + hmm.emit:
                self.assertEqual(sum(row), 1)
                self.assertTrue(all(isinstance(p, Fraction) and p > 0 for p in row))

    def test_rejects_bad_rows(self):
        good = HMM([Fraction(1)], [[Fraction(1)]], [[Fraction(1), Fraction(0)]])
        self.assertEqual(good.n_symbols, 2)
        with self.assertRaises(ValueError):
            HMM([Fraction(1, 2), Fraction(1, 3)], [[1, 0], [0, 1]], [[1, 0], [1, 0]])
        with self.assertRaises(ValueError):
            HMM([1], [[1, 0]], [[1, 0]])  # trans is not 1 x 1
        with self.assertRaises(ValueError):
            HMM([1], [[1]], [[Fraction(-1, 2), Fraction(3, 2)]])
        with self.assertRaises(ValueError):
            HMM([1], [[1]], [[Fraction(1, 2), Fraction(1, 3)]])
        with self.assertRaises(ValueError):
            HMM([], [], [])

    def test_empty_observation_sequence_rejected(self):
        hmm = HMM([1], [[1]], [[1]])
        for fn in (viterbi, forward_backward, forward_log, forward_naive, exact):
            with self.assertRaises(ValueError):
                fn(hmm, [])


class TestNumeric(unittest.TestCase):
    def test_logsumexp_matches_direct_sum(self):
        rng = random.Random(2)
        for _ in range(50):
            values = [rng.uniform(-20, 5) for _ in range(rng.randint(1, 6))]
            want = math.log(sum(math.exp(v) for v in values))
            self.assertAlmostEqual(logsumexp(values), want, places=10)

    def test_logsumexp_extremes(self):
        self.assertEqual(logsumexp([]), NEG_INF)
        self.assertEqual(logsumexp([NEG_INF, NEG_INF]), NEG_INF)
        self.assertAlmostEqual(logsumexp([-1000.0, -1001.0]),
                               -1000.0 + math.log1p(math.exp(-1.0)), places=12)


class TestAgainstExact(unittest.TestCase):
    """The dynamic programs against brute-force enumeration with Fractions."""

    def test_viterbi_matches_oracle(self):
        for hmm, obs in CASES:
            score, path = viterbi(hmm, obs)
            ex = exact(hmm, obs)
            self.assertEqual(len(path), len(obs))
            self.assertAlmostEqual(score, math.log(float(ex["best_prob"])), places=9)
            # ties could pick another optimal path: hold the path to its value
            self.assertEqual(path_weight(hmm, path, obs), ex["best_prob"])

    def test_forward_matches_oracle(self):
        for hmm, obs in CASES:
            fb = forward_backward(hmm, obs)
            logged, _ = forward_log(hmm, obs)
            want = math.log(float(exact(hmm, obs)["prob"]))
            self.assertAlmostEqual(fb["loglik"], want, places=9)
            self.assertAlmostEqual(logged, want, places=9)

    def test_gamma_matches_oracle(self):
        for hmm, obs in CASES:
            gamma = forward_backward(hmm, obs)["gamma"]
            exgamma = exact(hmm, obs)["gamma"]
            for t in range(len(obs)):
                for i in range(hmm.n_states):
                    self.assertAlmostEqual(gamma[t][i], float(exgamma[t][i]), places=9)

    def test_xi_matches_oracle(self):
        for hmm, obs in CASES:
            xi = forward_backward(hmm, obs)["xi"]
            exxi = exact(hmm, obs)["xi"]
            self.assertEqual(len(xi), len(obs) - 1)
            for t in range(len(obs) - 1):
                for i in range(hmm.n_states):
                    for j in range(hmm.n_states):
                        self.assertAlmostEqual(xi[t][i][j], float(exxi[t][i][j]), places=9)

    def test_scaling_factor_is_the_conditional(self):
        # c_t = P(obs_0..t) / P(obs_0..t-1), both from the exact oracle
        for hmm, obs in CASES[:10]:
            scales = forward_backward(hmm, obs)["scales"]
            for t, c in enumerate(scales):
                prefix = exact(hmm, obs[:t + 1])["prob"]
                before = exact(hmm, obs[:t])["prob"] if t else Fraction(1)
                self.assertAlmostEqual(c, float(prefix / before), places=9)


class TestPosteriors(unittest.TestCase):
    def test_gamma_rows_are_distributions(self):
        for hmm, obs in CASES:
            for row in forward_backward(hmm, obs)["gamma"]:
                self.assertAlmostEqual(sum(row), 1.0, places=12)
                self.assertTrue(all(p >= 0 for p in row))

    def test_xi_marginals_agree_with_gamma(self):
        for hmm, obs in CASES:
            fb = forward_backward(hmm, obs)
            gamma, xi = fb["gamma"], fb["xi"]
            for t in range(len(obs) - 1):
                total = sum(sum(row) for row in xi[t])
                self.assertAlmostEqual(total, 1.0, places=12)
                for i in range(hmm.n_states):
                    self.assertAlmostEqual(sum(xi[t][i]), gamma[t][i], places=12)


class TestStability(unittest.TestCase):
    def test_naive_underflows_while_scaled_and_log_survive(self):
        rare = HMM([Fraction(1)], [[Fraction(1)]],
                   [[Fraction(1, 1000), Fraction(999, 1000)]])
        obs = [0] * 4000
        self.assertEqual(forward_naive(rare, obs), 0.0)  # 1e-12000 underflows
        scaled = forward_backward(rare, obs)["loglik"]
        logged, _ = forward_log(rare, obs)
        want = 4000 * math.log(1 / 1000)
        self.assertAlmostEqual(scaled, want, places=9)
        self.assertAlmostEqual(logged, want, places=9)
        for row in forward_backward(rare, obs)["gamma"]:
            self.assertAlmostEqual(sum(row), 1.0, places=12)

    def test_all_three_forwards_agree_where_nothing_underflows(self):
        for hmm, obs in CASES:
            naive = forward_naive(hmm, obs)
            self.assertGreater(naive, 0.0)
            self.assertAlmostEqual(forward_backward(hmm, obs)["loglik"],
                                   math.log(naive), places=9)


class TestViterbiVsPosterior(unittest.TestCase):
    def test_the_paths_can_differ(self):
        # Viterbi maximises the joint path probability; the per-step argmax
        # maximises each marginal. They disagree whenever the best overall
        # path is not built from each step's individually likeliest state.
        rng = random.Random(3)
        found = None
        for _ in range(200):
            hmm = random_hmm(rng, 2, 2)
            obs = [rng.randrange(2) for _ in range(rng.randint(3, 6))]
            _, path = viterbi(hmm, obs)
            gamma = forward_backward(hmm, obs)["gamma"]
            argmax = [max(range(2), key=lambda i: gamma[t][i]) for t in range(len(obs))]
            if path != argmax:
                found = (hmm, obs, path, argmax)
                break
        self.assertIsNotNone(found, "no witness found in 200 random models")
        assert found is not None  # narrows the type for the unpacking below
        hmm, obs, path, argmax = found
        # and the Viterbi path really is the more probable one
        self.assertGreater(path_weight(hmm, path, obs),
                           path_weight(hmm, argmax, obs))


class TestSampling(unittest.TestCase):
    def test_samples_are_consistent(self):
        rng = random.Random(4)
        hmm = random_hmm(rng, 3, 3)
        for _ in range(20):
            path, obs = sample(hmm, rng, 25)
            self.assertEqual(len(path), 25)
            self.assertEqual(len(obs), 25)
            for t in range(25):
                self.assertGreater(hmm.emit[path[t]][obs[t]], 0)

    def test_deterministic_model_has_one_sample(self):
        hmm = HMM([Fraction(1), Fraction(0)], [[Fraction(1), Fraction(0)],
                                              [Fraction(0), Fraction(1)]],
                  [[Fraction(1), Fraction(0)], [Fraction(0), Fraction(1)]])
        path, obs = sample(hmm, random.Random(5), 10)
        self.assertEqual(path, [0] * 10)
        self.assertEqual(obs, [0] * 10)

    def test_observation_frequencies_match_the_model(self):
        # exact P(obs = 0) for a one-step model is init . emit[:, 0]
        rng = random.Random(6)
        hmm = random_hmm(rng, 2, 2)
        want = float(hmm.init[0] * hmm.emit[0][0] + hmm.init[1] * hmm.emit[1][0])
        draws = [sample(hmm, rng, 1)[1][0] for _ in range(20000)]
        got = draws.count(0) / len(draws)
        self.assertLess(abs(got - want), 0.02)


class TestBaumWelch(unittest.TestCase):
    def setUp(self):
        rng = random.Random(7)
        self.truth = HMM(
            init=[Fraction(1, 2), Fraction(1, 2)],
            trans=[[Fraction(9, 10), Fraction(1, 10)],
                   [Fraction(1, 5), Fraction(4, 5)]],
            emit=[[Fraction(3, 4), Fraction(1, 4)],
                  [Fraction(1, 4), Fraction(3, 4)]],
        )
        _, self.data = sample(self.truth, rng, 200)
        self.start = random_hmm(rng, 2, 2)

    def test_likelihood_never_decreases(self):
        _, logliks = baum_welch(self.start, self.data, iterations=10)
        self.assertEqual(len(logliks), 11)
        for before, after in zip(logliks, logliks[1:]):
            self.assertGreaterEqual(after, before - 1e-9)
        self.assertGreater(logliks[-1], logliks[0])  # and it does climb

    def test_parameters_stay_stochastic(self):
        model, _ = baum_welch(self.start, self.data, iterations=5)
        self.assertAlmostEqual(sum(model.init), 1.0, places=9)
        for row in model.trans + model.emit:
            self.assertAlmostEqual(sum(row), 1.0, places=9)
            self.assertTrue(all(p >= 0 for p in row))

    def test_one_observation(self):
        model, logliks = baum_welch(self.start, [0], iterations=3)
        self.assertEqual(len(logliks), 4)
        for before, after in zip(logliks, logliks[1:]):
            self.assertGreaterEqual(after, before - 1e-9)


class TestImpossibleObservations(unittest.TestCase):
    def test_zero_probability_observation(self):
        hmm = HMM([Fraction(1, 2), Fraction(1, 2)],
                  [[Fraction(1, 2), Fraction(1, 2)],
                   [Fraction(1, 2), Fraction(1, 2)]],
                  [[Fraction(1), Fraction(0)], [Fraction(1), Fraction(0)]])
        obs = [0, 1]
        self.assertEqual(forward_naive(hmm, obs), 0.0)
        self.assertEqual(viterbi(hmm, obs)[0], NEG_INF)
        with self.assertRaises(ValueError):
            forward_backward(hmm, obs)
        with self.assertRaises(ValueError):
            exact(hmm, obs)


if __name__ == "__main__":
    unittest.main()
