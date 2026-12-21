import contextlib
import io
import itertools
import random
import unittest

from interpolation import (FALSE, Solver, TRUE, check_interpolant,
                            check_refutation, eval_formula, interpolate,
                            is_sat, main, mk_and, mk_not, mk_or, postorder,
                            projection_check, shared_vars, tseitin,
                            vars_of_clauses, vars_of_formula)

# ---------------------------------------------------------------------------
# Helpers: random instances, splits, and one runner
# ---------------------------------------------------------------------------

def random_cnf(rng, nvars=8, nclauses=34, width=3):
    clauses, seen = [], set()
    for _ in range(nclauses):
        vs = rng.sample(range(1, nvars + 1), min(width, nvars))
        clause = frozenset(v if rng.random() < 0.5 else -v for v in vs)
        if clause in seen:
            continue
        seen.add(clause)
        clauses.append(clause)
    return clauses


def split(rng, clauses):
    sides = ["A" if rng.random() < 0.5 else "B" for _ in clauses]
    sides[0], sides[-1] = "A", "B"
    return [(c, s) for c, s in zip(clauses, sides)]


def sat_clauses(clauses, model):
    return all(any(model[abs(l)] == (l > 0) for l in c) for c in clauses)


def unsat_split(rng, nvars=8, nclauses=34, width=3):
    """A random split whose two sides are jointly unsatisfiable."""
    for _ in range(300):
        clauses = split(rng, random_cnf(rng, nvars, nclauses, width))
        solver = Solver(clauses)
        status, root = solver.solve()
        if status == "unsat":
            return clauses, solver.proof, root
    raise AssertionError("no unsat instance found")


def interpolant_of(rng, nvars=8, nclauses=34, width=3):
    clauses, proof, root = unsat_split(rng, nvars, nclauses, width)
    vars_a = {abs(l) for lits, side in clauses if side == "A" for l in lits}
    vars_b = {abs(l) for lits, side in clauses if side == "B" for l in lits}
    return clauses, interpolate(proof, root, vars_a, vars_b)


def unfold_size(proof, root):
    """Size of the proof read as a tree (nodes counted once per path)."""
    if proof.clauses[root].parents is None:
        return 1
    return 1 + sum(unfold_size(proof, p) for p in proof.clauses[root].parents)


def random_formula(rng, depth=3, nvars=3):
    if depth == 0 or rng.random() < 0.3:
        return ("var", rng.randint(1, nvars))
    op = rng.choice(["not", "and", "or"])
    if op == "not":
        return mk_not(random_formula(rng, depth - 1, nvars))
    f = random_formula(rng, depth - 1, nvars)
    g = random_formula(rng, depth - 1, nvars)
    return mk_and(f, g) if op == "and" else mk_or(f, g)


def all_assignments(variables):
    variables = sorted(variables)
    for bits in itertools.product((False, True), repeat=len(variables)):
        yield dict(zip(variables, bits))


# ---------------------------------------------------------------------------
# The proof-producing solver
# ---------------------------------------------------------------------------

