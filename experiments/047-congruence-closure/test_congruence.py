import contextlib
import io
import itertools
import random
import unittest

from congruence import (CongruenceClosure, check_conflict, check_derivation,
                        format_literal, format_term, main, naive_closure,
                        subterms, term_count)


# ---------------------------------------------------------------------------
# Helpers: random instances and a runner
# ---------------------------------------------------------------------------

def random_instance(rng, n_apps=7):
    """A pool of small terms plus a few random equalities between them."""
    atoms = ["a", "b", "c", "d"]
    pool = list(atoms)
    small = list(atoms)
    for _ in range(n_apps):
        sym, arity = rng.choice([("f", 1), ("g", 2), ("h", 3)])
        args = tuple(rng.choice(small) for _ in range(arity))
        t = (sym,) + args
        if t in pool:
            continue
        pool.append(t)
        if term_count(t) <= 4:
            small.append(t)
    equalities = []
    for _ in range(rng.randrange(0, 5)):
        a, b = rng.sample(pool, 2)
        equalities.append((a, b))
    return pool, equalities


def build(terms, equalities):
    cc = CongruenceClosure()
    for t in terms:
        cc.add_term(t)
    for a, b in equalities:
        cc.merge(a, b)
    return cc


# ---------------------------------------------------------------------------
# Terms
# ---------------------------------------------------------------------------

class TestTerms(unittest.TestCase):
    def test_subterms_bottom_up_and_unique(self):
        t = ("g", ("f", "a"), ("f", "a"))
        self.assertEqual(subterms(t), ["a", ("f", "a"), t])

    def test_term_count(self):
        self.assertEqual(term_count("a"), 1)
        self.assertEqual(term_count(("g", ("f", "a"), "b")), 4)

    def test_format(self):
        self.assertEqual(format_term(("g", ("f", "a"), "b")), "g(f(a), b)")
        self.assertEqual(format_literal((("f", "a"), "b")), "f(a) = b")


# ---------------------------------------------------------------------------
# Congruence semantics
# ---------------------------------------------------------------------------

class TestCongruence(unittest.TestCase):
    def test_congruence_propagates(self):
        cc = CongruenceClosure()
        for t in [("f", "a"), ("f", "b"), ("g", ("f", "a"), "c"),
                  ("g", ("f", "b"), "c")]:
            cc.add_term(t)
        cc.merge("a", "b")
        self.assertEqual(cc.find(("f", "a")), cc.find(("f", "b")))
        self.assertEqual(cc.find(("g", ("f", "a"), "c")),
                         cc.find(("g", ("f", "b"), "c")))

    def test_no_injectivity(self):
        cc = CongruenceClosure()
        cc.merge(("f", "a"), ("f", "b"))
        self.assertNotEqual(cc.find("a"), cc.find("b"))

    def test_same_head_different_arity_stays_distinct(self):
        cc = CongruenceClosure()
        cc.add_term(("f", "a"))
        cc.add_term(("f", "a", "b"))
        cc.merge("a", "b")
        self.assertNotEqual(cc.find(("f", "a")), cc.find(("f", "a", "b")))

    def test_different_symbols_never_congruent(self):
        cc = CongruenceClosure()
        cc.add_term(("f", "a"))
        cc.add_term(("g", "b"))
        cc.merge("a", "b")
        self.assertNotEqual(cc.find(("f", "a")), cc.find(("g", "b")))

    def test_repeated_merge_is_a_no_op(self):
        cc = CongruenceClosure()
        self.assertIsNone(cc.merge("a", "b"))
        self.assertIsNone(cc.merge("b", "a"))
        self.assertEqual(cc.merges, 1)

    def test_select_store_congruence(self):
        cc = CongruenceClosure()
        t1 = ("select", ("store", "a", "i", "v"), "i")
        t2 = ("select", ("store", "a", "j", "v"), "j")
        cc.add_term(t1)
        cc.add_term(t2)
        cc.merge("i", "j")
        self.assertEqual(cc.find(t1), cc.find(t2))


# ---------------------------------------------------------------------------
# Against the naive reference
# ---------------------------------------------------------------------------

class TestAgainstNaiveClosure(unittest.TestCase):
    def test_random_instances_agree(self):
        for seed in range(10):
            rng = random.Random(seed)
            terms, equalities = random_instance(rng)
            cc = build(terms, equalities)
            rel = naive_closure(terms, equalities)
            for p, q in itertools.product(terms, repeat=2):
                self.assertEqual(
                    cc.find(p) == cc.find(q), q in rel[p],
                    "seed %d: %s vs %s" % (seed, format_term(p), format_term(q)))

    def test_naive_closure_itself(self):
        # The oracle is simple enough to check by hand.
        rel = naive_closure([("f", "a"), "b", ("f", "b")], [("a", "b")])
        self.assertIn(("f", "b"), rel[("f", "a")])
        self.assertNotIn("b", rel[("f", "a")])

    def test_hand_case_chain(self):
        # a = b, b = c, c = d  |=  a = d, and g(a, d) = g(d, a)
        terms = ["a", "b", "c", "d", ("g", "a", "d"), ("g", "d", "a")]
        eqs = [("a", "b"), ("b", "c"), ("c", "d")]
        cc = build(terms, eqs)
        self.assertEqual(cc.find("a"), cc.find("d"))
        self.assertEqual(cc.find(("g", "a", "d")), cc.find(("g", "d", "a")))


