import random
import unittest

from euf import check_conflict
from smt import (SMTSolver, brute_force_smt, model_ok, random_instance,
                 theory_consistent)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def solve(atoms, clauses):
    solver = SMTSolver(atoms, clauses)
    result = solver.solve()
    return solver, result


def propositional_sat(atoms, clauses):
    """Ignore the theory entirely: is the CNF satisfiable?"""
    n = len(atoms)
    for mask in range(1 << n):
        if all(any(((mask >> (abs(lit) - 1)) & 1) == (1 if lit > 0 else 0)
                   for lit in clause) for clause in clauses):
            return True
    return False


# ---------------------------------------------------------------------------
# Hand examples
# ---------------------------------------------------------------------------

class TestHandExamples(unittest.TestCase):
    def test_congruence_unsat(self):
        solver, result = solve([("a", "b"), (("f", "a"), ("f", "b"))],
                               [[1], [-2]])
        self.assertFalse(result)
        self.assertTrue(solver.unsat)

    def test_transitivity_unsat(self):
        solver, result = solve([("a", "b"), ("b", "c"), ("a", "c")],
                               [[1], [2], [-3]])
        self.assertFalse(result)

    def test_swap_unsat(self):
        atoms = [("a", "b"), ("c", "d"), (("f", "a", "d"), ("f", "b", "c"))]
        solver, result = solve(atoms, [[1], [2], [-3]])
        self.assertFalse(result)

    def test_implication_sat(self):
        atoms = [("x", "y"), ("u", "v"), (("f", "x", "u"), ("f", "y", "v"))]
        solver, result = solve(atoms, [[-1, -2, 3]])
        self.assertTrue(result)
        self.assertTrue(model_ok(atoms, [[-1, -2, 3]], solver.assignment()))

    def test_theory_does_real_work(self):
        # propositionally satisfiable, but no EUF model: a = b, b = c, a != c
        atoms = [("a", "b"), ("b", "c"), ("a", "c")]
        clauses = [[1], [2], [-3]]
        self.assertTrue(propositional_sat(atoms, clauses))
        _, result = solve(atoms, clauses)
        self.assertFalse(result)

    def test_sat_requires_a_real_model(self):
        # a = b is not forced: a != b with f(a) = f(b) is fine (no injectivity)
        atoms = [("a", "b"), (("f", "a"), ("f", "b"))]
        clauses = [[-1], [2]]
        solver, result = solve(atoms, clauses)
        self.assertTrue(result)
        self.assertTrue(model_ok(atoms, clauses, solver.assignment()))

    def test_empty_clause_is_unsat(self):
        _, result = solve([("a", "b")], [[]])
        self.assertFalse(result)

    def test_contradictory_units(self):
        _, result = solve([("a", "b")], [[1], [-1]])
        self.assertFalse(result)

    def test_tautology_and_duplicate_literals(self):
        atoms = [("a", "b"), ("b", "c")]
        _, result = solve(atoms, [[1, -1], [2, 2]])
        self.assertTrue(result)

    def test_duplicate_atom_is_rejected(self):
        with self.assertRaises(ValueError):
            SMTSolver([("a", "b"), ("b", "a")], [])


class TestTheoryLadder(unittest.TestCase):
    def test_retry_when_conflict_has_no_current_level_literal(self):
        # Defensive branch: a theory conflict whose literals all sit below
        # the current decision level cannot be analysed there.  It never
        # fires on random instances, so drive it directly: the solver must
        # backtrack to the lemma's level, not learn the lemma yet.
        atoms = [("a", "b"), ("b", "c"), ("a", "c"), ("p", "q")]
        solver = SMTSolver(atoms, [])
        core = solver.core
        for lit in (1, 4):          # a = b at level 1, p = q at level 2
            core.trail_lim.append(len(core.trail))
            solver.marks.append((solver.euf.mark(), len(core.trail)))
            core.enqueue(lit, None)
        solver._sync_theory()
        solver.euf.assert_eq("b", "c")
        solver.euf.assert_diseq("a", "c")
        conflict = solver.euf.check()
        self.assertIsNotNone(conflict)
        solver._handle_theory_conflict(conflict)
        self.assertEqual(solver.stats["theory_retries"], 1)
        self.assertEqual(solver.stats["theory_lemmas"], 0)
        self.assertEqual(len(core.trail_lim), 1)   # backed off to level 1
        self.assertNotIn(4, core.trail)            # and the decision is gone


