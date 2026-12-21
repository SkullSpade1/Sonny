"""Tests for the LALR(1) generator.

The load-bearing oracle is an Earley recognizer written here, independent of
the LR machinery: every parser the generator builds must never accept a word
the oracle rejects, and when the table is conflict-free the two languages
must coincide exactly on sampled strings.
"""

import random
import unittest
from collections import defaultdict

from lalr import EOF, Grammar, Parser


# -- independent oracle: Earley recognizer -----------------------------------


def earley_accepts(grammar, tokens):
    """CFG membership by Earley's algorithm (a chart of dotted items)."""
    prods_for = defaultdict(list)
    for lhs, rhs in grammar.user_prods:
        prods_for[lhs].append(rhs)
    n = len(tokens)
    chart = [set() for _ in range(n + 1)]
    start = ("__earley_start__", (grammar.start,), 0, 0)
    chart[0].add(start)
    for i in range(n + 1):
        changed = True
        while changed:
            changed = False
            for lhs, rhs, dot, origin in list(chart[i]):
                if dot < len(rhs):
                    sym = rhs[dot]
                    if sym in prods_for:  # predict
                        for brhs in prods_for[sym]:
                            item = (sym, brhs, 0, i)
                            if item not in chart[i]:
                                chart[i].add(item)
                                changed = True
                    elif i < n and tokens[i] == sym:  # scan
                        item = (lhs, rhs, dot + 1, origin)
                        if item not in chart[i + 1]:
                            chart[i + 1].add(item)
                else:  # complete
                    for lhs2, rhs2, dot2, origin2 in list(chart[origin]):
                        if dot2 < len(rhs2) and rhs2[dot2] == lhs:
                            item = (lhs2, rhs2, dot2 + 1, origin2)
                            if item not in chart[i]:
                                chart[i].add(item)
                                changed = True
    return (start[0], start[1], 1, 0) in chart[n]


# -- grammars ---------------------------------------------------------------

BAL = "S -> ( S ) S | ε"

EXPR = """E -> E + T | T
T -> T * F | F
F -> id | ( E )"""

AMBIG = "E -> E + E | E * E | id | ( E )"

LR1_NOT_LALR = """S -> a A d | b B d | a B e | b A e
A -> c
B -> c"""

ASSIGN = """S -> L = R | R
L -> * R | id
R -> L"""

NULLABLE = """S -> A B
A -> a | ε
B -> b | ε"""

CORPUS = {
    "balanced": BAL,
    "expr": EXPR,
    "ambiguous-expr": AMBIG,
    "lr1-not-lalr": LR1_NOT_LALR,
    "assign": ASSIGN,
    "nullable": NULLABLE,
}


def user_terminals(grammar):
    return sorted(grammar.terminals - {EOF})


def derive(rng, grammar, sym, budget):
    """Random leftmost-ish derivation, truncated when the budget runs out."""
    if sym not in grammar.nonterminals:
        return [sym]
    if budget <= 0:
        return []
    alts = [rhs for lhs, rhs in grammar.user_prods if lhs == sym] or [()]
    rhs = rng.choice(alts)
    out = []
    for s in rhs:
        out.extend(derive(rng, grammar, s, budget - 1))
    return out


def sample_words(rng, grammar, count, max_len=5):
    """Half random token strings, half mutated derivations."""
    terminals = user_terminals(grammar)
    words = []
    for _ in range(count):
        n = rng.randint(0, max_len)
        words.append([rng.choice(terminals) for _ in range(n)])
    for _ in range(count):
        word = derive(rng, grammar, grammar.start, budget=8)
        roll = rng.random()
        if word and roll < 0.4:
            word = word[:rng.randrange(len(word))] + word[rng.randrange(len(word)) + 1:]
        elif word and roll < 0.7:
            word[rng.randrange(len(word))] = rng.choice(terminals)
        elif roll < 0.85:
            word = word + [rng.choice(terminals)]
        words.append(word)
    return words


# -- tests ------------------------------------------------------------------


