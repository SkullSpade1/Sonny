"""CDCL satisfiability solver with pluggable restart and clause-database
reduction policies.

045 built the engine -- watched literals, 1UIP learning, VSIDS -- and showed
that learning pays off.  The knobs around it are policy questions: *when*
should the solver restart (throw away a deep trail but keep the clauses it
learned), and *which* learned clauses should it forget when the database
grows?  This experiment makes both policies interchangeable and holds every
combination to one contract: a policy may change the search -- decisions,
conflicts, propagations -- but never the answer, and never the learned
clauses' derivation.

Restart policies:
    none        never restart
    luby        Luby sequence times a base budget (MiniSat's default shape)
    geometric   budget grows by a factor after every restart
    glucose     restart when recent LBD is worse than the global average

Deletion policies (applied to the learned database):
    none        keep everything
    size        delete the longest clauses first
    lbd         delete the highest-LBD clauses first (glue clauses kept)

Usage:
    python3 cdcl.py            # policy comparison on two pigeonhole instances
"""

import heapq
import random
import sys
from collections import deque


# ---------------------------------------------------------------------------
# Restart policies: on_conflict(lbd) -> True means "restart now"
# ---------------------------------------------------------------------------

def luby(i):
    """The Luby sequence (1-indexed): 1 1 2 1 1 2 4 1 1 2 1 1 2 4 8 ..."""
    k = i.bit_length()
    if i == (1 << k) - 1:
        return 1 << (k - 1)
    return luby(i - (1 << (k - 1)) + 1)


class NoRestart:
    name = "none"

    def __init__(self, **kwargs):
        pass

    def on_conflict(self, lbd):
        return False


class LubyRestart:
    name = "luby"

    def __init__(self, base=100, **kwargs):
        self.base = base
        self.index = 0
        self.left = 0

    def on_conflict(self, lbd):
        if self.left <= 0:
            self.index += 1
            self.left = luby(self.index) * self.base
        self.left -= 1
        return self.left <= 0


class GeometricRestart:
    name = "geometric"

    def __init__(self, first=100, factor=1.5, **kwargs):
        self.factor = factor
        self.budget = first
        self.left = first

    def on_conflict(self, lbd):
        self.left -= 1
        if self.left <= 0:
            self.budget = max(1, int(round(self.budget * self.factor)))
            self.left = self.budget
            return True
        return False


class GlucoseRestart:
    name = "glucose"

    def __init__(self, window=50, factor=1.25, min_conflicts=100, **kwargs):
        self.window = window
        self.factor = factor
        self.min_conflicts = min_conflicts
        self.recent = deque(maxlen=window)
        self.conflicts = 0
        self.lbd_total = 0

    def on_conflict(self, lbd):
        self.conflicts += 1
        self.recent.append(lbd)
        self.lbd_total += lbd
        if self.conflicts < self.min_conflicts or len(self.recent) < self.window:
            return False
        recent = sum(self.recent) / len(self.recent)
        overall = self.lbd_total / self.conflicts
        return recent > self.factor * overall


# ---------------------------------------------------------------------------
# Clause-database deletion policies
#
# select(candidates, limit) receives (clause_id, size, lbd) triples that are
# learned, non-binary and not currently a reason for an assignment, and
# returns at most `limit` clause ids to delete.
# ---------------------------------------------------------------------------

class NoDeletion:
    name = "none"

    def select(self, candidates, limit):
        return []


class SizeDeletion:
    name = "size"

    def select(self, candidates, limit):
        ranked = sorted(candidates, key=lambda c: (-c[1], -c[2]))
        return [cid for cid, _, _ in ranked[:limit]]


class LbdDeletion:
    name = "lbd"

    def select(self, candidates, limit):
        glue_or_worse = [c for c in candidates if c[2] > 2]
        ranked = sorted(glue_or_worse, key=lambda c: (-c[2], -c[1]))
        return [cid for cid, _, _ in ranked[:limit]]


RESTARTS = {"none": NoRestart, "luby": LubyRestart,
            "geometric": GeometricRestart, "glucose": GlucoseRestart}
DELETIONS = {"none": NoDeletion, "size": SizeDeletion, "lbd": LbdDeletion}


def make_restart(name, **kwargs):
    return RESTARTS[name](**kwargs)


def make_deletion(name):
    return DELETIONS[name]()


