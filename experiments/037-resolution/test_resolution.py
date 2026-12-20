"""Tests for the resolution prover and its proof checker (experiment 037).

Two things must hold independently:

- the prover is **complete enough**: every unsatisfiable formula it is
  given (within the step budget) yields a refutation, and every
  satisfiable one yields none;
- the checker is **sound**: it accepts real refutations and rejects
  tampered ones -- wrong clause, wrong pivot, swapped parents, forward
  references, tautologies, truncated proof.
"""

import random
import unittest

from resolution import (
    Proof,
    ProofError,
    ResolutionError,
    Step,
    check,
    is_tautology,
    parse_dimacs,
    pigeonhole,
    prove,
    prune,
    resolve,
    satisfiable,
)


def random_cnf(rng, n_vars=4, n_clauses=6, width=3):
    clauses = []
    for _ in range(n_clauses):
        variables = rng.sample(range(1, n_vars + 1), rng.randint(1, width))
        clauses.append(frozenset(v if rng.random() < 0.5 else -v for v in variables))
    return clauses


class ResolutionRuleTests(unittest.TestCase):
    def test_resolve(self):
        self.assertEqual(resolve(frozenset({1, 2}), frozenset({-1, 3}), 1), frozenset({2, 3}))

    def test_pivot_must_be_complementary(self):
        with self.assertRaises(ResolutionError):
            resolve(frozenset({1}), frozenset({2}), 1)

    def test_tautology(self):
        self.assertTrue(is_tautology(frozenset({1, -1, 2})))
        self.assertFalse(is_tautology(frozenset({1, 2})))


class CheckerTests(unittest.TestCase):
    def simple_proof(self):
        # {a}, {-a} |- []
        return Proof((Step(frozenset({1})), Step(frozenset({-1})), Step(frozenset(), 0, 1, 1)))

    def test_accepts_valid(self):
        self.assertTrue(check(self.simple_proof()))

    def test_rejects_wrong_clause(self):
        bad = Proof((Step(frozenset({1})), Step(frozenset({-1})), Step(frozenset({2}), 0, 1, 1)))
        with self.assertRaises(ProofError):
            check(bad)

    def test_rejects_bad_pivot(self):
        bad = Proof((Step(frozenset({1})), Step(frozenset({-1})), Step(frozenset(), 0, 1, 2)))
        with self.assertRaises(ProofError):
            check(bad)

    def test_rejects_swapped_parents(self):
        # pivot 1 is not in the second parent, so it cannot be parent1.
        bad = Proof((Step(frozenset({1})), Step(frozenset({-1})), Step(frozenset(), 1, 0, 1)))
        with self.assertRaises(ProofError):
            check(bad)

    def test_rejects_forward_parent(self):
        bad = Proof((Step(frozenset({1})), Step(frozenset(), 0, 2, 1)))
        with self.assertRaises(ProofError):
            check(bad)

    def test_rejects_tautology_step(self):
        bad = Proof((
            Step(frozenset({1, 2})),
            Step(frozenset({-1, -2})),
            Step(frozenset({2, -2}), 0, 1, 1),
        ))
        with self.assertRaises(ProofError):
            check(bad)

    def test_rejects_truncated_proof(self):
        complete = self.simple_proof()
        with self.assertRaises(ProofError):
            check(Proof(complete.steps[:-1]))


class ProverTests(unittest.TestCase):
    def test_simple_unsat(self):
        proof = prove([frozenset({1}), frozenset({-1})])
        assert proof is not None
        self.assertTrue(check(proof))

    def test_empty_clause_input(self):
        proof = prove([frozenset()])
        assert proof is not None
        self.assertTrue(check(proof))

    def test_tautology_input_is_dropped(self):
        # {a, -a} is useless; with nothing else the formula is satisfiable.
        self.assertIsNone(prove([frozenset({1, -1})]))

    def test_duplicates_deduped(self):
        proof = prove([frozenset({1}), frozenset({1}), frozenset({-1})])
        assert proof is not None
        axioms = [s for s in proof.steps if s.is_axiom()]
        self.assertEqual(len(axioms), 2)

    def test_pigeonhole_is_refuted_and_checked(self):
        clauses = pigeonhole(3, 2)  # 3 pigeons, 2 holes: unsatisfiable
        self.assertFalse(satisfiable(clauses))
        proof = prove(clauses)
        assert proof is not None
        small = prune(proof)
        self.assertTrue(check(small))
        self.assertLessEqual(len(small.steps), len(proof.steps))

    def test_random_cnfs_match_brute_force(self):
        rng = random.Random(20261219)
        proved = 0
        for _ in range(30):
            clauses = random_cnf(rng)
            expected = satisfiable(clauses)
            proof = prove(clauses, max_steps=5000)
            self.assertEqual(proof is None, expected, f"{clauses} (sat={expected})")
            if proof is not None:
                self.assertTrue(check(prune(proof)))
                proved += 1
        self.assertGreater(proved, 5)  # the sample really contains unsat cases


class DimacsTests(unittest.TestCase):
    def test_parse(self):
        text = "c comment\np cnf 3 2\n1 -2 0\n3 0\n"
        self.assertEqual(parse_dimacs(text), [frozenset({1, -2}), frozenset({3})])

    def test_empty_clause_is_kept(self):
        self.assertEqual(parse_dimacs("p cnf 1 1\n0\n"), [frozenset()])


if __name__ == "__main__":
    unittest.main()
