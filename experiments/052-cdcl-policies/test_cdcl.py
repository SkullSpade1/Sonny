"""Tests for the CDCL policy experiment.

The style follows the repository: every claim is judged by an independent
engine -- brute force for satisfiability, naive unit propagation for the
watched-literal machinery, and a RUP replay for the learned clauses.  The
central contract: choosing a restart or deletion policy may change the
search, never the answer or the validity of the learned clauses.
"""

import random
import unittest

from cdcl import (GeometricRestart, GlucoseRestart, LbdDeletion, LubyRestart,
                  NoDeletion, NoRestart, SizeDeletion, Solver, brute_force,
                  check_learned_sequence, luby, model_satisfies, pigeonhole,
                  random_cnf, unit_propagate_naive)


POLICY_COMBOS = [(r, d) for r in ("none", "luby", "geometric", "glucose")
                 for d in ("none", "size", "lbd")]


class TestLubySequence(unittest.TestCase):
    def test_values(self):
        self.assertEqual([luby(i) for i in range(1, 16)],
                         [1, 1, 2, 1, 1, 2, 4, 1, 1, 2, 1, 1, 2, 4, 8])


class TestRestartPolicies(unittest.TestCase):
    def restart_points(self, policy, conflicts):
        return [i for i in range(1, conflicts + 1) if policy.on_conflict(2)]

    def test_luby_budgets(self):
        # Budgets are luby(i) * base: 5 5 10 5 5 10 20 ...
        self.assertEqual(self.restart_points(LubyRestart(base=5), 60),
                         [5, 10, 20, 25, 30, 40, 60])

    def test_geometric_budgets(self):
        # Budgets 5, 10, 20 -> restarts at 5, 15, 35.
        self.assertEqual(self.restart_points(GeometricRestart(first=5, factor=2), 35),
                         [5, 15, 35])

    def test_no_restart_never_fires(self):
        self.assertEqual(self.restart_points(NoRestart(), 100), [])

    def test_glucose_fires_when_recent_lbd_worsens(self):
        policy = GlucoseRestart(window=4, factor=1.0, min_conflicts=0)
        fired = [policy.on_conflict(lbd) for lbd in (1, 1, 1, 1, 5)]
        self.assertEqual(fired, [False, False, False, False, True])

    def test_glucose_waits_for_its_window(self):
        policy = GlucoseRestart(window=5, factor=0.5, min_conflicts=0)
        self.assertEqual([policy.on_conflict(9) for _ in range(4)],
                         [False, False, False, False])


class TestDeletionPolicies(unittest.TestCase):
    CANDIDATES = [(1, 3, 5), (2, 9, 1), (3, 4, 2), (4, 8, 4)]

    def test_size_prefers_long_clauses(self):
        self.assertEqual(SizeDeletion().select(self.CANDIDATES, 2), [2, 4])

    def test_lbd_prefers_high_lbd_and_keeps_glue(self):
        # LBD <= 2 is glue and immune; among the rest, highest LBD first.
        self.assertEqual(LbdDeletion().select(self.CANDIDATES, 3), [1, 4])

    def test_lbd_limit_smaller_than_candidates(self):
        self.assertEqual(LbdDeletion().select(self.CANDIDATES, 1), [1])

    def test_no_deletion_selects_nothing(self):
        self.assertEqual(NoDeletion().select(self.CANDIDATES, 3), [])


class TestPropagation(unittest.TestCase):
    def test_watched_matches_naive(self):
        """The watched-literal engine derives exactly what plain repeated-scan
        unit propagation derives -- same conflict verdict, same forced values."""
        rng = random.Random(11)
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
            solver = Solver(formula, restart="none", deletion="none")
            if solver.initial_conflict:
                self.assertTrue(naive_conflict)
                continue
            conflict = solver._propagate()
            self.assertEqual(naive_conflict, conflict is not None,
                             msg="formula=%r" % (formula,))
            if not naive_conflict:
                for var, value in naive_assignment.items():
                    self.assertEqual(solver.assigns[var], value,
                                     msg="var %d, formula=%r" % (var, formula))


