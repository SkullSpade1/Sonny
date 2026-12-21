"""Tests for tabling.

The contract: for a definite-clause program the tabled engine returns exactly
the query's instances in the least Herbrand model -- and it terminates on the
left-recursive programs where plain SLD resolution does not.
"""

import itertools
import random
import unittest

import tabling
from tabling import (
    NIL,
    Var,
    canonical,
    cons,
    grammar_program,
    path_program,
    py_list,
    query_answers,
    resolve,
    sld_answers,
    unify,
)

CONSTS = ("a", "b", "c")


def atom(name):
    return (name, ())


def ground_instances(term, consts):
    """Every ground instance of term over consts (each variable gets each constant)."""
    variables = []

    def collect(t):
        if isinstance(t, Var):
            if all(v.id != t.id for v in variables):
                variables.append(t)
        else:
            for arg in t[1]:
                collect(arg)

    collect(term)
    out = set()
    for values in itertools.product(sorted(consts), repeat=len(variables)):
        binding = {v.id: (val, ()) for v, val in zip(variables, values)}
        out.add(canonical(resolve(term, binding)))
    return out


def least_model(program):
    """The least Herbrand model of a Datalog program, by naive fixpoint."""
    facts = [head for head, body in program if not body]
    keys = {canonical(f) for f in facts}
    changed = True
    while changed:
        changed = False
        for head, body in program:
            if not body:
                continue
            for combo in itertools.product(facts, repeat=len(body)):
                binding = {}
                if all(unify(goal, fact, binding) for goal, fact in zip(body, combo)):
                    instance = resolve(head, binding)
                    key = canonical(instance)
                    if key not in keys:
                        keys.add(key)
                        facts.append(instance)
                        changed = True
    return facts


def reachable(edges, start):
    """Nodes reachable from start by one or more edges (start only if on a cycle)."""
    seen = set()
    frontier = [start]
    while frontier:
        u = frontier.pop()
        for a, b in edges:
            if a == u and b not in seen:
                seen.add(b)
                frontier.append(b)
    return seen


def earley_accepts(grammar, start, tokens):
    """Classic Earley recognizer.  grammar: {nonterminal: [rhs, ...]}; an rhs item
    is a nonterminal (a key) or a terminal symbol."""
    rules = [(lhs, tuple(rhs)) for lhs, alternatives in grammar.items() for rhs in alternatives]
    chart = [set() for _ in range(len(tokens) + 1)]
    chart[0] = {(i, 0, 0) for i, (lhs, _) in enumerate(rules) if lhs == start}
    for pos in range(len(tokens) + 1):
        changed = True
        while changed:
            changed = False
            for ri, dot, origin in list(chart[pos]):
                _lhs, rhs = rules[ri]
                if dot == len(rhs):
                    for rj, dj, oj in list(chart[origin]):
                        lhs2, rhs2 = rules[rj]
                        if dj < len(rhs2) and rhs2[dj] == rules[ri][0]:
                            if (rj, dj + 1, oj) not in chart[pos]:
                                chart[pos].add((rj, dj + 1, oj))
                                changed = True
                elif rhs[dot] in grammar:
                    for rj, (lhs2, _) in enumerate(rules):
                        if lhs2 == rhs[dot] and (rj, 0, pos) not in chart[pos]:
                            chart[pos].add((rj, 0, pos))
                            changed = True
                elif pos < len(tokens) and tokens[pos] == rhs[dot]:
                    if (ri, dot + 1, origin) not in chart[pos + 1]:
                        chart[pos + 1].add((ri, dot + 1, origin))
    return any(rules[ri][0] == start and dot == len(rules[ri][1]) and origin == 0
               for ri, dot, origin in chart[len(tokens)])


EXPR_GRAMMAR = {
    "E": [["E", "+", "T"], ["T"]],
    "T": [["T", "*", "F"], ["F"]],
    "F": ["a"],
}


def random_program(rng):
    """A small safe Datalog program over p/1, q/1, r/2 and the constants a, b, c."""
    signature = [("p", 1), ("q", 1), ("r", 2)]
    program = []
    for _ in range(rng.randint(1, 4)):
        name, arity = rng.choice(signature)
        args = tuple((rng.choice(CONSTS), ()) for _ in range(arity))
        program.append(((name, args), ()))
    for _ in range(rng.randint(1, 3)):
        name, arity = rng.choice(signature)
        head_vars = tuple(Var() for _ in range(arity))
        body = []
        for _ in range(rng.randint(1, 2)):
            bname, barity = rng.choice(signature)
            body.append((bname, tuple(rng.choice(head_vars) for _ in range(barity))))
        body_vars = {v.id for goal in body for v in goal[1] if isinstance(v, Var)}
        if any(v.id not in body_vars for v in head_vars):
            continue  # unsafe rule: a head variable would stay unconstrained
        program.append(((name, head_vars), tuple(body)))
    return program


class TermTests(unittest.TestCase):
    def test_canonical_is_variant_independent(self):
        x, y, a, b = Var(), Var(), Var(), Var()
        self.assertEqual(canonical(("p", (x, y))), canonical(("p", (a, b))))
        self.assertNotEqual(canonical(("p", (x, y))), canonical(("p", (x, x))))

    def test_unify(self):
        x, y = Var(), Var()
        binding = {}
        self.assertTrue(unify(("p", (x, ("a", ()))), ("p", (("b", ()), y)), binding))
        self.assertEqual(resolve(x, binding), ("b", ()))
        self.assertEqual(resolve(y, binding), ("a", ()))
        self.assertFalse(unify(("p", (("a", ()),)), ("q", (("a", ()),)), {}))
        self.assertFalse(unify(("p", (("a", ()),)), ("p", (("b", ()),)), {}))


