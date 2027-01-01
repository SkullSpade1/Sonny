"""Tests for 077-growing.

067's pieces are trusted from their own tests.  These check the wider
grammar against slow versions, the growth loop, and every verdict against
065's fixpoint.
"""
import itertools
import random
import unittest

from hoare import Machine, parse_formula
from main import (
    CONSTS, Bench, candidate, family, grammar_size, grow, refuted, relations,
)
from templates import (
    BENCHMARKS, COEFFS, grammar, guess, head_samples, monomials,
    satisfiable_family,
)

M3 = Machine(3)
_BENCHES = {}
NEED = 's + s + i * (i + 1) == n * (n + 1)'


def bench(name):
    if name not in _BENCHES:
        _BENCHES[name] = Bench(name, M3)
    return _BENCHES[name]


class TestGrammar(unittest.TestCase):
    def test_size_formula_matches_enumeration(self):
        for names in (['i', 'n'], ['i', 'n', 's']):
            total = 0
            for t in (1, 2, 3):
                total += grammar_size(len(names), t)
                self.assertEqual(total, sum(1 for _ in grammar(names, t)))

    def test_same_guesses_as_067_up_to_three_terms(self):
        for name in ('sumdown', 'divide'):
            b = bench(name)
            samples = head_samples(b, b.pre_mask, 2, random.Random(1))
            old = {f for _, f in guess(b, samples)}
            new = {candidate(b, *r)[1] for t in (1, 2, 3)
                   for r in relations(b, samples, t)}
            self.assertGreater(len(new), 100)
            self.assertEqual(new, {f for f in old if f[0] == 'eq'})

    def test_five_term_relations_match_brute_force(self):
        b = bench('sumdown')
        samples = head_samples(b, b.pre_mask, 1, random.Random(0))
        mons = monomials(b.names)
        want = set()
        for idx in itertools.combinations(range(len(mons)), 5):
            vals = [[mons[i][1](st) for i in idx] for st in samples]
            for cs in itertools.product(COEFFS, repeat=5):
                if cs[0] > 0:
                    sums = [sum(c * v for c, v in zip(cs, r)) for r in vals]
                    want |= {(cs, idx, k) for k in CONSTS
                             if all((x - k) % 8 == 0 for x in sums)}
        self.assertGreater(len(want), 0)
        self.assertEqual(set(relations(b, samples, 5)), want)

    def test_masks_match_formula_masks(self):
        b = bench('sumdown')
        samples = head_samples(b, b.pre_mask, 1, random.Random(0))
        rng = random.Random(2)
        for t in (2, 4, 5):
            rels = list(relations(b, samples, t))
            for rel in rng.sample(rels, min(10, len(rels))):
                text, f = candidate(b, *rel)
                self.assertEqual(b.masks([(text, f)])[0],
                                 b.problem.space.mask(f), text)


class TestGrow(unittest.TestCase):
    def test_sumdown_is_proved_at_size_five_and_not_before(self):
        b = bench('sumdown')
        for guided in (False, True):
            o = grow(b, b.pre_mask, random.Random(77), guided)
            self.assertEqual((o.status, o.size), ('proved', 5))
            self.assertTrue(o.verdict.valid)
            self.assertTrue(all(s.bad for s in o.steps[:-1]))
            self.assertEqual(o.steps[-1].bad, 0)
            o = grow(b, b.pre_mask, random.Random(77), guided, max_size=4)
            self.assertEqual(o.status, 'gave up')

    def test_sumdown_finds_the_textbook_invariant(self):
        b = bench('sumdown')
        o = grow(b, b.pre_mask, random.Random(77))
        target = b.problem.space.mask(parse_formula(NEED))
        self.assertIn(target, b.masks(o.kept))

    def test_stops_at_the_first_size_that_works(self):
        b = bench('countdown')
        o = grow(b, b.pre_mask, random.Random(0))
        self.assertEqual((o.status, len(o.steps)), ('proved', 1))

    def test_guided_keeps_only_relations_false_at_a_bad_exit(self):
        b = bench('sumdown')
        blind = grow(b, b.pre_mask, random.Random(5), False, runs=1)
        guided = grow(b, b.pre_mask, random.Random(5), True, runs=1)
        self.assertEqual(blind.steps[0].pool, guided.steps[0].pool)
        self.assertLess(guided.steps[-1].pool, blind.steps[-1].pool)

    def test_fresh_runs_refute_a_triple_the_first_runs_miss(self):
        b = bench('mult')
        pm = b.problem.space.mask(parse_formula('m >= 0 && n <= 0'))
        first = head_samples(b, pm, 8, random.Random(77))
        self.assertFalse(refuted(b, first))
        o = grow(b, pm, random.Random(77))
        self.assertEqual(o.status, 'refuted')
        self.assertLess(len(o.steps), 3)


class TestReferee(unittest.TestCase):
    def test_refuted_triples_are_invalid(self):
        for name in BENCHMARKS:
            b = bench(name)
            for src, f in satisfiable_family(b):
                pm = b.problem.space.mask(f)
                if refuted(b, head_samples(b, pm, 8, random.Random(3))):
                    self.assertTrue(pm & ~b.exact, (name, src))

    def test_all_eight_families_sound_and_complete(self):
        for name in BENCHMARKS:
            for src, valid, o in family(bench(name), True, 77):
                self.assertFalse(o.unsound, (name, src))
                self.assertEqual(o.status, 'proved' if valid else 'refuted',
                                 (name, src))


if __name__ == '__main__':
    unittest.main()
