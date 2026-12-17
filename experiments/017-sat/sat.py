"""A small DPLL SAT solver over CNF formulas.

Representation
--------------
A literal is a non-zero int: ``+v`` means "variable v is true", ``-v``
means "variable v is false".  A clause is a tuple of literals, a formula
is a list of clauses (a conjunction of disjunctions), and a model is a
dict mapping variable number -> bool.

The solver is textbook DPLL:

* unit propagation    -- a clause with one literal left forces it,
* pure literal rule   -- a variable occurring with one polarity only
                         can be set to satisfy every clause it's in,
* branching           -- pick the variable occurring most often and try
                         true before false (deterministic, reproducible).

Every simplification returns ``None`` when a clause becomes empty --
that branch is a conflict and the search backtracks.
"""

from __future__ import annotations

import sys


# ---------------------------------------------------------------------------
# core operations
# ---------------------------------------------------------------------------

def satisfies(clauses, model):
    """True iff `model` makes every clause true."""
    return all(
        any(model.get(abs(lit)) == (lit > 0) for lit in clause)
        for clause in clauses
    )


def _assign(clauses, lit):
    """Apply literal `lit` to the formula.

    Satisfied clauses are dropped, the falsified literal is removed from
    the rest.  Returns the simplified clause list, or None on conflict
    (some clause became empty).
    """
    v, val = abs(lit), lit > 0
    true_lit, false_lit = (v if val else -v), (-v if val else v)
    out = []
    for clause in clauses:
        if true_lit in clause:
            continue
        if false_lit in clause:
            new = tuple(l for l in clause if l != false_lit)
            if not new:
                return None
            out.append(new)
        else:
            out.append(clause)
    return out


def _propagate(clauses, assignment):
    """Unit propagation. Mutates `assignment`; returns clauses or None."""
    while True:
        if any(len(c) == 0 for c in clauses):
            return None
        unit = next((c[0] for c in clauses if len(c) == 1), None)
        if unit is None:
            return clauses
        assignment[abs(unit)] = unit > 0
        clauses = _assign(clauses, unit)
        if clauses is None:
            return None


def _pure_literals(clauses):
    """Literals whose variable occurs with only one polarity."""
    pos, neg = set(), set()
    for clause in clauses:
        for lit in clause:
            (pos if lit > 0 else neg).add(abs(lit))
    return [v for v in pos - neg] + [-v for v in neg - pos]


def _choose(clauses):
    """Branch variable: the one occurring in the most clauses."""
    counts = {}
    for clause in clauses:
        for lit in clause:
            counts[abs(lit)] = counts.get(abs(lit), 0) + 1
    return max(counts, key=lambda v: counts[v])


def _solve(clauses, assignment):
    clauses = _propagate(clauses, assignment)
    if clauses is None:
        return None
    if not clauses:
        return assignment

    pures = _pure_literals(clauses)
    if pures:
        for lit in pures:
            assignment[abs(lit)] = lit > 0
            clauses = _assign(clauses, lit)
            if clauses is None:
                return None
            if not clauses:
                return assignment
        clauses = _propagate(clauses, assignment)
        if clauses is None:
            return None
        if not clauses:
            return assignment

    var = _choose(clauses)
    for lit in (var, -var):
        branch = dict(assignment)
        branch[var] = lit > 0
        reduced = _assign(clauses, lit)
        if reduced is None:
            continue
        found = _solve(reduced, branch)
        if found is not None:
            return found
    return None


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------

def solve(clauses, assignment=None):
    """Return a satisfying model (dict var -> bool) or None."""
    return _solve([tuple(c) for c in clauses], dict(assignment or {}))


def count_solutions(clauses, n_vars, limit=None):
    """Count satisfying assignments over variables 1..n_vars.

    With `limit`, stop as soon as that many have been found (useful to
    answer "is the solution unique?" with limit=2).
    """
    clauses = [tuple(c) for c in clauses]
    count = 0

    def rec(clauses, assignment):
        nonlocal count
        if limit is not None and count >= limit:
            return
        clauses = _propagate(clauses, assignment)
        if clauses is None:
            return
        if not clauses:
            # every unassigned variable is free
            count += 2 ** (n_vars - len(assignment))
            if limit is not None:
                count = min(count, limit)
            return
        var = _choose(clauses)
        for lit in (var, -var):
            branch = dict(assignment)
            branch[var] = lit > 0
            reduced = _assign(clauses, lit)
            if reduced is not None:
                rec(reduced, branch)
            if limit is not None and count >= limit:
                return

    rec(clauses, {})
    return count


def parse_dimacs(text):
    """Parse DIMACS CNF text into a clause list.

    Comment lines start with 'c', the header with 'p'.  Clauses are
    terminated by 0 and may span lines.
    """
    clauses, current = [], []
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "cp":
            continue
        for token in line.split():
            lit = int(token)
            if lit == 0:
                clauses.append(tuple(current))
                current = []
            else:
                current.append(lit)
    if current:
        raise ValueError("unterminated clause (missing final 0)")
    return clauses


def format_model(model):
    """DIMACS-style answer line: v 1 -2 3 0 (sorted by variable)."""
    lits = [str(v if model[v] else -v) for v in sorted(model)]
    return "v " + " ".join(lits) + " 0"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = {a for a in argv[1:] if a.startswith("--")}
    if len(args) != 1:
        print("usage: python3 sat.py FILE.cnf [--count N_VARS]", file=sys.stderr)
        return 2
    with open(args[0], encoding="utf-8") as f:
        clauses = parse_dimacs(f.read())

    if "--count" in flags:
        n_vars = max((abs(l) for c in clauses for l in c), default=0)
        print(count_solutions(clauses, n_vars))
        return 0

    model = solve(clauses)
    if model is None:
        print("s UNSATISFIABLE")
        return 1
    print("s SATISFIABLE")
    print(format_model(model))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