class EarleyOracleTest(unittest.TestCase):
    def test_oracle_known_cases(self):
        bal = Grammar.from_text(BAL)
        cases = [
            ([], True),
            (["("], False),
            (["(", ")"], True),
            (["(", "(", ")", ")"], True),
            (["(", ")", "(", ")"], True),
            ([")", "("], False),
            (["(", ")", "("], False),
        ]
        for word, expected in cases:
            self.assertEqual(earley_accepts(bal, word), expected, word)

        expr = Grammar.from_text(EXPR)
        cases = [
            (["id"], True),
            (["id", "+", "id"], True),
            (["id", "+", "id", "*", "id"], True),
            (["+", "id"], False),
            (["id", "id"], False),
            (["(", "id", ")"], True),
        ]
        for word, expected in cases:
            self.assertEqual(earley_accepts(expr, word), expected, word)


class GrammarTest(unittest.TestCase):
    def test_text_format_comments_and_epsilon(self):
        g = Grammar.from_text(
            "# a comment\nS -> A $ignored\nA -> a | ε  # trailing comment"
        )
        self.assertEqual(g.start, "S")
        self.assertIn(("A", ()), g.user_prods)

    def test_augmented_start_never_collides(self):
        g = Grammar.from_text("S -> S' | x\nS' -> y")
        self.assertNotIn(g.aug_start, {"S", "S'"})
        self.assertNotIn(g.aug_start, {s for _, rhs in g.user_prods for s in rhs})
        parser = Parser(g)
        self.assertTrue(parser.accepts(["y"]))
        self.assertTrue(parser.accepts(["x"]))
        self.assertFalse(parser.accepts(["y", "x"]))

    def test_eof_is_reserved(self):
        with self.assertRaises(ValueError):
            Grammar.from_text("S -> $ a")

    def test_empty_grammar_rejected(self):
        with self.assertRaises(ValueError):
            Grammar.from_text("   # nothing here\n")


class FirstSetsTest(unittest.TestCase):
    def test_expression_first_sets(self):
        g = Grammar.from_text(EXPR)
        first, nullable = g.first_sets()
        self.assertEqual(first["E"], {"id", "("})
        self.assertEqual(first["T"], {"id", "("})
        self.assertEqual(first["F"], {"id", "("})
        self.assertEqual(nullable, set())

    def test_nullable_chain(self):
        g = Grammar.from_text(NULLABLE)
        first, nullable = g.first_sets()
        self.assertEqual(first["S"], {"a", "b"})
        self.assertEqual(nullable, {g.aug_start, "S", "A", "B"})
        self.assertEqual(g.first_of(("A", "B"), "$"), {"a", "b", "$"})


class AutomatonTest(unittest.TestCase):
    def test_lalr_is_exactly_the_core_merge(self):
        for name, text in CORPUS.items():
            g = Grammar.from_text(text)
            lr1_states, _ = g.lr1_automaton()
            lalr_states, _ = g.lalr_automaton()
            groups = defaultdict(set)
            for items in lr1_states:
                core = frozenset((p, dot) for p, dot, _ in items)
                groups[core] |= items
            self.assertEqual(len(lalr_states), len(groups), name)
            self.assertEqual(set(lalr_states), set(map(frozenset, groups.values())), name)
            self.assertLessEqual(len(lalr_states), len(lr1_states), name)

    def test_automata_are_deterministic(self):
        g = Grammar.from_text(EXPR)
        a1, t1 = g.lr1_automaton()
        a2, t2 = g.lr1_automaton()
        self.assertEqual(a1, a2)
        self.assertEqual(t1, t2)
        m1, mt1 = g.lalr_automaton()
        m2, mt2 = g.lalr_automaton()
        self.assertEqual(m1, m2)
        self.assertEqual(mt1, mt2)

    def test_lr1_states_are_closed(self):
        for name, text in CORPUS.items():
            g = Grammar.from_text(text)
            states, transitions = g.lr1_automaton()
            for items in states:
                self.assertEqual(g.closure(items), items, name)
            for (i, sym), j in transitions.items():
                self.assertTrue(any(
                    dot < len(g.prods[p][1]) and g.prods[p][1][dot] == sym
                    for p, dot, _ in states[i]
                ), name)


