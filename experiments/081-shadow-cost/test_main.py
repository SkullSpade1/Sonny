import unittest
from multiprocessing import Pool
from unittest import mock

import flow_shadow as S
import main as M
from adaptive import Counted, dopri5
from integrators import verlet
from threebody import NBody, logh_nbody, pythagorean


class Tally(NBody):
    """Counts force evaluations independently of the integrators' own counts."""
    calls = 0

    def accel(self, q):
        self.calls += 1
        return super().accel(q)


def _spent(row):
    method, setting, budget = row
    _, q, v = pythagorean()
    sys = Tally((3.0, 4.0, 5.0))
    path, evals = M.run(sys, q, v, method, setting, M.T_END)
    return row, sys.calls, evals, path[-1][0], path[-2][0]


class TestRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sys, cls.q, cls.v = pythagorean()

    def test_every_row_spends_its_budget_over_the_whole_window(self):
        with Pool() as pool:
            out = pool.map(_spent, M.ROWS, chunksize=1)
        self.assertEqual({(m, b) for m, _, b in M.ROWS},
                         {(m, b) for m in M.METHODS for b in M.BUDGETS})
        for b in M.BUDGETS:
            spent = [calls for row, calls, *_ in out if row[2] == b]
            self.assertLessEqual(max(spent), 1.05 * min(spent), b)
        for row, calls, evals, last, before in out:
            self.assertEqual(calls, evals, row)
            self.assertLess(abs(calls - row[2]) / row[2], 0.05, row)
            self.assertLess(before, M.T_END)
            self.assertGreaterEqual(last, M.T_END)

    def test_dopri5_is_070s(self):
        F = Counted(self.sys.accel)
        q, v, _, _ = dopri5(F, self.q, self.v, 3.0, rtol=1e-7, atol=1e-9)
        path, evals = M.run(self.sys, self.q, self.v, 'dopri5', 1e-7, 3.0)
        self.assertEqual((path[-1], evals), ((3.0, q, v), F.calls))

    def test_logh_is_071s(self):
        q, v, t, n = logh_nbody(self.sys, self.q, self.v, 3.0, 0.01)
        path, evals = M.run(self.sys, self.q, self.v, 'logh', 0.01, 3.0)
        self.assertEqual((path[-1], evals), ((t, q, v), n))

    def test_verlet_steps_are_069s_with_one_evaluation_each(self):
        path, evals = M.run(self.sys, self.q, self.v, 'verlet', 0.02, 3.0)
        self.assertEqual(evals, len(path))  # one per step and one to start
        for (ta, qa, va), (tb, _, _) in list(zip(path, path[1:]))[:-1]:
            h = 0.02 * M.pair_time(self.sys, qa)
            self.assertAlmostEqual(tb - ta, h, places=12)
        ta, q, v = path[0]
        for (ta, qa, va), (tb, qb, vb) in list(zip(path, path[1:]))[:50]:
            q, v = verlet(self.sys.accel, qa, va, 0.02 * M.pair_time(self.sys, qa))
            self.assertEqual((q, v), (qb, vb))

    def test_pair_time_is_the_shortest_pairs(self):
        # 1 apart with masses 1 + 3, the others far away
        sys = NBody((1.0, 3.0, 1.0))
        self.assertAlmostEqual(M.pair_time(sys, (0, 0, 1, 0, 100, 0)), 0.5)


class TestSegments(unittest.TestCase):
    def test_cover_the_run_and_are_short_at_encounters(self):
        sys, q, v = pythagorean()
        path, _ = M.run(sys, q, v, 'logh', 0.01, 3.0)
        cuts = M.segments(sys, path)
        self.assertEqual((cuts[0], cuts[-1]), (0, len(path) - 1))
        self.assertEqual(cuts, sorted(set(cuts)))
        for a, b in zip(cuts, cuts[1:]):
            close = min(sys.min_distance(s[1]) for s in path[a:b + 1]) < 0.02
            self.assertLess(path[b][0] - path[a][0], 0.05 if close else 0.25)
        self.assertGreater(len(cuts), 16)  # the encounter at 1.88 was cut up


