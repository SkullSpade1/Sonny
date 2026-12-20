"""DPLL(T): CDCL plus congruence closure -- an SMT solver for EUF.

The Boolean structure is decided by a CDCL core (watched literals, 1UIP
learning); the theory of equality over uninterpreted functions is decided
by the backtrackable congruence closure of euf.py.  The two are joined the
classic way:

- the SAT solver assigns a truth value to every equality atom;
- the theory solver asserts the corresponding equality or disequality,
  and is popped back whenever the SAT solver backtracks;
- when it finds a disequality whose sides have become equal, its
  explanation (the assumed equalities actually used) is turned into a
  blocking clause -- the negation of those equalities plus the equality
  itself -- which is added to the clause database and analysed like any
  other conflict.  The search never repeats that theory mistake.

The explanation is a derivation, not a claim: every conflict this solver
produces is replayed by the naive checker in the tests, and every blocking
clause is checked to be entailed by congruence closure alone.

Usage:
    python3 smt.py                  # demo: hand examples + random cross-check
    python3 smt.py --seed 3 -n 300   # more random instances
"""

import argparse
import random
import sys

from euf import (EUF, check_conflict, format_literal, format_term,
                 naive_closure, term_count)


# ---------------------------------------------------------------------------
# The CDCL core
# ---------------------------------------------------------------------------

class SATCore:
    """A compact CDCL SAT solver: watched literals and 1UIP learning.

    No restarts, no VSIDS: the interesting search here is the theory
    interaction, and a deterministic first-unassigned decision keeps the
    runs reproducible.
    """

    def __init__(self, nvars):
        self.nvars = nvars
        self.clauses = []           # clause id -> list of literals
        self.watches = {}           # literal -> clause ids watching it
        self.assigns = [None] * (nvars + 1)
        self.level = [0] * (nvars + 1)
        self.reason = [None] * (nvars + 1)
        self.phase = [False] * (nvars + 1)
        self.trail = []
        self.trail_lim = []
        self.qhead = 0
        self.stats = {"decisions": 0, "conflicts": 0, "propagations": 0,
                      "learned": 0}

    def value(self, lit):
        val = self.assigns[abs(lit)]
        if val is None:
            return None
        return val if lit > 0 else not val

    def add_clause(self, clause):
        cid = len(self.clauses)
        self.clauses.append(list(clause))
        if len(clause) >= 2:
            self.watches.setdefault(clause[0], []).append(cid)
            self.watches.setdefault(clause[1], []).append(cid)
        return cid

    def enqueue(self, lit, reason):
        var = abs(lit)
        self.assigns[var] = lit > 0
        self.level[var] = len(self.trail_lim)
        self.reason[var] = reason
        self.trail.append(lit)

    def propagate(self):
        """Unit propagation over the watches; returns a conflicting cid."""
        while self.qhead < len(self.trail):
            lit = self.trail[self.qhead]
            self.qhead += 1
            self.stats["propagations"] += 1
            false_lit = -lit
            watching = self.watches.get(false_lit)
            if not watching:
                continue
            kept = []
            i = 0
            while i < len(watching):
                cid = watching[i]
                i += 1
                clause = self.clauses[cid]
                # Put the false literal at clause[1]; clause[0] is the other
                # watch.
                if clause[0] == false_lit:
                    clause[0], clause[1] = clause[1], clause[0]
                # Already satisfied through the other watch: keep it.
                if self.value(clause[0]) is True:
                    kept.append(cid)
                    continue
                moved = False
                for k in range(2, len(clause)):
                    if self.value(clause[k]) is not False:
                        clause[1], clause[k] = clause[k], clause[1]
                        self.watches.setdefault(clause[1], []).append(cid)
                        moved = True
                        break
                if moved:
                    continue        # no longer watches false_lit
                kept.append(cid)
                if self.value(clause[0]) is False:
                    # Conflict: preserve the unprocessed part of the list.
                    self.watches[false_lit] = kept + watching[i:]
                    self.qhead = len(self.trail)
                    return cid
                self.enqueue(clause[0], cid)
            self.watches[false_lit] = kept
        return None

    def analyze(self, conflict_cid):
        """1UIP conflict analysis.  Returns (learnt, backjump level)."""
        seen = [False] * (self.nvars + 1)
        others = []
        counter = 0
        clause = self.clauses[conflict_cid]
        idx = len(self.trail) - 1
        current_level = len(self.trail_lim)
        pivot = None
        while True:
            for lit in clause:
                var = abs(lit)
                if pivot is not None and var == abs(pivot):
                    continue        # the propagated literal itself
                if not seen[var] and self.level[var] > 0:
                    seen[var] = True
                    if self.level[var] == current_level:
                        counter += 1
                    else:
                        others.append(lit)
            while idx >= 0 and not seen[abs(self.trail[idx])]:
                idx -= 1
            if idx < 0:  # pragma: no cover - the caller guarantees a current-level lit
                raise AssertionError("conflict analysis ran off the trail")
            pivot = self.trail[idx]
            idx -= 1
            seen[abs(pivot)] = False
            counter -= 1
            if counter == 0:
                learnt = [-pivot] + others
                break
            clause = self.clauses[self.reason[abs(pivot)]]
        backjump = max((self.level[abs(lit)] for lit in learnt[1:]), default=0)
        return learnt, backjump

    def decide(self):
        for var in range(1, self.nvars + 1):
            if self.assigns[var] is None:
                return var
        return None


