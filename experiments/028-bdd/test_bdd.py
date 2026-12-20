"""Tests for the BDD experiment.

Every claim is cross-checked against an independent engine:

* semantics -- the AST evaluator (``eval_expr``) over all assignments;
* counting -- brute force enumeration, and closed-form combinatorics
  for the queens and pigeonhole demos;
* canonicity -- equivalence by node identity must agree with
  equivalence by truth table.
"""

import random
import unittest

from bdd import (
    AND, EQUIV, FALSE, IMPLIES, OR, TRUE, XOR,
    BDD, all_assignments, compile_expr, eval_expr, php_bdd, queens_bdd,
    random_expr, truth,
)


def bdd_of(order, expr):
    bdd = BDD(order)
    return bdd, compile_expr(bdd, expr)


def sat_count_bruteforce(expr, variables):
    return sum(1 for env in all_assignments(variables) if eval_expr(expr, env))


class StructureTests(unittest.TestCase):
    def test_idempotence_reduces(self):
        bdd = BDD(["x", "y"])
        x = bdd.var("x")
        self.assertEqual(bdd.conj(x, x), x)
        self.assertEqual(bdd.disj(x, x), x)
        self.assertEqual(bdd.apply(XOR, x, x), FALSE)

    def test_uniqueness_shares_nodes(self):
        bdd = BDD(["x", "y"])
        self.assertEqual(bdd.var("y"), bdd.var("y"))
        self.assertEqual(bdd.conj(bdd.var("x"), bdd.var("y")),
                         bdd.conj(bdd.var("x"), bdd.var("y")))
        self.assertEqual(bdd.node_count, 3)  # x, y, and the x-and-y node

    def test_node_count_is_shared_dag(self):
        # (x and y) or (x and y) must reuse the same nodes, not double them.
        bdd, expr = bdd_of(["x", "y"], ("or", ("and", ("var", "x"), ("var", "y")),
                                       ("and", ("var", "x"), ("var", "y"))))
        xy = bdd.conj(bdd.var("x"), bdd.var("y"))
        self.assertEqual(expr, xy)
        self.assertEqual(bdd.node_count, 3)  # x, y, and the x-and-y node


class SemanticsTests(unittest.TestCase):
    def test_all_16_binary_ops_match_truth_tables(self):
        rng = random.Random(7)
        variables = ["a", "b", "c"]
        for op in range(16):
            for _ in range(10):
                e1 = random_expr(rng, variables, 2)
                e2 = random_expr(rng, variables, 2)
                bdd = BDD(variables)
                u = bdd.apply(op, compile_expr(bdd, e1), compile_expr(bdd, e2))
                for env in all_assignments(variables):
                    expected = truth(op, eval_expr(e1, env), eval_expr(e2, env))
                    self.assertEqual(bdd.evaluate(u, env), bool(expected),
                                     msg=f"op={op:04b} {e1} {e2} {env}")

    def test_named_ops(self):
        bdd = BDD(["x", "y"])
        x, y = bdd.var("x"), bdd.var("y")
        self.assertEqual(bdd.evaluate(bdd.apply(AND, x, y), {"x": True, "y": False}), False)
        self.assertEqual(bdd.evaluate(bdd.apply(OR, x, y), {"x": True, "y": False}), True)
        self.assertEqual(bdd.evaluate(bdd.apply(XOR, x, y), {"x": True, "y": True}), False)
        self.assertEqual(bdd.evaluate(bdd.apply(IMPLIES, x, y), {"x": True, "y": False}), False)
        self.assertEqual(bdd.evaluate(bdd.apply(EQUIV, x, y), {"x": True, "y": True}), True)

    def test_random_formulas_match_ast_evaluator(self):
        rng = random.Random(11)
        variables = ["a", "b", "c", "d"]
        for _ in range(100):
            expr = random_expr(rng, variables, 3)
            bdd, root = bdd_of(variables, expr)
            for env in all_assignments(variables):
                self.assertEqual(bdd.evaluate(root, env), eval_expr(expr, env),
                                 msg=f"{expr} {env}")

    def test_restrict_matches_substitution(self):
        rng = random.Random(13)
        variables = ["a", "b", "c"]
        for _ in range(50):
            expr = random_expr(rng, variables, 3)
            bdd = BDD(variables)
            root = compile_expr(bdd, expr)
            name = rng.choice(variables)
            value = rng.random() < 0.5
            restricted = bdd.restrict(root, name, value)
            for env in all_assignments(variables):
                if env[name] == value:
                    self.assertEqual(bdd.evaluate(restricted, env),
                                     eval_expr(expr, env),
                                     msg=f"{expr} restrict {name}={value} {env}")


