"""074 -- A Taylor-series three-body reference (copied verbatim from experiments/074-taylor/main.py).

071 had to trust its Pythagorean reference only as far as two
double-precision runs agreed (t = 44.7), and 072 predicted that the best of
them (Dormand-Prince at rtol 1e-13) is off by ~1e-6 by t = 45 and much more
later.  073 then needed, for shadowing, an orbit computed with far more
accuracy than any double can give.  This experiment builds that orbit.

The method is the Taylor series method (as in Jorba & Zou 2005, and the
N-body codes that use it): at each step, compute the Taylor coefficients of
the solution to order p by recurrences, in Decimal arithmetic at a chosen
precision, then sum the series.  For the planar N-body problem only a few
series operations are needed per pair i < j:

    dx = x_j - x_i,  dy = y_j - y_i          (subtraction)
    s  = dx^2 + dy^2                         (Cauchy products)
    w  = s^(-3/2)                            (power recurrence)
    a_i += m_j dx w,  a_j -= m_i dx w        (Cauchy products)

and then x_{k+1} = v_k / (k+1), v_{k+1} = a_k / (k+1).  The step size comes
from the size of the last two coefficients, aiming at a per-step error
below 10^-tol_digits.  Positions between steps are read off the same
polynomial, so the output lands exactly on any grid.

Nothing here is trusted on its own: it is checked against two-body orbits
(exact from Kepler's equation, solved in Decimal), against itself at two
precisions and by running backwards, and against energy and angular
momentum.  Then it grades 071's and 072's double-precision claims.
"""
import math
import sys as _sys
from decimal import Decimal, getcontext, localcontext

from threebody import escaper, pyth_run, pythagorean, reference_grid

# ---------------------------------------------------------------------------
# Series helpers (lists of Decimals: coefficients of t^0, t^1, ...)


def cauchy(a, b, k):
    """Coefficient k of the product of series a and b."""
    return sum(a[j] * b[k - j] for j in range(k + 1))


def power_coeff(s, f, k, alpha):
    """Coefficient k (k >= 1) of f = s^alpha, from f_0..f_{k-1}:
    k s_0 f_k = sum_{j<k} (alpha (k - j) - j) s_{k-j} f_j."""
    tot = sum((alpha * (k - j) - j) * s[k - j] * f[j] for j in range(k))
    return tot / (k * s[0])


# ---------------------------------------------------------------------------
# The Taylor integrator


