"""044 -- The simplex method, exactly, with a certificate for every answer.

    max c.x   subject to   A x <= b,   x >= 0

Solved over exact rationals (fractions.Fraction) by a two-phase tableau
simplex with Bland's rule, which rules out cycling on degenerate problems.
Every answer comes with a certificate an independent checker can verify:

    optimal     x, y  with  x >= 0, A x <= b, y >= 0, A^T y >= c,
                            c.x == b.y            (strong duality)
    infeasible  y     with  y >= 0, A^T y >= 0, b.y < 0   (Farkas' lemma)
    unbounded   d     with  d >= 0, A d <= 0, c.d > 0     (an improving ray)

An optimality certificate needs no trust in the solver: primal feasibility
makes x achievable, dual feasibility bounds every feasible point by b.y,
and c.x == b.y means x attains the bound.  A Farkas vector refutes the
constraints outright, and a ray proves the objective has no upper bound.

Internally the LP is kept in standard form  max c.x  s.t.  M x = b, x >= 0
with slacks appended.  Phase I minimises the sum of artificial variables;
phase II optimises the real objective.  The tableau is a full matrix of
Fractions, so there is no floating-point tolerance anywhere.
"""

from fractions import Fraction
from itertools import combinations

OPTIMAL = "optimal"
INFEASIBLE = "infeasible"
UNBOUNDED = "unbounded"


class Result:
    """What solve() returns: a status plus the matching certificate."""

    def __init__(self, status, x=None, value=None, dual=None, farkas=None,
                 ray=None, pivots=0):
        self.status = status
        self.x = x            # primal solution        (optimal)
        self.value = value    # optimal objective      (optimal)
        self.dual = dual      # dual solution y        (optimal)
        self.farkas = farkas  # infeasibility witness  (infeasible)
        self.ray = ray        # improving direction d  (unbounded)
        self.pivots = pivots

    def __repr__(self):
        return "Result(%r, value=%r, pivots=%d)" % (self.status, self.value,
                                                    self.pivots)


def _fracs(vector):
    return [Fraction(v) for v in vector]


def _pivot(T, basis, row, col):
    """Make T[row][col] the unit pivot, updating every other row."""
    p = T[row][col]
    T[row] = [v / p for v in T[row]]
    for i in range(len(T)):
        if i != row and T[i][col] != 0:
            f = T[i][col]
            T[i] = [a - f * b for a, b in zip(T[i], T[row])]
    basis[row] = col


def _reduced(T, basis, cost):
    """r_j = cost_j - sum_i cost[basis_i] * T[i][j]  (the objective row)."""
    r = list(cost)
    for i, row in enumerate(T):
        cb = cost[basis[i]]
        if cb:
            for j in range(len(r)):
                r[j] -= cb * row[j]
    return r


def _iterate(T, basis, cost, allowed, max_pivots):
    """Run simplex from a feasible basis until optimal or unbounded.

    Bland's rule: enter the smallest-index improving column, and among tied
    ratios leave with the smallest-index basic variable.  That is what
    guarantees termination on degenerate (cycling-prone) problems.
    Returns (status, pivots, entering_column_or_None).
    """
    pivots = 0
    while True:
        r = _reduced(T, basis, cost)
        enter = next((j for j in range(len(cost))
                      if j in allowed and r[j] > 0), None)
        if enter is None:
            return OPTIMAL, pivots, None
        best = None
        for i in range(len(T)):
            a = T[i][enter]
            if a > 0:
                key = (T[i][-1] / a, basis[i])
                if best is None or key < best[0]:
                    best = (key, i)
        if best is None:
            return UNBOUNDED, pivots, enter
        _pivot(T, basis, best[1], enter)
        pivots += 1
        if pivots > max_pivots:
            raise RuntimeError("pivot limit exceeded (%d)" % max_pivots)


def _dual(T, basis, cost, n, m):
    """y = c_B B^-1, read off the slack columns.

    T = B^-1 (D M) with M = [A | I] and D the row-flip signs, so
    T[:, n+i] = sign_i * (B^-1)_i.  Then
    y_i = c_B B^-1 e_i = sign_i * sum_k c_B[k] T[k][n+i],
    and mapping back through D (y_orig = D y) cancels the sign:
    y_orig_i = sum_k c_B[k] T[k][n+i].
    """
    y = [Fraction(0)] * m
    for k in range(len(T)):
        cb = cost[basis[k]]
        if cb:
            for i in range(m):
                y[i] += cb * T[k][n + i]
    return y


