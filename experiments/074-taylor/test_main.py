import math
import unittest
from decimal import Decimal, localcontext

import main as M
from threebody import figure_eight, FIG8_PERIOD, pythagorean, reference_grid


class TestSeries(unittest.TestCase):
    def test_power_recurrence_gives_binomial_series(self):
        # s = 1 + 2t  ->  s^(-3/2) = sum C(-3/2, k) 2^k t^k
        with localcontext() as ctx:
            ctx.prec = 40
            s = [Decimal(1), Decimal(2)] + [Decimal(0)] * 8
            f = [Decimal(1)]
            for k in range(1, 10):
                f.append(M.power_coeff(s, f, k, Decimal(-3) / 2))
            for k in range(10):
                binom = 1.0
                for j in range(k):
                    binom *= (-1.5 - j) / (j + 1)
                self.assertAlmostEqual(float(f[k]), binom * 2 ** k, delta=1e-9 * 2 ** k)

    def test_cauchy_product(self):
        a = [Decimal(1), Decimal(2), Decimal(3)]
        b = [Decimal(4), Decimal(5), Decimal(6)]
        self.assertEqual(M.cauchy(a, b, 2), Decimal(1 * 6 + 2 * 5 + 3 * 4))


class TestDecimalFunctions(unittest.TestCase):
    def test_pi_and_trig(self):
        with localcontext() as ctx:
            ctx.prec = 50
            self.assertAlmostEqual(float(M.dec_pi()), math.pi, places=15)
            s, c = M.dec_sin_cos(Decimal('1.234'))
            self.assertAlmostEqual(float(s), math.sin(1.234), places=15)
            self.assertLess(abs(s * s + c * c - 1), Decimal('1e-45'))
            s, c = M.dec_sin_cos(M.dec_pi() / 6)
            self.assertLess(abs(s - Decimal('0.5')), Decimal('1e-45'))

    def test_kepler_orbit_energy_and_start(self):
        with localcontext() as ctx:
            ctx.prec = 40
            q, v = M.kepler_two_body(1, 2, 0.6, 0)
            # periapsis distance a(1 - e) = 0.4 along x
            self.assertLess(abs(q[2] - q[0] - Decimal('0.4')), Decimal('1e-35'))
            # E = -m1 m2 / (2a)
            self.assertLess(abs(M.energy((1, 2), q, v, prec=40) + 1), Decimal('1e-35'))
            q, v = M.kepler_two_body(1, 2, 0.6, 3.7)
            self.assertLess(abs(M.energy((1, 2), q, v, prec=40) + 1), Decimal('1e-35'))


class TestTaylor(unittest.TestCase):
    def test_two_body_matches_kepler(self):
        with localcontext() as ctx:
            ctx.prec = 40
            q, v = M.kepler_two_body(1, 2, 0.6, 0)
            tay = M.Taylor((1, 2), prec=40, order=32)
            qe, ve, _ = tay.run(q, v, 5)
            qx, vx = M.kepler_two_body(1, 2, 0.6, 5)
            self.assertLess(max(M.max_gap(qe, qx), M.max_gap(ve, vx)), Decimal('1e-32'))

    def test_dense_output_matches_stepping(self):
        system, q, v = figure_eight()
        _, _, grid = M.Taylor(system.m, prec=30, order=24).run(q, v, 1.0, dt_out=0.25)
        q1, v1, _ = M.Taylor(system.m, prec=30, order=24).run(q, v, 0.5)
        self.assertEqual([float(t) for t, _, _ in grid], [0, 0.25, 0.5, 0.75, 1.0])
        with localcontext() as ctx:
            ctx.prec = 30
            self.assertLess(M.max_gap(grid[2][1], q1), Decimal('1e-24'))

    def test_figure_eight_conserves_and_reverses(self):
        system, q, v = figure_eight()
        tay = M.Taylor(system.m, prec=30, order=24)
        q1, v1, _ = tay.run(q, v, FIG8_PERIOD / 2)
        E0 = M.energy(system.m, M.to_dec(q), M.to_dec(v))
        self.assertLess(abs(M.energy(system.m, q1, v1) - E0), Decimal('1e-24'))
        self.assertLess(abs(M.angular_momentum(system.m, q1, v1)), Decimal('1e-24'))
        d = M.reverse_defect(M.Taylor(system.m, prec=30, order=24), q, v, 1.0)
        self.assertLess(d, Decimal('1e-24'))

    def test_pythagorean_start_two_precisions_and_doubles(self):
        system, q, v = pythagorean()
        qa, _, _ = M.Taylor(system.m, prec=30, order=24).run(q, v, 2.0)
        qb, _, _ = M.Taylor(system.m, prec=40, order=32).run(q, v, 2.0)
        with localcontext() as ctx:
            ctx.prec = 40
            self.assertLess(M.max_gap(qa, qb), Decimal('1e-20'))
        ref = reference_grid(system, q, v, 2.0, 1e-12, 2.0)
        self.assertLess(M.gap_float(ref[-1][1], qb), 1e-8)


class TestHelpers(unittest.TestCase):
    def test_gap_float(self):
        self.assertAlmostEqual(M.gap_float((0.1, 2.0), (Decimal('0.1'), Decimal(1))), 1.0)
        # the double nearest 0.1 is 0.1000000000000000055511151231257827...
        self.assertAlmostEqual(M.gap_float((0.1,), (Decimal('0.1'),)), 5.551115123125783e-18, delta=1e-30)

    def test_first_exceeding(self):
        self.assertEqual(M.first_exceeding([(0, 1e-9), (1, 1e-3), (2, 1)], 1e-2), 2)
        self.assertIsNone(M.first_exceeding([(0, 1e-9)], 1e-2))


if __name__ == '__main__':
    unittest.main()
