"""Tests for the DPLL SAT solver.

The style is invariants over examples: random formulas cross-checked
against brute force, known counting answers for n-queens, and the
pigeonhole family (the classic unsatisfiable benchmark) checked in
both directions.
"""

import itertools
import random
import unittest

from sat import (
    count_solutions,
    format_model,
    parse_dimacs,
    satisfies,
    solve,
)


def brute_force(clauses, n_vars):
    """First satisfying full assignment by enumeration, or None."""
    for bits in itertools.product((False, True), repeat=n_vars):
        model = {i + 1: bits[i] for i in range(n_vars)}
        if satisfies(clauses, model):
            return model
    return None


def brute_count(clauses, n_vars):
    return sum(
        1
        for bits in itertools.product((False, True), repeat=n_vars)
        if satisfies(clauses, {i + 1: bits[i] for i in range(n_vars)})
    )


def random_formula(rng, n_vars, n_clauses):
    """Random CNF, allowing tautologies and repeated literals."""
    clauses = []
    for _ in range(n_clauses):
        width = rng.choice([1, 2, 3, 3])
        clauses.append(
            tuple(rng.choice([-1, 1]) * rng.randint(1, n_vars) for _ in range(width))
        )
    return clauses


def pigeonhole(pigeons, holes):
    """PHP(pigeons, holes): inject pigeons into holes -> unsat if > holes."""
    def v(p, h):
        return p * holes + h + 1

    clauses = [tuple(v(p, h) for h in range(holes)) for p in range(pigeons)]
    for h in range(holes):
        for p1 in range(pigeons):
            for p2 in range(p1 + 1, pigeons):
                clauses.append((-v(p1, h), -v(p2, h)))
    return clauses


def queens_clauses(n):
    """n-queens: exactly one queen per row/column, at most one per diagonal."""
    def v(r, c):
        return r * n + c + 1

    clauses = []
    for r in range(n):
        clauses.append(tuple(v(r, c) for c in range(n)))
        for c1, c2 in itertools.combinations(range(n), 2):
            clauses.append((-v(r, c1), -v(r, c2)))
    for c in range(n):
        for r1, r2 in itertools.combinations(range(n), 2):
            clauses.append((-v(r1, c), -v(r2, c)))
    for r1 in range(n):
        for c1 in range(n):
            for r2 in range(r1 + 1, n):
                for c2 in range(n):
                    if abs(r1 - r2) == abs(c1 - c2):
                        clauses.append((-v(r1, c1), -v(r2, c2)))
    return clauses


class TestBasics(unittest.TestCase):
    def test_empty_formula_is_sat(self):
        self.assertEqual(solve([]), {})

    def test_empty_clause_is_unsat(self):
        self.assertIsNone(solve([()]))

    def test_unit_clauses(self):
        self.assertEqual(solve([(1,), (2,)]), {1: True, 2: True})

    def test_contradicting_units_are_unsat_without_branching(self):
        self.assertIsNone(solve([(1,), (-1,)]))

    def test_propagation_chain(self):
        # 1 -> 2, 2 -> 3, 1 is true, so 3 must be true
        model = solve([(1,), (-1, 2), (-2, 3)])
        self.assertEqual(model, {1: True, 2: True, 3: True})

    def test_tautology_imposes_nothing(self):
        model = solve([(1, -1), (2,)])
        self.assertTrue(model[2])

    def test_model_satisfies(self):
        clauses = [(1, 2), (-1, 3), (-3, -2)]
        model = solve(clauses)
        self.assertIsNotNone(model)
        self.assertTrue(satisfies(clauses, model))


