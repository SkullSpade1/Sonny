"""Tests for 031 -- regex derivatives.

The strategy is invariants over examples: random ASTs are checked against
Python's re and against a naive structural matcher, the derivative DFA is
checked exhaustively on small alphabets, and minimisation must preserve
the language without ever adding states.
"""

import itertools
import random
import re
import unittest

from deriv import (
    ANY,
    Alt,
    Class,
    DFA,
    EPS,
    NULL,
    Lit,
    ParseError,
    alphabet,
    alt,
    cat,
    cls,
    deriv,
    derivs,
    generate,
    matches,
    minimize,
    naive_matches,
    nullable,
    parse,
    sample_strings,
    star,
    to_source,
)


def random_regex(rng, depth=0):
    """A random AST the parser itself could have produced (never NULL)."""
    atoms = [
        lambda: Lit(rng.choice("abc")),
        lambda: cls(rng.choice(["ab", "bc", "a"])),
        lambda: ANY,
        lambda: cls("ab", negated=True),
    ]
    roll = rng.random()
    if depth >= 3 or roll < 0.35:
        return rng.choice(atoms)()
    if roll < 0.50:
        return alt(random_regex(rng, depth + 1), random_regex(rng, depth + 1))
    if roll < 0.65:
        return cat(random_regex(rng, depth + 1), random_regex(rng, depth + 1))
    if roll < 0.80:
        return star(random_regex(rng, depth + 1))
    if roll < 0.90:
        return EPS
    return rng.choice(atoms)()


def random_string(rng, alphabet="abc", hi=8):
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(0, hi)))


def all_strings(alphabet, max_len):
    for n in range(max_len + 1):
        for tup in itertools.product(alphabet, repeat=n):
            yield "".join(tup)


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------

class ParseTest(unittest.TestCase):
    def test_precedence_and_ast_shape(self):
        a, b, c = Lit("a"), Lit("b"), Lit("c")
        self.assertEqual(parse("ab|c"), alt(cat(a, b), c))
        self.assertEqual(parse("a|bc"), alt(a, cat(b, c)))
        self.assertEqual(parse("ab*"), cat(a, star(b)))
        self.assertEqual(parse("(ab)*"), star(cat(a, b)))

    def test_sugar(self):
        a = Lit("a")
        self.assertEqual(parse("a+"), cat(a, star(a)))
        self.assertEqual(parse("a?"), alt(a, EPS))

    def test_empty_forms(self):
        self.assertEqual(parse(""), EPS)
        self.assertEqual(parse("()"), EPS)
        self.assertEqual(parse("a|"), alt(Lit("a"), EPS))
        self.assertEqual(parse("|a"), alt(Lit("a"), EPS))

    def test_class_parsing(self):
        self.assertEqual(parse("[a-c]"), cls("abc"))
        self.assertEqual(parse("[abc]"), cls("abc"))
        self.assertEqual(parse("[^a]"), cls("a", negated=True))
        self.assertEqual(parse("[a-]"), cls("a-"))
        self.assertEqual(parse(r"[\d]"), cls("0123456789"))

    def test_literal_bracket_outside_class(self):
        # like Python's re, a lone ']' outside a class is just a character
        self.assertEqual(parse("]"), Lit("]"))

    def test_parse_errors(self):
        for bad in ["(a", "a)", "[a", "\\", "*a", "a|*", "?a"]:
            with self.subTest(bad=bad):
                with self.assertRaises(ParseError):
                    parse(bad)


# --------------------------------------------------------------------------
# Smart constructors
# --------------------------------------------------------------------------

class AlgebraTest(unittest.TestCase):
    def test_identities(self):
        a = Lit("a")
        self.assertEqual(alt(NULL, a), a)
        self.assertEqual(alt(a, a), a)
        self.assertEqual(alt(a, NULL, a), a)
        self.assertEqual(cat(NULL, a), NULL)
        self.assertEqual(cat(EPS, a), a)
        self.assertEqual(cat(star(a), EPS), star(a))
        self.assertEqual(star(NULL), EPS)
        self.assertEqual(star(EPS), EPS)
        self.assertEqual(star(star(a)), star(a))

    def test_alt_is_commutative(self):
        a, b = Lit("a"), cls("bc")
        self.assertEqual(alt(a, b), alt(b, a))

    def test_alt_sorts_operands(self):
        r = alt(Lit("b"), Lit("a"), Lit("c"))
        assert isinstance(r, Alt)
        self.assertEqual(r.parts, (Lit("a"), Lit("b"), Lit("c")))

    def test_any_absorbs_single_char_alternatives(self):
        self.assertEqual(alt(ANY, Lit("x")), ANY)
        self.assertEqual(alt(Lit("x"), ANY, cls("ab")), ANY)
        # ... but not things that can match more than one character
        self.assertEqual(set(alt(ANY, EPS).parts), {ANY, EPS})

    def test_cat_is_associative(self):
        a, b, c = Lit("a"), Lit("b"), Lit("c")
        self.assertEqual(cat(cat(a, b), c), cat(a, cat(b, c)))

    def test_class_contains(self):
        k = cls("abc")
        assert isinstance(k, Class)
        self.assertTrue(all(k.contains(c) for c in "abc"))
        self.assertFalse(k.contains("d"))
        nk = cls("abc", negated=True)
        assert isinstance(nk, Class)
        self.assertTrue(nk.contains("d"))
        self.assertFalse(nk.contains("a"))


