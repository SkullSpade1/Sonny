r"""054 -- Craig interpolation from resolution refutations.

Given an unsatisfiable CNF split into two parts A and B, a resolution
refutation of A /\ B is turned into a Craig interpolant I: a formula over
the variables shared by A and B such that

    A |= I        and        I /\ B is unsatisfiable.

The refutation is produced by a DPLL search that logs every derived clause
as a resolution step, so the interpolant is computed over a real proof DAG
(nodes are shared between branches, not duplicated).

Interpolation rule
------------------
For a clause C in the proof let C_A / C_B be the parts of C over A's / B's
variables (a shared literal belongs to both).  The invariant maintained for
every node is

    A |= C_A \/ I(C)          B |= C_B \/ ~I(C)

At the root C is empty, so both C_A and C_B are empty and the invariant is
exactly the Craig property.  Axioms need I = false for A and I = true for B;
working through a resolution step C = C1 (pivot v) (+) C2 (~v) gives

    v local to A :  I = I1 \/ I2
    v local to B :  I = I1 /\ I2
    v shared     :  I = (v /\ I2) \/ (~v /\ I1)

(the shared case cannot be simplified to a pure /\ or \/ -- the invariant
only yields one of the two facts per side, and which one depends on v; the
test file keeps a counterexample where the "obvious" polarity rule fails).
"""

from __future__ import annotations

import itertools

# ---------------------------------------------------------------------------
# Formulas (interpolants).  Nested tuples:
#   ("const", True/False) | ("var", v) | ("not", f) | ("and", f, g) | ("or", f, g)
# ---------------------------------------------------------------------------

TRUE = ("const", True)
FALSE = ("const", False)


def mk_not(f):
    tag = f[0]
    if tag == "const":
        return ("const", not f[1])
    if tag == "not":
        return f[1]
    return ("not", f)


def mk_and(f, g):
    if f == TRUE:
        return g
    if g == TRUE:
        return f
    if f == FALSE or g == FALSE:
        return FALSE
    if f == g:
        return f
    return ("and", f, g)


def mk_or(f, g):
    if f == FALSE:
        return g
    if g == FALSE:
        return f
    if f == TRUE or g == TRUE:
        return TRUE
    if f == g:
        return f
    return ("or", f, g)


def eval_formula(f, assignment):
    """Truth value of `f` under `assignment` (dict var -> bool)."""
    tag = f[0]
    if tag == "const":
        return f[1]
    if tag == "var":
        return assignment[f[1]]
    if tag == "not":
        return not eval_formula(f[1], assignment)
    if tag == "and":
        return eval_formula(f[1], assignment) and eval_formula(f[2], assignment)
    if tag == "or":
        return eval_formula(f[1], assignment) or eval_formula(f[2], assignment)
    raise ValueError(f"bad formula node: {f!r}")


def vars_of_formula(f):
    out = set()
    stack = [f]
    while stack:
        node = stack.pop()
        tag = node[0]
        if tag == "var":
            out.add(node[1])
        elif tag == "not":
            stack.append(node[1])
        elif tag in ("and", "or"):
            stack.append(node[1])
            stack.append(node[2])
    return out


def format_formula(f, top=True):
    tag = f[0]
    if tag == "const":
        return "true" if f[1] else "false"
    if tag == "var":
        return f"x{f[1]}"
    if tag == "not":
        inner = f[1]
        text = format_formula(inner, top=False)
        if inner[0] in ("and", "or"):
            return f"~({text})"
        return f"~{text}"
    op = " & " if tag == "and" else " | "
    text = op.join(format_formula(child, top=False) for child in f[1:])
    if top:
        return text
    return f"({text})"


# ---------------------------------------------------------------------------
# Proof store
# ---------------------------------------------------------------------------

class ProofClause:
    """One clause of a refutation.

    `side` is "A"/"B" for axioms, None for derived clauses.  For a resolvent
    `parents = (pos, neg)` where the pivot occurs positively in `pos` and
    negatively in `neg`.
    """

    __slots__ = ("lits", "parents", "pivot", "side")

    def __init__(self, lits, parents=None, pivot=None, side=None):
        self.lits = frozenset(lits)
        self.parents = parents
        self.pivot = pivot
        self.side = side

    def __repr__(self):
        return (f"ProofClause({sorted(self.lits)}, parents={self.parents}, "
                f"pivot={self.pivot}, side={self.side!r})")