class TestAgainstBruteForce(unittest.TestCase):
    def test_random_formulas_agree_on_sat(self):
        rng = random.Random(1234)
        for _ in range(200):
            n = rng.randint(1, 7)
            clauses = random_formula(rng, n, rng.randint(0, 18))
            model = solve(clauses)
            expected = brute_force(clauses, n)
            self.assertEqual(
                model is not None, expected is not None, msg=repr(clauses)
            )
            if model is not None:
                self.assertTrue(satisfies(clauses, model), msg=repr(clauses))

    def test_random_formulas_agree_on_counts(self):
        rng = random.Random(99)
        for _ in range(100):
            n = rng.randint(1, 7)
            clauses = random_formula(rng, n, rng.randint(0, 14))
            self.assertEqual(
                count_solutions(clauses, n), brute_count(clauses, n), msg=repr(clauses)
            )

    def test_count_limit(self):
        # exactly one solution: counting with limit 2 must stop at ... 1
        clauses = [(1,), (2,), (3,)]
        self.assertEqual(count_solutions(clauses, 3, limit=2), 1)
        # many solutions: limit caps the count
        self.assertEqual(count_solutions([], 10, limit=5), 5)


class TestPigeonhole(unittest.TestCase):
    def test_unsat_when_more_pigeons_than_holes(self):
        for n in range(1, 5):
            clauses = pigeonhole(n + 1, n)
            self.assertIsNone(solve(clauses), msg=f"PHP({n + 1},{n})")
            self.assertEqual(count_solutions(clauses, (n + 1) * n), 0)

    def test_sat_when_pigeons_fit(self):
        for n in range(1, 4):
            clauses = pigeonhole(n, n)
            model = solve(clauses)
            self.assertIsNotNone(model, msg=f"PHP({n},{n})")
            self.assertTrue(satisfies(clauses, model))
            # every pigeon sits in exactly one hole
            for p in range(n):
                chosen = [h for h in range(n) if model[p * n + h + 1]]
                self.assertEqual(len(chosen), 1)

    def test_php_classic_6_5(self):
        # the smallest instance where naive DPLL starts to hurt
        self.assertIsNone(solve(pigeonhole(6, 5)))


class TestQueens(unittest.TestCase):
    # known numbers of n-queens solutions
    KNOWN = {1: 1, 2: 0, 3: 0, 4: 2, 5: 10, 6: 4, 8: 92}

    def test_known_counts(self):
        for n, expected in self.KNOWN.items():
            if n == 8:
                continue  # covered with a limit below
            self.assertEqual(
                count_solutions(queens_clauses(n), n * n), expected, msg=f"n={n}"
            )

    def test_eight_queens_with_limit(self):
        self.assertEqual(
            count_solutions(queens_clauses(8), 64, limit=93), 92
        )

    def test_solution_is_a_permutation(self):
        n = 8
        model = solve(queens_clauses(n))
        self.assertIsNotNone(model)
        queens = [next(c for c in range(n) if model[r * n + c + 1]) for r in range(n)]
        self.assertEqual(sorted(queens), list(range(n)))  # one per column, too
        for r1, r2 in itertools.combinations(range(n), 2):
            self.assertNotEqual(abs(queens[r1] - queens[r2]), r2 - r1)


class TestDimacs(unittest.TestCase):
    def test_parse_with_comments_and_header(self):
        text = "c comment\np cnf 3 2\n1 -3 0\n2 3 -1 0\n"
        self.assertEqual(parse_dimacs(text), [(1, -3), (2, 3, -1)])

    def test_clause_spanning_lines(self):
        text = "p cnf 3 1\n1 2\n-3 0\n"
        self.assertEqual(parse_dimacs(text), [(1, 2, -3)])

    def test_empty_clause(self):
        self.assertEqual(parse_dimacs("p cnf 1 1\n0\n"), [()])

    def test_unterminated_clause_raises(self):
        with self.assertRaises(ValueError):
            parse_dimacs("1 2\n")

    def test_round_trip_through_solver(self):
        text = "c demo\np cnf 2 2\n1 2 0\n-1 2 0\n"
        model = solve(parse_dimacs(text))
        self.assertEqual(model, {2: True})

    def test_format_model(self):
        self.assertEqual(format_model({3: True, 1: False}), "v -1 3 0")


if __name__ == "__main__":
    unittest.main()