# ---------------------------------------------------------------------------
# Reference engines: naive propagation, RUP, brute force, instance families
# ---------------------------------------------------------------------------

def lit_value(lit, assignment):
    val = assignment.get(abs(lit))
    if val is None:
        return None
    return val if lit > 0 else not val


def unit_propagate_naive(clauses, assignment):
    """Plain repeated-scan unit propagation.  assignment: dict var->bool.

    Returns (assignment, conflict).  No watches, no solver state: this is
    the reference semantics the solver is judged against.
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
    """True when assuming the negation of `clause` propagates to a conflict."""
    assumption = {abs(lit): (lit < 0) for lit in clause}
    _, conflict = unit_propagate_naive(clauses, assumption)
    return conflict


def check_learned_sequence(original, learned):
    """Replay a sequence of learned clauses as a proof.

    Each clause must be RUP with respect to the original clauses plus every
    earlier learned clause (deletions are ignored: keeping clauses can only
    make the RUP check stronger).  Returns (ok, message).
    """
    clauses = [list(c) for c in original]
    for index, clause in enumerate(learned):
        if not is_rup(clauses, clause):
            return False, "learned clause %d %r is not RUP" % (index, clause)
        clauses.append(list(clause))
    return True, "ok: %d learned clauses replayed" % len(learned)


def brute_force(clauses):
    """Exhaustive check over all assignments of the variables that appear."""
    nvars = max((abs(l) for c in clauses for l in c), default=0)
    for mask in range(1 << nvars):
        if all(any(((mask >> (abs(lit) - 1)) & 1) == (1 if lit > 0 else 0)
                   for lit in clause) for clause in clauses):
            return True
    return False


def random_cnf(rng, nvars, nclauses, k=3):
    return [[rng.choice([-1, 1]) * rng.randint(1, nvars) for _ in range(k)]
            for _ in range(nclauses)]


def pigeonhole(pigeons, holes=None):
    """Pigeonhole CNF: every pigeon in a hole, no hole holds two pigeons.

    Variable x(i,j) (1-based) means pigeon i sits in hole j.  Unsat exactly
    when pigeons > holes.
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


# ---------------------------------------------------------------------------
# The solver
# ---------------------------------------------------------------------------