class Proof:
    def __init__(self):
        self.clauses = []

    def axiom(self, lits, side):
        self.clauses.append(ProofClause(lits, side=side))
        return len(self.clauses) - 1

    def resolve(self, pos_id, neg_id, pivot):
        c1 = self.clauses[pos_id]
        c2 = self.clauses[neg_id]
        assert pivot in c1.lits, (pivot, c1)
        assert -pivot in c2.lits, (pivot, c2)
        lits = (c1.lits - {pivot}) | (c2.lits - {-pivot})
        self.clauses.append(ProofClause(lits, (pos_id, neg_id), pivot))
        return len(self.clauses) - 1

    def __len__(self):
        return len(self.clauses)


# ---------------------------------------------------------------------------
# DPLL with proof logging
# ---------------------------------------------------------------------------

class Solver:
    """DPLL over an input CNF that returns either a model or a refutation.

    Every derived clause is a resolution step recorded in `self.proof`, so
    the final empty clause is the root of a resolution DAG whose leaves are
    input clauses.
    """

    def __init__(self, clauses):
        self.proof = Proof()
        self.input_ids = [self.proof.axiom(lits, side) for lits, side in clauses]
        self.nvars = max((abs(l) for lits, _ in clauses for l in lits), default=0)
        self.assignment = {}   # var -> (value, reason clause id or None)
        self.order = {}        # var -> assignment sequence number
        self.trail = []
        self.counter = 0

    # -- assignment bookkeeping -------------------------------------------
    def _assign(self, var, value, reason):
        assert var not in self.assignment
        self.assignment[var] = (value, reason)
        self.order[var] = self.counter
        self.counter += 1
        self.trail.append(var)

    def _undo(self, mark):
        for var in self.trail[mark:]:
            del self.assignment[var]
            del self.order[var]
        del self.trail[mark:]

    def _value(self, lit):
        entry = self.assignment.get(abs(lit))
        if entry is None:
            return None
        return entry[0] == (lit > 0)

    # -- propagation -------------------------------------------------------
    def _propagate(self):
        while True:
            changed = False
            for cid in self.input_ids:
                lits = self.proof.clauses[cid].lits
                unassigned = None
                count = 0
                satisfied = False
                for lit in lits:
                    val = self._value(lit)
                    if val is True:
                        satisfied = True
                        break
                    if val is None:
                        count += 1
                        unassigned = lit
                if satisfied:
                    continue
                if count == 0:
                    return cid
                if count == 1:
                    self._assign(abs(unassigned), unassigned > 0, cid)
                    changed = True
            if not changed:
                return None

    # -- conflict analysis -------------------------------------------------
    def _analyze(self, cid):
        """Resolve propagated literals away until only decisions remain."""
        while True:
            lits = self.proof.clauses[cid].lits
            target = None
            best = -1
            for lit in lits:
                var = abs(lit)
                reason = self.assignment[var][1]
                if reason is not None and self.order[var] > best:
                    target = var
                    best = self.order[var]
            if target is None:
                return cid
            value, reason = self.assignment[target]
            # `reason` contains the propagated literal of `target`; `cid`
            # contains its negation (every literal of cid is false).
            if value:
                cid = self.proof.resolve(reason, cid, target)
            else:
                cid = self.proof.resolve(cid, reason, target)

    # -- search ------------------------------------------------------------
    def _pick(self):
        for var in range(1, self.nvars + 1):
            if var not in self.assignment:
                return var
        return None

    def _prove(self):
        conflict = self._propagate()
        if conflict is not None:
            return self._analyze(conflict)
        var = self._pick()
        if var is None:
            return None
        mark = len(self.trail)
        self._assign(var, True, None)
        left = self._prove()
        if left is None:
            return None
        self._undo(mark)
        self._assign(var, False, None)
        right = self._prove()
        if right is None:
            return None
        self._undo(mark)
        c1 = self.proof.clauses[left]
        c2 = self.proof.clauses[right]
        if -var not in c1.lits:
            return left
        if var not in c2.lits:
            return right
        # left contains -var, right contains +var: resolve on var
        return self.proof.resolve(right, left, var)

    def solve(self):
        """Return ("sat", model) or ("unsat", root_clause_id)."""
        result = self._prove()
        if result is None:
            model = {var: value for var, (value, _) in self.assignment.items()}
            return "sat", model
        return "unsat", result


def refute(clauses):
    """Convenience: (status, payload) for a list of (lits, side) pairs."""
    return Solver(clauses).solve()


# ---------------------------------------------------------------------------
# Refutation checking
# ---------------------------------------------------------------------------