# ---------------------------------------------------------------------------
# The CDCL core on purely propositional instances
# ---------------------------------------------------------------------------

class TestPropositionalCore(unittest.TestCase):
    def test_agrees_with_brute_force(self):
        # Atoms over disjoint constant pairs: congruence can never equate
        # them, so the theory is vacuous and this is plain CDCL.
        rng = random.Random(21)
        unsat = sat = 0
        for case in range(100):
            n = 5
            atoms = [("a%d" % i, "b%d" % i) for i in range(n)]
            clauses = [[rng.randint(1, n) * rng.choice([-1, 1])
                        for _ in range(3)] for _ in range(rng.randrange(8, 22))]
            solver, result = solve(atoms, clauses)
            expected = propositional_sat(atoms, clauses)
            with self.subTest(case=case, clauses=clauses):
                self.assertEqual(result, expected)
            if result:
                sat += 1
            else:
                unsat += 1
        # the sample exercises both outcomes, so agreement is not vacuous
        self.assertGreater(sat, 5)
        self.assertGreater(unsat, 5)


# ---------------------------------------------------------------------------
# Random agreement with the brute-force oracle
# ---------------------------------------------------------------------------

class TestRandomAgreement(unittest.TestCase):
    def test_agrees_with_brute_force(self):
        rng = random.Random(5)
        sat_count = unsat_count = 0
        for case in range(150):
            atoms, clauses = random_instance(rng)
            solver, result = solve(atoms, clauses)
            expected = brute_force_smt(atoms, clauses)
            with self.subTest(case=case, atoms=atoms, clauses=clauses):
                self.assertEqual(result, expected)
                if result:
                    self.assertTrue(model_ok(atoms, clauses,
                                             solver.assignment()))
            if result:
                sat_count += 1
            else:
                unsat_count += 1
        self.assertGreater(sat_count, 10)
        self.assertGreater(unsat_count, 10)

    def test_a_second_seed(self):
        rng = random.Random(17)
        for case in range(100):
            atoms, clauses = random_instance(rng)
            solver, result = solve(atoms, clauses)
            with self.subTest(case=case):
                self.assertEqual(result, brute_force_smt(atoms, clauses))


# ---------------------------------------------------------------------------
# Certificates: every conflict replays, every lemma is entailed
# ---------------------------------------------------------------------------

class TestCertificates(unittest.TestCase):
    def test_every_conflict_replays(self):
        rng = random.Random(9)
        total = 0
        for case in range(150):
            atoms, clauses = random_instance(rng)
            solver, _ = solve(atoms, clauses)
            for entry in solver.conflict_log:
                total += 1
                with self.subTest(case=case):
                    self.assertTrue(check_conflict(entry["conflict"],
                                                   entry["eqs"],
                                                   entry["diseqs"]))
        self.assertGreater(total, 0)

    def test_every_lemma_is_theory_entailed(self):
        rng = random.Random(13)
        total = 0
        for case in range(150):
            atoms, clauses = random_instance(rng)
            solver, _ = solve(atoms, clauses)
            terms = [t for pair in atoms for t in pair]
            for lemma in solver.lemma_log:
                total += 1
                eqs = [solver.atoms[abs(l) - 1] for l in lemma if l < 0]
                diseqs = [solver.atoms[abs(l) - 1] for l in lemma if l > 0]
                with self.subTest(case=case, lemma=lemma):
                    self.assertFalse(
                        theory_consistent(eqs, diseqs, terms),
                        "lemma %r is not entailed by the theory" % (lemma,))
        self.assertGreater(total, 0)


if __name__ == "__main__":
    unittest.main()