class TablingTests(unittest.TestCase):
    def assert_query_answers(self, program, query, consts):
        """The tabled answers are exactly the query's instances in the least model.

        Returns the expected answer set, so callers can count non-trivial cases:
        agreement on empty sets proves nothing.
        """
        answers = query_answers(program, query, max_rounds=500)
        got = set()
        for answer in answers:
            self.assertTrue(unify(query, answer, {}),
                            "answer %r is not an instance of query %r" % (answer, query))
            got |= ground_instances(answer, consts)
        want = {canonical(fact) for fact in least_model(program) if unify(query, fact, {})}
        self.assertEqual(got, want)
        return want

    def test_left_recursion_with_no_base_case(self):
        x = Var()
        program = [(("p", (x,)), (("p", (x,)),))]
        self.assertEqual(query_answers(program, ("p", (atom("a"),))), [])

    def test_left_recursion_with_base_case(self):
        x = Var()
        program = [
            (("p", (x,)), (("p", (x,)),)),
            (("p", (x,)), (("q", (x,)),)),
            (("q", (atom("a"),)), ()),
        ]
        self.assert_query_answers(program, ("p", (Var(),)), CONSTS)

    def test_mutual_recursion(self):
        x = Var()
        program = [
            (("p", (x,)), (("q", (x,)),)),
            (("q", (x,)), (("p", (x,)),)),
            (("p", (x,)), (("base", (x,)),)),
            (("base", (atom("z"),)), ()),
        ]
        self.assert_query_answers(program, ("p", (Var(),)), CONSTS)

    def test_path_matches_bfs(self):
        rng = random.Random(11)
        vertices = "abcde"
        for _ in range(8):
            edges = [(u, v) for u in vertices for v in vertices if rng.random() < 0.3]
            program = path_program(edges)
            for start in vertices[:3]:
                query = ("path", ((start, ()), Var()))
                got = {canonical(a) for a in query_answers(program, query)}
                want = {canonical(("path", ((start, ()), (v, ()))))
                        for v in reachable(edges, start)}
                self.assertEqual(got, want, (edges, start))

    def test_answers_are_unique(self):
        # d is reachable from a two ways: b -> d and c -> d.
        edges = [("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")]
        answers = query_answers(path_program(edges), ("path", (atom("a"), Var())))
        keys = [canonical(a) for a in answers]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn(canonical(("path", (atom("a"), atom("d")))), set(keys))

    def test_untabled_search_exhausts_budget(self):
        program = path_program([("a", "b"), ("b", "a")])
        query = ("path", (atom("a"), Var()))
        _plain, _steps, exhausted = sld_answers(program, query, max_steps=2000)
        self.assertTrue(exhausted)
        got = {canonical(a) for a in query_answers(program, query)}
        self.assertEqual(got, {canonical(("path", (atom("a"), atom("a")))),
                               canonical(("path", (atom("a"), atom("b"))))})

    def test_random_datalog_matches_least_model(self):
        rng = random.Random(7)
        checked = 0
        nonempty = 0
        for case in range(40):
            program = random_program(rng)
            if not program:
                continue
            name, arity = rng.choice([("p", 1), ("q", 1), ("r", 2)])
            query = (name, tuple(Var() if rng.random() < 0.6 else (rng.choice(CONSTS), ())
                                for _ in range(arity)))
            with self.subTest(case=case, program=program, query=query):
                want = self.assert_query_answers(program, query, CONSTS)
                checked += 1
                nonempty += 1 if want else 0
        self.assertGreaterEqual(checked, 30)
        self.assertGreaterEqual(nonempty, 10)


class GrammarTests(unittest.TestCase):
    def accepts(self, program, tokens):
        word = py_list([(t, ()) for t in tokens])
        return bool(query_answers(program, ("expr", (word, NIL)), max_rounds=2000))

    def test_two_grammar_forms_agree(self):
        hand = grammar_program(implicit=False)
        dcg = grammar_program(implicit=True)
        rng = random.Random(5)
        words = [w for length in range(4) for w in itertools.product("a+*", repeat=length)]
        words += [tuple(rng.choice("a+*") for _ in range(rng.randint(4, 5))) for _ in range(10)]
        for tokens in words:
            with self.subTest(tokens=tokens):
                self.assertEqual(self.accepts(hand, tokens), self.accepts(dcg, tokens))

    def test_left_recursive_grammar_matches_earley(self):
        program = grammar_program(implicit=False)
        rng = random.Random(9)
        words = [w for length in range(4) for w in itertools.product("a+*", repeat=length)]
        words += [tuple(rng.choice("a+*") for _ in range(rng.randint(4, 6))) for _ in range(10)]
        for tokens in words:
            with self.subTest(tokens=tokens):
                self.assertEqual(self.accepts(program, tokens),
                                 earley_accepts(EXPR_GRAMMAR, "E", tokens))

    def test_difference_list_left_recursion_matches_earley(self):
        # s --> s a | a ;  a --> x.   written directly as difference lists.
        x, y, z = Var(), Var(), Var()
        program = [
            (("s", (x, y)), (("s", (x, z)), ("a", (z, y)))),
            (("s", (x, y)), (("a", (x, y)),)),
        ]
        x = Var()
        program.append((("a", (cons(atom("x"), x), x)), ()))
        grammar = {"S": [["S", "A"], ["A"]], "A": ["x"]}
        for length in range(7):
            tokens = ("x",) * length
            word = py_list([(t, ()) for t in tokens])
            got = bool(query_answers(program, ("s", (word, NIL))))
            self.assertEqual(got, earley_accepts(grammar, "S", tokens), tokens)


if __name__ == "__main__":
    unittest.main()
