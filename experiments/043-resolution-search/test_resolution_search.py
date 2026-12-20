#!/usr/bin/env python3
"""Tests for 043 -- subsumption and hyper-resolution over checked proofs."""

import random
import unittest

from resolution_search import (
    HORN_CHAIN,
    Prover,
    Proof,
    ProofError,
    ResolutionError,
    Step,
    check,
    parse_dimacs,
    pigeonhole,
    prune,
    resolve,
    satisfiable,
)


def random_cnf(rng, variables=4, max_clauses=6):
    clauses = []
    for _ in range(rng.randint(1, max_clauses)):
        chosen = rng.sample(range(1, variables + 1), rng.randint(1, 3))
        clauses.append(frozenset(v if rng.random() < 0.5 else -v for v in chosen))
    return clauses


# A tiny refutation: {1,2}, {-1}, {-2}  =>  {2}  =>  {}.
GOOD_PROOF = Proof((
    Step(frozenset({1, 2})),
    Step(frozenset({-1})),
    Step(frozenset({-2})),
    Step(frozenset({2}), 0, 1, 1),
    Step(frozenset(), 3, 2, 2),
))


class ResolutionRuleTests(unittest.TestCase):
    def test_resolve_removes_the_pivot(self):
        self.assertEqual(resolve(frozenset({1, 2}), frozenset({-1, 3}), 1), frozenset({2, 3}))

    def test_resolve_requires_a_complementary_pivot(self):
        with self.assertRaises(ResolutionError):
            resolve(frozenset({1}), frozenset({2}), 1)


class CheckerTests(unittest.TestCase):
    def test_good_proof_checks(self):
        self.assertTrue(check(GOOD_PROOF))

    def test_wrong_clause_is_rejected(self):
        bad = Proof(GOOD_PROOF.steps[:3] + (Step(frozenset({1}), 0, 1, 1), GOOD_PROOF.steps[4]))
        with self.assertRaises(ProofError):
            check(bad)

    def test_forward_parent_is_rejected(self):
        bad = Proof(GOOD_PROOF.steps[:4] + (Step(frozenset(), 4, 2, 2),))
        with self.assertRaises(ProofError):
            check(bad)

    def test_non_complementary_pivot_is_rejected(self):
        bad = Proof(GOOD_PROOF.steps[:4] + (Step(frozenset(), 3, 2, 1),))
        with self.assertRaises(ProofError):
            check(bad)

    def test_truncated_proof_is_rejected(self):
        with self.assertRaises(ProofError):
            check(Proof(GOOD_PROOF.steps[:-1]))

    def test_tautology_axiom_is_rejected(self):
        with self.assertRaises(ProofError):
            check(Proof((Step(frozenset({1, -1})), Step(frozenset()))))


class SubsumptionTests(unittest.TestCase):
    @staticmethod
    def active(prover):
        return sorted(tuple(sorted(prover.steps[i].clause)) for i in prover.active)

    def test_weaker_clause_is_rejected(self):
        prover = Prover([frozenset({1}), frozenset({1, 2})])
        self.assertEqual(self.active(prover), [(1,)])
        self.assertNotIn(frozenset({1, 2}), prover.index)

    def test_stronger_clause_deletes_the_weaker_one(self):
        prover = Prover([frozenset({1, 2}), frozenset({1})])
        self.assertEqual(self.active(prover), [(1,)])
        # the certificate stays append-only: the deleted step is still there
        self.assertIn(frozenset({1, 2}), prover.index)
        self.assertEqual(prover.stats.deleted, 1)

    def test_active_clauses_are_never_mutually_subsumed(self):
        prover = Prover(pigeonhole(3, 2))
        self.assertIsNotNone(prover.run())
        for i in prover.active:
            for j in prover.active:
                if i != j:
                    self.assertFalse(prover.steps[i].clause <= prover.steps[j].clause)