class TestSolver(unittest.TestCase):
    def test_refutations_are_valid(self):
        rng = random.Random(1)
        for _ in range(15):
            clauses, proof, root = unsat_split(rng)
            problems = check_refutation(proof, root, clauses)
            self.assertEqual(problems, [])
            self.assertEqual(proof.clauses[root].lits, frozenset())

    def test_checker_rejects_doctored_refutations(self):
        rng = random.Random(2)
        clauses, proof, root = unsat_split(rng)
        self.assertEqual(check_refutation(proof, root, clauses), [])
        # A refutation of a different clause set no longer checks.
        other = [(c, "B" if s == "A" else "A") for c, s in clauses]
        self.assertNotEqual(check_refutation(proof, root, other), [])
        # Nor does a non-empty root.
        if proof.clauses[root].parents is not None:
            parent = proof.clauses[root].parents[0]
            self.assertNotEqual(check_refutation(proof, parent, clauses), [])

    def test_sat_returns_a_model(self):
        rng = random.Random(3)
        checked = 0
        for _ in range(60):
            clauses = [((c), "A") for c in random_cnf(rng, nvars=6, nclauses=8)]
            status, payload = Solver(clauses).solve()
            if status == "sat":
                checked += 1
                self.assertTrue(sat_clauses([c for c, _ in clauses], payload))
        self.assertGreater(checked, 10)

    def test_solver_agrees_with_oracle(self):
        rng = random.Random(4)
        for _ in range(80):
            clauses = [((c), "A") for c in random_cnf(rng, nvars=5, nclauses=12)]
            status, _ = Solver(clauses).solve()
            self.assertEqual(status == "sat", is_sat([c for c, _ in clauses]), clauses)

    def test_is_sat_agrees_with_bruteforce(self):
        rng = random.Random(5)
        for _ in range(120):
            nvars = rng.randint(1, 4)
            clauses = random_cnf(rng, nvars=nvars, nclauses=rng.randint(0, 8), width=2)
            brute = any(sat_clauses(clauses, m)
                        for m in all_assignments(range(1, nvars + 1)))
            self.assertEqual(is_sat(clauses), brute, clauses)
        self.assertFalse(is_sat([()]))
        self.assertTrue(is_sat([]))

    def test_postorder_visits_dag_nodes_once(self):
        rng = random.Random(6)
        saw_sharing = False
        for _ in range(10):
            clauses, proof, root = unsat_split(rng, nvars=9, nclauses=40)
            order = postorder(proof, root)
            self.assertEqual(len(order), len(set(order)))
            if len(order) < unfold_size(proof, root):
                saw_sharing = True
        self.assertTrue(saw_sharing, "DPLL proofs should share derived clauses")


# ---------------------------------------------------------------------------
# Interpolants
# ---------------------------------------------------------------------------