class Taylor:
    """Planar N-body (G = 1) by the Taylor series method in Decimal.

    masses: numbers (converted with Decimal(str(m))).
    prec: Decimal digits; order: series order p; tol_digits: per-step error
    target 10^-tol_digits (relative to the size of the state).
    """

    def __init__(self, masses, prec=50, order=40, tol_digits=None):
        self.m = [Decimal(str(x)) for x in masses]
        self.n = len(masses)
        self.prec = prec
        self.order = order
        self.tol_digits = tol_digits if tol_digits is not None else prec - 8
        self.steps = 0

    def coefficients(self, q, v):
        """Taylor coefficients X[c][k], V[c][k] for every coordinate c."""
        n, p, m = self.n, self.order, self.m
        d = 2 * n
        X = [[qc] for qc in q]
        V = [[vc] for vc in v]
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        DX = {pr: [] for pr in pairs}
        DY = {pr: [] for pr in pairs}
        S = {pr: [] for pr in pairs}
        W = {pr: [] for pr in pairs}
        three_halves = Decimal(-3) / 2
        for k in range(p):
            a = [Decimal(0)] * d
            for pr in pairs:
                i, j = pr
                dx, dy, s, w = DX[pr], DY[pr], S[pr], W[pr]
                dx.append(X[2 * j][k] - X[2 * i][k])
                dy.append(X[2 * j + 1][k] - X[2 * i + 1][k])
                s.append(cauchy(dx, dx, k) + cauchy(dy, dy, k))
                if k == 0:
                    w.append(1 / (s[0] * s[0].sqrt()))
                else:
                    w.append(power_coeff(s, w, k, three_halves))
                fx = cauchy(dx, w, k)
                fy = cauchy(dy, w, k)
                a[2 * i] += m[j] * fx
                a[2 * i + 1] += m[j] * fy
                a[2 * j] -= m[i] * fx
                a[2 * j + 1] -= m[i] * fy
            for c in range(d):
                X[c].append(V[c][k] / (k + 1))
                V[c].append(a[c] / (k + 1))
        return X, V

    def step_size(self, X, V):
        """Jorba-Zou style: h = min over the last two orders of
        (eps / |coefficient|)^(1/k), times a safety factor."""
        p = self.order
        eps = Decimal(10) ** (-self.tol_digits)
        size = max(max(abs(x[0]) for x in X), max(abs(v[0]) for v in V), Decimal(1))
        h = None
        for k in (p - 1, p):
            c = max(max(abs(x[k]) for x in X), max(abs(v[k]) for v in V))
            if c > 0:
                hk = (eps * size / c) ** (Decimal(1) / k)
                h = hk if h is None else min(h, hk)
        return h * Decimal('0.9')

    @staticmethod
    def evaluate(series, h):
        """Horner sum of one coordinate's series at h."""
        tot = Decimal(0)
        for c in reversed(series):
            tot = tot * h + c
        return tot

    def run(self, q, v, t_end, dt_out=None, observe=None):
        """Integrate from t = 0 to t_end.  If dt_out is given, returns the
        states on that grid (exact grid times, read off the polynomials);
        observe(t, q, v) is called after every step."""
        with localcontext() as ctx:
            ctx.prec = self.prec
            q = [Decimal(str(x)) if not isinstance(x, Decimal) else +x for x in q]
            v = [Decimal(str(x)) if not isinstance(x, Decimal) else +x for x in v]
            t_end = Decimal(str(t_end))
            t = Decimal(0)
            out = [(t, tuple(q), tuple(v))] if dt_out else None
            dt_out = Decimal(str(dt_out)) if dt_out else None
            k_out = 1
            while t < t_end:
                X, V = self.coefficients(q, v)
                h = min(self.step_size(X, V), t_end - t)
                if dt_out:
                    while k_out * dt_out <= t + h and k_out * dt_out <= t_end:
                        tau = k_out * dt_out - t
                        out.append((k_out * dt_out,
                                    tuple(self.evaluate(x, tau) for x in X),
                                    tuple(self.evaluate(u, tau) for u in V)))
                        k_out += 1
                q = [self.evaluate(x, h) for x in X]
                v = [self.evaluate(u, h) for u in V]
                t += h
                self.steps += 1
                if observe:
                    observe(t, q, v)
            return (tuple(q), tuple(v), out)


# ---------------------------------------------------------------------------
# Conserved quantities in Decimal


def energy(masses, q, v, prec=60):
    with localcontext() as ctx:
        ctx.prec = prec
        return _energy(masses, q, v)


def _energy(masses, q, v):
    m = [Decimal(str(x)) for x in masses]
    n = len(m)
    ke = sum(m[i] * (v[2 * i] ** 2 + v[2 * i + 1] ** 2) for i in range(n)) / 2
    pe = Decimal(0)
    for i in range(n):
        for j in range(i + 1, n):
            r = ((q[2 * j] - q[2 * i]) ** 2 + (q[2 * j + 1] - q[2 * i + 1]) ** 2).sqrt()
            pe += m[i] * m[j] / r
    return ke - pe


def angular_momentum(masses, q, v, prec=60):
    m = [Decimal(str(x)) for x in masses]
    with localcontext() as ctx:
        ctx.prec = prec
        return sum(m[i] * (q[2 * i] * v[2 * i + 1] - q[2 * i + 1] * v[2 * i])
                   for i in range(len(m)))


# ---------------------------------------------------------------------------
# Exact two-body orbits in Decimal (the known answer)


def dec_sin_cos(x):
    """sin and cos by their series, at the current precision, after
    reducing x modulo 2 pi."""
    pi = dec_pi()
    x = x % (2 * pi)
    eps = Decimal(10) ** (-(getcontext().prec + 2))
    s, c = Decimal(0), Decimal(0)
    term = Decimal(1)  # x^k / k!
    k = 0
    while True:
        if k % 4 == 0:
            c += term
        elif k % 4 == 1:
            s += term
        elif k % 4 == 2:
            c -= term
        else:
            s -= term
        k += 1
        term = term * x / k
        if abs(term) < eps and k > 4:
            break
    return s, c


_PI = {}