# --------------------------------------------------------------------------
# Derivatives
# --------------------------------------------------------------------------

class DerivativeTest(unittest.TestCase):
    def test_basics(self):
        a = Lit("a")
        self.assertEqual(deriv(a, "a"), EPS)
        self.assertEqual(deriv(a, "b"), NULL)
        self.assertEqual(deriv(EPS, "a"), NULL)
        self.assertEqual(deriv(NULL, "a"), NULL)
        self.assertEqual(deriv(ANY, "\n"), EPS)
        self.assertEqual(deriv(cls("ab", True), "c"), EPS)
        self.assertEqual(deriv(cls("ab", True), "a"), NULL)

    def test_star(self):
        a = Lit("a")
        # d(a*) = a*: after one 'a' the remainder can still be any number of a's
        self.assertEqual(deriv(star(a), "a"), star(a))
        self.assertEqual(derivs(star(a), "aaa"), star(a))
        # ... but when the loop body is longer, the derivative keeps the rest
        ab = cat(a, Lit("b"))
        self.assertEqual(deriv(star(ab), "a"), cat(Lit("b"), star(ab)))

    def test_concat_uses_nullability(self):
        self.assertEqual(deriv(cat(Lit("a"), Lit("b")), "a"), Lit("b"))
        # (a?)b after 'a' is b, because the optional a consumed it
        r = cat(alt(Lit("a"), EPS), Lit("b"))
        self.assertEqual(deriv(r, "a"), Lit("b"))

    def test_nullable(self):
        self.assertFalse(nullable(Lit("a")))
        self.assertTrue(nullable(EPS))
        self.assertTrue(nullable(star(Lit("a"))))
        self.assertTrue(nullable(alt(Lit("a"), EPS)))
        self.assertFalse(nullable(cat(star(Lit("a")), Lit("b"))))
        self.assertTrue(nullable(cat(star(Lit("a")), EPS)))

    def test_derivative_is_the_right_quotient(self):
        # the defining property: d_c(r) matches t  <=>  r matches c+t.
        # Judged by the naive matcher, which knows nothing about derivatives.
        rng = random.Random(21)
        for _ in range(40):
            r = random_regex(rng)
            c = rng.choice("abc")
            t = random_string(rng, hi=5)
            self.assertEqual(naive_matches(deriv(r, c), t), naive_matches(r, c + t),
                             (to_source(r), c, t))


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------

class MatchTest(unittest.TestCase):
    def test_examples(self):
        cases = [
            ("a", "a", True), ("a", "", False), ("a", "aa", False),
            ("ab", "ab", True), ("ab", "a", False),
            ("a*", "", True), ("a*", "aaaa", True), ("a*", "aab", False),
            ("(a|b)*abb", "aababb", True), ("(a|b)*abb", "aabab", False),
            (".", "\n", True), (".", "", False),
            ("[^a]", "b", True), ("[^a]", "a", False), ("[^a]", "", False),
            (r"\d+", "123", True), (r"\d+", "12a", False),
            ("()", "", True), ("a|", "", True), ("a|", "a", True), ("a|", "b", False),
            (r"a\.b", "a.b", True), (r"a\.b", "axb", False),
        ]
        for pattern, s, expected in cases:
            with self.subTest(pattern=pattern, s=s):
                self.assertEqual(matches(parse(pattern), s), expected)

    def test_fullmatch_not_search(self):
        self.assertFalse(matches(parse("b"), "ab"))
        self.assertFalse(naive_matches(parse("b"), "ab"))

    def test_star_is_the_closure(self):
        rng = random.Random(5)
        for _ in range(30):
            r = random_regex(rng)
            u, v = random_string(rng, hi=4), random_string(rng, hi=4)
            self.assertTrue(matches(star(r), ""))
            if matches(r, u) and matches(r, v):
                self.assertTrue(matches(star(r), u + v), (to_source(r), u, v))