def check_refutation(proof, root, input_clauses):
    """Independently check that `root` is an empty clause derived from inputs.

    `input_clauses` is the list of (lits, side) the refutation claims to use.
    Returns a list of problems (empty means the refutation is valid).
    """
    problems = []
    inputs = {(frozenset(lits), side) for lits, side in input_clauses}
    seen = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        c = proof.clauses[node]
        if c.parents is None:
            if (c.lits, c.side) not in inputs:
                problems.append(f"node {node}: axiom {sorted(c.lits)} not an input clause")
            continue
        pos, neg = c.parents
        cp = proof.clauses[pos]
        cn = proof.clauses[neg]
        pivot = c.pivot
        if pivot not in cp.lits or -pivot not in cn.lits:
            problems.append(f"node {node}: pivot {pivot} not present with the right polarity")
        expected = (cp.lits - {pivot}) | (cn.lits - {-pivot})
        if expected != c.lits:
            problems.append(f"node {node}: clause {sorted(c.lits)} is not the resolvent "
                            f"{sorted(expected)}")
        stack.extend((pos, neg))
    if proof.clauses[root].lits:
        problems.append(f"root {root} is not the empty clause: {sorted(proof.clauses[root].lits)}")
    return problems


# ---------------------------------------------------------------------------
# Interpolation
# ---------------------------------------------------------------------------

def postorder(proof, root):
    """Node ids reachable from `root`, children before parents, each once."""
    order = []
    seen = set()
    stack = [(root, False)]
    while stack:
        node, expanded = stack.pop()
        if expanded:
            order.append(node)
            continue
        if node in seen:
            continue
        seen.add(node)
        stack.append((node, True))
        c = proof.clauses[node]
        if c.parents is not None:
            for parent in c.parents:
                if parent not in seen:
                    stack.append((parent, False))
    return order


def interpolate(proof, root, vars_a, vars_b):
    """McMillan-style interpolant over `proof` for a partition of variables.

    Every clause must be labelled A or B; `vars_a`/`vars_b` are the variable
    sets of the two parts (shared variables are in both).
    """
    memo = {}
    for node in postorder(proof, root):
        c = proof.clauses[node]
        if c.parents is None:
            memo[node] = FALSE if c.side == "A" else TRUE
            continue
        pos, neg = c.parents
        pivot = c.pivot
        i_pos = memo[pos]   # the parent where pivot occurs positively
        i_neg = memo[neg]   # the parent where -pivot occurs
        in_a = pivot in vars_a
        in_b = pivot in vars_b
        if in_a and not in_b:
            memo[node] = mk_or(i_pos, i_neg)
        elif in_b and not in_a:
            memo[node] = mk_and(i_pos, i_neg)
        else:
            # shared: v -> I(neg parent), ~v -> I(pos parent)
            memo[node] = mk_or(mk_and(("var", pivot), i_neg),
                               mk_and(mk_not(("var", pivot)), i_pos))
    return memo[root]


def vars_of_clauses(clauses):
    return {abs(l) for lits, _ in clauses for l in lits}


def shared_vars(clauses):
    a = {abs(l) for lits, side in clauses if side == "A" for l in lits}
    b = {abs(l) for lits, side in clauses if side == "B" for l in lits}
    return a & b


# ---------------------------------------------------------------------------
# Independent verification of an interpolant
# ---------------------------------------------------------------------------

def is_sat(clauses):
    """Plain DPLL, written independently of the proof-logging solver."""
    def simplify(cl, var, value):
        out = []
        for c in cl:
            if (var if value else -var) in c:
                continue
            reduced = tuple(l for l in c if l != (-var if value else var))
            if not reduced:
                return None
            out.append(reduced)
        return out

    def rec(cl):
        cl = [tuple(c) for c in cl]
        if any(len(c) == 0 for c in cl):
            return False
        while True:
            units = [c[0] for c in cl if len(c) == 1]
            if not units:
                break
            for u in units:
                cl = simplify(cl, abs(u), u > 0)
                if cl is None:
                    return False
                if not cl:
                    return True
        if not cl:
            return True
        lit = cl[0][0]
        for value in (True, False):
            sub = simplify(cl, abs(lit), value)
            if sub is not None and rec(sub):
                return True
        return False

    return rec(clauses)


