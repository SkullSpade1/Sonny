import math
import random
import unittest

import main as M
from threebody import reference_grid


class TestJacobian(unittest.TestCase):
    def test_planar_jvp_matches_finite_differences(self):
        rng = random.Random(1)
        for make in (M.figure_eight, M.pythagorean):
            system, q, _ = make()
            P = M.Planar(system)
            for _ in range(5):
                dq = tuple(rng.gauss(0, 1) for _ in q)
                exact = P.jvp(q, dq)
                fd = M.jvp_fd(P, q, dq)
                scale = max(abs(x) for x in exact)
                self.assertLess(max(abs(a - b) for a, b in zip(exact, fd)),
                                1e-7 * scale)

    def test_kepler_jvp_matches_finite_differences(self):
        q = (0.3, -0.8)
        for dq in ((1.0, 0.0), (0.0, 1.0), (0.6, -0.2)):
            exact = M.Kepler.jvp(q, dq)
            fd = M.jvp_fd(M.Kepler, q, dq)
            self.assertLess(max(abs(a - b) for a, b in zip(exact, fd)), 1e-7)

    def test_planar_jvp_keeps_newtons_third_law(self):
        # the total force is zero for every q, so its derivative is too
        system, q, _ = M.pythagorean()
        P = M.Planar(system)
        da = P.jvp(q, (0.3, -1.0, 0.7, 0.2, -0.5, 0.9))
        self.assertAlmostEqual(sum(m * da[2 * i] for i, m in enumerate(system.m)), 0, 12)
        self.assertAlmostEqual(sum(m * da[2 * i + 1] for i, m in enumerate(system.m)), 0, 12)


class TestKnownAnswers(unittest.TestCase):
    def test_oscillator_has_zero_growth(self):
        curve = M.tangent_lyapunov(M.Oscillator, (1.0,), (0.0,), 50.0)
        self.assertLess(max(abs(g) for _, g in curve), 1e-8)

    def test_saddle_exponent_is_one(self):
        curve = M.tangent_lyapunov(M.Saddle, (0.0,), (0.0,), 20.0)
        lam = (M.growth_at(curve, 20) - M.growth_at(curve, 10)) / 10
        self.assertAlmostEqual(lam, 1.0, 6)

    def test_kepler_growth_is_linear(self):
        q, v = M.Kepler.initial(0.5)
        curve = M.tangent_lyapunov(M.Kepler, q, v, 100 * math.pi)
        ratio = math.exp(M.growth_at(curve, 100 * math.pi) - M.growth_at(curve, 20 * math.pi))
        self.assertAlmostEqual(ratio, 5.0, delta=0.25)

    def test_figure_eight_growth_is_linear(self):
        system, q, v = M.figure_eight()
        T = M.FIG8_PERIOD
        curve = M.tangent_lyapunov(M.Planar(system), q, v, 10 * T, dt=T / 20)
        ratio = math.exp(M.growth_at(curve, 10 * T) - M.growth_at(curve, 5 * T))
        self.assertAlmostEqual(ratio, 2.0, delta=0.1)


class TestDriver(unittest.TestCase):
    def test_base_orbit_is_unchanged_by_the_tangent(self):
        system, q, v = M.figure_eight()
        T = M.FIG8_PERIOD
        end = []
        M.tangent_lyapunov(M.Planar(system), q, v, T, dt=0.1, rtol=1e-11,
                           observe=lambda t, qb, vb: end.append(qb))
        ref = reference_grid(system, q, v, T, 1e-13, T)
        self.assertLess(max(abs(a - b) for a, b in zip(end[-1], ref[-1][1])), 1e-8)

    def test_renormalisation_lands_on_every_mark(self):
        curve = M.tangent_lyapunov(M.Oscillator, (1.0,), (0.0,), 2.0, dt=0.25)
        self.assertEqual([round(t, 12) for t, _ in curve],
                         [0.25 * k for k in range(9)])


class TestPythagorean(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        system, cls.q, cls.v = M.pythagorean()
        cls.P = M.Planar(system)
        cls.tan = M.tangent_lyapunov(cls.P, cls.q, cls.v, 15.0, rtol=1e-12)

    def test_shadow_in_its_window_agrees_with_tangent(self):
        sh = M.shadow_lyapunov(self.P, self.q, self.v, 15.0, rtol=1e-12, d0=1e-6)
        for t in (5, 10, 15):
            self.assertAlmostEqual(M.growth_at(sh, t), M.growth_at(self.tan, t), delta=0.2)

    def test_large_shadow_overestimates(self):
        # at d0 = 1e-2 the separation is no longer small next to the close
        # encounters, and the growth it reports is not the linear one
        sh = M.shadow_lyapunov(self.P, self.q, self.v, 15.0, rtol=1e-12, d0=1e-2)
        self.assertGreater(M.growth_at(sh, 15), M.growth_at(self.tan, 15) + 5)

    def test_growth_is_positive_and_not_monotone(self):
        g = [M.growth_at(self.tan, t) for t in (5, 10, 15)]
        self.assertGreater(g[1], 2.0)
        self.assertLess(g[2], g[1])  # finite-time growth can shrink


class TestHelpers(unittest.TestCase):
    def test_growth_at_interpolates(self):
        curve = [(0.0, 0.0), (1.0, 2.0), (2.0, 1.0)]
        self.assertEqual(M.growth_at(curve, 0.5), 1.0)
        self.assertEqual(M.growth_at(curve, 1.5), 1.5)
        self.assertEqual(M.growth_at(curve, 5.0), 1.0)

    def test_template_horizon_scales(self):
        errors = [(t * 0.1, 1e-11 * math.exp(t * 0.1)) for t in range(400)]
        # e(t) * 1e3 crosses 1e-2 where exp(t) = 1e6
        t = M.template_horizon(errors, 1e-11, 1e-8)
        self.assertAlmostEqual(t, math.log(1e6), delta=0.11)
        self.assertIsNone(M.template_horizon(errors, 1e-11, 1e-20))

    def test_fit_and_correlation(self):
        xs = [1.0, 2.0, 3.0, 4.0]
        a, b = M.fit_line(xs, [2 * x + 1 for x in xs])
        self.assertAlmostEqual(a, 1.0)
        self.assertAlmostEqual(b, 2.0)
        self.assertAlmostEqual(M.correlation(xs, [-x for x in xs]), -1.0)


if __name__ == '__main__':
    unittest.main()
