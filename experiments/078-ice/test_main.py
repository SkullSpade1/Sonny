"""Tests for 078-ice.

065-077's pieces are trusted from their own tests.  These check the teacher's
counterexamples, the learner against an exhaustive answer, and every verdict
against 065's fixpoint.
"""
import random
import unittest

from growing import candidate, grammar_size, grow
from hoare import Machine, parse_formula
from main import (
    Learner, base_atoms, ice, teacher, tried_by_growing,
)
from templates import BENCHMARKS, Bench, grammar, satisfiable_family

M3 = Machine(3)
_BENCHES = {}


def bench(name):
    if name not in _BENCHES:
        _BENCHES[name] = Bench(name, M3)
    return _BENCHES[name]


def smallest_size(b, pre_mask, max_size):
    """Smallest grammar size at which some conjunction proves the triple,
    by running Houdini on the whole grammar.  None if there is none."""
    masks = [a.mask for a in base_atoms(b)]
    for size in range(max_size + 1):
        if size:
            masks += b.masks([candidate(b, *rel) for rel in grammar(b.names, size)
                              if len(rel[1]) == size])
        if b.prove(masks, pre_mask).proved:
            return size
    return None


class TestTeacher(unittest.TestCase):
    def test_each_kind_of_counterexample_is_real(self):
        b = bench('sumdown')
        p = b.problem
        init, _ = p.entry(b.pre_mask)
        rng = random.Random(1)
        seen = set()
        for _ in range(200):
            inv = rng.getrandbits(len(p.space.states)) | rng.choice((0, init))
            if rng.random() < 0.5:
                inv &= p.b | b.post_mask  # no bad exit, so steps get checked
                inv |= init
            kind, s, t = teacher(b, init, inv, rng)
            seen.add(kind)
            if kind == 'pos':
                self.assertTrue(init >> s & 1 and not inv >> s & 1)
            elif kind == 'neg':
                self.assertTrue(inv >> s & 1)
                self.assertFalse(p.b >> s & 1 or b.post_mask >> s & 1)
            else:
                self.assertTrue(inv >> s & 1 and p.b >> s & 1)
                self.assertEqual(p.succ[s], t)
                self.assertFalse(inv >> t & 1)
        self.assertEqual(seen, {'pos', 'neg', 'imp'})

    def test_accepts_exactly_the_proofs(self):
        b = bench('sumdown')
        init, _ = b.problem.entry(b.pre_mask)
        text = 's + s + i * (i + 1) == n * (n + 1)'
        need = b.problem.space.mask(parse_formula(text))
        bounds = b.problem.space.mask(parse_formula('0 <= i'))
        rng = random.Random(0)
        self.assertIsNone(teacher(b, init, need & bounds, rng))
        self.assertIsNotNone(teacher(b, init, need, rng))


class TestLearner(unittest.TestCase):
    def test_atoms_agree_with_their_formulas(self):
        b = bench('sumdown')
        ln = Learner(b)
        for _ in range(3):
            ln.widen()
            list(ln.stream)
        rng = random.Random(3)
        for a in rng.sample(ln.live, 40) + base_atoms(b):
            mask = b.problem.space.mask(a.formula)
            self.assertEqual(a.mask, mask)
            for x in rng.sample(range(512), 40):
                self.assertEqual(a.at(x), bool(mask >> x & 1))

    def test_tried_counts_the_whole_grammar_when_it_is_exhausted(self):
        b = bench('sumdown')
        ln = Learner(b)
        want = len(base_atoms(b))
        self.assertEqual(ln.tried, want)
        ln.positive(0)
        for size in (1, 2, 3):
            ln.widen()
            list(ln.stream)
            want += grammar_size(3, size)
            self.assertEqual(ln.tried, want)

    def test_order_changes_the_sequence_but_not_the_relations(self):
        b = bench('sumdown')
        found = []
        for order in (None, [8, 3, 0, 5, 1, 7, 2, 6, 4]):
            ln = Learner(b, order)
            ln.positive(0)
            ln.positive(300)
            ln.widen()
            ln.widen()
            found.append([a.mask for a in ln.stream])
        self.assertNotEqual(found[0], found[1])
        self.assertEqual(sorted(found[0]), sorted(found[1]))

    def test_hypotheses_fit_every_example(self):
        b = bench('divide')
        seen = []

        def watch(ln, inv):
            seen.append(inv)
            for s in ln.pos:
                self.assertTrue(inv >> s & 1)
            for s in ln.neg:
                self.assertFalse(inv >> s & 1)
            for s, t in ln.imp.items():
                self.assertTrue(not inv >> s & 1 or inv >> t & 1)

        ice(b, b.pre_mask, random.Random(0), watch=watch)
        self.assertGreater(len(seen), 5)

    def test_grows_only_when_no_smaller_conjunction_works(self):
        for name in ('countdown', 'sumdown', 'twice'):
            b = bench(name)
            for src, f in satisfiable_family(b):
                pm = b.problem.space.mask(f)
                want = smallest_size(b, pm, 2)
                for runs in (0, 8):
                    o = ice(b, pm, random.Random(4), runs, max_size=2)
                    got = o.size if o.status == 'proved' else None
                    self.assertEqual(got, want, (name, src, runs))


class TestVerdicts(unittest.TestCase):
    def test_sumdown_is_proved_at_size_five(self):
        b = bench('sumdown')
        for runs in (0, 8):
            o = ice(b, b.pre_mask, random.Random(77), runs)
            self.assertEqual((o.status, o.size), ('proved', 5))
            self.assertEqual(b.pre_mask & ~b.exact, 0)

    def test_all_eight_families_against_the_referee(self):
        for name in BENCHMARKS:
            b = bench(name)
            for src, f in satisfiable_family(b):
                pm = b.problem.space.mask(f)
                valid = pm & ~b.exact == 0
                o = ice(b, pm, random.Random(77), 8)
                self.assertEqual(o.status, 'proved' if valid else 'refuted',
                                 (name, src))

    def test_tried_by_growing_counts_every_size_and_the_bounds(self):
        b = bench('sumdown')
        o = grow(b, b.pre_mask, random.Random(77))
        self.assertEqual(tried_by_growing(b, o),
                         12 + sum(grammar_size(3, k) for k in range(1, 6)))


if __name__ == '__main__':
    unittest.main()
