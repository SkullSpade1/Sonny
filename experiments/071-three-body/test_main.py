"""Tests for 071-three-body.

With no closed-form solution, the oracle itself is the first thing tested:
the force law against the potential, the choreography check against a
synthetic exact choreography and a deliberately broken one, the escape test
against hand-built configurations, and reference runs against each other.
"""
import math
import unittest

from adaptive import dopri5
from integrators import rk4, verlet, yoshida4
from main import (
    FIG8_PERIOD, NBody, adaptive_rk, agreement_horizon, choreography_defect,
    conservation, dopri_rtol_for, escape_watch, escaper, fig8_run, figure_eight, fixed, logh_nbody, pyth_run, pythagorean,
    reference_grid, return_defect,
)


class TestSystem(unittest.TestCase):
    def test_accel_is_minus_grad_potential(self):
        sys = NBody((1.0, 2.0, 3.5))
        q = (0.3, -0.2, 1.1, 0.4, -0.7, 0.9)
        a = sys.accel(q)
        eps = 1e-6
        for k in range(6):
            qp = list(q)
            qm = list(q)
            qp[k] += eps
            qm[k] -= eps
            # potential energy is -U; force = -grad(-U) = grad U; a = F / m
            dU = (sys.potential_u(tuple(qp)) - sys.potential_u(tuple(qm))) / (2 * eps)
            self.assertAlmostEqual(a[k], dU / sys.m[k // 2], places=6)

    def test_newtons_third_law(self):
        sys = NBody((3.0, 4.0, 5.0))
        a = sys.accel((1.0, 3.0, -2.0, -1.0, 1.0, -1.0))
        fx = sum(sys.m[i] * a[2 * i] for i in range(3))
        fy = sum(sys.m[i] * a[2 * i + 1] for i in range(3))
        self.assertAlmostEqual(fx, 0.0, places=12)
        self.assertAlmostEqual(fy, 0.0, places=12)

    def test_initial_conditions(self):
        sys, q, v = figure_eight()
        self.assertAlmostEqual(sys.momentum(v)[0], 0.0, places=12)
        self.assertAlmostEqual(sys.momentum(v)[1], 0.0, places=12)
        self.assertAlmostEqual(sys.angular_momentum(q, v), 0.0, places=7)
        sys, q, v = pythagorean()
        # centre of mass at the origin, sides 3, 4, 5 opposite masses 3, 4, 5
        self.assertAlmostEqual(sum(sys.m[i] * q[2 * i] for i in range(3)), 0.0)
        self.assertAlmostEqual(sum(sys.m[i] * q[2 * i + 1] for i in range(3)), 0.0)
        for i in range(3):
            j, k = [x for x in range(3) if x != i]
            side = math.hypot(q[2 * j] - q[2 * k], q[2 * j + 1] - q[2 * k + 1])
            self.assertAlmostEqual(side, sys.m[i], places=12)


class TestChoreographyOracle(unittest.TestCase):
    def test_synthetic_choreography_scores_zero(self):
        T = 3.0
        samples = []
        for k in range(301):
            t = k * T / 300
            q = ()
            for b in range(3):
                th = 2 * math.pi * (t / T + b / 3)
                q += (math.cos(th), math.sin(th))
            samples.append((t, q))
        # body b leads by b/3 of a period here, so body 1 at t equals body 2
        # at t - T/3; reverse the order to match the oracle's convention
        rev = [(t, q[4:6] + q[2:4] + q[0:2]) for t, q in samples]
        self.assertLess(choreography_defect(rev, T), 1e-12)
        self.assertGreater(choreography_defect(samples, T), 0.5)

    def test_figure_eight_is_a_choreography(self):
        sys, q0, v0 = figure_eight()
        grid = reference_grid(sys, q0, v0, FIG8_PERIOD, 1e-10, FIG8_PERIOD / 150)
        samples = [(t, q) for t, q, _ in grid]
        self.assertLess(choreography_defect(samples, FIG8_PERIOD), 1e-6)
        _, qT, vT = grid[-1]
        self.assertLess(return_defect(q0, v0, qT, vT), 1e-6)

    def test_broken_initial_conditions_are_caught(self):
        sys, q0, v0 = figure_eight()
        v0 = (v0[0] * 1.01,) + v0[1:]
        grid = reference_grid(sys, q0, v0, FIG8_PERIOD, 1e-10, FIG8_PERIOD / 150)
        samples = [(t, q) for t, q, _ in grid]
        self.assertGreater(choreography_defect(samples, FIG8_PERIOD), 1e-3)


class TestIntegrators(unittest.TestCase):
    def test_conservation_on_figure_eight(self):
        sys, q0, v0 = figure_eight()
        h = FIG8_PERIOD / 300
        results = {}
        for m in ('verlet', 'yoshida4', 'rk4'):
            obs, worst = conservation(sys, q0, v0)
            fixed(m, sys, q0, v0, h, 300 * 5, observe=obs)
            results[m] = worst
        for m in ('verlet', 'yoshida4'):
            self.assertLess(results[m]['L'], 1e-12, m)
        self.assertGreater(results['rk4']['L'], 1e-10)
        for m in results:
            self.assertLess(results[m]['P'], 1e-12, m)  # every method here
        self.assertLess(results['yoshida4']['E'], results['verlet']['E'])

    def test_logh_energy_and_return(self):
        sys, q0, v0 = figure_eight()
        obs, worst = conservation(sys, q0, v0)
        q, v, t, steps = logh_nbody(sys, q0, v0, FIG8_PERIOD, 0.003, observe=obs)
        self.assertLess(worst['E'], 1e-5)
        self.assertLess(worst['L'], 1e-12)

    def test_logh_reversible(self):
        sys, q0, v0 = pythagorean()
        q, v, t, n = logh_nbody(sys, q0, v0, 1.0, 0.005)
        # run the same number of steps back with the momentum flipped
        E0 = sys.energy(q0, v0)
        v = tuple(-x for x in v)
        for _ in range(n):
            dt = 0.0025 / (sys.kinetic(v) - E0)
            q = tuple(x + dt * u for x, u in zip(q, v))
            a = sys.accel(q)
            dtk = 0.005 / sys.potential_u(q)
            v = tuple(u + dtk * w for u, w in zip(v, a))
            dt = 0.0025 / (sys.kinetic(v) - E0)
            q = tuple(x + dt * u for x, u in zip(q, v))
        self.assertLess(max(abs(a - b) for a, b in zip(q, q0)), 1e-10)


class TestEqualCost(unittest.TestCase):
    def test_every_figure_eight_row_spends_its_budget(self):
        for m in ('verlet', 'yoshida4', 'rk4', 'dopri5', 'logh'):
            spent = fig8_run(m, 10, 600)['evals']
            self.assertLess(abs(spent / 600 - 1), 0.05, (m, spent))

    def test_sampling_does_not_change_the_dopri5_run(self):
        r = fig8_run('dopri5', 3, 1500)
        sys, q0, v0 = figure_eight()
        T = FIG8_PERIOD
        rtol = dopri_rtol_for(sys, q0, v0, 3 * T, 4500)
        q, v, evals = adaptive_rk(sys, q0, v0, 3 * T, rtol)
        self.assertEqual(r['evals'], evals / 3)
        self.assertEqual(r['return'], return_defect(q0, v0, q, v))
        # the sampled curve is the orbit: a real choreography to 1e-5
        self.assertLess(r['choreo'], 1e-5)


class TestPythagorean(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sys, cls.q0, cls.v0 = pythagorean()
        cls.ref = reference_grid(cls.sys, cls.q0, cls.v0, 5.0, 1e-12, 0.1)

    def test_references_agree_early(self):
        other = reference_grid(self.sys, self.q0, self.v0, 5.0, 1e-9, 0.1)
        self.assertIsNone(agreement_horizon(self.ref, other, 1e-4))

    def test_fixed_steps_fail_at_the_first_close_encounter(self):
        bad = pyth_run(self.sys, self.q0, self.v0, 'verlet', 1e-3, self.ref, t_end=5.0)
        good = pyth_run(self.sys, self.q0, self.v0, 'dopri5', 1e-9, self.ref, t_end=5.0)
        self.assertNotEqual(bad['horizon'], '5 (all)')
        self.assertLess(float(bad['horizon']), 3.0)
        self.assertEqual(good['horizon'], '5 (all)')  # never left the band
        self.assertGreater(bad['dE'], 1.0)
        self.assertLess(good['dE'], 1e-5)

    def test_fixed_step_energy_error_is_taken_at_every_step(self):
        E0 = self.sys.energy(self.q0, self.v0)
        for method, step in (('verlet', verlet), ('rk4', rk4), ('yoshida4', yoshida4)):
            q, v, worst, on_grid = self.q0, self.v0, 0.0, 0.0
            for k in range(1, 5001):
                q, v = step(self.sys.accel, q, v, 1e-3)
                dE = abs(self.sys.energy(q, v) - E0)
                worst = max(worst, dE)
                if k % 100 == 0:
                    on_grid = max(on_grid, dE)
            if method == 'verlet':
                self.assertGreater(worst, 1.05 * on_grid)  # the grid misses it
            res = pyth_run(self.sys, self.q0, self.v0, method, 1e-3, self.ref, t_end=5.0)
            self.assertAlmostEqual(res['dE'] / worst, 1.0, places=6, msg=method)

    def test_reference_extremes_are_taken_at_every_step(self):
        obs, seen = conservation(self.sys, self.q0, self.v0)
        ref = reference_grid(self.sys, self.q0, self.v0, 5.0, 1e-12, 0.1, observe=obs)
        self.assertEqual(ref, self.ref)  # observing does not change the run
        E0 = self.sys.energy(self.q0, self.v0)
        states = []
        q, v = self.q0, self.v0
        for _ in range(50):
            q, v, _, _ = dopri5(self.sys.accel, q, v, 0.1, rtol=1e-12, atol=1e-14,
                                observe=lambda t, q, v: states.append((q, v)))
        self.assertEqual(seen['E'], max(abs(self.sys.energy(q, v) - E0) for q, v in states))
        self.assertEqual(seen['rmin'], min(self.sys.min_distance(q) for q, v in states))
        grid_E = max(abs(self.sys.energy(q, v) - E0) for _, q, v in ref)
        grid_rmin = min(self.sys.min_distance(q) for _, q, _ in ref)
        self.assertGreater(seen['E'], grid_E)
        self.assertLess(seen['rmin'], grid_rmin)

    def test_escaper(self):
        sys = NBody((3.0, 4.0, 5.0))
        # a tight 4-5 binary and body 3 far away flying outward fast
        q = (50.0, 0.0, -0.2, 0.0, 0.16, 0.0)
        v = (5.0, 0.0, 0.0, -3.0, 0.0, 2.4)
        self.assertEqual(escaper(sys, q, v), 0)
        # same, but body 3 falling back in: not escaping
        v2 = (-5.0,) + v[1:]
        self.assertIsNone(escaper(sys, q, v2))

    def test_escape_watch_sees_an_escape_between_grid_points(self):
        # from t = 59.4 on, the test first passes for only 0.03 time units
        _, q, v = reference_grid(self.sys, self.q0, self.v0, 59.4, 1e-12, 0.1)[-1]
        watch, first = escape_watch(self.sys, 0.1)
        grid = reference_grid(self.sys, q, v, 2.0, 1e-12, 0.1, observe=watch)
        on_grid = next(t for t, a, b in grid if escaper(self.sys, a, b) is not None)
        states, k = [], 0
        for k in range(20):
            q, v, _, _ = dopri5(self.sys.accel, q, v, 0.1, rtol=1e-12, atol=1e-14,
                                observe=lambda t, a, b: states.append((k * 0.1 + t, a, b)))
        direct = next(t for t, a, b in states if escaper(self.sys, a, b) is not None)
        self.assertEqual(first[0], direct)
        self.assertLess(direct, on_grid - 0.5)


if __name__ == '__main__':
    unittest.main()
