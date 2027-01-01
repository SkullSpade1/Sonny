import random
import unittest
from decimal import Decimal

import main as M
from threebody import pythagorean


def full_min_norm(D, e, F=None):
    """Brute force: build A explicitly (with one time column per segment if
    F is given) and solve A A^T lambda = -e."""
    n, d = len(D), len(e[0])
    cols = d * (n + 1) + (n if F else 0)
    A = []
    for k in range(n):
        for i in range(d):
            row = [0.0] * cols
            for j in range(d):
                row[k * d + j] = -D[k][i][j]
            row[(k + 1) * d + i] = 1.0
            if F:
                row[d * (n + 1) + k] = -F[k][i]
            A.append(row)
    r = [-x for ek in e for x in ek]
    lam = M.solve(M.mat_mul(A, M.transpose(A)), r)
    x = M.mat_vec(M.transpose(A), lam)
    phi = [x[k * d:(k + 1) * d] for k in range(n + 1)]
    return (phi, x[d * (n + 1):]) if F else phi


class TestLinearAlgebra(unittest.TestCase):
    def test_solve(self):
        a = [[2.0, 1.0], [1.0, 3.0]]
        x = M.solve(a, [3.0, 5.0])
        self.assertAlmostEqual(x[0], 0.8)
        self.assertAlmostEqual(x[1], 1.4)
        X = M.solve(a, [[1.0, 0.0], [0.0, 1.0]])
        self.assertAlmostEqual(M.mat_mul(a, X)[0][1], 0.0)

    def test_min_norm_matches_brute_force(self):
        rng = random.Random(3)
        d, n = 3, 5
        D = [[[rng.gauss(0, 1.5) for _ in range(d)] for _ in range(d)] for _ in range(n)]
        e = [[rng.gauss(0, 1) for _ in range(d)] for _ in range(n)]
        phi = M.min_norm_corrections(D, e)
        ref = full_min_norm(D, e)
        for a, b in zip(phi, ref):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=9)
        for k in range(n):  # the constraints hold
            pred = M.mat_vec(D[k], phi[k])
            for a, b, c in zip(phi[k + 1], pred, e[k]):
                self.assertAlmostEqual(a - b, -c, places=10)

    def test_min_norm_with_retiming_matches_brute_force(self):
        rng = random.Random(4)
        d, n = 3, 4
        D = [[[rng.gauss(0, 1.5) for _ in range(d)] for _ in range(d)] for _ in range(n)]
        e = [[rng.gauss(0, 1) for _ in range(d)] for _ in range(n)]
        F = [[rng.gauss(0, 1) for _ in range(d)] for _ in range(n)]
        phi, tau = M.min_norm_corrections(D, e, F)
        ref_phi, ref_tau = full_min_norm(D, e, F)
        for a, b in zip(tau, ref_tau):
            self.assertAlmostEqual(a, b, places=9)
        for a, b in zip(phi, ref_phi):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=9)


class TestFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sys, q, v = pythagorean()
        cls.state = list(q) + list(v)

    def test_jacobian_matches_finite_differences(self):
        J = M.flow_jacobian(self.sys, self.state, 0.2)
        eps = 1e-6
        for j in (0, 5, 9):
            sp, sm = list(self.state), list(self.state)
            sp[j] += eps
            sm[j] -= eps
            fp, fm = M.flow(self.sys, sp, 0.2), M.flow(self.sys, sm, 0.2)
            for i in range(12):
                self.assertAlmostEqual((fp[i] - fm[i]) / (2 * eps), J[i][j], delta=1e-7)

    def test_double_and_taylor_flows_agree(self):
        tay = M.Taylor(self.sys.m, prec=30, order=24)
        a = M.flow(self.sys, self.state, 0.5)
        b = M.taylor_flow(tay, [Decimal(x) for x in self.state], 0.5)
        self.assertLess(max(abs(x - float(y)) for x, y in zip(a, b)), 1e-10)