def tseitin(formula, start_var):
    """CNF encoding f <-> formula.  Returns (clauses, f_var, next_var)."""
    clauses = []
    counter = [start_var]

    def fresh():
        counter[0] += 1
        return counter[0]

    def go(f):
        tag = f[0]
        if tag == "const":
            v = fresh()
            clauses.append((v,) if f[1] else (-v,))
            return v
        if tag == "var":
            return f[1]
        if tag == "not":
            a = go(f[1])
            c = fresh()
            clauses.extend([(-c, -a), (c, a)])
            return c
        a = go(f[1])
        b = go(f[2])
        c = fresh()
        if tag == "and":
            clauses.extend([(-c, a), (-c, b), (c, -a, -b)])
        else:  # or
            clauses.extend([(c, -a), (c, -b), (-c, a, b)])
        return c

    root = go(formula)
    return clauses, root, counter[0]


def check_interpolant(formula, clauses):
    """Check vars(I) is shared, A and ~I unsat, B and I unsat.

    Returns a list of problems (empty means `formula` is a Craig interpolant).
    """
    problems = []
    shared = shared_vars(clauses)
    extra = vars_of_formula(formula) - shared
    if extra:
        problems.append(f"interpolant mentions non-shared variables {sorted(extra)}")
    a_clauses = [c for c, side in clauses if side == "A"]
    b_clauses = [c for c, side in clauses if side == "B"]
    nvars = max(vars_of_clauses(clauses), default=0)
    enc, root, _ = tseitin(formula, nvars)
    if is_sat([tuple(c) for c in a_clauses] + enc + [(-root,)]):
        problems.append("A /\\ ~I is satisfiable")
    if is_sat([tuple(c) for c in b_clauses] + enc + [(root,)]):
        problems.append("B /\\ I is satisfiable")
    return problems


# ---------------------------------------------------------------------------
# Semantic oracle: the definition, by exhaustive enumeration
# ---------------------------------------------------------------------------

def projection_check(formula, clauses, nvars):
    """Check the definition directly on every assignment (small instances).

    For every shared assignment that extends to a model of A the interpolant
    must be true; for every one that extends to a model of B it must be
    false.  This is the definition of a Craig interpolant, checked without
    any SAT solver.
    """
    shared = sorted(shared_vars(clauses))
    a_clauses = [tuple(c) for c, side in clauses if side == "A"]
    b_clauses = [tuple(c) for c, side in clauses if side == "B"]

    def satisfied(model, cl):
        return all(any(model[abs(l)] == (l > 0) for l in c) for c in cl)

    proj_a, proj_b = set(), set()
    for bits in itertools.product((False, True), repeat=nvars):
        model = {v: bits[v - 1] for v in range(1, nvars + 1)}
        key = tuple(model[v] for v in shared)
        if satisfied(model, a_clauses):
            proj_a.add(key)
        if satisfied(model, b_clauses):
            proj_b.add(key)
    overlap = proj_a & proj_b
    if overlap:
        raise AssertionError(f"A and B share a model on {sorted(shared)}: {overlap}")
    for key in proj_a:
        if not eval_formula(formula, dict(zip(shared, key))):
            raise AssertionError(f"interpolant false on an A-projection {key}")
    for key in proj_b:
        if eval_formula(formula, dict(zip(shared, key))):
            raise AssertionError(f"interpolant true on a B-projection {key}")


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

def _demo_instance():
    # A: ~p \/ q  (p -> q)      B: p /\ ~q      ->  A /\ B unsat
    clauses = [(( -1, 2), "A"), ((1,), "B"), ((-2,), "B")]
    return clauses


def main():
    clauses = _demo_instance()
    solver = Solver(clauses)
    status, root = solver.solve()
    print("== interpolation ==")
    for c, side in clauses:
        print(f"  [{side}] {_format_clause(c)}")
    assert status == "unsat"
    proof = solver.proof
    print("  refutation:")
    for node in postorder(proof, root):
        c = proof.clauses[node]
        if c.parents is None:
            step = f"axiom [{c.side}]"
        else:
            step = f"resolve on x{c.pivot}"
        print(f"    {_format_clause(sorted(c.lits)):12s} {step}")
    vars_a = {abs(l) for lits, side in clauses if side == "A" for l in lits}
    vars_b = {abs(l) for lits, side in clauses if side == "B" for l in lits}
    formula = interpolate(proof, root, vars_a, vars_b)
    print(f"  interpolant: {format_formula(formula)}")
    print(f"  shared variables: {sorted(vars_a & vars_b)}")
    print(f"  check: {check_interpolant(formula, clauses) or 'valid'}")
    projection_check(formula, clauses, nvars=max(vars_of_clauses(clauses)))


def _format_clause(lits):
    if not lits:
        return "()"
    return "(" + " | ".join(f"x{l}" if l > 0 else f"~x{-l}" for l in sorted(lits, key=abs)) + ")"


if __name__ == "__main__":
    main()
