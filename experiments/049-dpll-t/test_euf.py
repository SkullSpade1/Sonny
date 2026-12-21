import random
import unittest

from euf import (EUF, check_conflict, check_derivation, format_term,
                 naive_closure, subterms, term_count)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def random_terms(rng, count=6):
    """A pool of small, distinct terms over four constants."""
    constants = ["a", "b", "c", "d"]
    pool = list(constants)      # type: list
    small = list(constants)     # type: list
    while len(pool) < count:
        sym, arity = rng.choice([("f", 1), ("g", 2)])
        args = tuple(rng.choice(small) for _ in range(arity))
        t = (sym,) + args
        if t in pool:
            continue
        pool.append(t)
        if term_count(t) <= 3:
            small.append(t)
    return pool


def rebuild(assertions):
    """A fresh EUF holding exactly the given assertions, in order."""
    euf = EUF()
    for kind, x, y in assertions:
        if kind == "eq":
            euf.assert_eq(x, y)
        else:
            euf.assert_diseq(x, y)
    return euf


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


# ---------------------------------------------------------------------------
# Congruence semantics
# ---------------------------------------------------------------------------

class TestCongruence(unittest.TestCase):
    def test_congruence_propagates(self):
        euf = EUF()
        for t in [("f", "a"), ("f", "b"), ("g", ("f", "a"), "c"),
                  ("g", ("f", "b"), "c")]:
            euf.add_term(t)
        euf.assert_eq("a", "b")
        self.assertEqual(euf.find(("f", "a")), euf.find(("f", "b")))
        self.assertEqual(euf.find(("g", ("f", "a"), "c")),
                         euf.find(("g", ("f", "b"), "c")))

    def test_no_injectivity(self):
        euf = EUF()
        euf.assert_eq(("f", "a"), ("f", "b"))
        self.assertNotEqual(euf.find("a"), euf.find("b"))

    def test_classes_partition(self):
        euf = EUF()
        euf.assert_eq("a", "b")
        euf.assert_eq("b", "c")
        euf.assert_eq(("f", "a"), ("f", "c"))
        groups = euf.classes()
        self.assertIn(["a", "b", "c"], groups)
        self.assertIn([("f", "a"), ("f", "c")], groups)


# ---------------------------------------------------------------------------
# Explanations are checked derivations
# ---------------------------------------------------------------------------

class TestExplanations(unittest.TestCase):
    def test_chain_explanation_is_the_chain(self):
        terms = ["t%d" % i for i in range(6)]
        euf = EUF()
        for x, y in zip(terms, terms[1:]):
            euf.assert_eq(x, y)
        literals, steps = euf.explain(terms[0], terms[-1])
        assumed = list(zip(terms, terms[1:]))
        self.assertEqual(len(literals), 5)
        self.assertTrue(check_derivation((terms[0], terms[-1]), literals, assumed))
        # every literal is needed: dropping one disconnects the chain
        for i in range(len(literals)):
            shortened = literals[:i] + literals[i + 1:]
            self.assertFalse(
                check_derivation((terms[0], terms[-1]), shortened, assumed),
                "literal %d was redundant" % i)

    def test_tampered_explanation_is_rejected(self):
        euf = EUF()
        euf.assert_eq("a", "b")
        literals, _ = euf.explain("a", "b")
        self.assertTrue(check_derivation(("a", "b"), literals, [("a", "b")]))
        # a literal that was never assumed cannot be smuggled in
        self.assertFalse(check_derivation(("a", "b"), literals + [("b", "zz")],
                                          [("a", "b")]))
        # and with no assumption at all the derivation has no ground
        self.assertFalse(check_derivation(("a", "b"), literals, []))

    def test_congruence_explanation_expands_arguments(self):
        a, b = "a", "b"
        gfa, gfb = ("g", ("f", a)), ("g", ("f", b))
        euf = EUF()
        euf.add_term(gfa)
        euf.add_term(gfb)
        euf.assert_eq(a, b)
        literals, steps = euf.explain(gfa, gfb)
        self.assertEqual(len(literals), 1)
        self.assertTrue(check_derivation((gfa, gfb), literals, [(a, b)]))
        self.assertTrue(any(step[0] == "cong" for step in steps))

    def test_explain_none_across_classes(self):
        euf = EUF()
        euf.add_term("a")
        euf.add_term("b")
        self.assertIsNone(euf.explain("a", "b"))

    def test_random_explanations_check(self):
        rng = random.Random(3)
        checked = 0
        for case in range(40):
            pool = random_terms(rng, 6)
            euf = EUF()
            assumed = []
            for _ in range(rng.randrange(1, 8)):
                x, y = rng.sample(pool, 2)
                euf.assert_eq(x, y)
                assumed.append((x, y))
            for group in euf.classes():
                for other in group[1:]:
                    literals, steps = euf.explain(group[0], other)
                    with self.subTest(case=case, goal=(group[0], other)):
                        self.assertTrue(check_derivation(
                            (group[0], other), literals, assumed))
                    checked += 1
        self.assertGreater(checked, 20)