class TestShadowing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sys, cls.q, cls.v = pythagorean()
        cls.dt = 0.2
        cls.cheap = M.pseudo_orbit(cls.sys, cls.q, cls.v, 2.0, cls.dt, 1e-5)
        cls.res = M.refine_flow(cls.sys, cls.cheap, cls.dt, prec=30, order=24)

    def test_cheap_run_has_real_errors(self):
        e = M.errors_float(self.sys, self.cheap, self.dt)
        self.assertGreater(M.biggest(e)[0], 1e-9)

    def test_refinement_converges(self):
        self.assertTrue(self.res['converged'])
        self.assertLess(self.res['max_error'], 1e-17)

    def test_referee_confirms_the_shadow(self):
        start = [Decimal(x) for x in self.res['orbit'][0]]
        steps = self.res['steps']  # retimed segment lengths
        true_orbit = M.referee(self.sys, start, 2.0, steps, prec=30, order=24)
        to_cheap = max(g for _, g in M.gaps_by_time(true_orbit, self.cheap, steps))
        to_refined = max(g for _, g in M.gaps_by_time(true_orbit, self.res['orbit'], steps))
        self.assertLess(to_refined, 1e-15)
        self.assertLess(to_cheap, 2 * self.res['delta'] + 1e-15)

    def test_every_step_is_never_below_segment_ends(self):
        steps = [self.dt] * (len(self.cheap) - 1)
        shadow = M.referee(self.sys, self.res['orbit'][0], 2.0, self.res['steps'],
                           prec=30, order=24)
        ends = M.gaps_by_time(shadow, self.cheap, self.res['steps'])
        inside = M.gaps_inside(self.sys, shadow, self.cheap, steps, self.res['steps'],
                               1e-5, prec=30, order=24)
        both = M.every_step(ends, inside)
        self.assertGreater(len(inside), 2 * len(steps))
        self.assertGreaterEqual(max(g for _, g in both), max(g for _, g in ends))
        # the inside points reach each segment end and agree with it there
        for t, g in ends[1:]:
            at = min(inside, key=lambda z: abs(z[0] - t))
            self.assertAlmostEqual(at[0], t, delta=1e-8)
            self.assertAlmostEqual(at[1], g, delta=1e-12)

    def test_a_peak_inside_a_segment_is_seen(self):
        # one segment through the t = 3.8 encounter: the gap peaks
        # there at over twice its value at t = 4
        start = list(self.q) + list(self.v)
        cheap = M.pseudo_orbit_on(self.sys, self.q, self.v, [4.0], 1e-5)
        shadow = M.referee(self.sys, start, 4.0, [4.0], prec=30, order=24)
        ends = M.gaps_by_time(shadow, cheap, [4.0])
        inside = M.gaps_inside(self.sys, shadow, cheap, [4.0], [4.0], 1e-5, prec=30, order=24)
        t, gap, _, _ = max(inside, key=lambda z: z[1])
        self.assertGreater(gap, 2 * max(g for _, g in ends))
        # independent check of the peak: both orbits integrated straight to it
        seen = []
        M.dopri5(self.sys.accel, self.q, self.v, 4.0, rtol=1e-5, atol=1e-7,
                 observe=lambda s, q, v: seen.append((s, q)))
        s, q = min(seen, key=lambda z: abs(z[0] - t))
        true = M.taylor_flow(M.Taylor(self.sys.m, prec=30, order=24),
                             [Decimal(x) for x in start], s)
        self.assertAlmostEqual(gap, max(abs(float(a) - b) for a, b in zip(true[:6], q)),
                               delta=1e-12)

    def test_closest_encounter_matches_direct_integration(self):
        start = list(self.q) + list(self.v)
        cheap = M.pseudo_orbit_on(self.sys, self.q, self.v, [2.0], 1e-5)
        shadow = [[Decimal(x) for x in start]]
        t, _, apart, pair_gap = min(
            M.gaps_inside(self.sys, shadow, cheap, [2.0], [2.0], 1e-5, prec=30, order=24),
            key=lambda z: z[2])
        seen = []
        M.dopri5(self.sys.accel, self.q, self.v, 2.0, rtol=1e-5, atol=1e-7,
                 observe=lambda s, q, v: seen.append((s, q)))
        s, q = min(seen, key=lambda z: self.sys.min_distance(z[1]))
        self.assertAlmostEqual(t, s, delta=1e-12)
        self.assertAlmostEqual(apart, self.sys.min_distance(q), delta=1e-15)
        true = [float(x) for x in M.taylor_flow(
            M.Taylor(self.sys.m, prec=30, order=24), shadow[0], s)[:6]]
        i, j = min(((0, 1), (0, 2), (1, 2)),
                   key=lambda p: (q[2 * p[0]] - q[2 * p[1]]) ** 2
                   + (q[2 * p[0] + 1] - q[2 * p[1] + 1]) ** 2)
        direct = max(abs((true[2 * j + c] - true[2 * i + c]) - (q[2 * j + c] - q[2 * i + c]))
                     for c in (0, 1))
        self.assertAlmostEqual(pair_gap, direct, delta=1e-12)
        self.assertGreater(pair_gap, 1e-9)

    def test_a_true_orbit_barely_moves(self):
        truth = M.referee(self.sys, list(self.q) + list(self.v), 1.0, self.dt, prec=30, order=24)
        res = M.refine_flow(self.sys, [[float(x) for x in p] for p in truth], self.dt,
                            prec=30, order=24)
        self.assertLess(res['delta'], 1e-13)

    def test_a_jump_is_not_shadowed_closely(self):
        bad = [list(p) for p in self.cheap]
        bad[5][0] += 0.01  # one body jumps 0.01 at t = 1
        res = M.refine_flow(self.sys, bad, self.dt, prec=30, order=24)
        self.assertFalse(res['converged'] and res['delta'] < 1e-3)


if __name__ == '__main__':
    unittest.main()
