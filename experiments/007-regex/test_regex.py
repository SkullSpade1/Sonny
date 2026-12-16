"""Tests for the dual-engine regex matcher (experiment 007).

The interesting test is test_engines_agree_on_random_inputs: two
independently written engines implementing the same language must agree
on every random pattern/string pair, which is a much stronger claim
than hand-picked examples.
"""

import random
import unittest

from regex import (
    RegexError,
    fullmatch_backtrack,
    fullmatch_nfa,
    parse,
)

BOTH = (fullmatch_backtrack, fullmatch_nfa)


def matches(pattern: str, text: str) -> tuple[bool, bool]:
    node = parse(pattern)
    return (fullmatch_backtrack(node, text), fullmatch_nfa(node, text))


class ParserTests(unittest.TestCase):
    def test_sequence_of_chars(self):
        self.assertEqual(parse("ab"), ("seq", (("char", "a"), ("char", "b"))))

    def test_alternation_binds_loosest(self):
        self.assertEqual(
            parse("a|bc"),
            ("alt", ("char", "a"), ("seq", (("char", "b"), ("char", "c")))),
        )

    def test_quantifier_binds_tightest(self):
        self.assertEqual(parse("ab*"), ("seq", (("char", "a"), ("star", ("char", "b")))))

    def test_grouping(self):
        self.assertEqual(parse("(ab)*"), ("star", ("seq", (("char", "a"), ("char", "b")))))

    def test_any(self):
        self.assertEqual(parse("."), ("any",))

    def test_class_with_range(self):
        self.assertEqual(parse("[a-cx]"), ("class", frozenset("abcx"), False))

    def test_negated_class(self):
        self.assertEqual(parse("[^ab]"), ("class", frozenset("ab"), True))

    def test_escape(self):
        self.assertEqual(parse(r"\*"), ("char", "*"))

    def test_empty_pattern(self):
        self.assertEqual(parse(""), ("seq", ()))

    def test_errors(self):
        for bad in ["(", ")", "*a", "[", "[a", "\\", "a|*"]:
            with self.assertRaises(RegexError, msg=bad):
                parse(bad)

    def test_bad_range(self):
        with self.assertRaises(RegexError):
            parse("[z-a]")


class MatchingTests(unittest.TestCase):
    CASES = [
        # pattern, text, expected
        ("abc", "abc", True),
        ("abc", "abd", False),
        ("abc", "ab", False),
        ("a.c", "abc", True),
        ("a.c", "ac", False),
        ("a*", "", True),
        ("a*", "aaa", True),
        ("a+b", "aaab", True),
        ("a+b", "b", False),
        ("ab?c", "ac", True),
        ("ab?c", "abc", True),
        ("(a|b)+", "abba", True),
        ("(a|b)+", "abc", False),
        ("[a-c]+", "abc", True),
        ("[a-c]+", "abd", False),
        ("[^a-c]+", "xyz", True),
        ("[^a-c]+", "xay", False),
        ("[a-]", "-", True),              # trailing dash is a literal in a class
        (".*", "anything\nreally", True),  # '.' matches any char here, even newline
        ("(a*)*b", "aaab", True),          # nested star must terminate
        ("()*", "", True),                # empty-matching star must terminate
    ]

    def test_hand_picked_cases_on_both_engines(self):
        for pattern, text, expected in self.CASES:
            with self.subTest(pattern=pattern, text=text):
                self.assertEqual(matches(pattern, text), (expected, expected))


def random_pattern(rng: random.Random, depth: int = 0) -> str:
    if depth > 2 or rng.random() < 0.35:
        return rng.choice(["a", "b", ".", "[ab]", "[^a]"])
    op = rng.choice(["seq", "alt", "star", "plus", "opt"])
    if op == "seq":
        return random_pattern(rng, depth + 1) + random_pattern(rng, depth + 1)
    if op == "alt":
        return f"({random_pattern(rng, depth + 1)}|{random_pattern(rng, depth + 1)})"
    quant = {"star": "*", "plus": "+", "opt": "?"}[op]
    return f"({random_pattern(rng, depth + 1)}){quant}"


class EquivalenceTests(unittest.TestCase):
    def test_engines_agree_on_random_inputs(self):
        rng = random.Random(2026)
        for _ in range(300):
            pattern = random_pattern(rng)
            text = "".join(rng.choice("ab") for _ in range(rng.randint(0, 5)))
            with self.subTest(pattern=pattern, text=text):
                try:
                    node = parse(pattern)
                except RegexError:
                    continue
                bt = fullmatch_backtrack(node, text)
                nfa = fullmatch_nfa(node, text)
                self.assertEqual(bt, nfa, f"engines disagree on {pattern!r} / {text!r}")


if __name__ == "__main__":
    unittest.main()
