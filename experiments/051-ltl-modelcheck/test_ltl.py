import random
import unittest

import ltl
from ltl import (And, F, FALSE, G, Kripke, Not, Or, R, TRUE, U, X, check,
                 brute_force_holds, holds_on_lasso, lasso_as_kripke, nnf,
                 parse, random_formula, random_kripke, random_rho,
                 random_walk_lasso, subformulas, to_str)


def p(name='p'):
    return ('lit', name, True)


def valid_lasso(kripke, prefix, cycle):
    """Assert that (prefix, cycle) is a real lasso in the model."""
    assert cycle, 'a lasso needs a non-empty cycle'
    states = list(prefix) + list(cycle)
    assert states[0] in kripke.initials, (states, kripke.initials)
    for a, b in zip(states, states[1:]):
        assert b in kripke.succs[a], (a, b)
    assert cycle[0] in kripke.succs[cycle[-1]], (cycle[-1], cycle[0])


class TestParser(unittest.TestCase):
    def test_precedence(self):
        self.assertEqual(parse('p & q | r'), ('or', ('and', p(), p('q')), p('r')))
        self.assertEqual(parse('!p & q'), ('and', ('not', p()), p('q')))
        self.assertEqual(parse('p U q U r'), ('U', ('U', p(), p('q')), p('r')))
        self.assertEqual(parse('X p U q'), ('U', ('X', p()), p('q')))
        self.assertEqual(parse('p -> q -> r'),
                         ('or', ('not', p()), ('or', ('not', p('q')), p('r'))))

    def test_sugar(self):
        self.assertEqual(parse('F p'), ('F', p()))
        self.assertEqual(parse('G p'), ('G', p()))
        self.assertEqual(parse('p W q'),
                         ('or', ('U', p(), p('q')), ('G', p())))

    def test_errors(self):
        for text in ['', 'p &', '(p', 'p)', 'U p', 'p q']:
            with self.assertRaises(ltl.LTLParseError, msg=text):
                parse(text)

    def test_round_trip(self):
        rng = random.Random(7)
        for _ in range(300):
            f = random_formula(rng, rng.randint(0, 4))
            self.assertEqual(nnf(parse(to_str(f))), nnf(f), to_str(f))

    def test_to_str_minimal_parentheses(self):
        self.assertEqual(to_str(parse('(p & q) | r')), 'p & q | r')
        self.assertEqual(to_str(parse('p & (q | r)')), 'p & (q | r)')
        self.assertEqual(to_str(parse('!(p & q)')), '!(p & q)')


class TestNNF(unittest.TestCase):
    def test_no_negations_left(self):
        rng = random.Random(11)
        for _ in range(200):
            f = random_formula(rng, rng.randint(0, 4))

            def walk(g):
                if g[0] == 'not':
                    self.assertNotIn(g[1][0], ('not', 'and', 'or', 'U', 'R', 'X', 'F', 'G'))
                    walk(g[1])
                elif g[0] in ('and', 'or', 'U', 'R'):
                    walk(g[1])
                    walk(g[2])
                elif g[0] in ('X', 'F', 'G'):
                    walk(g[1])

            walk(nnf(f))

    def test_negation_dual(self):
        rng = random.Random(13)
        for _ in range(100):
            f = random_formula(rng, rng.randint(0, 3))
            self.assertEqual(nnf(f, True), nnf(('not', f)))

    def test_until_release_duality(self):
        a, b = And(p(), X(p('q'))), Or(p('r'), G(p('q')))
        self.assertEqual(nnf(Not(U(a, b))), nnf(R(Not(a), Not(b))))

    def test_sugar_expansion(self):
        f = p()
        self.assertEqual(nnf(F(f)), ('U', TRUE, f))
        self.assertEqual(nnf(G(f)), ('R', FALSE, f))
        self.assertEqual(nnf(Not(F(f))), ('R', FALSE, ('lit', 'p', False)))


class TestLassoOracle(unittest.TestCase):
    def setUp(self):
        # 0 -> 1 -> 1 -> ... ; p only at 0.
        self.k = Kripke(states=(0, 1), labels={0: {'p'}, 1: set()},
                        succs={0: [1], 1: [1]}, initials=(0,))

    def holds(self, text, prefix=(0,), cycle=(1,)):
        return holds_on_lasso(parse(text), self.k, list(prefix), list(cycle))

    def test_once_then_forever(self):
        self.assertTrue(self.holds('p'))
        self.assertTrue(self.holds('F p'))
        self.assertFalse(self.holds('G F p'))  # p holds once, then never
        self.assertFalse(self.holds('G p'))
        self.assertTrue(self.holds('X G !p'))
        self.assertTrue(self.holds('p U G !p'))
        self.assertTrue(self.holds('F G !p'))
        self.assertFalse(self.holds('X p'))
        self.assertTrue(self.holds('F p & F !p'))

    def test_cycle_only(self):
        k = Kripke(states=(0,), labels={0: {'p'}}, succs={0: [0]}, initials=(0,))
        self.assertTrue(holds_on_lasso(parse('G p'), k, [], [0]))
        self.assertFalse(holds_on_lasso(parse('G !p'), k, [], [0]))

    def test_release_is_dual_of_until(self):
        rng = random.Random(17)
        for _ in range(60):
            k = random_rho(rng)
            prefix, cycle = rng.choice([(list(x), list(y))
                                        for x, y in _all_lassos(k)])
            a = random_formula(rng, 2)
            b = random_formula(rng, 2)
            self.assertEqual(
                holds_on_lasso(R(a, b), k, prefix, cycle),
                holds_on_lasso(Not(U(Not(a), Not(b))), k, prefix, cycle))

    def test_f_and_g_dual(self):
        rng = random.Random(19)
        for _ in range(60):
            k = random_rho(rng)
            prefix, cycle = rng.choice([(list(x), list(y))
                                        for x, y in _all_lassos(k)])
            f = random_formula(rng, 2)
            self.assertEqual(holds_on_lasso(F(f), k, prefix, cycle),
                             not holds_on_lasso(G(Not(f)), k, prefix, cycle))


