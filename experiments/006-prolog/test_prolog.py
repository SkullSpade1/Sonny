import unittest

from prolog import (
    Atom,
    Program,
    PrologError,
    Struct,
    Var,
    format_term,
    parse_query,
    unify,
    walk,
)


def run(source, query, limit=None):
    prog = Program()
    prog.load_text(source)
    return list(prog.query(query, limit=limit))


def solve_ground(source, query):
    """Run a query with no named variables; return True if it succeeds."""
    prog = Program()
    prog.load_text(source)
    goals, _ = parse_query(query)
    return next(prog.solve(goals), None) is not None


class ReaderTest(unittest.TestCase):
    def test_fact(self):
        prog = Program()
        prog.load_text("rain.")
        clause = prog.clauses[("rain", 0)][0]
        self.assertEqual(clause.head, Atom("rain"))
        self.assertEqual(clause.body, ())

    def test_rule_shares_variables_between_head_and_body(self):
        prog = Program()
        prog.load_text("ancestor(X, Y) :- parent(X, Z), ancestor(Z, Y).")
        clause = prog.clauses[("ancestor", 2)][0]
        self.assertEqual(clause.head.args[0], clause.body[0].args[0])
        self.assertEqual(clause.head.args[1], clause.body[1].args[1])
        self.assertNotEqual(clause.head.args[0], clause.head.args[1])

    def test_anonymous_variables_are_distinct(self):
        prog = Program()
        prog.load_text("p(_, _).")
        args = prog.clauses[("p", 2)][0].head.args
        self.assertNotEqual(args[0], args[1])

    def test_list_syntax(self):
        prog = Program()
        prog.load_text("p([1, 2 | T]).")
        term = prog.clauses[("p", 1)][0].head.args[0]
        self.assertEqual(format_term(term), "[1, 2 | T]")

    def test_empty_list(self):
        prog = Program()
        prog.load_text("p([]).")
        term = prog.clauses[("p", 1)][0].head.args[0]
        self.assertEqual(format_term(term), "[]")

    def test_infix_operator_precedence(self):
        prog = Program()
        prog.load_text("p(X) :- X is 2 + 3 * 4.")
        body = prog.clauses[("p", 1)][0].body[0]
        self.assertEqual(body.functor, "is")
        rhs = body.args[1]
        self.assertEqual(rhs.functor, "+")
        self.assertEqual(rhs.args[1].functor, "*")

    def test_missing_period_is_an_error(self):
        with self.assertRaises(PrologError):
            Program().load_text("p(a)")


class UnificationTest(unittest.TestCase):
    def test_binds_variable(self):
        x = Var("X")
        subst = unify(Struct("f", (x,)), Struct("f", (Atom("a"),)))
        self.assertIsNotNone(subst)
        self.assertEqual(walk(x, subst), Atom("a"))

    def test_repeated_variable_must_match(self):
        x = Var("X")
        self.assertIsNone(unify(Struct("f", (x, x)), Struct("f", (Atom("a"), Atom("b")))))
        self.assertIsNotNone(unify(Struct("f", (x, x)), Struct("f", (Atom("a"), Atom("a")))))

    def test_atoms_and_numbers(self):
        self.assertIsNotNone(unify(Atom("a"), Atom("a")))
        self.assertIsNone(unify(Atom("a"), Atom("b")))
        self.assertIsNotNone(unify(3, 3))
        self.assertIsNone(unify(3, Atom("3")))

    def test_occurs_check(self):
        x = Var("X")
        cyclic = Struct("f", (x,))
        self.assertIsNotNone(unify(x, cyclic))
        self.assertIsNone(unify(x, cyclic, occurs_check=True))

    def test_binding_chains_resolve(self):
        x, y = Var("X"), Var("Y")
        subst = unify(x, y)
        subst = unify(y, 3, subst)
        self.assertEqual(format_term(x, subst), "3")