def solve(A, b, c, max_pivots=100000):
    """Solve  max c.x  s.t.  A x <= b, x >= 0  exactly, with a certificate."""
    A = [_fracs(row) for row in A]
    b = _fracs(b)
    c = _fracs(c)
    m, n = len(A), len(c)
    if len(b) != m:
        raise ValueError("A and b disagree on the number of constraints")
    for row in A:
        if len(row) != n:
            raise ValueError("A must have one column per entry of c")

    # Standard form A x + s = b, s >= 0; flip rows so the right side is >= 0.
    signs = [Fraction(1)] * m
    T = []
    for i in range(m):
        row = A[i] + [Fraction(1 if j == i else 0) for j in range(m)]
        rhs = b[i]
        if rhs < 0:
            row = [-v for v in row]
            rhs = -rhs
            signs[i] = Fraction(-1)
        T.append(row + [rhs])

    ncols = n + m          # structural variables + slacks
    art = [ncols + i for i in range(m)]
    pivots = 0

    if m:
        for i in range(m):
            T[i] = T[i][:-1] + [Fraction(1 if j == i else 0)
                                for j in range(m)] + [T[i][-1]]
        basis = art[:]

        # Phase I: maximise minus the sum of artificials (a bounded problem).
        cost1 = [Fraction(0)] * (ncols + m)
        for j in art:
            cost1[j] = Fraction(-1)
        status, piv, _ = _iterate(T, basis, cost1, set(range(ncols)),
                                 max_pivots)
        if status != OPTIMAL:  # -sum a <= 0 is bounded above
            raise AssertionError("phase I cannot be unbounded")
        pivots += piv
        leftover = sum(T[i][-1] for i in range(m) if basis[i] >= ncols)
        if leftover > 0:
            # In the flipped system, y = c_B B^-1 has b.y == -sum a < 0 and
            # M^T y >= 0.  _dual maps it back through the row flips, so it is
            # the Farkas vector for the original LP (b.y < 0, A^T y >= 0 and,
            # from the slack block, y >= 0).
            return Result(INFEASIBLE, farkas=_dual(T, basis, cost1, n, m),
                          pivots=pivots)

        # Drive basic artificials out, then delete their columns: left in,
        # they could grow back to positive values during phase II and the
        # extracted x would no longer solve the system.
        rows, kept_basis = [], []
        for i in range(m):
            if basis[i] >= ncols:
                col = next((j for j in range(ncols) if T[i][j] != 0), None)
                if col is None:
                    continue  # redundant row: 0 = 0
                _pivot(T, basis, i, col)
            rows.append(T[i])
            kept_basis.append(basis[i])
        T = [[row[j] for j in range(ncols)] + [row[-1]] for row in rows]
        basis = kept_basis
    else:
        basis = []

    # Phase II: the real objective.
    cost2 = c + [Fraction(0)] * m
    status, piv, enter = _iterate(T, basis, cost2, set(range(ncols)),
                                  max_pivots)
    pivots += piv

    if status == UNBOUNDED:
        d = [Fraction(0)] * ncols
        d[enter] = Fraction(1)
        for i in range(len(basis)):
            d[basis[i]] = -T[i][enter]
        return Result(UNBOUNDED, ray=d[:n], pivots=pivots)

    x = [Fraction(0)] * n
    for i, j in enumerate(basis):
        if j < n:
            x[j] = T[i][-1]
    y = _dual(T, basis, cost2, n, m)
    value = sum(c[j] * x[j] for j in range(n))
    return Result(OPTIMAL, x=x, value=value, dual=y, pivots=pivots)


# ---------------------------------------------------------------------------
# Independent checkers: they only see the certificate, never the solver state.
# Each returns a list of problems; an empty list means the certificate holds.


def check_optimal(A, b, c, x, y, value=None):
    """Verify an optimality certificate for  max c.x, A x <= b, x >= 0."""
    A = [_fracs(row) for row in A]
    b, c, x, y = _fracs(b), _fracs(c), _fracs(x), _fracs(y)
    m, n = len(A), len(c)
    errors = []
    if len(x) != n:
        return ["x has length %d, expected %d" % (len(x), n)]
    if len(y) != m:
        return ["y has length %d, expected %d" % (len(y), m)]
    if any(v < 0 for v in x):
        errors.append("x is not nonnegative")
    if any(v < 0 for v in y):
        errors.append("y is not nonnegative")
    ax = [sum(A[i][j] * x[j] for j in range(n)) for i in range(m)]
    for i in range(m):
        if ax[i] > b[i]:
            errors.append("x violates constraint %d: %s > %s"
                          % (i, ax[i], b[i]))
    aty = [sum(A[i][j] * y[i] for i in range(m)) for j in range(n)]
    for j in range(n):
        if aty[j] < c[j]:
            errors.append("y violates dual constraint %d: %s < %s"
                          % (j, aty[j], c[j]))
    cx = sum(c[j] * x[j] for j in range(n))
    by = sum(b[i] * y[i] for i in range(m))
    if cx != by:
        errors.append("duality gap: c.x = %s != b.y = %s" % (cx, by))
    if value is not None and Fraction(value) != cx:
        errors.append("reported value %s != c.x = %s" % (value, cx))
    return errors