class TestShadow(unittest.TestCase):
    """Through the first close encounter, at t = 1.88."""

    @classmethod
    def setUpClass(cls):
        cls.sys, cls.q, cls.v = pythagorean()
        cls.args = [('dopri5', 1e-7), ('verlet', 0.005), ('logh', 0.01), ('verlet', 0.3)]
        with Pool() as pool:
            cls.out = dict(zip(cls.args, pool.starmap(
                M.shadow_case, [a + (2.4,) for a in cls.args], chunksize=1)))

    def test_each_method_can_be_shadowed(self):
        for a in self.args[:3]:
            r = self.out[a]
            self.assertTrue(r['converged'], a)
            self.assertLess(r['distance'], 1e-2, a)
            self.assertGreater(r['distance'], 1e-9, a)
            self.assertLess(r['to_refined'], 1e-15, a)

    def test_the_distance_covers_every_step_and_the_ends(self):
        for a in self.args[:3]:
            r = self.out[a]
            self.assertEqual(len(r['gaps']), r['steps'] + 1)
            self.assertGreaterEqual(r['distance'], r['at_ends'])

    def test_a_failed_refinement_gives_no_distance(self):
        r = self.out[self.args[3]]
        self.assertFalse(r['converged'])
        self.assertIsNone(r['distance'])
        self.assertIsNone(r['shadow'])
        self.assertFalse(r['cut_short'])  # it stopped gaining

    def test_running_out_of_iterations_is_not_reported_as_a_failure(self):
        # a limit of 8 stopped the 50,000-evaluation logh run while it was converging
        r = M.shadow_case('logh', 0.01, 1.0, limit=0)
        self.assertFalse(r['converged'])
        self.assertTrue(r['cut_short'])


class TestGrowingWindows(unittest.TestCase):
    def test_reaches_the_same_shadow_and_measures_from_the_cheap_run(self):
        sys, q, v = pythagorean()
        path, _ = M.run(sys, q, v, 'verlet', 0.01, 2.4)
        cuts = M.segments(sys, path)
        lengths = [path[b][0] - path[a][0] for a, b in zip(cuts, cuts[1:])]
        cheap = [list(path[i][1]) + list(path[i][2]) for i in cuts]
        a = M.refine(sys, cheap, lengths)
        b = M.refine(sys, cheap, lengths, grow=(1.0, 2.0))
        self.assertTrue(a['converged'] and b['converged'])
        self.assertAlmostEqual(b['reached'], 2.0, delta=0.05)
        self.assertEqual(b['moved'], S.position_gap(b['orbit'], cheap))
        self.assertLess(abs(a['moved'] - b['moved']), 0.1 * a['moved'])


class TestResuming(unittest.TestCase):
    """075's refinement stops when one iteration gains less than 2x, even while
    it is still getting somewhere.  Stub it to control what each pass gains."""

    def passes(self, errors):
        sys, q, v = pythagorean()
        calls = []

        def stub(sys, orbit, steps, **_):
            calls.append(orbit[0][0])
            e = errors[len(calls) - 1]
            return {'orbit': [[x + 1e-6 for x in p] for p in orbit], 'steps': steps,
                    'history': [('double', e, 0), ('taylor', e, 0)],
                    'max_error': e, 'converged': e < 1e-22}
        p = list(q) + list(v)
        with mock.patch.object(S, 'refine_flow', stub):
            return M.refine(sys, [p, p], [0.1]), calls

    def test_goes_on_from_the_last_orbit_while_the_error_falls(self):
        res, calls = self.passes([1e-9, 1e-11, 1e-23])
        self.assertTrue(res['converged'])
        self.assertEqual(len(calls), 3)
        self.assertAlmostEqual(calls[2] - calls[0], 2e-6, places=9)
        self.assertEqual(len(res['history']), 6)
        self.assertAlmostEqual(res['moved'], 3e-6, places=9)

    def test_stops_when_a_pass_gains_nothing(self):
        res, calls = self.passes([1e-3, 9e-4, 1e-23])
        self.assertFalse(res['converged'])
        self.assertEqual(len(calls), 2)


class TestGaps(unittest.TestCase):
    def test_zero_against_itself_and_sees_an_offset_inside_a_segment(self):
        sys, q, v = pythagorean()
        path, _ = M.run(sys, q, v, 'dopri5', 1e-13, 1.0)
        cuts = [0, len(path) // 2, len(path) - 1]
        lengths = [path[b][0] - path[a][0] for a, b in zip(cuts, cuts[1:])]
        true = S.referee(sys, list(q) + list(v), 1.0, lengths)
        self.assertLess(max(g for _, g in M.gaps(sys, true, path, cuts, lengths)), 1e-10)
        t, qq, vv = path[3]
        path[3] = (t, (qq[0] + 0.5,) + qq[1:], vv)
        at, worst = max(M.gaps(sys, true, path, cuts, lengths), key=lambda z: z[1])
        self.assertAlmostEqual(at, t, places=9)
        self.assertAlmostEqual(worst, 0.5, places=9)


if __name__ == '__main__':
    unittest.main()
