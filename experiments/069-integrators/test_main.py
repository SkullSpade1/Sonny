"""Tests for 069-integrators.

The oracles are checked first (the Kepler solution really is an orbit with
the right energy, angular momentum and period), then every integrator is
held to them: convergence order, exact shadow invariants in rational
arithmetic, bounded vs drifting energy, reversibility and symplecticity.
"""
import math
import unittest
from fractions import Fraction

from main import (
    FORCE_EVALS, INTEGRATORS, YOSHIDA_W0, YOSHIDA_W1, Kepler, Oscillator,
    convergence_order, det, exact_steps, integrate, kepler_run,
    reversibility, shadow_energy, step_jacobian, symplectic_defect,
)


class TestOracles(unittest.TestCase):
    def test_oscillator_exact_conserves_energy(self):
        for t in (0.0, 0.3, 2.0, 17.5):
            q, p = Oscillator.exact((1.0,), (0.5,), t)
            self.assertAlmostEqual(Oscillator.energy(q, p), 0.625, places=12)

    def test_kepler_exact_is_an_orbit(self):
        for e in (0.0, 0.3, 0.5, 0.9):
            q0, p0 = Kepler.initial(e)
            E0 = Kepler.energy(q0, p0)
            L0 = Kepler.angular_momentum(q0, p0)
            self.assertAlmostEqual(E0, -0.5, places=12)  # semi-major axis 1
            for t in (0.0, 0.7, 2.5, 4.0, 2 * math.pi):
                q, p = Kepler.exact(e, t)
                self.assertAlmostEqual(Kepler.energy(q, p), E0, places=10)
                self.assertAlmostEqual(Kepler.angular_momentum(q, p), L0, places=10)
            q, p = Kepler.exact(e, 2 * math.pi)
            self.assertAlmostEqual(q[0], q0[0], places=10)
            self.assertAlmostEqual(q[1], q0[1], places=10)

    def test_kepler_exact_matches_a_fine_integration(self):
        e = 0.5
        q0, p0 = Kepler.initial(e)
        n = 20000
        T = 1.3
        q, p, _ = integrate(INTEGRATORS['rk4'][0], Kepler.force, q0, p0, T / n, n)
        qe, pe = Kepler.exact(e, T)
        self.assertLess(max(abs(a - b) for a, b in zip(q + p, qe + pe)), 1e-10)

    def test_runge_lenz_is_eccentricity(self):
        for e in (0.1, 0.5, 0.8):
            A = Kepler.runge_lenz(*Kepler.initial(e))
            self.assertAlmostEqual(math.hypot(*A), e, places=12)
            self.assertAlmostEqual(A[1], 0.0, places=12)


class TestOrder(unittest.TestCase):
    def test_measured_orders(self):
        for name, (_, order, _) in INTEGRATORS.items():
            _, slopes = convergence_order(name)
            for s in slopes:
                self.assertAlmostEqual(s, order, delta=0.1, msg=name)

    def test_yoshida_weights(self):
        self.assertAlmostEqual(2 * YOSHIDA_W1 + YOSHIDA_W0, 1.0, places=14)
        self.assertAlmostEqual(2 * YOSHIDA_W1 ** 3 + YOSHIDA_W0 ** 3, 0.0, places=14)
        self.assertLess(YOSHIDA_W0, 0)  # the backward step in the middle

    def test_force_eval_table_covers_all(self):
        self.assertEqual(set(FORCE_EVALS), set(INTEGRATORS))


class TestShadowEnergy(unittest.TestCase):
    def test_exactly_conserved_in_rationals(self):
        for name in ('verlet', 'symp_euler'):
            for h in (Fraction(1, 2), Fraction(1, 3), Fraction(3, 7)):
                H = shadow_energy(name, h)
                traj = exact_steps(name, h, Fraction(2), Fraction(-1), 200)
                vals = {H(q, p) for q, p in traj}
                self.assertEqual(len(vals), 1, (name, h))
                # ...while the true energy is not conserved
                self.assertGreater(len({q * q + p * p for q, p in traj}), 100)

    def test_euler_has_no_such_invariant(self):
        # Explicit Euler multiplies q^2 + p^2 by exactly 1 + h^2 every step.
        h = Fraction(1, 4)
        traj = exact_steps('euler', h, Fraction(1), Fraction(0), 20)
        for (q0, p0), (q1, p1) in zip(traj, traj[1:]):
            self.assertEqual(q1 * q1 + p1 * p1, (1 + h * h) * (q0 * q0 + p0 * p0))

    def test_unknown(self):
        with self.assertRaises(ValueError):
            shadow_energy('rk4', Fraction(1, 2))


class TestLongRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {name: kepler_run(name, 0.5, 2 * math.pi / 200, 200,
                                     samples=4, window=50)
                    for name in INTEGRATORS}

    def test_symplectic_energy_bounded(self):
        for name in ('symp_euler', 'verlet', 'yoshida4'):
            k = self.runs[name]
            self.assertLess(k['last_max'], 1.2 * k['first_max'], name)
            self.assertIsNone(k['escaped'])

    def test_rk4_energy_drifts(self):
        k = self.runs['rk4']
        self.assertGreater(k['last_max'], 2 * k['first_max'])
        ds = [r['dE'] for r in k['rows']]
        self.assertTrue(all(d < 0 for d in ds))
        self.assertEqual(ds, sorted(ds, reverse=True))  # monotone decay

    def test_euler_escapes(self):
        self.assertIsNotNone(self.runs['euler']['escaped'])

    def test_angular_momentum(self):
        # Every method here except Euler and RK4 conserves L to roundoff on
        # a central force: each kick is parallel to q and each drift to p.
        for name in ('symp_euler', 'verlet', 'yoshida4'):
            self.assertLess(abs(self.runs[name]['rows'][-1]['dL']), 1e-12, name)
        self.assertGreater(abs(self.runs['rk4']['rows'][-1]['dL']), 1e-8)

    def test_rk4_equal_cost_collapse_and_escape(self):
        k = kepler_run('rk4', 0.5, 2 * math.pi / 50, 700, samples=7)
        self.assertIsNotNone(k['escaped'])
        v = kepler_run('verlet', 0.5, 2 * math.pi / 200, 700, samples=7)
        self.assertIsNone(v['escaped'])


class TestGeometry(unittest.TestCase):
    def test_reversibility(self):
        self.assertLess(reversibility('verlet'), 1e-9)
        self.assertLess(reversibility('yoshida4'), 1e-9)
        # symplectic is not the same as symmetric: symplectic Euler is not
        # time-reversible, and neither is RK4
        self.assertGreater(reversibility('symp_euler'), 1e-3)
        self.assertGreater(reversibility('rk4'), 1e-3)

    def test_symplectic_jacobians(self):
        q0, p0 = Kepler.initial(0.5)
        for name, (_, _, symp) in INTEGRATORS.items():
            m = step_jacobian(name, q0, p0, 0.05)
            if symp:
                self.assertLess(symplectic_defect(m), 1e-8, name)
                self.assertAlmostEqual(det(m), 1.0, places=8, msg=name)
            else:
                self.assertGreater(symplectic_defect(m), 1e-7, name)

    def test_det(self):
        self.assertAlmostEqual(det([[2, 0], [0, 3]]), 6.0)
        self.assertAlmostEqual(det([[0, 1], [1, 0]]), -1.0)
        self.assertAlmostEqual(det([[1, 2], [2, 4]]), 0.0)


if __name__ == '__main__':
    unittest.main()