def check_farkas(A, b, y):
    """Verify a proof that  A x <= b, x >= 0  is infeasible."""
    A = [_fracs(row) for row in A]
    b, y = _fracs(b), _fracs(y)
    m, n = len(A), len(A[0]) if A else 0
    errors = []
    if len(y) != m:
        return ["y has length %d, expected %d" % (len(y), m)]
    if any(v < 0 for v in y):
        errors.append("y is not nonnegative")
    aty = [sum(A[i][j] * y[i] for i in range(m)) for j in range(n)]
    if any(v < 0 for v in aty):
        errors.append("A^T y is not nonnegative: %s" % aty)
    by = sum(b[i] * y[i] for i in range(m))
    if by >= 0:
        errors.append("b.y = %s is not negative" % by)
    return errors


def check_ray(A, c, d):
    """Verify a proof that the objective is unbounded above."""
    A = [_fracs(row) for row in A]
    c, d = _fracs(c), _fracs(d)
    m, n = len(A), len(c)
    errors = []
    if len(d) != n:
        return ["d has length %d, expected %d" % (len(d), n)]
    if any(v < 0 for v in d):
        errors.append("d is not nonnegative")
    ad = [sum(A[i][j] * d[j] for j in range(n)) for i in range(m)]
    if any(v > 0 for v in ad):
        errors.append("A d is not <= 0: %s" % ad)
    cd = sum(c[j] * d[j] for j in range(n))
    if cd <= 0:
        errors.append("c.d = %s is not positive" % cd)
    return errors


# ---------------------------------------------------------------------------
# Brute force, for cross-checking on small LPs: enumerate every basis.


def _solve_square(M, rhs):
    """Solve the square system M z = rhs exactly; None if singular."""
    n = len(M)
    aug = [[Fraction(M[i][j]) for j in range(n)] + [Fraction(rhs[i])]
           for i in range(n)]
    for col in range(n):
        pivot = next((i for i in range(col, n) if aug[i][col] != 0), None)
        if pivot is None:
            return None
        aug[col], aug[pivot] = aug[pivot], aug[col]
        p = aug[col][col]
        aug[col] = [v / p for v in aug[col]]
        for i in range(n):
            if i != col and aug[i][col] != 0:
                f = aug[i][col]
                aug[i] = [a - f * bb for a, bb in zip(aug[i], aug[col])]
    return [aug[i][-1] for i in range(n)]


def brute_force(A, b, c):
    """Classify a small LP by enumerating all bases -- exponential by design.

    Returns (status, best_value): 'optimal' with the best basic feasible
    value, 'infeasible' when no basis is feasible, or 'unbounded' when an
    improving ray leaves some basis.
    """
    A = [_fracs(row) for row in A]
    b, c = _fracs(b), _fracs(c)
    m, n = len(A), len(c)
    M = [A[i] + [Fraction(1 if j == i else 0) for j in range(m)]
         for i in range(m)]
    total = n + m
    best = None
    bases = []
    for cols in combinations(range(total), m):
        B = [[M[i][j] for j in cols] for i in range(m)]
        sol = _solve_square(B, b)
        if sol is None or any(v < 0 for v in sol):
            continue
        x = [Fraction(0)] * total
        for j, v in zip(cols, sol):
            x[j] = v
        val = sum(c[j] * x[j] for j in range(n))
        bases.append((val, cols))
        if best is None or val > best:
            best = val
    if not bases:
        return INFEASIBLE, None
    for val, cols in bases:
        B = [[M[i][j] for j in cols] for i in range(m)]
        colset = set(cols)
        for j in range(total):
            if j in colset:
                continue
            w = _solve_square(B, [-M[i][j] for i in range(m)])
            if w is None or any(v < 0 for v in w):
                continue
            gain = (c[j] if j < n else 0) + sum(
                (c[k] if k < n else 0) * w[idx] for idx, k in enumerate(cols))
            if gain > 0:
                return UNBOUNDED, best
    return OPTIMAL, best


def _show(title, res, A, b, c):
    print("== %s ==" % title)
    print("   status:", res.status, " pivots:", res.pivots)
    if res.status == OPTIMAL:
        print("   x =", res.x, " value =", res.value, " y =", res.dual)
        print("   certificate:", check_optimal(A, b, c, res.x, res.dual,
                                               res.value) or "checked")
    elif res.status == INFEASIBLE:
        print("   Farkas y =", res.farkas)
        print("   certificate:", check_farkas(A, b, res.farkas) or "checked")
    else:
        print("   ray d =", res.ray)
        print("   certificate:", check_ray(A, c, res.ray) or "checked")


def main():
    A = [[1, 1], [1, 0], [0, 1]]
    b = [4, 2, 3]
    c = [3, 2]
    _show("max 3x + 2y  s.t.  x + y <= 4, x <= 2, y <= 3", solve(A, b, c),
          A, b, c)

    A = [[1], [-1]]
    b = [-1, 0]
    c = [1]
    _show("x <= -1 and x >= 0: infeasible", solve(A, b, c), A, b, c)

    A = [[1, -1]]
    b = [1]
    c = [1, 1]
    _show("max x1 + x2  s.t.  x1 - x2 <= 1: unbounded", solve(A, b, c),
          A, b, c)


if __name__ == "__main__":
    main()
