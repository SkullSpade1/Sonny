"""CDCL satisfiability solver -- conflict-driven clause learning with
watched literals, 1UIP learning, VSIDS and restarts, plus a DRAT proof
log that an independent RUP checker can replay.

The complement of 017 (plain DPLL): DPLL only branches and propagates;
CDCL learns a clause from every conflict, so the search never repeats a
mistake.  The proof log is the certificate: every learned clause must be
derivable from the formula so far by unit propagation alone (RUP).

Usage:
    python3 cdcl.py                 # solve pigeonhole(4,3), print stats
    python3 cdcl.py --proof         # ... and replay the proof through the checker
    python3 cdcl.py hole.5.4.cnf    # solve a DIMACS file
"""

import heapq
import sys


# --------------------------------------------------------------------------
# DIMACS
# --------------------------------------------------------------------------

def parse_dimacs(text):
    """Parse DIMACS CNF text into a list of clauses (each a list of ints)."""
    clauses = []
    current = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("c") or line.startswith("%"):
            continue
        if line.startswith("p"):
            continue
        for token in line.split():
            lit = int(token)
            if lit == 0:
                clauses.append(current)
                current = []
            else:
                current.append(lit)
    if current:
        raise ValueError("unterminated clause (missing 0)")
    return clauses


def format_dimacs(clauses, nvars):
    lines = ["p cnf %d %d" % (nvars, len(clauses))]
    for clause in clauses:
        lines.append(" ".join(str(lit) for lit in clause) + " 0")
    return "\n".join(lines) + "\n"


def pigeonhole(pigeons, holes=None):
    """Pigeonhole CNF (same convention as 037): every pigeon in a hole, no
    hole holds two pigeons.  Unsat exactly when pigeons > holes.

    Variable x(i,j) (1-based) means pigeon i sits in hole j.
    """
    if holes is None:
        holes = pigeons - 1

    def var(i, j):
        return i * holes + j + 1

    clauses = []
    for i in range(pigeons):
        clauses.append([var(i, j) for j in range(holes)])
    for j in range(holes):
        for i1 in range(pigeons):
            for i2 in range(i1 + 1, pigeons):
                clauses.append([-var(i1, j), -var(i2, j)])
    return clauses


# --------------------------------------------------------------------------
# Proof log (DRAT: addition lines, 'd' deletion lines)
# --------------------------------------------------------------------------

def clause_line(clause):
    return (" ".join(str(lit) for lit in clause) + " 0") if clause else "0"


class ProofLog:
    """Collects a DRAT-style proof: additions and deletions."""

    def __init__(self, enabled=False):
        self.enabled = enabled
        self.lines = []

    def add(self, clause):
        if self.enabled:
            self.lines.append(clause_line(clause))

    def delete(self, clause):
        if self.enabled:
            self.lines.append("d " + clause_line(clause))

    def text(self):
        return "\n".join(self.lines) + ("\n" if self.lines else "")


# --------------------------------------------------------------------------
# Reference engines: naive unit propagation, RUP checker, brute force, DPLL
# --------------------------------------------------------------------------

def lit_value(lit, assignment):
    val = assignment.get(abs(lit))
    if val is None:
        return None
    return val if lit > 0 else not val


def unit_propagate_naive(clauses, assignment):
    """Plain repeated-scan unit propagation.  assignment: dict var->bool.

    Returns (assignment, conflict).  No watched literals, no solver state:
    this is the reference semantics the solver is judged against.
    """
    assignment = dict(assignment)
    changed = True
    while changed:
        changed = False
        for clause in clauses:
            unassigned = []
            satisfied = False
            for lit in clause:
                val = lit_value(lit, assignment)
                if val is True:
                    satisfied = True
                    break
                if val is None and lit not in unassigned:
                    unassigned.append(lit)
            if satisfied:
                continue
            if not unassigned:
                return assignment, True
            if len(unassigned) == 1:
                assignment[abs(unassigned[0])] = unassigned[0] > 0
                changed = True
    return assignment, False


def is_rup(clauses, clause):
    """clause is RUP w.r.t. clauses: assuming its negation propagates to a
    conflict."""
    assumption = {abs(lit): (lit < 0) for lit in clause}
    _, conflict = unit_propagate_naive(clauses, assumption)
    return conflict