# ---------------------------------------------------------------------------
# DPLL(T)
# ---------------------------------------------------------------------------

class SMTSolver:
    """A CDCL core over equality atoms, with congruence closure as the theory.

    atoms is a list of equality pairs (x, y); atom i is SAT variable i+1.
    clauses are over those variables (1-based, negative = negated atom).
    """

    @staticmethod
    def normalize(clause):
        """Drop duplicate literals; None for a tautology."""
        seen = set()
        out = []
        for lit in clause:
            if -lit in seen:
                return None
            if lit not in seen:
                seen.add(lit)
                out.append(lit)
        return out

    def __init__(self, atoms, clauses):
        self.atoms = []
        self.var_of = {}
        for x, y in atoms:
            key = self.atom_key(x, y)
            if key in self.var_of:
                raise ValueError("duplicate atom %r" % (key,))
            self.atoms.append((x, y))
            self.var_of[key] = len(self.atoms)
        self.core = SATCore(len(self.atoms))
        for clause in clauses:
            normal = self.normalize(clause)
            if normal is not None:      # a tautology constrains nothing
                self.core.add_clause(normal)
        self.euf = EUF()
        self.marks = []             # per decision level: (EUF mark, trail len)
        self.theory_qhead = 0       # trail entries already asserted
        self.unsat = False
        self.model = None
        self.conflict_log = []      # every theory conflict, with its assumption
        self.lemma_log = []         # every blocking clause
        self.stats = {"theory_checks": 0, "theory_conflicts": 0,
                      "theory_lemmas": 0, "theory_retries": 0}

    @staticmethod
    def atom_key(x, y):
        """Atoms are unordered pairs; the key is orientation-independent."""
        return (x, y) if repr(x) <= repr(y) else (y, x)

    def var_for(self, x, y):
        return self.var_of[self.atom_key(x, y)]

    # -- the theory ladder -------------------------------------------------
    def _sync_theory(self):
        core = self.core
        while self.theory_qhead < len(core.trail):
            lit = core.trail[self.theory_qhead]
            self.theory_qhead += 1
            x, y = self.atoms[abs(lit) - 1]
            if lit > 0:
                self.euf.assert_eq(x, y)
            else:
                self.euf.assert_diseq(x, y)

    def _backtrack(self, target):
        """Undo SAT and theory state above decision level target."""
        core = self.core
        if len(core.trail_lim) <= target:
            return
        while len(self.marks) > target:
            mark, tlen = self.marks.pop()
            self.euf.pop_to(mark)
            self.theory_qhead = tlen
        limit = core.trail_lim[target]
        while len(core.trail) > limit:
            lit = core.trail.pop()
            var = abs(lit)
            core.phase[var] = core.assigns[var]
            core.assigns[var] = None
            core.reason[var] = None
            core.level[var] = 0
        del core.trail_lim[target:]
        core.qhead = limit

    def blocking_clause(self, conflict):
        """The negation of the conflict's assumption, as a SAT clause."""
        diseq_var = self.var_for(*conflict.diseq)
        clause = [diseq_var]
        seen = {diseq_var}
        for a, b in conflict.literals:
            lit = -self.var_for(a, b)
            if lit in seen:
                continue
            if -lit in seen:  # pragma: no cover - needs an atom both true and false
                raise AssertionError("theory lemma is a tautology")
            seen.add(lit)
            clause.append(lit)
        return clause

    def _handle_theory_conflict(self, conflict):
        core = self.core
        self.stats["theory_conflicts"] += 1
        self.conflict_log.append({
            "conflict": conflict,
            "eqs": [self.atoms[abs(lit) - 1] for lit in core.trail if lit > 0],
            "diseqs": [self.atoms[abs(lit) - 1] for lit in core.trail if lit < 0],
        })
        lemma = self.blocking_clause(conflict)
        self.lemma_log.append(lemma)
        blevel = max(core.level[abs(lit)] for lit in lemma)
        if blevel < len(core.trail_lim):
            # No literal at the current level: give back the levels above the
            # lemma's highest one and let the theory re-derive the conflict
            # there, where it can be analysed.
            self.stats["theory_retries"] += 1
            self._backtrack(blevel)
            return
        if blevel == 0:
            self.unsat = True
            return
        cid = core.add_clause(lemma)
        self.stats["theory_lemmas"] += 1
        self._resolve_conflict(cid)

    def _resolve_conflict(self, cid):
        core = self.core
        core.stats["conflicts"] += 1
        if not core.trail_lim:
            self.unsat = True
            return
        learnt, backjump = core.analyze(cid)
        self._backtrack(backjump)
        new_cid = core.add_clause(learnt)
        core.stats["learned"] += 1
        core.enqueue(learnt[0], new_cid)

    # -- the loop ------------------------------------------------------------
    def solve(self):
        """True (model in self.model) or False (self.unsat)."""
        core = self.core
        if any(not clause for clause in core.clauses):
            self.unsat = True
            return False
        for cid, clause in enumerate(core.clauses):
            if len(clause) != 1:
                continue
            val = core.value(clause[0])
            if val is False:
                self.unsat = True
                return False
            if val is None:
                core.enqueue(clause[0], cid)
        while True:
            conflict = core.propagate()
            if conflict is not None:
                self._resolve_conflict(conflict)
                if self.unsat:
                    return False
                continue
            self._sync_theory()
            self.stats["theory_checks"] += 1
            tconflict = self.euf.check()
            if tconflict is not None:
                self._handle_theory_conflict(tconflict)
                if self.unsat:
                    return False
                continue
            var = core.decide()
            if var is None:
                self.model = list(core.assigns)
                return True
            core.stats["decisions"] += 1
            core.trail_lim.append(len(core.trail))
            self.marks.append((self.euf.mark(), len(core.trail)))
            core.enqueue(var if core.phase[var] else -var, None)

    # -- what the tests inspect ---------------------------------------------
    def assignment(self):
        """The model as a list of (atom, True/False), or None."""
        if self.model is None:
            return None
        return [(self.atoms[v - 1], self.model[v])
                for v in range(1, len(self.atoms) + 1)]


