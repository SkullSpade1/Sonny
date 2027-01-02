import unittest
from decimal import Decimal

import flow_shadow as S
import main as M
from threebody import NBody, escaper, pythagorean, reference_grid


class TestEscapeSummary(unittest.TestCase):
    def test_final_body_and_its_first_time(self):
        seen = [(1.0, None), (2.0, 0), (3.0, None), (4.0, 0), (5.0, 0)]
        self.assertEqual(M.escape_summary(seen), (2.0, 0))

    def test_an_escape_that_does_not_last_is_not_an_ejection(self):
        self.assertEqual(M.escape_summary([(1.0, None), (2.0, 1), (3.0, None)]), (None, None))

    def test_the_final_body_wins_over_an_earlier_one(self):
        seen = [(1.0, 2), (2.0, None), (3.0, 1), (4.0, 1)]
        self.assertEqual(M.escape_summary(seen), (3.0, 1))


class TestRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sys, cls.q, cls.v = pythagorean()

    def test_the_longer_run_continues_075s(self):
        # 075's window and the longer one must be the same run
        a_steps, a = M.cheap_run(self.sys, self.q, self.v, 1e-6, 30.0)
        b_steps, b = M.cheap_run(self.sys, self.q, self.v, 1e-6, 32.0)
        self.assertEqual(a_steps, b_steps[:len(a_steps)])
        self.assertEqual(a, b[:len(a)])
        self.assertEqual(len(a_steps), 185)  # as 075 reports

    def test_cheap_runs_eject_nobody_by_70_but_a_tight_one_does(self):
        for rtol, body in ((1e-6, None), (1e-7, None), (1e-8, None), (1e-11, 0)):
            steps, cheap = M.cheap_run(self.sys, self.q, self.v, rtol, 70.0)
            seen = M.cheap_escapes(self.sys, cheap, steps, rtol)
            self.assertAlmostEqual(seen[-1][0], 70.0, places=9)
            self.assertEqual(M.escape_summary(seen)[1], body, rtol)

    def test_true_orbit_matches_075s_referee(self):
        start = list(self.q) + list(self.v)
        steps = [Decimal('0.5')] * 4
        ours, seen = M.true_orbit(self.sys, start, steps, prec=30, order=24)
        theirs = S.referee(self.sys, start, 2.0, steps, prec=30, order=24)
        self.assertEqual([list(p) for p in ours], [list(p) for p in theirs])
        self.assertAlmostEqual(seen[-1][0], 2.0, places=12)
        self.assertTrue(all(b is None for _, b in seen))


class TestShadowThroughAnEjection(unittest.TestCase):
    """A short window around the real ejection: start from an accurate run's
    state at t = 59.4 and go on cheaply for 2.8 time units."""

    @classmethod
    def setUpClass(cls):
        cls.sys, q, v = pythagorean()
        _, q, v = reference_grid(cls.sys, q, v, 59.4, 1e-12, 0.2)[-1]
        cls.start = (q, v)
        cls.out = M.shadow_case(cls.sys, q, v, 1e-6, 2.8, float_iters=2)

    def test_nobody_has_left_at_the_start(self):
        self.assertIsNone(escaper(self.sys, *self.start))

    def test_shadowed(self):
        self.assertTrue(self.out['converged'])
        self.assertLess(self.out['distance'], 1e-2)
        self.assertGreater(self.out['distance'], 1e-9)  # the cheap run has real errors
        self.assertLess(self.out['to_refined'], 1e-15)

    def test_both_eject_mass_3(self):
        self.assertEqual(self.out['cheap'][1], 0)
        self.assertEqual(self.out['shadow'][1], 0)
        self.assertAlmostEqual(self.out['cheap'][0], self.out['shadow'][0], delta=0.1)

    def test_the_true_orbit_passes_the_escape_test_before_60(self):
        # 071 and 074 looked only every 0.1 and reported 60.6
        q, v = self.start
        _, seen = M.true_orbit(self.sys, list(q) + list(v), [1.0], prec=30, order=24)
        first = next(t for t, b in seen if b is not None)
        self.assertAlmostEqual(59.4 + first, 59.76, delta=0.02)


class TestEscapeTestOnKnownMotion(unittest.TestCase):
    def test_a_body_sent_away_fast_is_named(self):
        # a tight circular pair of masses 1 and 1, and a third body leaving
        sys = NBody((1.0, 1.0, 1.0))
        u = 0.5 ** 0.5
        start = [0.5, 0, -0.5, 0, 20, 0, 0, u, 0, -u, 5, 0]
        _, seen = M.true_orbit(sys, [Decimal(x) for x in start], [Decimal(1)],
                               prec=30, order=24)
        self.assertEqual(M.escape_summary(seen)[1], 2)


if __name__ == '__main__':
    unittest.main()
