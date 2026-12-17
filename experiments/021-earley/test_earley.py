"""Tests for the Earley parser (experiment 021).

Earley is cross-checked against an independent span-fixpoint recogniser on
handwritten grammars and on hundreds of randomly generated ones.
"""

import random
import unittest

from earley import (
    GRAMMARS,
    ParseError,
    earley_recognize,
    span_recognize,
)

PARENS = GRAMMARS["parens"]
ARITH = GRAMMARS["arith"]
AMBIG = GRAMMARS["ambig"]


class HandwrittenTests(unittest.TestCase):
    def check_both(self, grammar, start, text, expected):
        tokens = text.split()
        self.assertEqual(earley_recognize(grammar, start, tokens), expected, f"earley: {text!r}")
        self.assertEqual(span_recognize(grammar, start, tokens), expected, f"span: {text!r}")

    def test_balanced_parens(self):
        for text in ["", "( )", "( ( ) )", "( ) ( )", "( ( ) ) ( )"]:
            self.check_both(PARENS, "S", text, True)
        for text in ["(", ")", "( ( )", "( ) ) (", ") ("]:
            self.check_both(PARENS, "S", text, False)

    def test_left_recursive_arithmetic(self):
        for text in ["n", "n + n", "n * n", "n + n * n", "( n + n ) * n", "( ( n ) )"]:
            self.check_both(ARITH, "E", text, True)
        for text in ["+", "n +", "* n", "n (", "( n", "n n"]:
            self.check_both(ARITH, "E", text, False)

    def test_ambiguous_grammar_recognises_sums(self):
        for text in ["n", "n + n", "n + n + n + n"]:
            self.check_both(AMBIG, "E", text, True)
        self.check_both(AMBIG, "E", "n +", False)

    def test_unknown_start_symbol(self):
        with self.assertRaises(ParseError):
            earley_recognize(PARENS, "Nope", [])


def random_grammar(rng):
    """Small random CFG: 2-4 nonterminals, a/b terminals, nullable allowed."""
    nts = ["A", "B", "C", "D"][: rng.randint(2, 4)]
    grammar = {}
    for i, nt in enumerate(nts):
        prods = []
        for _ in range(rng.randint(1, 3)):
            length = rng.randint(0, 3)
            symbols = []
            for _ in range(length):
                if rng.random() < 0.5:
                    symbols.append(rng.choice(nts))
                else:
                    symbols.append(rng.choice(["a", "b"]))
            prods.append(tuple(symbols))
        grammar[nt] = prods
    return grammar, nts[0]


class DifferentialTests(unittest.TestCase):
    """Two independent algorithms must agree on random grammars."""

    def test_two_hundred_random_grammar_string_pairs(self):
        rng = random.Random(20261217)
        agreed = 0
        for _ in range(200):
            grammar, start = random_grammar(rng)
            length = rng.randint(0, 4)
            tokens = [rng.choice(["a", "b"]) for _ in range(length)]
            mine = earley_recognize(grammar, start, tokens)
            reference = span_recognize(grammar, start, tokens)
            self.assertEqual(mine, reference, f"grammar={grammar} start={start} tokens={tokens}")
            agreed += mine
        # Sanity: the sample was not all-rejects (that would prove little).
        self.assertGreater(agreed, 5)


if __name__ == "__main__":
    unittest.main()