# ---------------------------------------------------------------------------
# Reference oracle: brute force over the atoms, theory-consistency by the
# naive closure.
# ---------------------------------------------------------------------------

def theory_consistent(eqs, diseqs, terms):
    rel = naive_closure(terms, eqs)
    return all(not (b in rel[a]) for a, b in diseqs)


def brute_force_smt(atoms, clauses):
    """Is there an assignment satisfying the CNF and the theory?"""
    terms = [t for pair in atoms for t in pair]
    n = len(atoms)
    for mask in range(1 << n):
        if not all(any(((mask >> (abs(lit) - 1)) & 1) == (1 if lit > 0 else 0)
                       for lit in clause) for clause in clauses):
            continue
        eqs = [atoms[i] for i in range(n) if (mask >> i) & 1]
        diseqs = [atoms[i] for i in range(n) if not ((mask >> i) & 1)]
        if theory_consistent(eqs, diseqs, terms):
            return True
    return False


def model_ok(atoms, clauses, assignment):
    """Check a model: the CNF holds and so does the theory."""
    values = {i + 1: val for i, (_, val) in enumerate(assignment)}
    for clause in clauses:
        if not any(values[abs(lit)] == (lit > 0) for lit in clause):
            return False
    eqs = [pair for pair, val in assignment if val]
    diseqs = [pair for pair, val in assignment if not val]
    return theory_consistent(eqs, diseqs, [t for pair in atoms for t in pair])


# ---------------------------------------------------------------------------
# Random instances
# ---------------------------------------------------------------------------

def random_instance(rng, n_terms=6, n_atoms=5, n_clauses=6):
    """A pool of small terms, some equality atoms over it, a random CNF."""
    constants = ["a", "b", "c", "d"]
    pool = list(constants)      # type: list
    small = list(constants)     # type: list
    while len(pool) < n_terms:
        sym, arity = rng.choice([("f", 1), ("g", 2)])
        args = tuple(rng.choice(small) for _ in range(arity))
        t = (sym,) + args
        if t in pool:
            continue
        pool.append(t)
        if term_count(t) <= 3:
            small.append(t)
    atoms = []
    seen = set()
    while len(atoms) < n_atoms:
        x, y = rng.sample(pool, 2)
        key = SMTSolver.atom_key(x, y)
        if key in seen:
            continue
        seen.add(key)
        atoms.append((x, y))
    clauses = []
    for _ in range(n_clauses):
        k = rng.randrange(1, 4)
        clause = []
        for _ in range(k):
            v = rng.randint(1, n_atoms)
            clause.append(v if rng.random() < 0.5 else -v)
        clauses.append(clause)
    return atoms, clauses


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

