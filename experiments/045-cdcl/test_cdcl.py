"""Tests for the CDCL solver.

The style follows the repository: every claim is judged by an independent
engine -- brute force for satisfiability, naive unit propagation for the
watched-literal machinery, and the RUP checker for the proof log.
"""

import random
import unittest

from cdcl import (ProofLog, Solver, brute_force, check_drat, dpll_solve,
                  format_dimacs, is_rup, luby, parse_dimacs, pigeonhole,
                  random_cnf, unit_propagate_naive)


def model_satisfies(clauses, model):
    """model is a 0-based list indexed by variable (index 0 unused)."""
    for clause in clauses:
        if not any((model[abs(lit)] if lit > 0 else not model[abs(lit)])
                   for lit in clause):
            return False
    return True


class TestEncoding(unittest.TestCase):
    def test_dimacs_roundtrip(self):
        clauses = [[1, -2], [3], [-1, 2, -3]]
        text = format_dimacs(clauses, 3)
        self.assertEqual(parse_dimacs(text), clauses)

    def test_dimacs_comments_and_empty_clause(self):
        text = "c hello\np cnf 2 2\n1 -2 0\n0\n"
        self.assertEqual(parse_dimacs(text), [[1, -2], []])

    def test_dimacs_unterminated_clause(self):
        with self.assertRaises(ValueError):
            parse_dimacs("1 2")

    def test_pigeonhole_shape(self):
        # 3 pigeons, 2 holes: 3 "at least one" clauses + 2 holes x 3 pairs.
        clauses = pigeonhole(3, 2)
        self.assertEqual(len(clauses), 3 + 2 * 3)
        # Each variable appears exactly once positively (one pigeon's clause).
        self.assertEqual(sorted(l for c in clauses for l in c if l > 0),
                         list(range(1, 7)))
        self.assertEqual(max(abs(l) for c in clauses for l in c), 6)


class TestPropagation(unittest.TestCase):
    def test_watched_matches_naive(self):
        """The two-watched-literal engine must derive exactly what plain
        repeated-scan unit propagation derives -- same conflict verdict,
        same forced values."""
        rng = random.Random(5)
        for _ in range(80):
            nvars = rng.randint(2, 6)
            clauses = [[rng.choice([-1, 1]) * rng.randint(1, nvars)
                        for _ in range(rng.randint(1, 4))]
                       for _ in range(rng.randint(1, 10))]
            units = []
            for v in range(1, nvars + 1):
                choice = rng.choice([None, True, False])
                if choice is not None:
                    units.append([v if choice else -v])
            formula = clauses + units
            naive_assignment, naive_conflict = unit_propagate_naive(formula, {})
            solver = Solver(formula)
            if solver.initial_conflict:
                # Contradictory unit clauses: the formula is trivially unsat.
                self.assertTrue(naive_conflict, msg="formula=%r" % (formula,))
                continue
            conflict = solver._propagate()
            self.assertEqual(naive_conflict, conflict is not None,
                             msg="formula=%r" % (formula,))
            if not naive_conflict:
                for var, value in naive_assignment.items():
                    self.assertEqual(solver.assigns[var], value,
                                     msg="var %d, formula=%r" % (var, formula))

    def test_naive_propagation_handles_duplicate_literals(self):
        # [-1, -1] is a unit clause, [1, 1, 2] becomes [1, 2].
        assignment, conflict = unit_propagate_naive([[-1, -1], [1, 1, 2]], {})
        self.assertFalse(conflict)
        self.assertEqual(assignment, {1: False, 2: True})