class TestInterpolation(unittest.TestCase):
    def test_interpolant_semantics_random(self):
        rng = random.Random(10)
        nontrivial = 0
        for _ in range(25):
            clauses, formula = interpolant_of(rng)
            self.assertEqual(check_interpolant(formula, clauses), [])
            projection_check(formula, clauses, nvars=max(vars_of_clauses(clauses)))
            a_sat = is_sat([c for c, s in clauses if s == "A"])
            b_sat = is_sat([c for c, s in clauses if s == "B"])
            if a_sat and b_sat:
                # neither constant can be an interpolant
                self.assertNotEqual(vars_of_formula(formula), set())
                nontrivial += 1
        self.assertGreater(nontrivial, 15)

    def test_naive_polarity_rule_is_unsound(self):
        # The "obvious" shared-pivot rule -- if the pivot occurs positively in
        # the first parent use \/, else /\ -- is what the invariant suggests
        # before you notice that each side only yields one of the two facts.
        # On this two-step example it produces `true`, which fails the B side.
        clauses = [((-1, 2), "A"), ((1,), "B"), ((-2,), "B")]
        solver = Solver(clauses)
        _, root = solver.solve()
        memo = {}
        for node in postorder(solver.proof, root):
            c = solver.proof.clauses[node]
            if c.parents is None:
                memo[node] = FALSE if c.side == "A" else TRUE
                continue
            pos, neg = c.parents
            if c.pivot in (1, 2):
                memo[node] = (mk_or(memo[pos], memo[neg]) if c.pivot in solver.proof.clauses[pos].lits
                              else mk_and(memo[pos], memo[neg]))
            else:
                memo[node] = mk_or(memo[pos], memo[neg])
        naive = memo[root]
        self.assertNotEqual(check_interpolant(naive, clauses), [])
        proper = interpolate(solver.proof, root, {1, 2}, {1, 2})
        self.assertEqual(check_interpolant(proper, clauses), [])

    def test_interpolant_vars_are_shared(self):
        rng = random.Random(11)
        for _ in range(10):
            clauses, formula = interpolant_of(rng)
            self.assertLessEqual(vars_of_formula(formula), shared_vars(clauses))

    def test_hand_implication(self):
        # A: ~p \/ q      B: p /\ ~q
        clauses = [((-1, 2), "A"), ((1,), "B"), ((-2,), "B")]
        solver = Solver(clauses)
        status, root = solver.solve()
        self.assertEqual(status, "unsat")
        formula = interpolate(solver.proof, root, {1, 2}, {1, 2})
        self.assertEqual(check_interpolant(formula, clauses), [])
        projection_check(formula, clauses, nvars=2)
        # The interpolant has to mention a shared variable (B is satisfiable,
        # so it cannot be the constant true; A is satisfiable, so it cannot
        # be false).
        self.assertTrue(vars_of_formula(formula))

    def test_hand_disjunction(self):
        # A: p \/ q      B: ~p /\ ~q
        clauses = [((1, 2), "A"), ((-1,), "B"), ((-2,), "B")]
        solver = Solver(clauses)
        status, root = solver.solve()
        formula = interpolate(solver.proof, root, {1, 2}, {1, 2})
        self.assertEqual(check_interpolant(formula, clauses), [])
        projection_check(formula, clauses, nvars=2)

    def test_unit_conflict_is_the_variable(self):
        # A: p    B: ~p  ->  the only interpolant over {p} is p itself
        clauses = [((1,), "A"), ((-1,), "B")]
        solver = Solver(clauses)
        _, root = solver.solve()
        formula = interpolate(solver.proof, root, {1}, {1})
        self.assertEqual(check_interpolant(formula, clauses), [])
        self.assertTrue(eval_formula(formula, {1: True}))
        self.assertFalse(eval_formula(formula, {1: False}))

    def test_pigeonhole(self):
        # n+1 pigeons, n holes -- every pigeon has a hole, no hole has two.
        for n_pigeons, n_holes in ((3, 2), (4, 3)):
            def var(p, h):
                return (p - 1) * n_holes + h
            clauses = []
            for p in range(1, n_pigeons + 1):
                clauses.append((tuple(var(p, h) for h in range(1, n_holes + 1)), "A"))
            for h in range(1, n_holes + 1):
                for p in range(1, n_pigeons + 1):
                    for q in range(p + 1, n_pigeons + 1):
                        clauses.append(((-var(p, h), -var(q, h)), "B"))
            solver = Solver(clauses)
            status, root = solver.solve()
            self.assertEqual(status, "unsat")
            nvars = n_pigeons * n_holes
            formula = interpolate(solver.proof, root, set(range(1, nvars + 1)),
                                  set(range(1, nvars + 1)))
            self.assertEqual(check_interpolant(formula, clauses), [])
            projection_check(formula, clauses, nvars=nvars)

    def test_no_shared_variables_gives_a_constant(self):
        # A is unsat on its own, B lives on disjoint variables.
        clauses = [((1,), "A"), ((-1,), "A"), ((2,), "B")]
        solver = Solver(clauses)
        _, root = solver.solve()
        formula = interpolate(solver.proof, root, {1}, {2})
        self.assertEqual(vars_of_formula(formula), set())
        self.assertEqual(check_interpolant(formula, clauses), [])

    def test_one_side_unsat(self):
        rng = random.Random(12)
        checked = 0
        for _ in range(40):
            nvars = 4
            a = random_cnf(rng, nvars=nvars, nclauses=14, width=2)
            b = random_cnf(rng, nvars=nvars, nclauses=3, width=2)
            clauses = [(c, "A") for c in a] + [(c, "B") for c in b]
            solver = Solver(clauses)
            status, root = solver.solve()
            if status != "unsat":
                continue
            checked += 1
            formula = interpolate(solver.proof, root,
                                  {abs(l) for c in a for l in c},
                                  {abs(l) for c in b for l in c})
            self.assertEqual(check_interpolant(formula, clauses), [])
            projection_check(formula, clauses, nvars=nvars)
        self.assertGreater(checked, 5)

    def test_both_directions_of_the_partition(self):
        rng = random.Random(13)
        for _ in range(10):
            clauses, _, _ = unsat_split(rng)
            swapped = [(c, "B" if s == "A" else "A") for c, s in clauses]
            for instance in (clauses, swapped):
                solver = Solver(instance)
                status, root = solver.solve()
                self.assertEqual(status, "unsat")
                vars_a = {abs(l) for lits, s in instance if s == "A" for l in lits}
                vars_b = {abs(l) for lits, s in instance if s == "B" for l in lits}
                formula = interpolate(solver.proof, root, vars_a, vars_b)
                self.assertEqual(check_interpolant(formula, instance), [])
                projection_check(formula, instance,
                                 nvars=max(vars_of_clauses(instance)))

    def test_many_splits_of_one_cnf(self):
        rng = random.Random(14)
        clauses = random_cnf(rng, nvars=9, nclauses=42)
        while True:
            solver = Solver([(c, "A") for c in clauses])
            if solver.solve()[0] == "unsat":
                break
            clauses = random_cnf(rng, nvars=9, nclauses=42)
        for _ in range(8):
            instance = split(rng, clauses)
            solver = Solver(instance)
            status, root = solver.solve()
            self.assertEqual(status, "unsat")
            vars_a = {abs(l) for lits, s in instance if s == "A" for l in lits}
            vars_b = {abs(l) for lits, s in instance if s == "B" for l in lits}
            formula = interpolate(solver.proof, root, vars_a, vars_b)
            self.assertEqual(check_interpolant(formula, instance), [])

    def test_empty_clause_axiom(self):
        clauses = [((), "A"), ((1,), "B")]
        solver = Solver(clauses)
        status, root = solver.solve()
        self.assertEqual(status, "unsat")
        formula = interpolate(solver.proof, root, set(), {1})
        self.assertEqual(formula, FALSE)
        self.assertEqual(check_interpolant(formula, clauses), [])

    def test_validators_catch_a_wrong_interpolant(self):
        # For the implication example the constant true is NOT an interpolant.
        clauses = [((-1, 2), "A"), ((1,), "B"), ((-2,), "B")]
        self.assertNotEqual(check_interpolant(TRUE, clauses), [])
        with self.assertRaises(AssertionError):
            projection_check(TRUE, clauses, nvars=2)


