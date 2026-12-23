import math
import unittest
from decimal import Decimal, localcontext

import main as M


class TestMap(unittest.TestCase):
    def test_inverse_undoes_the_map(self):
        with localcontext() as ctx:
            ctx.prec = 50
            p = (Decimal('0.3'), Decimal('-0.17'))
            q = M.henon_inverse(M.henon(p))
            self.assertLess(M.big((q[0] - p[0], q[1] - p[1])), Decimal('1e-45'))

    def test_jacobian_and_its_inverse(self):
        with localcontext() as ctx:
            ctx.prec = 50
            p = (Decimal('0.61'), Decimal('0.12'))
            v = (Decimal('0.7'), Decimal('-0.4'))
            w = M.jac_inverse_apply(p, M.matvec(M.jac(p), v))
            self.assertLess(M.big((w[0] - v[0], w[1] - v[1])), Decimal('1e-45'))
            eps = Decimal('1e-20')
            fp = M.henon((p[0] + eps * v[0], p[1] + eps * v[1]))
            fm = M.henon((p[0] - eps * v[0], p[1] - eps * v[1]))
            fd = ((fp[0] - fm[0]) / (2 * eps), (fp[1] - fm[1]) / (2 * eps))
            jv = M.matvec(M.jac(p), v)
            self.assertLess(M.big((fd[0] - jv[0], fd[1] - jv[1])), Decimal('1e-30'))

    def test_float_map_agrees_with_exact(self):
        p = M.attractor_point()
        self.assertLess(M.gap(M.henon_float(p), M.henon(M.to_dec(p))), 1e-15)


class TestDirections(unittest.TestCase):
    def test_directions_are_carried_by_the_jacobian(self):
        orbit = M.float_orbit(M.attractor_point(), 60)
        with localcontext() as ctx:
            ctx.prec = 40
            p = [M.to_dec(q) for q in orbit]
            u, m, s, kf = M.split_directions(p)
            for k in range(60):
                ju = M.matvec(M.jac(p[k]), u[k])
                js = M.matvec(M.jac(p[k]), s[k])
                self.assertLess(M.big((ju[0] - m[k] * u[k + 1][0],
                                       ju[1] - m[k] * u[k + 1][1])), Decimal('1e-30'))
                self.assertLess(M.big((js[0] - kf[k] * s[k + 1][0],
                                       js[1] - kf[k] * s[k + 1][1])), Decimal('1e-30'))
            # u grows and s shrinks on average: the Lyapunov exponents
            n = len(m)
            lam_u = sum(float(x.ln()) for x in m) / n
            lam_s = sum(float(abs(x).ln()) for x in kf) / n
            self.assertGreater(lam_u, 0.2)
            self.assertLess(lam_s, -1.0)


    def test_exponents_sum_to_log_determinant(self):
        # det J = -b everywhere, so lambda_u + lambda_s = log(0.3) exactly in
        # the limit; lambda_u ~ 0.42 is the published value for Henon
        lam_u, lam_s = M.exponents(M.float_orbit(M.attractor_point(), 5000))
        self.assertAlmostEqual(lam_u + lam_s, math.log(0.3), delta=0.01)
        self.assertAlmostEqual(lam_u, 0.42, delta=0.02)


class TestShadowing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p0 = M.attractor_point()
        cls.n = 300
        cls.comp = M.float_orbit(cls.p0, cls.n)
        cls.r, cls.d_true, cls.d_prec = M.shadow_check(cls.comp)

    def test_same_start_true_orbit_diverges(self):
        truth = M.direct(M.to_dec(self.p0), self.n, M.digits_needed(self.n))
        k = M.divergence_step(self.comp, truth, 1e-2)
        self.assertIsNotNone(k)
        self.assertLess(k, 120)

    def test_refinement_converges_quadratically(self):
        h = self.r['history']
        self.assertTrue(self.r['converged'])
        # each Newton step roughly doubles the number of correct digits
        e = [x.adjusted() for x in h[:3]]  # decimal exponents of the errors
        gain1, gain2 = e[0] - e[1], e[1] - e[2]
        self.assertGreater(gain1, 8)
        self.assertGreater(gain2, 1.5 * gain1)

    def test_referee_true_orbit_stays_close(self):
        self.assertLess(self.d_true, 1e-13)
        self.assertLess(self.d_prec, 1e-20)

    def test_true_orbit_is_left_where_it_is(self):
        truth = M.direct(M.to_dec(self.p0), 200, 80)
        r = M.refine(truth, prec=60)
        self.assertTrue(r['converged'])
        self.assertLess(r['delta'], 1e-35)

    def test_a_real_jump_has_no_shadow(self):
        a = M.float_orbit(self.p0, 100)
        b = M.float_orbit(a[57], 100)  # jump 57 steps ahead at step 50
        spliced = a[:50] + b[:51]
        r = M.refine(spliced, prec=40)
        self.assertFalse(r['converged'] and r['delta'] < 1e-2)

    def test_delta_grows_with_noise(self):
        d = {}
        for noise in (1e-12, 1e-10):
            r = M.refine(M.float_orbit(self.p0, 300, noise=noise, seed=1), prec=40)
            self.assertTrue(r['converged'])
            d[noise] = r['delta']
        self.assertGreater(d[1e-10] / d[1e-12], 10)
        self.assertLess(d[1e-10] / d[1e-12], 1000)

    def test_failure_sits_at_a_near_tangency(self):
        # seed 13 at noise 1e-8 is the one of 30 the demo cannot shadow
        r = M.refine(M.float_orbit(self.p0, 1000, noise=1e-8, seed=13), prec=40)
        self.assertFalse(r['converged'])
        self.assertLess(r['min_sine'], 1e-4)
        self.assertLessEqual(abs(r['worst_step'] - r['min_sine_step']), 2)


class TestHelpers(unittest.TestCase):
    def test_correlation(self):
        self.assertAlmostEqual(M.correlation([1, 2, 3], [2, 4, 6]), 1.0)
        self.assertAlmostEqual(M.correlation([1, 2, 3], [3, 2, 1]), -1.0)

    def test_distance_mixes_floats_and_decimals(self):
        self.assertAlmostEqual(M.distance([(0.0, 0.0)], [(Decimal(1), Decimal(-2))]), 2.0)


if __name__ == '__main__':
    unittest.main()