# --------------------------------------------------------------------------
# Cross-checks: naive vs derivative vs DFA vs re
# --------------------------------------------------------------------------

class CrossCheckTest(unittest.TestCase):
    def test_three_engines_agree_with_re(self):
        rng = random.Random(1234)
        for _ in range(120):
            r = random_regex(rng)
            src = to_source(r)
            dfa = DFA(r)
            for _ in range(8):
                s = random_string(rng)
                expected = re.fullmatch(src, s, re.DOTALL) is not None
                msg = (src, s)
                self.assertEqual(naive_matches(r, s), expected, msg)
                self.assertEqual(matches(r, s), expected, msg)
                self.assertEqual(dfa.accepts(s), expected, msg)

    def test_dfa_exhaustive_small(self):
        patterns = ["(a|b)*abb", "a*b*", "(ab|a)*", "[^a]*b", "a?b?c?", "(a|bb)*"]
        for pattern in patterns:
            r = parse(pattern)
            alphabet = "abc"
            dfa = DFA(r).explore(alphabet)
            for s in all_strings(alphabet, 5):
                expected = re.fullmatch(pattern, s) is not None
                msg = (pattern, s)
                self.assertEqual(dfa.accepts(s), expected, msg)
                self.assertEqual(matches(r, s), expected, msg)
                self.assertEqual(naive_matches(r, s), expected, msg)

    def test_derivative_dfa_states_are_finite(self):
        # exploring over a finite alphabet must terminate with a finite
        # state set, and further walking must not add states
        dfa = DFA(parse("(a|b)*abb")).explore("ab")
        n = len(dfa.order)
        for s in all_strings("ab", 6):
            dfa.accepts(s)
        self.assertEqual(len(dfa.order), n)

    def test_alphabet_covers_the_distinctions(self):
        self.assertEqual(alphabet(parse("a*b")), ["a", "b"])
        self.assertEqual(alphabet(parse("[ab]c")), ["a", "b", "c"])
        # a negated class needs a character from outside it
        self.assertEqual(alphabet(parse("[^a]b")), ["a", "b", "z"])
        self.assertEqual(alphabet(parse(".")), ["z"])


# --------------------------------------------------------------------------
# Minimisation
# --------------------------------------------------------------------------

class MinimizeTest(unittest.TestCase):
    def test_preserves_language_never_grows(self):
        patterns = ["(a|b)*abb", "a*b*", "(ab|a)*", "[^a]*b", "a?b?c?",
                    "(a|bb)*", "a(a|b)*a"]
        for pattern in patterns:
            r = parse(pattern)
            alphabet = "abc"
            dfa = DFA(r).explore(alphabet)
            mini = minimize(dfa, alphabet)
            self.assertLessEqual(mini.size, len(dfa.order), pattern)
            for s in all_strings(alphabet, 4):
                self.assertEqual(mini.accepts(s), dfa.accepts(s), (pattern, s))

    def test_classic_minimal_state_count(self):
        # the textbook minimal DFA for (a|b)*abb has 4 states
        dfa = DFA(parse("(a|b)*abb")).explore("ab")
        self.assertEqual(minimize(dfa, "ab").size, 4)


# --------------------------------------------------------------------------
# Printing and generation
# --------------------------------------------------------------------------

class PrintTest(unittest.TestCase):
    def test_to_source_roundtrip(self):
        rng = random.Random(42)
        for _ in range(80):
            r = random_regex(rng)
            src = to_source(r)
            reparsed = parse(src)
            for _ in range(6):
                s = random_string(rng)
                self.assertEqual(matches(reparsed, s), matches(r, s), (src, s))
                self.assertEqual(matches(r, s),
                                 re.fullmatch(src, s, re.DOTALL) is not None,
                                 (src, s))


class GenerateTest(unittest.TestCase):
    def test_generated_strings_match(self):
        rng = random.Random(7)
        for _ in range(60):
            r = random_regex(rng)
            for _ in range(4):
                s = generate(r, rng)
                self.assertTrue(naive_matches(r, s), (to_source(r), s))
                self.assertTrue(matches(r, s), (to_source(r), s))
                self.assertTrue(re.fullmatch(to_source(r), s, re.DOTALL),
                                (to_source(r), s))

    def test_sample_strings(self):
        got = sample_strings(parse("(a|b)*abb"), 10, seed=3)
        self.assertEqual(len(got), 10)
        for s in got:
            self.assertIsNotNone(re.fullmatch("(a|b)*abb", s))


if __name__ == "__main__":
    unittest.main()