class Solver:
    """A CDCL solver over a fixed clause list, with policy objects."""

    def __init__(self, clauses, restart="luby", deletion="lbd",
                 restart_base=100, reduce_every=100, max_learned=100,
                 var_decay=0.95):
        self.nvars = max((abs(l) for c in clauses for l in c), default=0)
        self.clauses = []           # clause id -> list of literals (None if deleted)
        self.watches = {}           # literal -> clause ids watching it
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

        self.restart_policy = (make_restart(restart, base=restart_base)
                               if isinstance(restart, str) else restart)
        self.deletion_policy = (make_deletion(deletion)
                                if isinstance(deletion, str) else deletion)
        self.reduce_every = reduce_every
        self.max_learned_limit = max_learned

        self.learned = []           # ids of live learned clauses
        self.lbd = {}               # clause id -> LBD
        self.learned_log = []       # every learned clause, in order (proof)
        self.stats = {"decisions": 0, "conflicts": 0, "propagations": 0,
                      "restarts": 0, "learned": 0, "deleted": 0,
                      "max_learned": 0}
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
        """Unit propagation over the watches.

        Returns a conflicting clause id, or None.
        """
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
                # Satisfied through the other watch: keep it.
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
        """1UIP conflict analysis.  Returns (learned, backjump level, lbd)."""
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
                learned = [-pivot] + others
                break
            clause = self.clauses[self.reason[abs(pivot)]]
        # Self-subsuming minimization: drop literals whose reason is covered
        # by the rest of the learned clause.
        in_learned = [False] * (self.nvars + 1)
        for lit in learned:
            in_learned[abs(lit)] = True
        kept = [learned[0]]
        for lit in learned[1:]:
            if not self._lit_redundant(lit, in_learned):
                kept.append(lit)
        learned = kept
        backjump = max((self.level[abs(lit)] for lit in learned[1:]), default=0)
        lbd = len({self.level[abs(lit)] for lit in learned})
        return learned, backjump, lbd

    def _lit_redundant(self, lit, in_learned):
        """True if lit is implied by the other literals of the learned clause."""
        stack = [lit]
        to_clear = []
        while stack:
            l = stack.pop()
            reason_cid = self.reason[abs(l)]
            if reason_cid is None:
                for v in to_clear:
                    in_learned[v] = False
                return False
            for q in self.clauses[reason_cid]:
                var = abs(q)
                if var == abs(l) or in_learned[var]:
                    continue
                if self.reason[var] is not None:
                    in_learned[var] = True
                    to_clear.append(var)
                    stack.append(q)
                else:
                    for v in to_clear:
                        in_learned[v] = False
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
        """Let the deletion policy shrink the learned database."""
        if len(self.learned) < self.max_learned_limit:
            return
        locked = {self.reason[v] for v in range(1, self.nvars + 1)
                  if self.assigns[v] is not None and self.reason[v] is not None}
        candidates = [(cid, len(self.clauses[cid]), self.lbd.get(cid, 0))
                      for cid in self.learned
                      if self.clauses[cid] is not None
                      and len(self.clauses[cid]) > 2
                      and cid not in locked]
        limit = len(candidates) // 2
        for cid in self.deletion_policy.select(candidates, limit):
            clause = self.clauses[cid]
            for lit in clause[:2]:
                self.watches[lit].remove(cid)
            self.learned.remove(cid)
            self.clauses[cid] = None
            self.stats["deleted"] += 1

    # -- public API --------------------------------------------------------

    def solve(self):
        """Return True (SAT, model in self.model) or False (UNSAT)."""
        if self.initial_conflict:
            return False
        conflict = self._propagate()
        if conflict is not None:
            return False
        while True:
            conflict = self._propagate()
            if conflict is not None:
                self.stats["conflicts"] += 1
                if not self.trail_lim:
                    return False
                learned, backjump, lbd = self._analyze(conflict)
                self._backtrack(backjump)
                cid = self._add_clause(learned, learnt=True)
                self.lbd[cid] = lbd
                self.learned_log.append(list(learned))
                self.stats["learned"] += 1
                self.stats["max_learned"] = max(self.stats["max_learned"],
                                               len(self.learned))
                self._enqueue(learned[0], cid)
                self.var_inc /= self.var_decay
                if (self.reduce_every
                        and self.stats["conflicts"] % self.reduce_every == 0):
                    self._reduce_db()
                if self.restart_policy.on_conflict(lbd):
                    self.stats["restarts"] += 1
                    self._backtrack(0)
                continue
            var = self._decide()
            if var is None:
                self.model = [False] + [bool(self.assigns[v])
                                        for v in range(1, self.nvars + 1)]
                return True
            self.stats["decisions"] += 1
            self.trail_lim.append(len(self.trail))
            self._enqueue(var if self.phase[var] else -var, None)


# ---------------------------------------------------------------------------
# Demo: the same instance under every policy
# ---------------------------------------------------------------------------

def model_satisfies(clauses, model):
    """model is 1-indexed; index 0 is unused."""
    return all(any((model[abs(lit)] if lit > 0 else not model[abs(lit)])
                   for lit in clause) for clause in clauses)


def main(argv):
    instances = [
        ("pigeonhole(6,5)", pigeonhole(6, 5)),
        ("pigeonhole(7,6)", pigeonhole(7, 6)),
    ]
    for label, clauses in instances:
        print("%s -- %d vars, %d clauses"
              % (label, max(abs(l) for c in clauses for l in c), len(clauses)))
        print("  %-10s %-6s %5s %8s %9s %8s %8s %8s %8s"
              % ("restart", "delete", "sat?", "decisions", "conflicts",
                 "restarts", "learned", "deleted", "max db"))
        for rname in ("none", "luby", "geometric", "glucose"):
            for dname in ("none", "lbd"):
                solver = Solver(clauses, restart=rname, deletion=dname,
                                restart_base=50, reduce_every=100,
                                max_learned=100)
                sat = solver.solve()
                st = solver.stats
                print("  %-10s %-6s %5s %8d %9d %8d %8d %8d %8d"
                      % (rname, dname, "SAT" if sat else "UNSAT",
                         st["decisions"], st["conflicts"], st["restarts"],
                         st["learned"], st["deleted"], st["max_learned"]))
                if sat and not model_satisfies(clauses, solver.model):
                    print("  !!! invalid model under", rname, dname)
                    return 1
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
