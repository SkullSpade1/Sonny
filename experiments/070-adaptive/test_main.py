"""Tests for 070-adaptive.

Dormand-Prince is checked against its own theory (orders 5 and 4 on fixed
steps, first-same-as-last, error control that tightens with the
tolerance); the logH leapfrog against the exact Kepler orbit and its
claimed symmetries; and the comparison's headline claims on short runs.
"""
import math
import unittest

from integrators import Kepler, Oscillator
from main import (
    Counted, dopri5, dopri_tolerance_for, dp_step, logh, logh_step,
    naive_adaptive_verlet, naive_eta_for, reversibility, run,
)


def osc_fixed(h, n, which):
    """Dormand-Prince on the oscillator at a fixed step, 5th or 4th order."""
    y = (1.0, 0.0)
    for _ in range(n):
        y5, y4, _ = dp_step(Oscillator.force, y, h)
        y = y5 if which == 5 else y4
    return y


class TestDormandPrince(unittest.TestCase):
    def test_orders(self):
        T = 1.0
        for which, order in ((5, 5), (4, 4)):
            errs = []
            for n in (8, 16, 32, 64):
                q, p = osc_fixed(T / n, n, which)
                errs.append(math.hypot(q - math.cos(T), p + math.sin(T)))
            for a, b in zip(errs, errs[1:]):
                self.assertAlmostEqual(math.log2(a / b), order, delta=0.25)

    def test_tableau_consistency(self):
        from main import DP_A, DP_B4, DP_B5, DP_C
        self.assertAlmostEqual(sum(DP_B5), 1.0, places=14)
        self.assertAlmostEqual(sum(DP_B4), 1.0, places=14)
        for c, row in zip(DP_C, DP_A):
            self.assertAlmostEqual(sum(row), c, places=14)

    def test_fsal(self):
        y = (0.7, -0.2, 0.1, 1.1)
        y5, _, k7 = dp_step(Kepler.force, y, 0.05)
        f = tuple(y5[2:]) + tuple(Kepler.force(y5[:2]))
        for a, b in zip(k7, f):
            self.assertAlmostEqual(a, b, places=12)

    def test_reaches_end_and_tightens(self):
        q0, p0 = Kepler.initial(0.5)
        errs = []
        for rtol in (1e-5, 1e-7, 1e-9):
            seen = []
            q, p, acc, rej = dopri5(Kepler.force, q0, p0, 2 * math.pi, rtol=rtol,
                                    atol=rtol * 1e-2, observe=lambda t, q, p: seen.append(t))
            self.assertAlmostEqual(seen[-1], 2 * math.pi, places=12)
            errs.append(math.hypot(q[0] - q0[0], q[1] - q0[1]))
        self.assertGreater(errs[0], errs[1])
        self.assertGreater(errs[1], errs[2])

    def test_counts_force_evaluations(self):
        F = Counted(Kepler.force)
        q0, p0 = Kepler.initial(0.3)
        _, _, acc, rej = dopri5(F, q0, p0, 1.0, rtol=1e-6)
        # 7 for the first attempt, then 6 per attempt (FSAL; a retry reuses
        # the still-valid first stage)
        self.assertEqual(F.calls, 1 + 6 * (acc + rej))


class TestLogH(unittest.TestCase):
    def test_energy_and_shape_to_roundoff(self):
        for e in (0.5, 0.9, 0.99):
            q0, p0 = Kepler.initial(e)
            E0 = Kepler.energy(q0, p0)
            worst = [0.0, 0.0]

            def obs(t, q, p):
                worst[0] = max(worst[0], abs(Kepler.energy(q, p) - E0))
                worst[1] = max(worst[1], abs(math.hypot(*Kepler.runge_lenz(q, p)) - e))
            logh(Kepler.force, q0, p0, 20 * 2 * math.pi, 2 * math.pi / 200, observe=obs)
            self.assertLess(worst[0], 1e-11, e)
            self.assertLess(worst[1], 1e-11, e)

    def test_physical_time_tracks_the_exact_orbit(self):
        e = 0.9
        q0, p0 = Kepler.initial(e)
        worst = [0.0]

        def obs(t, q, p):
            qe, _ = Kepler.exact(e, t)
            worst[0] = max(worst[0], math.hypot(q[0] - qe[0], q[1] - qe[1]))
        logh(Kepler.force, q0, p0, 2 * math.pi, 2 * math.pi / 400, observe=obs)
        self.assertLess(worst[0], 1e-3)

    def test_steps_per_orbit_match_fictitious_period(self):
        # ds = U dt, and the time-average of 1/r over an orbit is 1/a = 1,
        # so one orbit is 2 pi of fictitious time whatever e is.
        for e in (0.3, 0.9):
            q0, p0 = Kepler.initial(e)
            _, _, t, steps = logh(Kepler.force, q0, p0, 2 * math.pi, 2 * math.pi / 300)
            self.assertLessEqual(abs(steps - 300), 1)

    def test_reversible(self):
        self.assertLess(reversibility('logh'), 1e-10)


class TestComparison(unittest.TestCase):
    def test_adaptive_non_symplectic_methods_drift(self):
        for m in ('dopri5', 'naive_av'):
            r = run(m, 0.9, 40, 400)
            self.assertGreater(r['last'], 1.5 * r['first'], m)
        self.assertGreater(reversibility('dopri5'), 1e-4)
        self.assertGreater(reversibility('naive_av'), 1e-4)

    def test_budgets_are_honoured(self):
        self.assertAlmostEqual(run('logh', 0.9, 5, 400)['evals'], 400, delta=2)
        self.assertAlmostEqual(run('verlet', 0.9, 5, 400)['evals'], 400, delta=1)
        self.assertAlmostEqual(run('dopri5', 0.9, 5, 400)['evals'], 400, delta=40)
        self.assertGreater(naive_eta_for(0.9, 400), 0)
        self.assertGreater(dopri_tolerance_for(0.9, 400), 0)

    def test_cost_spent_over_the_whole_run_is_within_5_percent(self):
        # A step parameter tuned on the first two orbits drifts off budget
        # as the orbit itself drifts, so this needs more than a few orbits.
        for m in ('verlet', 'dopri5', 'naive_av', 'logh'):
            spent = run(m, 0.99, 30, 1000)['evals']
            self.assertLess(abs(spent / 1000 - 1), 0.05, (m, spent))

    def test_equal_cost_ranking_at_high_eccentricity(self):
        rs = {m: run(m, 0.9, 30, 400) for m in ('verlet', 'dopri5', 'naive_av', 'logh')}
        self.assertLess(rs['logh']['last'], 1e-10)
        self.assertLess(rs['dopri5']['last'], rs['verlet']['last'])
        self.assertLess(rs['logh']['last'], rs['dopri5']['last'])
        # angular momentum: exact for every Verlet-family method, not for RK
        for m in ('verlet', 'naive_av', 'logh'):
            self.assertLess(rs[m]['dL'], 1e-10, m)
        self.assertGreater(rs['dopri5']['dL'], 1e-8)

    def test_naive_adaptive_verlet_runs_to_end(self):
        q0, p0 = Kepler.initial(0.5)
        seen = []
        naive_adaptive_verlet(Kepler.force, q0, p0, 3.0, 0.05,
                              observe=lambda t, q, p: seen.append(t))
        self.assertAlmostEqual(seen[-1], 3.0, places=12)


if __name__ == '__main__':
    unittest.main()
