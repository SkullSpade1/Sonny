"""Tests for 066-houdini.

Houdini is checked against exact answers from 065's machinery: proved
triples must be valid by the fixpoint wlp, the inferred invariant must be
inductive and contain the exact reachable set, and on small pools it must be
precisely the largest inductive subset that brute force finds.
"""
import random
import unittest

from hoare import Machine, parse_formula, parse_program
from main import (
    BENCHMARKS, LoopProblem, Space, brute_force_largest, candidate_pool,
    completeness, houdini, inputs_of, precondition_family, prove, setup,
    split_loop,
)

M3 = Machine(3)


class TestPlumbing(unittest.TestCase):
    def test_space_masks(self):
        sp = Space(['x'], M3)
        m = sp.mask(parse_formula('x >= 0'))
        self.assertEqual(sp.count(m), 4)
        self.assertEqual([sp.states[i]['x'] for i in sp.members(m)], [0, 1, 2, 3])

    def test_split_loop(self):
        p = parse_program('x := 0; while x < 2 do x := x + 1 end')
        pre, loop = split_loop(p)
        self.assertEqual(pre[0], 'assign')
        self.assertEqual(loop[0], 'while')
        self.assertIsNone(split_loop(loop)[0])
        with self.assertRaises(ValueError):
            split_loop(parse_program('x := 1'))

    def test_inputs(self):
        d = setup('mult', M3)
        self.assertEqual(inputs_of(d['prog']), ['m', 'n'])
        self.assertEqual(inputs_of(setup('divide', M3)['prog']), ['d', 'x'])

    def test_pool_parses_and_has_templates(self):
        pool = candidate_pool(['i', 'm', 'n', 'r'], {0, 1})
        texts = [t for t, _ in pool]
        self.assertIn('r == i * m', texts)
        self.assertIn('i <= n', texts)
        self.assertEqual(len(texts), len(set(texts)))

    def test_reachable_is_exact(self):
        p = parse_program('i := 0; while i < 3 do i := i + 1 end')
        lp = LoopProblem(p, ['i'], M3)
        init, _ = lp.entry(lp.space.full)
        reach = lp.reachable(init)
        self.assertEqual(sorted(lp.space.states[k]['i'] for k in lp.space.members(reach)),
                         [0, 1, 2, 3])


class TestHoudini(unittest.TestCase):
    def test_result_is_inductive_and_contains_reach(self):
        for name in BENCHMARKS:
            d = setup(name, M3)
            lp = d['problem']
            init, _ = lp.entry(d['pre_mask'])
            res = houdini(lp, d['masks'], init)
            self.assertIsNotNone(res, name)
            self.assertTrue(lp.inductive(res.inv, init), name)
            reach = lp.reachable(init)
            self.assertEqual(reach & ~res.inv, 0, name)

    def test_matches_brute_force_largest_subset(self):
        rng = random.Random(1)
        for _ in range(25):
            name = rng.choice(list(BENCHMARKS))
            d = setup(name, M3)
            lp = d['problem']
            idx = rng.sample(range(len(d['pool'])), 9)
            sub = [d['masks'][k] for k in idx]
            init, _ = lp.entry(d['pre_mask'])
            res = houdini(lp, sub, init)
            best, union = brute_force_largest(lp, sub, init)
            self.assertIsNotNone(res)
            # Houdini's theorem: the union of inductive subsets is inductive,
            # so it is the unique largest one, and Houdini finds it.
            self.assertEqual(sorted(res.kept), sorted(best))
            self.assertEqual(sorted(best), union)

    def test_body_failure_means_no_invariant(self):
        p = parse_program('while x < 2 do assert x != 0; x := x + 1 end')
        lp = LoopProblem(p, ['x'], M3)
        init = lp.space.mask(parse_formula('x == 0'))
        self.assertIsNone(houdini(lp, [lp.space.full], init))
        # ...but from x == 1 the failing state is unreachable and true works
        init = lp.space.mask(parse_formula('x == 1'))
        pool = [lp.space.mask(parse_formula('x >= 1'))]
        self.assertEqual(houdini(lp, pool, init).kept, [0])


class TestProofs(unittest.TestCase):
    def test_benchmarks(self):
        expected = {'mult': True, 'countdown': True, 'lockstep': True,
                    'divide': True, 'triangle': False}
        for name, want in expected.items():
            d = setup(name, M3)
            v = prove(d['problem'], d['masks'], d['pre_mask'], d['post_mask'], d['exact'])
            self.assertTrue(v.valid, name)
            self.assertEqual(v.proved, want, name)

    def test_mult_invariant_is_exactly_reach(self):
        d = setup('mult', M3)
        v = prove(d['problem'], d['masks'], d['pre_mask'], d['post_mask'], d['exact'])
        self.assertEqual(v.result.inv, v.reach)
        kept = {d['pool'][k][0] for k in v.result.kept}
        self.assertIn('r == i * m', kept)
        self.assertIn('i <= n', kept)

    def test_one_template_fixes_triangle(self):
        d = setup('triangle', M3)
        lp = d['problem']
        extra = lp.space.mask(parse_formula('s + s == i * (i + 1)'))
        v = prove(lp, d['masks'] + [extra], d['pre_mask'], d['post_mask'], d['exact'])
        self.assertTrue(v.proved)

    def test_invalid_precondition_not_proved(self):
        d = setup('mult', M3)
        pm = d['problem'].space.mask(parse_formula('n <= (0 - 1)'))
        v = prove(d['problem'], d['masks'], pm, d['post_mask'], d['exact'])
        self.assertFalse(v.valid)
        self.assertFalse(v.proved)


class TestCompleteness(unittest.TestCase):
    def test_never_unsound_and_counts(self):
        table = {name: completeness(name, M3) for name in BENCHMARKS}
        for name, (n, valid, proved, unsound) in table.items():
            self.assertEqual(unsound, 0, name)
            self.assertLessEqual(proved, valid, name)
        # complete on four benchmarks; triangle misses exactly n>=0, n>=1
        # and their conjunction
        for name in ('mult', 'countdown', 'lockstep', 'divide'):
            self.assertEqual(table[name][1], table[name][2], name)
        self.assertEqual(table['triangle'][1] - table['triangle'][2], 3)

    def test_divide_is_partially_correct_everywhere(self):
        # q*d + r == x is maintained modulo 2^W whatever d is, and the loop
        # exits only with r < d, so every precondition is valid (some states
        # diverge, which partial correctness allows).
        d = setup('divide', M3)
        self.assertEqual(d['exact'], d['problem'].space.full)

    def test_family_shape(self):
        fam = precondition_family(['n'])
        self.assertEqual(fam[0], 'true')
        self.assertEqual(len(fam), 29)


if __name__ == '__main__':
    unittest.main()