# ---------------------------------------------------------------------------
# Explanations
# ---------------------------------------------------------------------------

class TestExplanations(unittest.TestCase):
    def test_every_equal_pair_explains_and_checks(self):
        for seed in range(10):
            rng = random.Random(seed)
            terms, equalities = random_instance(rng)
            cc = build(terms, equalities)
            for p, q in itertools.product(terms, repeat=2):
                if cc.find(p) != cc.find(q):
                    self.assertIsNone(cc.explain(p, q))
                    continue
                result = cc.explain(p, q)
                self.assertIsNotNone(result)
                literals, steps = result
                self.assertTrue(
                    check_derivation((p, q), literals, equalities),
                    "seed %d: %s = %s from %s" % (
                        seed, format_term(p), format_term(q),
                        [format_literal(l) for l in literals]))
                # Every literal really is one of the assumptions.
                assumed = {(a, b) for a, b in equalities}
                assumed |= {(b, a) for a, b in assumed}
                for lit in literals:
                    self.assertIn(lit, assumed)

    def test_chain_explanation_uses_every_link(self):
        cc = CongruenceClosure()
        for x, y in [("a", "b"), ("b", "c"), ("c", "d")]:
            cc.merge(x, y)
        literals, _ = cc.explain("a", "d")
        self.assertEqual({frozenset(l) for l in literals},
                         {frozenset(("a", "b")), frozenset(("b", "c")),
                          frozenset(("c", "d"))})

    def test_explanation_only_when_equal(self):
        cc = CongruenceClosure()
        cc.add_term(("f", "a"))
        cc.add_term(("f", "b"))
        self.assertIsNone(cc.explain(("f", "a"), ("f", "b")))


# ---------------------------------------------------------------------------
# Conflicts
# ---------------------------------------------------------------------------

class TestConflicts(unittest.TestCase):
    def test_disequality_between_equal_terms_is_a_conflict(self):
        for seed in range(10):
            rng = random.Random(seed)
            terms, equalities = random_instance(rng)
            cc = build(terms, equalities)
            equal = [(p, q) for p, q in itertools.combinations(terms, 2)
                     if cc.find(p) == cc.find(q)]
            if not equal:
                continue
            p, q = equal[0]
            conflict = cc.assert_diseq(p, q)
            self.assertIsNotNone(conflict)
            self.assertTrue(check_conflict(conflict, equalities, [(p, q)]))

    def test_disequality_then_equality_conflicts(self):
        cc = CongruenceClosure()
        self.assertIsNone(cc.assert_diseq("a", "b"))
        conflict = cc.merge("a", "b")
        self.assertIsNotNone(conflict)
        self.assertTrue(check_conflict(conflict, [("a", "b")], [("a", "b")]))

    def test_congruence_causes_the_conflict(self):
        cc = CongruenceClosure()
        self.assertIsNone(cc.assert_diseq(("f", "a"), ("f", "b")))
        conflict = cc.merge("a", "b")
        self.assertIsNotNone(conflict)
        self.assertEqual(set(conflict.diseq), {("f", "a"), ("f", "b")})
        self.assertTrue(check_conflict(conflict, [("a", "b")],
                                       [(("f", "a"), ("f", "b"))]))

    def test_no_conflict_between_distinct_terms(self):
        cc = CongruenceClosure()
        self.assertIsNone(cc.assert_diseq("a", "b"))
        self.assertIsNone(cc.merge("a", "c"))


# ---------------------------------------------------------------------------
# Structural invariants of the proof forest
# ---------------------------------------------------------------------------

class TestProofForest(unittest.TestCase):
    def test_every_non_root_has_a_reason_and_roots_do_not(self):
        rng = random.Random(42)
        terms, equalities = random_instance(rng)
        cc = build(terms, equalities)
        for n in range(len(cc._parent)):
            if cc._parent[n] == n:
                self.assertIsNone(cc._reason[n])
            else:
                self.assertIsNotNone(cc._reason[n])

    def test_no_path_compression_keeps_trees_shallow(self):
        # Union by rank alone: depth stays logarithmic.
        cc = CongruenceClosure()
        for i in range(64):
            cc.merge(i, i + 1)
        depth = 0
        for n in range(len(cc._parent)):
            d = 0
            while cc._parent[n] != n:
                n = cc._parent[n]
                d += 1
            depth = max(depth, d)
        self.assertLessEqual(depth, 7)  # log2(65) < 7


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

class TestCli(unittest.TestCase):
    def test_demo_runs_and_checks(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main([]), 0)
        text = out.getvalue()
        self.assertIn("congruence closure", text)
        self.assertIn("checker: True", text)
        self.assertNotIn("checker: False", text)


if __name__ == "__main__":
    unittest.main()