def check_drat(original, proof_text, verbose=False):
    """Replay a DRAT proof against the original clause list.

    Every addition must be RUP w.r.t. the current formula; deletions are
    applied as written; the proof must end with the empty clause.
    Returns (ok, message).
    """
    clauses = [list(c) for c in original]
    saw_empty = False
    for lineno, line in enumerate(proof_text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("c"):
            continue
        deletion = line.startswith("d ")
        payload = line[2:] if deletion else line
        lits = [int(t) for t in payload.split()]
        if not lits or lits[-1] != 0:
            return False, "line %d: not terminated by 0" % lineno
        clause = lits[:-1]
        if deletion:
            wanted = sorted(clause)
            for idx, existing in enumerate(clauses):
                if sorted(existing) == wanted:
                    del clauses[idx]
                    break
            else:
                if verbose:
                    print("line %d: deleting unknown clause %s" % (lineno, clause))
            continue
        if not is_rup(clauses, clause):
            return False, "line %d: %s is not RUP" % (lineno, clause)
        clauses.append(clause)
        if not clause:
            saw_empty = True
    if not saw_empty:
        return False, "proof does not derive the empty clause"
    return True, "ok: empty clause derived"


def brute_force(clauses):
    """Exhaustive check over all assignments of the variables that appear."""
    nvars = max((abs(l) for c in clauses for l in c), default=0)
    for mask in range(1 << nvars):
        ok = True
        for clause in clauses:
            if not any(((mask >> (abs(lit) - 1)) & 1) == (1 if lit > 0 else 0)
                       for lit in clause):
                ok = False
                break
        if ok:
            return True
    return False


def dpll_solve(clauses, stats=None):
    """Plain DPLL with unit propagation -- the 017-style baseline."""
    if stats is None:
        stats = {"decisions": 0}

    def search(assignment):
        assignment, conflict = unit_propagate_naive(clauses, assignment)
        if conflict:
            return None
        unassigned = None
        for clause in clauses:
            if any(lit_value(l, assignment) is True for l in clause):
                continue
            open_lits = [l for l in clause if lit_value(l, assignment) is None]
            if not open_lits:
                return None
            if unassigned is None:
                unassigned = abs(open_lits[0])
        if unassigned is None:
            return assignment
        stats["decisions"] += 1
        for choice in (True, False):
            branch = dict(assignment)
            branch[unassigned] = choice
            result = search(branch)
            if result is not None:
                return result
        return None

    return search({}) is not None


def random_cnf(rng, nvars, nclauses, k=3):
    return [[rng.choice([-1, 1]) * rng.randint(1, nvars) for _ in range(k)]
            for _ in range(nclauses)]


# --------------------------------------------------------------------------
# The solver
# --------------------------------------------------------------------------

def luby(i):
    """The Luby restart sequence (1-indexed): 1 1 2 1 1 2 4 1 1 2 1 1 2 4 8 ..."""
    k = i.bit_length()
    if i == (1 << k) - 1:
        return 1 << (k - 1)
    return luby(i - (1 << (k - 1)) + 1)


class Solver:
    """A CDCL SAT solver over a fixed clause list."""

    def __init__(self, clauses, proof=None, restarts=True, reduce_db=False,
                 var_decay=0.95, restart_base=1000):
        self.nvars = max((abs(l) for c in clauses for l in c), default=0)
        self.clauses = []           # clause id -> list of literals (None if deleted)
        self.watches = {}           # literal -> list of clause ids watching it
        self.assigns = [None] * (self.nvars + 1)
        self.level = [0] * (self.nvars + 1)
        self.reason = [None] * (self.nvars + 1)
        self.phase = [False] * (self.nvars + 1)
        self.activity = [0.0] * (self.nvars + 1)
        self.var_inc = 1.0
        self.var_decay = var_decay
        self.trail = []
        self.trail_lim = []
        self.heap = [(-0.0, v) for v in range(1, self.nvars + 1)]
        heapq.heapify(self.heap)
        self.qhead = 0
        self.proof = proof if proof is not None else ProofLog(False)
        self.restarts = restarts
        self.reduce_db = reduce_db
        self.restart_base = restart_base
        self.lbd = {}
        self.learned = []
        self.stats = {"decisions": 0, "conflicts": 0, "propagations": 0,
                      "restarts": 0, "learned": 0, "deleted": 0, "minimized": 0}
        self.model = None
        self.initial_conflict = False
        for clause in clauses:
            normal = self._normalize(clause)
            if normal is None:      # tautology
                continue
            self._add_clause(normal, learnt=False)
        for cid, clause in enumerate(self.clauses):
            if clause is not None and len(clause) == 1:
                lit = clause[0]
                val = self._value(lit)
                if val is False:
                    self.initial_conflict = True
                elif val is None:
                    self._enqueue(lit, cid)
        if any(c is not None and not c for c in self.clauses):
            self.initial_conflict = True

    # -- internal helpers --------------------------------------------------

    @staticmethod
    def _normalize(clause):
        """Drop duplicate literals; return None for a tautology."""
        seen = set()
        out = []
        for lit in clause:
            if -lit in seen:
                return None
            if lit not in seen:
                seen.add(lit)
                out.append(lit)
        return out

    def _value(self, lit):
        val = self.assigns[abs(lit)]
        if val is None:
            return None
        return val if lit > 0 else not val

    def _add_clause(self, clause, learnt):
        cid = len(self.clauses)
        self.clauses.append(clause)
        if len(clause) >= 2:
            self.watches.setdefault(clause[0], []).append(cid)
            self.watches.setdefault(clause[1], []).append(cid)
        if learnt:
            self.learned.append(cid)
        return cid

    def _enqueue(self, lit, reason):
        var = abs(lit)
        self.assigns[var] = lit > 0
        self.level[var] = len(self.trail_lim)
        self.reason[var] = reason
        self.trail.append(lit)

    def _propagate(self):
        """Unit propagation over the watches.  Returns a conflicting clause
        id, or None."""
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
                # Put the false literal at clause[1]; clause[0] is the other watch.
                if clause[0] == false_lit:
                    clause[0], clause[1] = clause[1], clause[0]
                # Already satisfied through the other watch: keep it.
                if self._value(clause[0]) is True:
                    kept.append(cid)
                    continue
                moved = False
                for k in range(2, len(clause)):
                    if self._value(clause[k]) is not False:
                        clause[1], clause[k] = clause[k], clause[1]
                        self.watches.setdefault(clause[1], []).append(cid)
                        moved = True
                        break
                if moved:
                    continue        # no longer watches false_lit
                kept.append(cid)
                if self._value(clause[0]) is False:
                    # Conflict: preserve the unprocessed part of the list.
                    self.watches[false_lit] = kept + watching[i:]
                    self.qhead = len(self.trail)
                    return cid
                self._enqueue(clause[0], cid)
            self.watches[false_lit] = kept
        return None

    def _backtrack(self, target_level):
        while len(self.trail_lim) > target_level:
            limit = self.trail_lim.pop()
            while len(self.trail) > limit:
                lit = self.trail.pop()
                var = abs(lit)
                self.phase[var] = self.assigns[var]
                self.assigns[var] = None
                self.reason[var] = None
                self.level[var] = 0
                heapq.heappush(self.heap, (-self.activity[var], var))
        self.qhead = min(self.qhead, len(self.trail))

    def _analyze(self, conflict_cid):
        """1UIP conflict analysis.  Returns (learnt, backjump level, lbd)."""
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
                    self._bump_var(var)
                    if self.level[var] == current_level:
                        counter += 1
                    else:
                        others.append(lit)
            while not seen[abs(self.trail[idx])]:
                idx -= 1
            pivot = self.trail[idx]
            idx -= 1
            seen[abs(pivot)] = False
            counter -= 1
            if counter == 0:
                learnt = [-pivot] + others
                break
            clause = self.clauses[self.reason[abs(pivot)]]
        # Self-subsuming minimization: drop literals whose reason clause is
        # covered by the rest of the learned clause (or recursively so).
        in_learnt = [False] * (self.nvars + 1)
        for lit in learnt:
            in_learnt[abs(lit)] = True
        kept = [learnt[0]]
        for lit in learnt[1:]:
            if self._lit_redundant(lit, in_learnt):
                self.stats["minimized"] += 1
            else:
                kept.append(lit)
        learnt = kept
        backjump = max((self.level[abs(lit)] for lit in learnt[1:]), default=0)
        lbd = len({self.level[abs(lit)] for lit in learnt})
        return learnt, backjump, lbd

    def _lit_redundant(self, lit, in_learnt):
        """True if lit is implied by the other literals of the learned clause."""
        stack = [lit]
        to_clear = []
        while stack:
            l = stack.pop()
            reason_cid = self.reason[abs(l)]
            if reason_cid is None:
                for v in to_clear:
                    in_learnt[v] = False
                return False
            for q in self.clauses[reason_cid]:
                var = abs(q)
                if var == abs(l) or in_learnt[var]:
                    continue
                if self.reason[var] is not None:
                    in_learnt[var] = True
                    to_clear.append(var)
                    stack.append(q)
                else:
                    for v in to_clear:
                        in_learnt[v] = False
                    return False
        return True

    def _bump_var(self, var):
        self.activity[var] += self.var_inc
        heapq.heappush(self.heap, (-self.activity[var], var))
        if self.activity[var] > 1e100:
            for v in range(1, self.nvars + 1):
                self.activity[v] *= 1e-100
            self.var_inc *= 1e-100
            self.heap = [(-self.activity[v], v) for v in range(1, self.nvars + 1)]
            heapq.heapify(self.heap)

    def _decide(self):
        while self.heap:
            neg_act, var = heapq.heappop(self.heap)
            if self.assigns[var] is None and -neg_act == self.activity[var]:
                return var
        return None

    def _reduce_db(self):
        """Delete the least useful half of the learned clauses (by LBD)."""
        if len(self.learned) < 200:
            return
        locked = {self.reason[v] for v in range(1, self.nvars + 1)
                  if self.assigns[v] is not None and self.reason[v] is not None}
        ranked = sorted((cid for cid in self.learned if len(self.clauses[cid]) > 2),
                        key=lambda cid: (self.lbd.get(cid, 0), -len(self.clauses[cid])))
        for cid in ranked[:len(ranked) // 2]:
            if cid in locked:
                continue
            clause = self.clauses[cid]
            for lit in clause[:2]:
                self.watches[lit].remove(cid)
            self.proof.delete(clause)
            self.learned.remove(cid)
            self.clauses[cid] = None
            self.stats["deleted"] += 1

    # -- public API --------------------------------------------------------

    def solve(self):
        """Returns True (SAT, model in self.model) or False (UNSAT)."""
        if self.initial_conflict:
            self.proof.add([])
            return False
        conflict = self._propagate()
        if conflict is not None:
            self.proof.add([])
            return False
        restart_index = 1
        restart_budget = luby(restart_index) * self.restart_base
        conflicts_since_restart = 0
        while True:
            conflict = self._propagate()
            if conflict is not None:
                self.stats["conflicts"] += 1
                conflicts_since_restart += 1
                if not self.trail_lim:
                    self.proof.add([])
                    return False
                learnt, backjump, lbd = self._analyze(conflict)
                self._backtrack(backjump)
                cid = self._add_clause(learnt, learnt=True)
                self.lbd[cid] = lbd
                self.proof.add(learnt)
                self.stats["learned"] += 1
                self._enqueue(learnt[0], cid)
                self.var_inc /= self.var_decay
                if self.reduce_db and self.stats["conflicts"] % 50 == 0:
                    self._reduce_db()
                if self.restarts and conflicts_since_restart >= restart_budget:
                    restart_index += 1
                    restart_budget = luby(restart_index) * self.restart_base
                    conflicts_since_restart = 0
                    self.stats["restarts"] += 1
                    self._backtrack(0)
                continue
            var = self._decide()
            if var is None:
                self.model = [bool(self.assigns[v]) for v in range(self.nvars + 1)]
                return True
            self.stats["decisions"] += 1
            self.trail_lim.append(len(self.trail))
            self._enqueue(var if self.phase[var] else -var, None)


# --------------------------------------------------------------------------
# Demo
# --------------------------------------------------------------------------

def main(argv):
    proof_on = "--proof" in argv
    args = [a for a in argv if not a.startswith("--")]
    if args:
        with open(args[0]) as fh:
            clauses = parse_dimacs(fh.read())
        label = args[0]
    else:
        clauses = pigeonhole(4, 3)
        label = "pigeonhole(4,3)"
    proof = ProofLog(proof_on)
    solver = Solver(clauses, proof=proof)
    sat = solver.solve()
    print("%s (%d vars, %d clauses): %s"
          % (label, solver.nvars, len(clauses), "SAT" if sat else "UNSAT"))
    print("  CDCL: %d decisions, %d conflicts, %d learned, %d propagations"
          % (solver.stats["decisions"], solver.stats["conflicts"],
             solver.stats["learned"], solver.stats["propagations"]))
    baseline_stats = {"decisions": 0}
    agree = dpll_solve(clauses, baseline_stats)
    print("  plain DPLL agrees: %-5s (%d decisions)"
          % ("SAT" if agree else "UNSAT", baseline_stats["decisions"]))
    if proof_on:
        ok, message = check_drat(clauses, proof.text())
        print("  DRAT proof replayed by the RUP checker: %s"
              % ("PASS -- " + message if ok else "FAIL -- " + message))
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