EXAMPLES = [
    ("a = b, b = c, a != c",
     [("a", "b"), ("b", "c"), ("a", "c")], [[1], [2], [-3]]),
    ("a = b, f(a) != f(b)",
     [("a", "b"), (("f", "a"), ("f", "b"))], [[1], [-2]]),
    ("f(a) = b, f(a) = c, b != c",
     [(("f", "a"), "b"), (("f", "a"), "c"), ("b", "c")], [[1], [2], [-3]]),
    ("a = b, c = d, f(a, d) != f(b, c)",
     [("a", "b"), ("c", "d"), (("f", "a", "d"), ("f", "b", "c"))],
     [[1], [2], [-3]]),
    ("x = y, u = v implies f(x, u) = f(y, v)",
     [("x", "y"), ("u", "v"), (("f", "x", "u"), ("f", "y", "v"))],
     [[-1, -2, 3]]),
    ("f(a) = b, f(b) = c, f(c) = a, a != b",
     [(("f", "a"), "b"), (("f", "b"), "c"), (("f", "c"), "a"), ("a", "b")],
     [[1], [2], [3], [-4]]),
]


def run_example(label, atoms, clauses, show_explanation=False):
    solver = SMTSolver(atoms, clauses)
    sat = solver.solve()
    expected = brute_force_smt(atoms, clauses)
    core = solver.core
    print("%-42s %-5s  decisions %-3d theory conflicts %-3d lemmas %-3d"
          % (label, "SAT" if sat else "UNSAT", core.stats["decisions"],
             solver.stats["theory_conflicts"], solver.stats["theory_lemmas"]))
    if sat != expected:  # pragma: no cover - the demo is checked by the tests
        print("  !! brute force disagrees: expected %s" % expected)
    if show_explanation and solver.conflict_log:
        entry = solver.conflict_log[0]
        conflict = entry["conflict"]
        print("  conflict: %s contradicted by %s"
              % (format_literal(conflict.diseq),
                 ", ".join(format_literal(l) for l in conflict.literals)))
        for step in conflict.steps:
            if step[0] == "lit":
                print("    assumed    ", format_literal(step[1]))
            else:
                print("    congruent  ", format_term(step[1]), "=",
                      format_term(step[2]))
        ok = check_conflict(conflict, entry["eqs"], entry["diseqs"])
        print("  replayed by the naive checker:", ok)
    return sat


def demo(seed=1, instances=200):
    print("== DPLL(T): CDCL + congruence closure ==")
    for i, (label, atoms, clauses) in enumerate(EXAMPLES):
        run_example(label, atoms, clauses, show_explanation=(i == 3))
    print()
    rng = random.Random(seed)
    agree = sat_count = conflicts = lemmas = decisions = clause_conflicts = 0
    for _ in range(instances):
        atoms, clauses = random_instance(rng)
        solver = SMTSolver(atoms, clauses)
        result = solver.solve()
        if result != brute_force_smt(atoms, clauses):
            print("disagreement on", atoms, clauses)
            return 1
        agree += 1
        sat_count += 1 if result else 0
        for entry in solver.conflict_log:
            conflicts += 1
            if not check_conflict(entry["conflict"], entry["eqs"], entry["diseqs"]):
                print("unchecked conflict on", atoms, clauses)
                return 1
        lemmas += solver.stats["theory_lemmas"]
        decisions += solver.core.stats["decisions"]
        clause_conflicts += solver.core.stats["conflicts"]
    print("random instances (seed %d): %d solved, %d SAT / %d UNSAT, "
          "brute force agrees on all" % (seed, agree, sat_count,
                                         agree - sat_count))
    print("  search: %d decisions, %d conflicts resolved" %
          (decisions, clause_conflicts))
    print("  theory: %d conflicts, all replayed by the naive checker; "
          "%d blocking clauses" % (conflicts, lemmas))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="DPLL(T): a CDCL core plus congruence closure.")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("-n", "--instances", type=int, default=200)
    args = parser.parse_args(argv)
    return demo(args.seed, args.instances)


if __name__ == "__main__":
    sys.exit(main())