def dec_pi():
    """pi to the current precision (Machin's formula)."""
    prec = getcontext().prec
    if prec not in _PI:
        with localcontext() as ctx:
            ctx.prec = prec + 10

            def arctan_inv(n):
                x = Decimal(1) / n
                x2 = x * x
                tot, term, k = Decimal(0), x, 0
                while term != 0:
                    tot += term / (2 * k + 1) if k % 2 == 0 else -term / (2 * k + 1)
                    term *= x2
                    k += 1
                    if abs(term) < Decimal(10) ** (-(prec + 12)):
                        break
                return tot
            pi = 4 * (4 * arctan_inv(5) - arctan_inv(239))
        _PI[prec] = +pi
    return _PI[prec]


def kepler_two_body(m1, m2, e, t):
    """Two bodies (masses m1, m2, G = 1), relative orbit with semi-major
    axis 1 and eccentricity e, starting at periapsis on the x axis, centre of
    mass at rest at the origin.  Returns (q, v) at time t, from Kepler's
    equation solved by Newton's method in Decimal."""
    m1, m2, e, t = (Decimal(str(x)) if not isinstance(x, Decimal) else x
                    for x in (m1, m2, e, t))
    M = m1 + m2
    nmean = M.sqrt()  # mean motion for a = 1
    mean = nmean * t
    E = mean if e < Decimal('0.8') else dec_pi()
    tiny = Decimal(10) ** (-(getcontext().prec - 3))
    for _ in range(200):
        s, c = dec_sin_cos(E)
        dE = (E - e * s - mean) / (1 - e * c)
        E -= dE
        if abs(dE) < tiny:
            break
    s, c = dec_sin_cos(E)
    b = (1 - e * e).sqrt()
    rx, ry = c - e, b * s
    Edot = nmean / (1 - e * c)
    ux, uy = -s * Edot, b * c * Edot
    f1, f2 = -m2 / M, m1 / M
    q = (f1 * rx, f1 * ry, f2 * rx, f2 * ry)
    v = (f1 * ux, f1 * uy, f2 * ux, f2 * uy)
    return q, v