class TableTest(unittest.TestCase):
    def test_expression_grammar_is_conflict_free(self):
        g = Grammar.from_text(EXPR)
        for mode in ("lr1", "lalr"):
            parser = Parser(g, mode)
            self.assertEqual(parser.table.conflicts, [], mode)

    def test_ambiguous_grammar_reports_shift_reduce(self):
        g = Grammar.from_text(AMBIG)
        parser = Parser(g)
        self.assertTrue(parser.table.conflicts)
        kind = {(kept[0], dropped[0]) for _, _, kept, dropped in parser.table.conflicts}
        self.assertIn(("shift", "reduce"), kind)

    def test_lr1_not_lalr(self):
        g = Grammar.from_text(LR1_NOT_LALR)
        lr1 = Parser(g, "lr1")
        lalr = Parser(g, "lalr")
        self.assertEqual(lr1.table.conflicts, [])
        self.assertTrue(lalr.table.conflicts)
        self.assertTrue(all(
            {kept[0], dropped[0]} == {"reduce"} for _, _, kept, dropped in lalr.table.conflicts
        ))
        # Merging costs a language: some valid word is no longer parsed.
        words = [["a", "c", "d"], ["a", "c", "e"], ["b", "c", "d"], ["b", "c", "e"]]
        lost = [w for w in words if lr1.accepts(w) and not lalr.accepts(w)]
        self.assertEqual(len(lost), 2)
        for w in words:
            self.assertTrue(earley_accepts(g, w), w)


class ParseTest(unittest.TestCase):
    def test_balanced_parens(self):
        parser = Parser(Grammar.from_text(BAL))
        for word, expected in [
            ([], True),
            (["(", ")"], True),
            (["(", "(", ")", ")"], True),
            (["(", ")", "(", ")"], True),
            (["("], False),
            ([")", "("], False),
            (["(", ")", "("], False),
        ]:
            self.assertEqual(parser.accepts(word), expected, word)

    def test_expression_grammar(self):
        parser = Parser(Grammar.from_text(EXPR))
        for word, expected in [
            (["id"], True),
            (["id", "+", "id", "*", "id"], True),
            (["(", "id", ")"], True),
            (["id", "+"], False),
            (["id", "id"], False),
            (["*", "id"], False),
        ]:
            self.assertEqual(parser.accepts(word), expected, word)

    def test_nullable_grammar(self):
        parser = Parser(Grammar.from_text(NULLABLE))
        for word, expected in [
            ([], True),
            (["a"], True),
            (["b"], True),
            (["a", "b"], True),
            (["b", "a"], False),
            (["a", "a"], False),
        ]:
            self.assertEqual(parser.accepts(word), expected, word)

    def test_assignment_grammar(self):
        # Classic SLR-conflicted grammar (FOLLOW(R) contains '=') that LALR
        # handles: the lookahead, not the follow set, decides the reduce.
        parser = Parser(Grammar.from_text(ASSIGN))
        self.assertEqual(parser.table.conflicts, [])
        for word, expected in [
            (["id"], True),
            (["id", "=", "id"], True),
            (["*", "id", "=", "id"], True),
            (["id", "="], False),
            (["=", "id"], False),
        ]:
            self.assertEqual(parser.accepts(word), expected, word)


class CrossCheckTest(unittest.TestCase):
    """Hold every generated parser to the Earley oracle on sampled strings."""

    SAMPLES = 120

    def test_soundness_and_completeness(self):
        rng = random.Random(20261220)
        for name, text in CORPUS.items():
            g = Grammar.from_text(text)
            lr1 = Parser(g, "lr1")
            lalr = Parser(g, "lalr")
            words = sample_words(rng, g, self.SAMPLES)
            for word in words:
                truth = earley_accepts(g, word)
                for label, parser in (("lr1", lr1), ("lalr", lalr)):
                    got = parser.accepts(word)
                    # Soundness: a parser can only ever miss words, never
                    # invent them -- even when its table has conflicts.
                    self.assertFalse(got and not truth,
                                     "%s/%s falsely accepted %r" % (name, label, word))
                    if not parser.table.conflicts:
                        self.assertEqual(got, truth,
                                         "%s/%s disagreed on %r" % (name, label, word))


if __name__ == "__main__":
    unittest.main()