def _all_lassos(k):
    for start in k.initials:
        for prefix in ltl._simple_paths(k, start):
            for cycle in ltl._simple_cycles(k, prefix[-1]):
                yield prefix, cycle


class TestTableau(unittest.TestCase):
    def setUp(self):
        self.k = Kripke(
            states=(0, 1, 2),
            labels={0: {'p'}, 1: set(), 2: set()},
            succs={0: [1], 1: [2], 2: [0]},
            initials=(0,),
        )

    def test_hand_cases(self):
        self.assertTrue(check(self.k, parse('G F p')).holds)
        self.assertFalse(check(self.k, parse('F G p')).holds)
        self.assertTrue(check(self.k, parse('G (p -> X !p)')).holds)
        self.assertFalse(check(self.k, parse('G p')).holds)
        self.assertTrue(check(self.k, parse('F p & F !p')).holds)
        self.assertFalse(check(self.k, parse('!p U G p')).holds)

    def test_self_loop_model(self):
        k = Kripke(states=(0,), labels={0: {'p'}}, succs={0: [0]}, initials=(0,))
        self.assertTrue(check(k, parse('G p')).holds)
        res = check(k, parse('G !p'))
        self.assertFalse(res.holds)
        valid_lasso(k, *res.lasso)
        self.assertFalse(holds_on_lasso(parse('G !p'), k, *res.lasso))

    def test_acceptance_sets_match_until_subformulas(self):
        for text in ['G F p', 'F G p', 'p U (q R !p)', 'G (p -> F q)']:
            f = nnf(parse(text))
            gba = ltl.GBA(f)
            untils = [g for g in subformulas(f) if g[0] == 'U']
            self.assertEqual(len(gba.acceptance), len(untils), text)

    def test_witness_is_rechecked(self):
        # Two seeds, many cases: the fairness walk can end far from the
        # target state, so the assembled cycle must still start at it.
        for seed in (23, 1247):
            rng = random.Random(seed)
            for _ in range(100):
                k = random_kripke(rng)
                f = random_formula(rng, rng.choice([2, 2, 3]))
                res = check(k, f)
                if not res.holds:
                    valid_lasso(k, *res.lasso)
                    self.assertFalse(holds_on_lasso(f, k, *res.lasso), to_str(f))

    def test_negation_flips(self):
        rng = random.Random(29)
        for _ in range(40):
            k = random_kripke(rng)
            f = random_formula(rng, 2)
            # Branching model: both f and !f can fail (different runs), but
            # never can both hold.
            self.assertFalse(check(k, f).holds and check(k, Not(f)).holds,
                             to_str(f))
        rng = random.Random(30)
        for _ in range(30):
            k = random_rho(rng)  # one run only: exactly one of f, !f holds
            f = random_formula(rng, 2)
            self.assertNotEqual(check(k, f).holds, check(k, Not(f)).holds,
                                to_str(f))


class TestCrossChecks(unittest.TestCase):
    def test_two_engines_agree_on_lasso_models(self):
        """rho models are lassos: exhaustive enumeration is complete."""
        rng = random.Random(31)
        cases = 0
        for _ in range(40):
            k = random_rho(rng)
            for _ in range(4):
                f = random_formula(rng, rng.choice([1, 2, 2, 3]))
                a = check(k, f).holds
                b, _witness = brute_force_holds(k, f)
                self.assertEqual(a, b, f'{to_str(f)} on {k.states} {k.succs}')
                cases += 1
        self.assertGreaterEqual(cases, 100)

    def test_product_agrees_with_oracle_on_every_lasso(self):
        """Any lasso of any model, checked as its own Kripke structure."""
        rng = random.Random(37)
        for _ in range(50):
            k = random_kripke(rng)
            prefix, cycle = random_walk_lasso(rng, k)
            lk = lasso_as_kripke(k, prefix, cycle)
            f = random_formula(rng, rng.choice([1, 2, 3]))
            self.assertEqual(check(lk, f).holds,
                             holds_on_lasso(f, k, prefix, cycle), to_str(f))

    def test_brute_force_witnesses_are_real(self):
        """On branching models brute force is one-sided, never wrong."""
        rng = random.Random(41)
        for _ in range(50):
            k = random_kripke(rng)
            f = random_formula(rng, 2)
            ok, witness = brute_force_holds(k, f)
            if not ok:
                self.assertFalse(check(k, f).holds)
                prefix, cycle = witness
                valid_lasso(k, prefix, cycle)
                self.assertFalse(holds_on_lasso(f, k, prefix, cycle))


if __name__ == '__main__':
    unittest.main()