def max_gap(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def to_dec(x):
    return tuple(Decimal(str(c)) if not isinstance(c, Decimal) else c for c in x)


def gap_float(a, b):
    """Max coordinate difference between a float state and a Decimal one
    (each float converted exactly)."""
    return max(abs(float(Decimal(x) - y)) if isinstance(x, float)
               else abs(float(x - y)) for x, y in zip(a, b))


def reverse_defect(tay, q, v, t):
    """Run to t, flip the velocities, run back: distance from the start."""
    q1, v1, _ = tay.run(q, v, t)
    q2, v2, _ = tay.run(q1, tuple(-x for x in v1), t)
    with localcontext() as ctx:
        ctx.prec = tay.prec
        return max(max_gap(q2, to_dec(q)), max_gap(tuple(-x for x in v2), to_dec(v)))


def first_exceeding(errors, tol):
    return next((t for t, e in errors if e > tol), None)


# ---------------------------------------------------------------------------
# Demo


def main(long=False):
    print('known answers: two-body orbits (masses 1 and 2) against Kepler\'s '
          'equation, 50 digits, order 40')
    for e in (0.0, 0.6, 0.9):
        with localcontext() as ctx:
            ctx.prec = 50
            q, v = kepler_two_body(1, 2, e, 0)
            tay = Taylor((1, 2), prec=50, order=40)
            qe, ve, _ = tay.run(q, v, 20)
            qx, vx = kepler_two_body(1, 2, e, 20)
            err = max(max_gap(qe, qx), max_gap(ve, vx))
        print(f'  e = {e}: {tay.steps:>5} steps to t = 20, error {float(err):.0e}')

    print()
    print('figure-eight, one period (40 digits, order 32):')
    from threebody import figure_eight, FIG8_PERIOD
    sysf, q0, v0 = figure_eight()
    tay = Taylor(sysf.m, prec=40, order=32)
    q1, v1, _ = tay.run(q0, v0, FIG8_PERIOD)
    E0 = energy(sysf.m, to_dec(q0), to_dec(v0))
    print(f'  {tay.steps} steps; energy change {float(energy(sysf.m, q1, v1) - E0):.0e}, '
          f'angular momentum {float(angular_momentum(sysf.m, q1, v1)):.0e}')
    print(f'  forward one period and back: defect '
          f'{float(reverse_defect(Taylor(sysf.m, prec=40, order=32), q0, v0, FIG8_PERIOD)):.0e}')

    print()
    print('Pythagorean problem to t = 70, at two precisions:')
    system, q0, v0 = pythagorean()
    runs = {}
    import time
    for prec, order in ((40, 32), (60, 48)):
        tay = Taylor(system.m, prec=prec, order=order)
        rmin = [float('inf')]
        first = [None]  # when the escape test first passes, at any step
        drift = [Decimal(0)]
        E0 = energy(system.m, to_dec(q0), to_dec(v0))

        def obs(t, q, v):
            if first[0] is None and escaper(system, [float(x) for x in q],
                                            [float(x) for x in v]) is not None:
                first[0] = float(t)
            drift[0] = max(drift[0], abs(energy(system.m, q, v) - E0))
            r = system.min_distance([float(x) for x in q])
            if r < rmin[0]:
                rmin[0] = r
        t0 = time.time()
        _, _, grid = tay.run(q0, v0, 70, dt_out=0.1, observe=obs)
        runs[prec] = grid
        print(f'  {prec} digits, order {order}: {tay.steps} steps, '
              f'{time.time() - t0:.0f} s, closest approach {rmin[0]:.2e}')
    with localcontext() as ctx:
        ctx.prec = 60
        agree = [(t, max_gap(qa, qb)) for (t, qa, _), (_, qb, _) in zip(runs[40], runs[60])]
    for t in (10, 30, 50, 70):
        print(f'  t = {t}: the two agree to {float(agree[t * 10][1]):.0e}')
    truth = runs[60]
    print(f'  energy drift (60 digits) {float(drift[0]):.0e}')
    _, qf, vf = truth[-1]
    who = escaper(system, [float(x) for x in qf], [float(x) for x in vf])
    print(f'  escape test first fires at t = {first[0]:.2f}; ejected at t = 70: mass '
          f'{system.m[who] if who is not None else None}')

    print()
    print('grading the double-precision references (071, 072) against it:')
    rtols = (1e-10, 1e-11, 1e-13)
    errs = {}
    for r in rtols:
        g = reference_grid(system, q0, v0, 70.0, r, 0.1)
        errs[r] = [(round(t, 1), gap_float(qa, qb)) for (t, qa, _), (_, qb, _) in zip(g, truth)]
    times = (10, 20, 30, 40, 45, 50, 60, 70)
    print(f'  {"rtol":>6}' + ''.join(f'{t:>9}' for t in times))
    for r in rtols:
        print(f'  {r:>6.0e}' + ''.join(f'{errs[r][t * 10][1]:>9.0e}' for t in times))
    print(f'  {"ratio":>6}' + ''.join(
        f'{errs[1e-11][t * 10][1] / errs[1e-13][t * 10][1]:>9.0f}' for t in times)
        + '   (error at 1e-11 / error at 1e-13; 100 if proportional to rtol)')
    for tol in (1e-3, 1e-2):
        print(f'  1e-13 reference first off by {tol:.0e} at t = '
              f'{first_exceeding(errs[1e-13], tol)}; 1e-10 run at t = '
              f'{first_exceeding(errs[1e-10], tol)}')

    print()
    print('071\'s horizons (within 1e-2 of the reference), regraded against the truth:')
    ref_float = [(float(t), tuple(float(x) for x in q), tuple(float(x) for x in v))
                 for t, q, v in truth]
    ref13 = reference_grid(system, q0, v0, 70.0, 1e-13, 0.1)
    runs = [('dopri5', 1e-6), ('dopri5', 1e-9)]
    if long:
        runs += [('logh', 2e-3), ('logh', 6e-4), ('logh', 2e-4)]
    print(f'  {"method":<7} {"setting":>8} {"vs 1e-13 ref":>13} {"vs truth":>9}')
    for method, setting in runs:
        a = pyth_run(system, q0, v0, method, setting, ref13)
        b = pyth_run(system, q0, v0, method, setting, ref_float)
        print(f'  {method:<7} {setting:>8.0e} {str(a["horizon"]):>13} {str(b["horizon"]):>9}')


if __name__ == '__main__':
    main(long='--long' in _sys.argv)
