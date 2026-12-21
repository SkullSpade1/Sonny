"""Tests for 067-templates.

Houdini (066) and the fixpoint referee (065) are trusted from their own
tests; these check the three candidate sources and the shortcuts taken for
speed (fast masks, fast preimage, the entry filter) against the slow,
obviously-correct versions.
"""
import random
import unittest

from hoare import Machine, parse_formula
from houdini import houdini
from main import (
    BENCHMARKS, Bench, _slow_preimage, entry_filter, family_score,
    fixed_pool, guess, guessed_pool, head_samples, mined_pool,
    satisfiable_family,
)

M3 = Machine(3)
_BENCHES = {}


def bench(name):
    if name not in _BENCHES:
        _BENCHES[name] = Bench(name, M3)
    return _BENCHES[name]


def texts(pool):
    return {t.split('    [')[0] for t, _ in pool}


class TestShortcuts(unittest.TestCase):
    def test_fast_mask_matches_formula_mask(self):
        b = bench('mult')
        sp = b.problem.space
        samples = head_samples(b, b.pre_mask, 2, random.Random(0))
        pool = guess(b, samples)
        self.assertGreater(len(pool), 30)
        rng = random.Random(1)
        for text, f in rng.sample(pool, 30):
            self.assertEqual(b.masks([(text, f)])[0], sp.mask(f), text)

    def test_fast_preimage_matches_original(self):
        b = bench('triangle')
        rng = random.Random(2)
        n = len(b.problem.space.states)
        for _ in range(40):
            m = rng.getrandbits(n)
            self.assertEqual(b.problem.preimage(m), _slow_preimage(b.problem, m))

    def test_entry_filter_does_not_change_houdini(self):
        b = bench('triangle')
        raw = guess(b, head_samples(b, b.pre_mask, 2, random.Random(3)))
        filtered = entry_filter(b, raw, b.pre_mask)
        self.assertLess(len(filtered), len(raw))
        init, _ = b.problem.entry(b.pre_mask)
        r1 = houdini(b.problem, b.masks(raw), init)
        r2 = houdini(b.problem, b.masks(filtered), init)
        self.assertEqual(r1.inv, r2.inv)
        self.assertEqual({raw[k][1] for k in r1.kept},
                         {filtered[k][1] for k in r2.kept})


class TestMined(unittest.TestCase):
    def test_textbook_heuristics_fire(self):
        self.assertIn('(r == (i * m))', texts(mined_pool(bench('mult'))))
        tri = texts(mined_pool(bench('triangle')))
        self.assertIn('((s + s) == (i * (i + 1)))', tri)  # post[n:=i]
        self.assertIn('(i <= n)', tri)                     # relaxed guard
        self.assertIn('(0 <= i)', tri)                     # init / direction
        self.assertIn('(s == (i * i))', texts(mined_pool(bench('squares'))))

    def test_mined_proves_every_benchmark_but_sumdown(self):
        for name in BENCHMARKS:
            b = bench(name)
            v = b.prove(b.masks(mined_pool(b)))
            self.assertTrue(v.valid, name)
            self.assertEqual(v.proved, name != 'sumdown', name)

    def test_mined_is_small(self):
        for name in BENCHMARKS:
            b = bench(name)
            self.assertLess(len(mined_pool(b)), 20)
            self.assertLess(len(mined_pool(b)), len(fixed_pool(b)) + 1)

    def test_precondition_atoms_follow_the_precondition(self):
        b = bench('sumdown')
        pool = texts(mined_pool(b, parse_formula('n == 1')))
        self.assertIn('(n == 1)', pool)
        self.assertNotIn('(0 <= n)', pool)


class TestGuessed(unittest.TestCase):
    def test_samples_are_reachable_loop_heads(self):
        b = bench('mult')
        init, _ = b.problem.entry(b.pre_mask)
        reach = b.problem.reachable(init)
        sp = b.problem.space
        for st in head_samples(b, b.pre_mask, 5, random.Random(4)):
            self.assertTrue(reach >> sp.index[sp.key(st)] & 1)

    def test_every_guess_holds_on_every_sample(self):
        from hoare import holds
        b = bench('squares')
        samples = head_samples(b, b.pre_mask, 3, random.Random(5))
        for _, f in guess(b, samples):
            for st in samples:
                self.assertTrue(holds(f, st, M3))

    def test_enough_runs_prove_the_quadratic_benchmarks(self):
        for name in ('triangle', 'squares', 'mult'):
            b = bench(name)
            for seed in range(5):
                pool = guessed_pool(b, b.pre_mask, 8, random.Random(seed))
                self.assertTrue(b.prove(b.masks(pool)).proved, (name, seed))

    def test_more_runs_fewer_wrong_guesses(self):
        b = bench('squares')
        dropped = []
        for runs in (1, 3, 8):
            total = 0
            for seed in range(5):
                pool = guessed_pool(b, b.pre_mask, runs, random.Random(seed))
                v = b.prove(b.masks(pool))
                total += len(pool) - len(v.result.kept)
            dropped.append(total)
        self.assertGreater(dropped[0], dropped[1])
        self.assertGreater(dropped[1], dropped[2])


class TestFamilies(unittest.TestCase):
    def test_contradictions_removed(self):
        b = bench('triangle')
        fam = [src for src, _ in satisfiable_family(b)]
        self.assertNotIn('n == 0 && n >= 1', fam)
        self.assertIn('n >= 0', fam)
        self.assertEqual(len(fam), 21)

    def test_no_source_is_ever_unsound(self):
        rng = random.Random(6)
        for name in ('triangle', 'sumdown', 'countdown'):
            b = bench(name)
            for pool_for_pre in (lambda f, pm: fixed_pool(b),
                                 lambda f, pm: mined_pool(b, f),
                                 lambda f, pm: guessed_pool(b, pm, 8, rng)):
                _, valid, proved, unsound, _ = family_score(b, pool_for_pre)
                self.assertEqual(unsound, 0, name)
                self.assertLessEqual(proved, valid)

    def test_sumdown_needs_a_five_term_invariant(self):
        b = bench('sumdown')
        need = ('needed', parse_formula('s + s + i * (i + 1) == n * (n + 1)'))
        self.assertFalse(b.prove(b.masks(fixed_pool(b))).proved)
        self.assertFalse(b.prove(b.masks(mined_pool(b))).proved)
        self.assertTrue(b.prove(b.masks(mined_pool(b) + [need])).proved)


if __name__ == '__main__':
    unittest.main()