class TestSolver(unittest.TestCase):
    def test_trivial_formulas(self):
        self.assertTrue(Solver([]).solve())
        self.assertFalse(Solver([[]]).solve())
        self.assertFalse(Solver([[1], [-1]]).solve())
        self.assertTrue(Solver([[1, -1], [2]]).solve())

    def test_sat_matches_brute_force_under_every_policy(self):
        rng = random.Random(3)
        for trial in range(15):
            nvars = rng.randint(1, 6)
            clauses = random_cnf(rng, nvars, rng.randint(1, 14),
                                 k=rng.randint(1, 3))
            expected = brute_force(clauses)
            for rname, dname in POLICY_COMBOS:
                solver = Solver(clauses, restart=rname, deletion=dname,
                                restart_base=3, reduce_every=7, max_learned=5)
                got = solver.solve()
                self.assertEqual(got, expected,
                                 msg="trial %d %s/%s: %r"
                                     % (trial, rname, dname, clauses))
                if got:
                    self.assertTrue(model_satisfies(clauses, solver.model),
                                    msg="trial %d: %r" % (trial, clauses))

    def test_learned_clauses_replay_as_a_proof(self):
        instances = [pigeonhole(4, 3), pigeonhole(3, 3)]
        rng = random.Random(9)
        for _ in range(10):
            nvars = rng.randint(2, 6)
            instances.append(random_cnf(rng, nvars, rng.randint(1, 14)))
        checked = 0
        for clauses in instances:
            for rname, dname in POLICY_COMBOS[::3]:
                solver = Solver(clauses, restart=rname, deletion=dname,
                                restart_base=5, reduce_every=11, max_learned=6)
                sat = solver.solve()
                ok, message = check_learned_sequence(clauses,
                                                     solver.learned_log)
                self.assertTrue(ok, msg="%r %s/%s: %s"
                                % (clauses, rname, dname, message))
                if not sat:
                    # The certificate also covers the final verdict: the
                    # original clauses plus all learned clauses must
                    # unit-propagate to a conflict when the solver says UNSAT.
                    _, conflict = unit_propagate_naive(
                        clauses + solver.learned_log, {})
                    self.assertTrue(conflict, msg="%r %s/%s"
                                    % (clauses, rname, dname))
                checked += 1
        self.assertGreater(checked, 20)

    def test_tampered_learned_clause_is_rejected(self):
        clauses = pigeonhole(4, 3)
        solver = Solver(clauses, restart="luby", deletion="lbd")
        self.assertFalse(solver.solve())
        ok, _ = check_learned_sequence(clauses, solver.learned_log)
        self.assertTrue(ok)
        tampered = solver.learned_log[:-1] + [[999]]
        ok, _ = check_learned_sequence(clauses, tampered)
        self.assertFalse(ok)

    def test_pigeonhole_answers_agree_across_policies(self):
        for pigeons, holes, expected in [(3, 3, True), (4, 3, False),
                                         (6, 5, False)]:
            clauses = pigeonhole(pigeons, holes)
            for rname, dname in POLICY_COMBOS:
                solver = Solver(clauses, restart=rname, deletion=dname,
                                restart_base=10, reduce_every=25,
                                max_learned=20)
                self.assertEqual(solver.solve(), expected,
                                 msg="%d pigeons / %d holes, %s/%s"
                                     % (pigeons, holes, rname, dname))

    def test_restart_policies_are_wired(self):
        clauses = pigeonhole(6, 5)
        solver = Solver(clauses, restart=LubyRestart(base=5),
                        deletion="none")
        self.assertFalse(solver.solve())
        self.assertGreater(solver.stats["restarts"], 0)
        solver = Solver(clauses, restart=NoRestart(), deletion="none")
        self.assertFalse(solver.solve())
        self.assertEqual(solver.stats["restarts"], 0)

    def test_deletion_policies_are_wired(self):
        clauses = pigeonhole(6, 5)
        solver = Solver(clauses, restart=NoRestart(), deletion=LbdDeletion(),
                        reduce_every=10, max_learned=5)
        self.assertFalse(solver.solve())
        self.assertGreater(solver.stats["deleted"], 0)
        solver = Solver(clauses, restart=NoRestart(), deletion=NoDeletion(),
                        reduce_every=10, max_learned=5)
        self.assertFalse(solver.solve())
        self.assertEqual(solver.stats["deleted"], 0)

    def test_deletion_never_removes_a_reason(self):
        """A learned clause that is currently a reason for an assignment is
        never deleted -- conflict analysis would index a dead clause."""
        class RecordingSolver(Solver):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.deleted_ids = []
                self.locked_overlaps = []

            def _reduce_db(self):
                locked = {self.reason[v] for v in range(1, self.nvars + 1)
                          if self.assigns[v] is not None
                          and self.reason[v] is not None}
                before = set(self.learned)
                super()._reduce_db()
                gone = before - set(self.learned)
                self.deleted_ids.extend(gone)
                self.locked_overlaps.append(locked & gone)

        solver = RecordingSolver(pigeonhole(6, 5), restart="none",
                                 deletion="lbd", reduce_every=10,
                                 max_learned=5)
        self.assertFalse(solver.solve())
        self.assertGreater(len(solver.deleted_ids), 0)
        self.assertTrue(all(not overlap for overlap in solver.locked_overlaps))

    def test_deterministic(self):
        def run():
            solver = Solver(pigeonhole(5, 4), restart="luby", deletion="lbd",
                            restart_base=7, reduce_every=13, max_learned=8)
            solver.solve()
            return dict(solver.stats), list(solver.learned_log)

        self.assertEqual(run(), run())

    def test_restarts_change_the_search_but_not_the_answer(self):
        clauses = pigeonhole(7, 6)
        counts = {}
        for rname in ("none", "luby"):
            solver = Solver(clauses, restart=rname, deletion="none",
                            restart_base=5)
            self.assertFalse(solver.solve())
            counts[rname] = solver.stats["decisions"]
        self.assertNotEqual(counts["none"], counts["luby"], msg=str(counts))


if __name__ == "__main__":
    unittest.main()