# ---------------------------------------------------------------------------
# Conflicts
# ---------------------------------------------------------------------------

class TestConflicts(unittest.TestCase):
    def test_conflict_replays(self):
        fa, fb = ("f", "a"), ("f", "b")
        euf = EUF()
        euf.assert_eq("a", "b")
        euf.assert_diseq(fa, fb)
        conflict = euf.check()
        self.assertIsNotNone(conflict)
        self.assertTrue(check_conflict(conflict, [("a", "b")], [(fa, fb)]))
        # the same explanation does not check against a different assumption
        self.assertFalse(check_conflict(conflict, [("a", "c")], [(fa, fb)]))

    def test_conflict_after_pop_is_gone(self):
        fa, fb = ("f", "a"), ("f", "b")
        euf = EUF()
        euf.assert_diseq(fa, fb)
        mark = euf.mark()
        euf.assert_eq("a", "b")
        self.assertIsNotNone(euf.check())
        euf.pop_to(mark)
        self.assertIsNone(euf.check())

    def test_diseq_conflict_only_when_actually_equal(self):
        euf = EUF()
        euf.assert_diseq("a", "b")
        self.assertIsNone(euf.check())
        euf.assert_eq("a", "c")
        self.assertIsNone(euf.check())
        euf.assert_eq("c", "b")
        conflict = euf.check()
        self.assertIsNotNone(conflict)
        self.assertEqual(tuple(conflict.diseq), ("a", "b"))
        self.assertTrue(check_conflict(conflict, [("a", "c"), ("c", "b")],
                                       [("a", "b")]))


# ---------------------------------------------------------------------------
# The undo trail: after any pop the structure is exactly the rebuild
# ---------------------------------------------------------------------------

class TestBacktracking(unittest.TestCase):
    def compare(self, euf, assertions):
        fresh = rebuild(assertions)
        self.assertEqual(euf.classes(), fresh.classes())
        self.assertEqual(list(euf.diseqs), list(fresh.diseqs))
        mine, theirs = euf.check(), fresh.check()
        self.assertEqual(tuple(mine.diseq) if mine else None,
                         tuple(theirs.diseq) if theirs else None)


    def test_pop_restores_exactly(self):
        rng = random.Random(11)
        for case in range(40):
            pool = random_terms(rng, 6)
            euf = EUF()
            levels = [[]]
            marks = []
            for step in range(50):
                choice = rng.random()
                if choice < 0.55:
                    x, y = rng.sample(pool, 2)
                    if rng.random() < 0.7:
                        euf.assert_eq(x, y)
                        levels[-1].append(("eq", x, y))
                    else:
                        euf.assert_diseq(x, y)
                        levels[-1].append(("diseq", x, y))
                elif choice < 0.7:
                    marks.append(euf.mark())
                    levels.append([])
                elif len(levels) > 1:
                    euf.pop_to(marks.pop())
                    levels.pop()
                flat = [entry for level in levels for entry in level]
                with self.subTest(case=case, step=step):
                    self.compare(euf, flat)
                    # explanations after the pop still check against the
                    # assumptions that survived it
                    assumed = [(x, y) for kind, x, y in flat if kind == "eq"]
                    for group in euf.classes():
                        for other in group[1:]:
                            literals, _ = euf.explain(group[0], other)
                            self.assertTrue(check_derivation(
                                (group[0], other), literals, assumed))

    def test_pop_to_an_older_mark(self):
        euf = EUF()
        euf.assert_eq("a", "b")
        old = euf.mark()
        euf.assert_eq("b", "c")
        euf.assert_eq("c", "d")
        newer = euf.mark()
        euf.assert_eq("d", "e")
        euf.pop_to(newer)      # back to a=b=c=d
        euf.pop_to(old)        # and now all the way to a=b
        self.compare(euf, [("eq", "a", "b")])
        # terms registered only above the mark are gone with it
        self.assertNotIn("c", euf.node)
        euf.add_term("c")
        self.assertNotEqual(euf.find("b"), euf.find("c"))

    def test_empty_mark_is_a_noop(self):
        euf = EUF()
        euf.assert_eq("a", "b")
        before = euf.classes()
        euf.pop_to(euf.mark())
        self.assertEqual(euf.classes(), before)

    def test_pop_undoes_term_registration(self):
        euf = EUF()
        euf.assert_eq("a", "b")
        mark = euf.mark()
        euf.assert_eq(("f", "a"), ("f", "b"))
        self.assertIn(("f", "a"), euf.node)
        euf.pop_to(mark)
        self.assertNotIn(("f", "a"), euf.node)
        self.assertEqual(euf.sig_map, {})
        # re-asserting the same terms after the pop must behave identically
        euf.assert_eq(("f", "a"), ("f", "b"))
        self.assertEqual(euf.find(("f", "a")), euf.find(("f", "b")))


if __name__ == "__main__":
    unittest.main()
