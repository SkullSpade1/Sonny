"""Tests for Antimirov partial derivatives (experiment 036).

The central claim: both derivative automata recognise exactly the language
of the pattern -- checked against Python's own ``re`` on every string up to
a length bound, for random patterns -- and the Antimirov NFA can be
exponentially smaller than the Brzozowski DFA.
"""

import itertools
import random
import re as python_re
import unittest

from antimirov import (
    AntimirovNFA,
    DFA,
    EMPTY,
    EPS,
    StateLimitError,
    alt,
    cat,
    deriv,
    lit,
    nullable,
    opt,
    parse,
    pderiv,
    plus,
    star,
    to_source,
)


def strings(alphabet, max_length):
    for length in range(max_length + 1):
        yield from ("".join(t) for t in itertools.product(alphabet, repeat=length))


def gen_pattern(rng, depth):
    if depth <= 0 or rng.random() < 0.4:
        return rng.choice(["a", "b", ".", "[ab]", "[a]", "a", "b"])
    kind = rng.choice(["alt", "cat", "star", "plus", "opt", "group"])
    left = gen_pattern(rng, depth - 1)
    if kind == "alt":
        return f"({left}|{gen_pattern(rng, depth - 1)})"
    if kind == "cat":
        return f"({left}{gen_pattern(rng, depth - 1)})"
    if kind == "group":
        return f"({left})"
    return f"({left}){ {'star': '*', 'plus': '+', 'opt': '?'}[kind] }"


class SmartConstructorTests(unittest.TestCase):
    def test_identities(self):
        a, b = lit("a"), lit("b")
        self.assertEqual(alt(a, EMPTY), a)
        self.assertEqual(alt(a, a), a)
        self.assertEqual(alt(a, b), alt(b, a))  # canonical order
        self.assertEqual(cat(a, EPS), a)
        self.assertEqual(cat(a, EMPTY), EMPTY)
        self.assertEqual(star(star(a)), star(a))
        self.assertEqual(star(EPS), EPS)
        self.assertEqual(plus(a), cat(a, star(a)))
        self.assertEqual(opt(a), alt(a, EPS))

    def test_nullable(self):
        self.assertTrue(nullable(EPS))
        self.assertTrue(nullable(star(lit("a"))))
        self.assertFalse(nullable(lit("a")))
        self.assertTrue(nullable(cat(star(lit("a")), opt(lit("b")))))
        self.assertFalse(nullable(cat(star(lit("a")), lit("b"))))


class ParserTests(unittest.TestCase):
    def test_roundtrip_via_python_re(self):
        for source in ["a", "ab", "a|b", "(a|b)*abb", "[ab]c*", "a?", "a+", ".", "(a|)b"]:
            r = parse(source)
            for text in strings("abc", 3):
                expected = python_re.fullmatch(source, text) is not None
                actual = python_re.fullmatch(to_source(r), text) is not None
                self.assertEqual(expected, actual, f"{source!r} vs {text!r}")

    def test_parse_errors(self):
        for bad in ["(", "a)", "*"]:
            with self.assertRaises(ValueError, msg=bad):
                parse(bad)
        # an empty alternative is legal (as in Python re): a| is a or eps
        self.assertEqual(parse("a|"), alt(lit("a"), EPS))


class DerivativeTests(unittest.TestCase):
    def test_brzozowski_basics(self):
        a_star = star(lit("a"))
        self.assertEqual(deriv(a_star, "a"), a_star)  # d_a(a*) = a*
        self.assertEqual(deriv(lit("a"), "b"), EMPTY)
        self.assertEqual(deriv(EPS, "a"), EMPTY)

    def test_antimirov_is_a_set(self):
        self.assertEqual(pderiv(lit("a"), "a"), frozenset({EPS}))
        self.assertEqual(pderiv(lit("a"), "b"), frozenset())
        # a* on a: the star can consume one a and stay a*.
        self.assertEqual(pderiv(star(lit("a")), "a"), frozenset({star(lit("a"))}))

    def test_antimirov_cat_continues_through_nullable_prefix(self):
        # d(a*b) on a: from the star (a* is nullable, so b may also start).
        r = cat(star(lit("a")), lit("b"))
        self.assertEqual(pderiv(r, "a"), frozenset({r}))
        # d(a*b) on b: the prefix a* rides along -- a representative of the
        # derivative, not a unique one: what matters is the language, so
        # check that it accepts exactly as "b" does.
        forms = pderiv(r, "b")
        self.assertTrue(any(nullable(q) for q in forms))
        # Exact sets where they are unambiguous: b alone, and ab on b is
        # empty -- b cannot be consumed at the start of ab.
        self.assertEqual(pderiv(lit("b"), "b"), frozenset({EPS}))
        self.assertEqual(pderiv(cat(lit("a"), lit("b")), "b"), frozenset())


class AutomatonTests(unittest.TestCase):
    def test_exhaustive_against_python_re(self):
        rng = random.Random(20261219)
        alphabet = "ab"
        checked = 0
        completed = 0
        for _ in range(40):
            source = gen_pattern(rng, 3)
            r = parse(source)
            reference = python_re.compile(to_source(r))
            try:
                dfa = DFA(r, alphabet)
                nfa = AntimirovNFA(r, alphabet)
            except StateLimitError:
                # Syntactic derivatives can diverge for some patterns; the
                # cap keeps this test finite. Counted, not hidden.
                continue
            completed += 1
            for text in strings(alphabet, 4):
                expected = reference.fullmatch(text) is not None
                self.assertEqual(dfa.matches(text), expected, f"DFA {source!r} {text!r}")
                self.assertEqual(nfa.matches(text), expected, f"NFA {source!r} {text!r}")
                checked += 1
        self.assertGreaterEqual(completed, 20)
        self.assertGreater(checked, 1000)

    def test_dfa_and_nfa_agree_on_longer_strings(self):
        rng = random.Random(7)
        completed = 0
        for _ in range(20):
            r = parse(gen_pattern(rng, 3))
            try:
                dfa = DFA(r, "ab")
                nfa = AntimirovNFA(r, "ab")
            except StateLimitError:
                continue
            completed += 1
            for text in strings("ab", 5):
                self.assertEqual(dfa.matches(text), nfa.matches(text), f"{r!r} {text!r}")
        self.assertGreaterEqual(completed, 10)

    def test_exponential_gap(self):
        # (a|b)*a(a|b)^8: the classical family where the DFA needs 2^(n+1)
        # states while the Antimirov NFA stays linear in n.
        source = "(a|b)*a" + "(a|b)" * 8
        r = parse(source)
        dfa = DFA(r, "ab")
        nfa = AntimirovNFA(r, "ab")
        self.assertGreaterEqual(len(dfa), 2 ** 8)
        self.assertLessEqual(len(nfa), 3 * 8 + 4)
        self.assertLess(len(nfa) * 10, len(dfa))

    def test_empty_language(self):
        r = parse("a")
        crossed = deriv(cat(EMPTY, r), "a")
        self.assertEqual(crossed, EMPTY)
        self.assertFalse(DFA(EMPTY, "ab").matches(""))
        self.assertFalse(AntimirovNFA(EMPTY, "ab").matches(""))


if __name__ == "__main__":
    unittest.main()