class TestFormulaMachinery(unittest.TestCase):
    def test_tseitin_preserves_truth(self):
        rng = random.Random(20)
        for _ in range(15):
            formula = random_formula(rng)
            variables = vars_of_formula(formula)
            enc, root, _ = tseitin(formula, max(variables))
            for assignment in all_assignments(variables):
                units = [(v if val else -v,) for v, val in assignment.items()]
                want = eval_formula(formula, assignment)
                self.assertEqual(is_sat(enc + units + [(root,)]), want)
                self.assertEqual(is_sat(enc + units + [(-root,)]), not want)

    def test_connectives_match_their_meaning(self):
        rng = random.Random(21)
        for _ in range(40):
            f = random_formula(rng)
            g = random_formula(rng)
            variables = vars_of_formula(f) | vars_of_formula(g)
            for assignment in all_assignments(variables):
                a = eval_formula(f, assignment)
                b = eval_formula(g, assignment)
                self.assertEqual(eval_formula(mk_and(f, g), assignment), a and b)
                self.assertEqual(eval_formula(mk_or(f, g), assignment), a or b)
                self.assertEqual(eval_formula(mk_not(f), assignment), not a)

    def test_demo_runs(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main()
        text = out.getvalue()
        self.assertIn("interpolant:", text)
        self.assertIn("check: valid", text)


if __name__ == "__main__":
    unittest.main()