class ResolutionTest(unittest.TestCase):
    COLORS = "color(red). color(blue)."

    def test_facts_enumerate_in_source_order(self):
        self.assertEqual(
            run(self.COLORS, "color(X)."),
            [{"X": "red"}, {"X": "blue"}],
        )

    def test_no_solution(self):
        self.assertEqual(run(self.COLORS, "color(green)."), [])

    def test_ground_query(self):
        self.assertTrue(solve_ground(self.COLORS, "color(red)."))
        self.assertFalse(solve_ground(self.COLORS, "color(green)."))

    def test_recursive_rule(self):
        family = (
            "parent(alice, bob). parent(bob, carol). parent(carol, dave)."
            "ancestor(X, Y) :- parent(X, Y)."
            "ancestor(X, Y) :- parent(X, Z), ancestor(Z, Y)."
        )
        results = [sol["Who"] for sol in run(family, "ancestor(alice, Who).")]
        self.assertEqual(results, ["bob", "carol", "dave"])

    def test_clauses_are_standardized_apart(self):
        # Without renaming clause variables on every use, the second call
        # would see X already bound to a and fail to match b.
        source = "id(X, X)."
        results = run(source, "id(a, Y), id(b, Z).")
        self.assertEqual(results, [{"Y": "a", "Z": "b"}])

    def test_shared_variables_across_goals(self):
        source = "edge(a, b). edge(b, c). edge(c, a)."
        results = run(source, "edge(X, Y), edge(Y, Z).")
        self.assertEqual(
            [(sol["X"], sol["Y"], sol["Z"]) for sol in results],
            [("a", "b", "c"), ("b", "c", "a"), ("c", "a", "b")],
        )

    def test_append_forward(self):
        source = "append([], L, L). append([H|T], L, [H|R]) :- append(T, L, R)."
        self.assertEqual(
            run(source, "append([1, 2], [3, 4], X)."),
            [{"X": "[1, 2, 3, 4]"}],
        )

    def test_append_backwards_enumerates_splits(self):
        source = "append([], L, L). append([H|T], L, [H|R]) :- append(T, L, R)."
        results = run(source, "append(X, Y, [1, 2]).")
        self.assertEqual(
            [(sol["X"], sol["Y"]) for sol in results],
            [("[]", "[1, 2]"), ("[1]", "[2]"), ("[1, 2]", "[]")],
        )

    def test_recursive_length(self):
        source = "len([], 0). len([_|T], N) :- len(T, M), N is M + 1."
        self.assertEqual(
            run(source, "len([a, b, c], N)."),
            [{"N": "3"}],
        )

    def test_depth_limit_stops_cyclic_rules(self):
        source = "loop :- loop."
        self.assertEqual(run(source, "loop."), [])

    def test_depth_limit_is_configurable(self):
        prog = Program()
        prog.depth_limit = 3
        prog.load_text("count(0). count(N) :- count(M), N is M + 1.")
        goals, _ = parse_query("count(N).")
        # Depth counts goal resolutions: with limit 3 the deepest
        # derivable answer is N = 2, so we get 0, 1 and 2.
        results = list(prog.solve(goals))
        self.assertEqual(
            [format_term(goals[0].args[0], sol) for sol in results],
            ["0", "1", "2"],
        )

    def test_true_and_fail(self):
        self.assertTrue(solve_ground("", "true."))
        self.assertFalse(solve_ground("", "fail."))


class BuiltinTest(unittest.TestCase):
    def test_unify_builtin(self):
        self.assertEqual(run("", "X = 3, Y = X."), [{"X": "3", "Y": "3"}])

    def test_unify_builtin_fails(self):
        self.assertEqual(run("", "3 = 4."), [])

    def test_not_unify(self):
        self.assertEqual(run("", "3 \\= 4."), [{}])
        self.assertEqual(run("", "3 \\= 3."), [])

    def test_arithmetic(self):
        self.assertEqual(run("", "X is 2 + 3 * 4."), [{"X": "14"}])
        self.assertEqual(run("", "X is 7 // 2."), [{"X": "3"}])
        self.assertEqual(run("", "X is 7 / 2."), [{"X": "3.5"}])

    def test_arithmetic_through_rule(self):
        source = "double(X, Y) :- Y is X * 2."
        self.assertEqual(run(source, "double(21, D)."), [{"D": "42"}])

    def test_comparisons(self):
        self.assertTrue(solve_ground("", "4 > 3."))
        self.assertFalse(solve_ground("", "4 < 3."))
        self.assertTrue(solve_ground("", "3 =< 3."))
        self.assertTrue(solve_ground("", "3 >= 3."))

    def test_negation_as_failure(self):
        source = "p(1). p(2). q(2)."
        self.assertEqual(run(source, "p(X), \\+ q(X)."), [{"X": "1"}])

    def test_negation_does_not_bind(self):
        # \+ succeeds without committing X, so X stays unbound afterwards.
        source = "q(2)."
        self.assertEqual(run(source, "\\+ q(1), X = ok."), [{"X": "ok"}])

    def test_arithmetic_error_on_unbound(self):
        prog = Program()
        goals, _ = parse_query("X is Y + 1.")
        with self.assertRaises(PrologError):
            next(prog.solve(goals))


class FormatTest(unittest.TestCase):
    def test_lists(self):
        prog = Program()
        prog.load_text("p([a, b, c]).")
        term = prog.clauses[("p", 1)][0].head.args[0]
        self.assertEqual(format_term(term), "[a, b, c]")

    def test_improper_list(self):
        prog = Program()
        prog.load_text("p([a | T]).")
        term = prog.clauses[("p", 1)][0].head.args[0]
        self.assertEqual(format_term(term), "[a | T]")

    def test_compound(self):
        prog = Program()
        prog.load_text("p(foo(a, bar(b))).")
        term = prog.clauses[("p", 1)][0].head.args[0]
        self.assertEqual(format_term(term), "foo(a, bar(b))")

    def test_unbound_variable_keeps_name(self):
        self.assertEqual(format_term(Var("Who")), "Who")


if __name__ == "__main__":
    unittest.main()