class CanonicityTests(unittest.TestCase):
    def test_equivalent_formulas_share_a_root(self):
        bdd = BDD(["x", "y"])
        x, y = bdd.var("x"), bdd.var("y")
        direct = bdd.conj(x, y)
        via_de_morgan = bdd.neg(bdd.disj(bdd.neg(x), bdd.neg(y)))
        via_implication = bdd.neg(bdd.apply(IMPLIES, x, bdd.neg(y)))
        self.assertEqual(direct, via_de_morgan)
        self.assertEqual(direct, via_implication)

    def test_identity_equivalence_agrees_with_truth_tables(self):
        rng = random.Random(17)
        variables = ["a", "b", "c"]
        for _ in range(60):
            e1 = random_expr(rng, variables, 2)
            e2 = random_expr(rng, variables, 2)
            bdd = BDD(variables)
            r1, r2 = compile_expr(bdd, e1), compile_expr(bdd, e2)
            by_table = all(eval_expr(e1, env) == eval_expr(e2, env)
                           for env in all_assignments(variables))
            self.assertEqual(bdd.equivalent(r1, r2), by_table,
                             msg=f"{e1} vs {e2}")

    def test_variable_order_does_not_change_semantics(self):
        expr = ("and", ("or", ("var", "a"), ("var", "b")),
                ("xor", ("var", "b"), ("var", "c")))
        b1, r1 = bdd_of(["a", "b", "c"], expr)
        b2, r2 = bdd_of(["c", "b", "a"], expr)
        for env in all_assignments(["a", "b", "c"]):
            self.assertEqual(b1.evaluate(r1, env), b2.evaluate(r2, env))
        self.assertEqual(b1.count_sat(r1), b2.count_sat(r2))


class CountingTests(unittest.TestCase):
    def test_constants(self):
        bdd = BDD(["x", "y", "z"])
        self.assertEqual(bdd.count_sat(TRUE), 8)
        self.assertEqual(bdd.count_sat(FALSE), 0)

    def test_single_variable_and_negation(self):
        bdd = BDD(["x", "y"])
        x = bdd.var("x")
        self.assertEqual(bdd.count_sat(x), 2)       # x true, y free
        self.assertEqual(bdd.count_sat(bdd.neg(x)), 2)

    def test_count_matches_brute_force(self):
        rng = random.Random(19)
        variables = ["a", "b", "c", "d"]
        for _ in range(80):
            expr = random_expr(rng, variables, 3)
            bdd, root = bdd_of(variables, expr)
            self.assertEqual(bdd.count_sat(root),
                             sat_count_bruteforce(expr, variables),
                             msg=str(expr))

    def test_any_sat_witness(self):
        rng = random.Random(23)
        variables = ["a", "b", "c"]
        for _ in range(80):
            expr = random_expr(rng, variables, 3)
            bdd, root = bdd_of(variables, expr)
            witness = bdd.any_sat(root)
            total = bdd.count_sat(root)
            if total == 0:
                self.assertIsNone(witness)
            else:
                self.assertIsNotNone(witness)
                env = {name: witness.get(name, False) for name in variables}
                self.assertTrue(eval_expr(expr, env), msg=f"{expr} {witness}")
                self.assertEqual(sum(1 for e in all_assignments(variables)
                                     if all(e[k] == v for k, v in witness.items())),
                                 1 << (len(variables) - len(witness)))

    def test_tautology_and_contradiction(self):
        bdd = BDD(["x", "y"])
        x = bdd.var("x")
        self.assertEqual(bdd.disj(x, bdd.neg(x)), TRUE)
        self.assertEqual(bdd.conj(x, bdd.neg(x)), FALSE)
        self.assertEqual(bdd.count_sat(bdd.disj(x, bdd.neg(x))), 4)


class DemoProblemTests(unittest.TestCase):
    def test_queens_counts(self):
        # known values: 4 -> 2, 5 -> 10, 6 -> 4
        for n, expected in [(1, 1), (4, 2), (5, 10), (6, 4)]:
            bdd, root = queens_bdd(n)
            self.assertEqual(bdd.count_sat(root), expected, msg=f"{n}-queens")

    def test_pigeonhole_counts(self):
        # injective assignments: holes! / (holes - pigeons)!, zero when impossible
        for pigeons, holes, expected in [
            (1, 3, 3), (2, 3, 6), (3, 3, 6), (3, 4, 24), (4, 3, 0), (5, 4, 0),
        ]:
            bdd, root = php_bdd(pigeons, holes)
            self.assertEqual(bdd.count_sat(root), expected,
                             msg=f"PHP({pigeons},{holes})")


if __name__ == "__main__":
    unittest.main()