class TestSolver(unittest.TestCase):
    def test_sat_matches_brute_force(self):
        rng = random.Random(1)
        for trial in range(120):
            nvars = rng.randint(1, 6)
            clauses = random_cnf(rng, nvars, rng.randint(1, 12), k=rng.randint(1, 3))
            expected = brute_force(clauses)
            solver = Solver(clauses)
            got = solver.solve()
            self.assertEqual(got, expected, msg="trial %d: %r" % (trial, clauses))
            if got:
                self.assertTrue(model_satisfies(clauses, solver.model),
                                msg="trial %d: %r" % (trial, clauses))

    def test_unsat_proofs_replay(self):
        rng = random.Random(2)
        checked = 0
        for _ in range(120):
            nvars = rng.randint(1, 6)
            clauses = random_cnf(rng, nvars, rng.randint(1, 12), k=rng.randint(1, 3))
            if brute_force(clauses):
                continue
            proof = ProofLog(True)
            solver = Solver(clauses, proof=proof)
            self.assertFalse(solver.solve())
            ok, message = check_drat(clauses, proof.text())
            self.assertTrue(ok, msg="%r: %s\n%s" % (clauses, message, proof.text()))
            checked += 1
        self.assertGreater(checked, 20)

    def test_sat_proof_does_not_claim_unsat(self):
        proof = ProofLog(True)
        solver = Solver([[1, 2], [-1, 2]], proof=proof)
        self.assertTrue(solver.solve())
        ok, _ = check_drat([[1, 2], [-1, 2]], proof.text())
        self.assertFalse(ok)   # no empty clause: the checker must not be fooled

    def test_tampered_proof_is_rejected(self):
        clauses = pigeonhole(4, 3)
        proof = ProofLog(True)
        solver = Solver(clauses, proof=proof)
        self.assertFalse(solver.solve())
        ok, _ = check_drat(clauses, proof.text())
        self.assertTrue(ok)
        lines = proof.text().splitlines()
        # Flip the sign of the first literal of the first learned clause.
        first = lines[0].split()
        first[0] = str(-int(first[0]))
        tampered = "\n".join([" ".join(first)] + lines[1:]) + "\n"
        ok, _ = check_drat(clauses, tampered)
        self.assertFalse(ok)

    def test_first_uip_clause(self):
        """Every learned clause has exactly one literal at the conflict level."""
        class RecordingSolver(Solver):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.learnt_level_counts = []
                self.backjumps = []

            def _analyze(self, conflict_cid):
                level = len(self.trail_lim)
                learnt, backjump, lbd = super()._analyze(conflict_cid)
                self.learnt_level_counts.append(
                    sum(1 for lit in learnt if self.level[abs(lit)] == level))
                self.backjumps.append((backjump, level))
                return learnt, backjump, lbd

        solver = RecordingSolver(pigeonhole(5, 4))
        self.assertFalse(solver.solve())
        self.assertGreater(len(solver.learnt_level_counts), 0)
        self.assertTrue(all(n == 1 for n in solver.learnt_level_counts),
                        msg=str(solver.learnt_level_counts))
        self.assertTrue(all(backjump <= level - 1 for backjump, level in solver.backjumps))

    def test_tautologies_duplicates_and_empty_clause(self):
        solver = Solver([[1, -1], [2, 2]])
        self.assertTrue(solver.solve())
        self.assertIsNotNone(solver.model)
        self.assertTrue(solver.model[2])
        solver = Solver([[1], []])
        self.assertFalse(solver.solve())
        solver = Solver([[1], [-1]])
        self.assertFalse(solver.solve())

    def test_restarts_and_deletion_agree(self):
        """All configurations must return the same verdict and a valid model."""
        rng = random.Random(3)
        for _ in range(40):
            nvars = rng.randint(2, 6)
            clauses = random_cnf(rng, nvars, rng.randint(2, 12), k=rng.randint(1, 3))
            verdicts = set()
            for kwargs in ({"restarts": False}, {"restarts": True},
                           {"restarts": True, "reduce_db": True, "restart_base": 2}):
                solver = Solver(clauses, **kwargs)
                got = solver.solve()
                verdicts.add(got)
                if got:
                    self.assertTrue(model_satisfies(clauses, solver.model))
            self.assertEqual(len(verdicts), 1, msg="%r" % (clauses,))

    def test_pigeonhole(self):
        self.assertFalse(Solver(pigeonhole(4, 3)).solve())
        self.assertTrue(Solver(pigeonhole(3, 3)).solve())
        proof = ProofLog(True)
        solver = Solver(pigeonhole(4, 3), proof=proof)
        self.assertFalse(solver.solve())
        ok, message = check_drat(pigeonhole(4, 3), proof.text())
        self.assertTrue(ok, msg=message)

    def test_cdcl_beats_dpll_on_pigeonhole(self):
        """The point of learning: on PHP(8,7) the CDCL search needs fewer
        decisions than plain DPLL.  Deterministic, so the numbers are
        stable; the assertion is only the ordering, not a threshold."""
        clauses = pigeonhole(8, 7)
        solver = Solver(clauses, restarts=False)
        self.assertFalse(solver.solve())
        dpll_stats = {"decisions": 0}
        self.assertFalse(dpll_solve(clauses, dpll_stats))
        self.assertLess(solver.stats["decisions"], dpll_stats["decisions"])

    def test_sat_models_agree_with_dpll(self):
        rng = random.Random(4)
        for _ in range(60):
            nvars = rng.randint(1, 7)
            clauses = random_cnf(rng, nvars, rng.randint(1, 14), k=rng.randint(1, 3))
            solver = Solver(clauses)
            got = solver.solve()
            self.assertEqual(got, dpll_solve(clauses))
            if got:
                self.assertTrue(model_satisfies(clauses, solver.model))


class TestProofChecker(unittest.TestCase):
    def test_rup_basics(self):
        clauses = [[1, 2], [-1], [-2]]
        self.assertTrue(is_rup(clauses, []))       # units force a conflict
        self.assertTrue(is_rup(clauses, [3]))       # any clause is RUP after conflict
        self.assertFalse(is_rup([[1, 2]], [1]))     # no conflict under -1

    def test_luby_sequence(self):
        self.assertEqual([luby(i) for i in range(1, 16)],
                         [1, 1, 2, 1, 1, 2, 4, 1, 1, 2, 1, 1, 2, 4, 8])

    def test_checker_rejects_missing_empty_clause(self):
        ok, message = check_drat([[1], [-1]], "1 0\n")
        self.assertFalse(ok)
        self.assertIn("empty clause", message)

    def test_checker_accepts_a_hand_written_proof(self):
        # [1] and [-1, 2] and [-2] is unsat; the empty clause is RUP directly.
        ok, _ = check_drat([[1], [-1, 2], [-2]], "0\n")
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
