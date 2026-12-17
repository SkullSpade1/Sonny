import random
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


def values(source, query, name="X"):
    return [sol[name] for sol in run(source, query)]


def pairs(source, query, first="X", second="Y"):
    return [(sol[first], sol[second]) for sol in run(source, query)]


MEMBER = "member(X, [X|_]). member(X, [_|T]) :- member(X, T)."


class ReaderTest(unittest.TestCase):
    def body(self, text):
        prog = Program()
        prog.load_text(text)
        return prog.clauses[("p", 1)][0].body

    def test_fact_has_no_body(self):
        prog = Program()
        prog.load_text("rain.")
        clause = prog.clauses[("rain", 0)][0]
        self.assertEqual(clause.head, Atom("rain"))
        self.assertIsNone(clause.body)

    def test_rule_shares_variables_between_head_and_body(self):
        prog = Program()
        prog.load_text("ancestor(X, Y) :- parent(X, Z), ancestor(Z, Y).")
        clause = prog.clauses[("ancestor", 2)][0]
        parent, ancestor = clause.body.args
        self.assertEqual(clause.head.args[0], parent.args[0])
        self.assertEqual(clause.head.args[1], ancestor.args[1])
        self.assertEqual(parent.args[1], ancestor.args[0])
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
        body = self.body("p(X) :- X is 2 + 3 * 4.")
        self.assertEqual(body.functor, "is")
        rhs = body.args[1]
        self.assertEqual(rhs.functor, "+")
        self.assertEqual(rhs.args[1].functor, "*")

    def test_conjunction_is_right_associative(self):
        body = self.body("p(X) :- a, b, c.")
        self.assertEqual(body.functor, ",")
        self.assertEqual(body.args[0], Atom("a"))
        self.assertEqual(body.args[1].functor, ",")
        self.assertEqual(body.args[1].args[0], Atom("b"))

    def test_comma_binds_tighter_than_semicolon(self):
        body = self.body("p(X) :- a, b ; c.")
        self.assertEqual(body.functor, ";")
        self.assertEqual(body.args[0].functor, ",")
        self.assertEqual(body.args[1], Atom("c"))

    def test_if_then_else_precedence(self):
        body = self.body("p(X) :- a -> b ; c.")
        self.assertEqual(body.functor, ";")
        self.assertEqual(body.args[0].functor, "->")
        self.assertEqual(body.args[1], Atom("c"))

    def test_if_then_else_binds_tighter_than_semicolon(self):
        body = self.body("p(X) :- a ; b -> c.")
        self.assertEqual(body.functor, ";")
        self.assertEqual(body.args[0], Atom("a"))
        self.assertEqual(body.args[1].functor, "->")

    def test_arrow_is_right_associative(self):
        body = self.body("p(X) :- a -> b -> c.")
        self.assertEqual(body.functor, "->")
        self.assertEqual(body.args[0], Atom("a"))
        self.assertEqual(body.args[1].functor, "->")

    def test_cut_is_an_atom_inside_conjunction(self):
        body = self.body("p(X) :- a, !, b.")
        self.assertEqual(body.args[0], Atom("a"))
        rest = body.args[1]
        self.assertEqual(rest.args[0], Atom("!"))
        self.assertEqual(rest.args[1], Atom("b"))

    def test_parenthesized_conjunction(self):
        body = self.body("p(X) :- (a, b).")
        self.assertEqual(body.functor, ",")

    def test_comma_separates_arguments_not_conjuncts(self):
        body = self.body("p(X) :- q(a, b), r.")
        self.assertEqual(body.args[0], Struct("q", (Atom("a"), Atom("b"))))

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
        self.assertEqual(run("loop :- loop.", "loop."), [])

    def test_depth_limit_is_configurable(self):
        # Each recursion level costs one depth unit, so with limit L the
        # derivable answers are exactly 0..L (the fact is reached at
        # depth L, and the next recursive body would exceed it).
        for limit in (2, 4):
            prog = Program()
            prog.depth_limit = limit
            prog.load_text("count(0). count(N) :- count(M), N is M + 1.")
            goals, _ = parse_query("count(N).")
            results = list(prog.solve(goals))
            self.assertEqual(
                [format_term(goals[0].args[0], sol) for sol in results],
                [str(n) for n in range(limit + 1)],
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

    def test_unbound_variables_are_omitted_from_answers(self):
        self.assertEqual(run(MEMBER, "\\+ member(3, [1]), Y = ok."), [{"Y": "ok"}])

    def test_arithmetic_error_on_unbound(self):
        prog = Program()
        goals, _ = parse_query("X is Y + 1.")
        with self.assertRaises(PrologError):
            next(prog.solve(goals))


class CutTest(unittest.TestCase):
    def test_cut_prunes_clause_alternatives(self):
        source = "p(X) :- X = 1, !. p(2)."
        self.assertEqual(values(source, "p(X)."), ["1"])

    def test_cut_not_reached_when_left_goals_fail(self):
        source = "p(X) :- X = 1, !. p(2)."
        self.assertTrue(solve_ground(source, "p(2)."))
        self.assertEqual(run(source, "p(2)."), [{}])

    def test_cut_prunes_goals_to_its_left(self):
        source = MEMBER + "q(X) :- member(X, [1, 2, 3]), !."
        self.assertEqual(values(source, "q(X)."), ["1"])

    def test_cut_does_not_prune_goals_to_its_right(self):
        source = MEMBER + "p(X, Y) :- member(X, [1, 2]), !, member(Y, [a, b])."
        self.assertEqual(pairs(source, "p(X, Y)."), [("1", "a"), ("1", "b")])

    def test_cut_inside_called_predicate_is_local(self):
        source = MEMBER + "inner(X) :- member(X, [1, 2]), !. outer(X) :- inner(X). outer(99)."
        self.assertEqual(values(source, "outer(X)."), ["1", "99"])

    def test_failure_after_cut_does_not_backtrack(self):
        source = MEMBER + "p(X) :- member(X, [1, 2]), !, X = 2."
        self.assertEqual(run(source, "p(X)."), [])

    def test_max_with_cut(self):
        source = "max(X, Y, X) :- X >= Y, !. max(_, Y, Y)."
        self.assertEqual(values(source, "max(3, 5, M).", "M"), ["5"])
        self.assertEqual(values(source, "max(5, 3, M).", "M"), ["5"])

    def test_cut_makes_sign_deterministic(self):
        source = (
            "sign(N, S) :- N < 0, !, S = negative."
            "sign(N, S) :- N = 0, !, S = zero."
            "sign(_, positive)."
        )
        self.assertEqual(values(source, "sign(-5, S).", "S"), ["negative"])
        self.assertEqual(values(source, "sign(0, S).", "S"), ["zero"])
        self.assertEqual(values(source, "sign(7, S).", "S"), ["positive"])
        self.assertEqual(run(source, "sign(-5, positive)."), [])

    def test_cut_scope_is_per_invocation(self):
        # The cut in the recursive pick commits only that invocation, so
        # the outer fallback clause still runs.
        source = (
            "pick([H|_], H) :- H = stop, !."
            "pick([_|T], X) :- pick(T, X)."
            "pick(_, fallback)."
        )
        self.assertEqual(values(source, "pick([a, stop], X)."), ["stop", "fallback"])

    def test_cut_as_meta_argument(self):
        self.assertTrue(solve_ground("", "once(!)."))
        self.assertFalse(solve_ground("", "\\+ !."))


class DisjunctionTest(unittest.TestCase):
    def test_or_enumerates_both_branches(self):
        self.assertEqual(values("", "(X = a ; X = b)."), ["a", "b"])

    def test_cut_after_or_prunes_both_branches(self):
        self.assertEqual(values("", "(X = a ; X = b), !."), ["a"])

    def test_cut_in_left_branch_prunes_right(self):
        self.assertEqual(values("", "(X = a, ! ; X = b)."), ["a"])

    def test_cut_not_reached_in_failing_left_branch(self):
        self.assertEqual(values("", "(fail, ! ; X = b)."), ["b"])

    def test_cut_in_right_branch(self):
        self.assertEqual(values("", "(X = a ; X = b, !)."), ["a", "b"])


class IfThenElseTest(unittest.TestCase):
    def test_then_branch_only(self):
        source = MEMBER
        self.assertEqual(
            values(source, "(member(X, [1, 2]) -> Y = first ; Y = none).", "Y"),
            ["first"],
        )

    def test_else_branch_when_condition_fails(self):
        self.assertEqual(
            values("", "(fail -> Y = first ; Y = none).", "Y"), ["none"]
        )

    def test_condition_is_committed(self):
        # The anonymous cut in the condition means member is not retried.
        source = MEMBER
        self.assertEqual(
            pairs(source, "(member(X, [1, 2]) -> Y = seen ; Y = none)."),
            [("1", "seen")],
        )

    def test_then_cut_escapes_to_enclosing_predicate(self):
        source = "p(X) :- (true -> !, X = 1 ; X = 2). p(3)."
        self.assertEqual(values(source, "p(X)."), ["1"])

    def test_condition_cut_does_not_escape(self):
        source = "p(X) :- (X = 1, ! -> fail ; true). p(2)."
        self.assertEqual(values(source, "p(X)."), ["2"])

    def test_nested_if_then_else(self):
        source = MEMBER
        self.assertEqual(
            pairs(
                source,
                "(member(X, [1, 2]) -> (X = 1 -> Y = one ; Y = two) ; Y = none).",
            ),
            [("1", "one")],
        )


class MetaCallTest(unittest.TestCase):
    def test_once_gives_first_solution_only(self):
        self.assertEqual(values(MEMBER, "once(member(X, [1, 2, 3]))."), ["1"])

    def test_once_cut_is_opaque(self):
        source = MEMBER + "p(X) :- once(member(X, [1, 2])). p(9)."
        self.assertEqual(values(source, "p(X)."), ["1", "9"])

    def test_call_is_transparent_to_cut(self):
        source = MEMBER + "p(X) :- call((member(X, [1, 2]), !)). p(9)."
        self.assertEqual(values(source, "p(X)."), ["1"])

    def test_call_enumerates_everything(self):
        self.assertEqual(values(MEMBER, "call(member(X, [1, 2]))."), ["1", "2"])

    def test_negation_with_cut_inside(self):
        # With the cut, member is not retried after X = 2 fails, so the
        # inner goal fails and \+ succeeds. Without it, X = 2 would be
        # found on the second try and the negation would fail.
        self.assertTrue(solve_ground(MEMBER, "\\+ (member(X, [1, 2]), !, X = 2)."))
        self.assertFalse(solve_ground(MEMBER, "\\+ (member(X, [1, 2]), X = 2)."))


class CutInvariantTest(unittest.TestCase):
    def test_cut_solutions_are_a_prefix_of_uncut_solutions(self):
        # A cut can only prune alternatives, never invent new ones, and it
        # prunes *later* branches -- so its answers must be a prefix of the
        # uncut answer sequence, and exactly the first left answer crossed
        # with every right answer.
        rng = random.Random(7)
        for _ in range(20):
            left = [rng.randrange(3) for _ in range(rng.randrange(1, 4))]
            right = [rng.randrange(3) for _ in range(rng.randrange(1, 4))]
            list1 = "[" + ", ".join(map(str, left)) + "]"
            list2 = "[" + ", ".join(map(str, right)) + "]"
            uncut = pairs(MEMBER, f"member(X, {list1}), member(Y, {list2}).")
            cut = pairs(MEMBER, f"member(X, {list1}), !, member(Y, {list2}).")
            self.assertEqual(cut, uncut[: len(cut)])
            self.assertEqual(cut, [(str(left[0]), str(y)) for y in right])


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