class VerdictTests(unittest.TestCase):
    def test_verdict_matches_brute_force(self):
        rng = random.Random(20261220)
        for _ in range(120):
            clauses = random_cnf(rng)
            expected = not satisfiable(clauses)
            for subsumption, hyper in [(False, False), (True, False), (True, True)]:
                prover = Prover(clauses, subsumption=subsumption, hyper=hyper)
                proof = prover.run()
                self.assertEqual(proof is not None, expected, (clauses, subsumption, hyper))

    def test_every_refutation_checks(self):
        rng = random.Random(7)
        checked = 0
        for _ in range(120):
            clauses = random_cnf(rng)
            if satisfiable(clauses):
                continue
            for subsumption, hyper in [(False, False), (True, False), (True, True)]:
                prover = Prover(clauses, subsumption=subsumption, hyper=hyper)
                proof = prover.run()
                self.assertIsNotNone(proof)
                assert proof is not None
                self.assertTrue(check(prune(proof)))
                checked += 1
        self.assertGreater(checked, 0)


class HyperResolutionTests(unittest.TestCase):
    def test_chain_ends_at_the_hyper_resolvent(self):
        nucleus = frozenset({-1, -2, 3})
        electrons = [frozenset({1, 4}), frozenset({2})]
        prover = Prover([nucleus] + electrons, subsumption=False, hyper=True)
        result = prover.hyper_resolve(prover.index[nucleus])
        self.assertIsNotNone(result)
        assert result is not None
        expected = (nucleus - {-1, -2}) | (electrons[0] - {1}) | (electrons[1] - {2})
        self.assertEqual(prover.steps[result].clause, expected)
        # every emitted step is an ordinary, valid binary resolution
        for step in prover.steps:
            if not step.is_axiom():
                p1, p2, pivot = step.parent1, step.parent2, step.pivot
                assert p1 is not None and p2 is not None and pivot is not None
                self.assertEqual(
                    step.clause,
                    resolve(prover.steps[p1].clause, prover.steps[p2].clause, pivot))

    def test_hyper_only_refutes_horn(self):
        prover = Prover(HORN_CHAIN, subsumption=True, hyper=True, binary=False)
        proof = prover.run()
        self.assertIsNotNone(proof)
        assert proof is not None
        self.assertTrue(check(prune(proof)))
        self.assertEqual(prover.stats.resolutions, 0)
        self.assertGreater(prover.stats.hyper, 0)

    def test_hyper_only_refutations_are_sound(self):
        rng = random.Random(11)
        for _ in range(120):
            clauses = random_cnf(rng)
            prover = Prover(clauses, subsumption=True, hyper=True, binary=False)
            proof = prover.run()
            if proof is not None:
                self.assertTrue(check(prune(proof)))
                self.assertFalse(satisfiable(clauses))


class PigeonholeTests(unittest.TestCase):
    def test_subsumption_shrinks_the_search(self):
        plain = Prover(pigeonhole(3, 2), subsumption=False)
        self.assertIsNotNone(plain.run())
        pruned = Prover(pigeonhole(3, 2), subsumption=True)
        self.assertIsNotNone(pruned.run())
        self.assertTrue(check(prune(pruned.proof())))
        self.assertLess(pruned.stats.resolutions, plain.stats.resolutions)
        self.assertLess(pruned.stats.clauses, plain.stats.clauses)

    def test_pigeonhole_4_3_is_refuted_with_subsumption(self):
        prover = Prover(pigeonhole(4, 3), subsumption=True)
        proof = prover.run()
        self.assertIsNotNone(proof)
        assert proof is not None
        self.assertTrue(check(prune(proof)))


class InputTests(unittest.TestCase):
    def test_empty_clause_refutes_immediately(self):
        prover = Prover([frozenset(), frozenset({1})])
        proof = prover.run()
        self.assertIsNotNone(proof)
        assert proof is not None
        self.assertTrue(check(prune(proof)))

    def test_dimacs_keeps_the_empty_clause(self):
        clauses = parse_dimacs("c comment\np cnf 2 2\n1 -2 0\n0\n")
        self.assertEqual(clauses, [frozenset({1, -2}), frozenset()])

    def test_tautology_axiom_is_dropped(self):
        prover = Prover([frozenset({1, -1}), frozenset({2})])
        self.assertNotIn(frozenset({1, -1}), prover.index)
        self.assertIn(frozenset({2}), prover.index)


if __name__ == "__main__":
    unittest.main()
