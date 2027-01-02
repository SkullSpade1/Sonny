"""072 -- Lyapunov exponents (copied verbatim from experiments/072-lyapunov/main.py).

071 found that every integrator, however accurate, loses the Pythagorean
three-body problem at some finite time, and that a tolerance 1000x tighter
buys only a few more time units.  That is the signature of exponential
divergence: an error e grows like e * exp(lambda t), so the time until it
reaches a fixed size grows only like log(1/e) / lambda.

This experiment measures lambda directly, two independent ways:

  * Tangent (variational) equations.  Alongside the orbit (q, v), integrate
    a tangent vector (dq, dv) with dq' = dv, dv' = J(q) dq, where J is the
    analytic Jacobian of the acceleration.  Renormalise it every dt
    (Benettin et al. 1980) and add up the logs of the growth.
  * A shadow orbit.  Integrate a second orbit started 1e-8 away, pull it
    back to 1e-8 every dt, and add up the logs the same way.  This needs no
    Jacobian, so it checks the Jacobian code as well as the idea.

Both run inside one Dormand-Prince driver whose step-size control looks at
the base orbit only, so the base orbit is the one 071's dopri5 would compute.

Then it checks the measurement on systems whose answer is known (an
oscillator: lambda = 0 exactly; a saddle, q'' = q: lambda = 1 exactly;
Kepler: growth linear in t, so lambda(t) ~ log(t)/t -> 0; the figure-eight:
linearly stable), and finally uses the Pythagorean problem's measured
growth curve G(t) to predict 071-style agreement horizons at every
tolerance, and compares the prediction with the horizons actually seen.

threebody.py, adaptive.py and integrators.py are verbatim copies of 071's,
070's and 069's main.py.
"""
import math
import sys as _sys

from adaptive import dp_step
from threebody import (FIG8_PERIOD, figure_eight,
                       pythagorean, reference_grid)

# ---------------------------------------------------------------------------
# Systems: accel(q) and its Jacobian-vector product jvp(q, dq)

class Oscillator:
    """q'' = -q.  The flow is a rotation of each (q_i, v_i) plane, so a
    tangent vector keeps its length exactly: lambda = 0, with no transient."""
    dim = 1

    @staticmethod
    def accel(q):
        return tuple(-x for x in q)

    @staticmethod
    def jvp(q, dq):
        return tuple(-x for x in dq)

class Saddle:
    """q'' = q.  The origin is a hyperbolic fixed point with eigenvalues
    +1 and -1, so the largest Lyapunov exponent there is exactly 1."""
    dim = 1

    @staticmethod
    def accel(q):
        return tuple(q)

    @staticmethod
    def jvp(q, dq):
        return tuple(dq)

class Kepler:
    """q'' = -q / |q|^3 (mu = 1).  Integrable: a tangent vector grows
    linearly, because the orbital period depends on the energy."""
    dim = 2

    @staticmethod
    def accel(q):
        r = math.hypot(q[0], q[1])
        s = -1.0 / (r * r * r)
        return (q[0] * s, q[1] * s)

    @staticmethod
    def jvp(q, dq):
        r = math.hypot(q[0], q[1])
        r3 = r * r * r
        qd = q[0] * dq[0] + q[1] * dq[1]
        c = 3.0 * qd / (r3 * r * r)
        return (-dq[0] / r3 + c * q[0], -dq[1] / r3 + c * q[1])

    @staticmethod
    def initial(e):
        return (1.0 - e, 0.0), (0.0, math.sqrt((1.0 + e) / (1.0 - e)))

class Planar:
    """071's NBody with the Jacobian-vector product of its acceleration.

    For a pair with d = r_j - r_i and r = |d|, body i feels m_j d / r^3, and
    the derivative of that along a change dd = dr_j - dr_i is
    m_j (dd / r^3 - 3 (d . dd) d / r^5).
    """

    def __init__(self, nbody):
        self.nb = nbody
        self.m = nbody.m
        self.n = nbody.n
        self.dim = 2 * nbody.n

    def accel(self, q):
        return self.nb.accel(q)

    def jvp(self, q, dq):
        n, m = self.n, self.m
        a = [0.0] * (2 * n)
        for i in range(n):
            for j in range(i + 1, n):
                dx = q[2 * j] - q[2 * i]
                dy = q[2 * j + 1] - q[2 * i + 1]
                ex = dq[2 * j] - dq[2 * i]
                ey = dq[2 * j + 1] - dq[2 * i + 1]
                r2 = dx * dx + dy * dy
                inv3 = 1.0 / (r2 * math.sqrt(r2))
                c = 3.0 * (dx * ex + dy * ey) * inv3 / r2
                gx = ex * inv3 - c * dx
                gy = ey * inv3 - c * dy
                a[2 * i] += m[j] * gx
                a[2 * i + 1] += m[j] * gy
                a[2 * j] -= m[i] * gx
                a[2 * j + 1] -= m[i] * gy
        return tuple(a)

def jvp_fd(system, q, dq, eps=1e-6):
    """Central finite difference of accel along dq, to check jvp."""
    qp = tuple(x + eps * d for x, d in zip(q, dq))
    qm = tuple(x - eps * d for x, d in zip(q, dq))
    return tuple((a - b) / (2 * eps)
                 for a, b in zip(system.accel(qp), system.accel(qm)))

# ---------------------------------------------------------------------------
# The driver: Dormand-Prince on an augmented state, step control on the base
# orbit only, with a renormalisation hook at every multiple of dt.

def renormalised_flow(force, Q, V, base, t_end, dt, renorm, rtol, atol=None,
                      observe=None):
    """Integrate q' = v, v' = force(q) for the augmented state (Q, V).

    The first `base` entries of Q and of V are the orbit; error control
    looks at them only.  At every multiple of dt, renorm(t, Q, V) returns
    the new (Q, V).  Steps are clipped to land on those times.  Returns
    (Q, V, accepted steps, force calls).
    """
    if atol is None:
        atol = rtol * 1e-2
    d = len(Q)
    y = tuple(Q) + tuple(V)
    idx = tuple(range(base)) + tuple(range(d, d + base))
    t = 0.0
    h = 1e-3
    k1 = None
    acc = calls = 0
    k = 1
    while t < t_end - 1e-12:
        mark = min(k * dt, t_end)
        h_try = min(h, mark - t)
        y5, y4, k7 = dp_step(force, y, h_try, k1)
        calls += 6 if k1 is not None else 7
        err = max(abs(y5[i] - y4[i]) / (atol + rtol * max(abs(y[i]), abs(y5[i])))
                  for i in idx)
        if err <= 1.0:
            t = t + h_try if mark - t - h_try > 1e-12 else mark
            y = y5
            k1 = k7
            acc += 1
            if observe:
                observe(t, y[:base], y[d:d + base])
            if t >= mark:
                Qn, Vn = renorm(t, y[:d], y[d:])
                y = tuple(Qn) + tuple(Vn)
                k1 = None  # the stored stage belongs to the old tangent part
                k += 1
            factor = min(5.0, max(0.2, 0.9 * (err if err > 0 else 1e-10) ** -0.2))
            # a step clipped to hit a mark says little about the next one
            h = max(h, h_try * factor) if h_try < h else h_try * factor
        else:
            h = h_try * max(0.2, 0.9 * err ** -0.2)
    return y[:d], y[d:], acc, calls

def tangent_lyapunov(system, q, v, t_end, dt=0.1, rtol=1e-10, dq=None, dv=None,
                     observe=None):
    """Largest Lyapunov exponent from the variational equations.

    Returns a list of (t, G) with G(t) the summed log growth of a unit
    tangent vector; the finite-time exponent is G / t.
    """
    n = len(q)
    if dq is None:
        # a fixed, generic direction: no symmetry of the problems here picks it
        dq = tuple(math.sin(1.0 + 0.7 * i) for i in range(n))
        dv = tuple(math.cos(2.0 + 1.3 * i) for i in range(n))
    s = math.sqrt(sum(x * x for x in dq + dv))
    dq = tuple(x / s for x in dq)
    dv = tuple(x / s for x in dv)

    def force(Q):
        qb, dqb = Q[:n], Q[n:]
        return tuple(system.accel(qb)) + tuple(system.jvp(qb, dqb))

    curve = [(0.0, 0.0)]
    total = [0.0]

    def renorm(t, Q, V):
        g = math.sqrt(sum(x * x for x in Q[n:]) + sum(x * x for x in V[n:]))
        total[0] += math.log(g)
        curve.append((t, total[0]))
        return (Q[:n] + tuple(x / g for x in Q[n:]),
                V[:n] + tuple(x / g for x in V[n:]))

    renormalised_flow(force, tuple(q) + dq, tuple(v) + dv, n, t_end, dt,
                      renorm, rtol, observe=observe)
    return curve

def shadow_lyapunov(system, q, v, t_end, dt=0.1, rtol=1e-10, d0=1e-8):
    """The same quantity from a second orbit kept d0 away from the first.

    Uses accel only.  The second orbit is integrated in the same steps as
    the first (one augmented system), so the step-size control adds no
    difference of its own between the two.
    """
    n = len(q)
    dq = tuple(math.sin(1.0 + 0.7 * i) for i in range(n))
    dv = tuple(math.cos(2.0 + 1.3 * i) for i in range(n))
    s = math.sqrt(sum(x * x for x in dq + dv)) / d0
    q2 = tuple(a + x / s for a, x in zip(q, dq))
    v2 = tuple(a + x / s for a, x in zip(v, dv))

    def force(Q):
        return tuple(system.accel(Q[:n])) + tuple(system.accel(Q[n:]))

    curve = [(0.0, 0.0)]
    total = [0.0]

    def renorm(t, Q, V):
        eq = [b - a for a, b in zip(Q[:n], Q[n:])]
        ev = [b - a for a, b in zip(V[:n], V[n:])]
        g = math.sqrt(sum(x * x for x in eq + ev)) / d0
        total[0] += math.log(g)
        curve.append((t, total[0]))
        return (Q[:n] + tuple(a + x / g for a, x in zip(Q[:n], eq)),
                V[:n] + tuple(a + x / g for a, x in zip(V[:n], ev)))

    renormalised_flow(force, tuple(q) + q2, tuple(v) + v2, n, t_end, dt,
                      renorm, rtol)
    return curve

def growth_at(curve, t):
    """G(t) by linear interpolation of a growth curve."""
    for (ta, ga), (tb, gb) in zip(curve, curve[1:]):
        if ta <= t <= tb:
            return ga + (gb - ga) * (t - ta) / (tb - ta) if tb > ta else gb
    return curve[-1][1]

def fit_line(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return my - b * mx, b



def correlation(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    return sxy / math.sqrt(sxx * syy)


# ---------------------------------------------------------------------------
# The referee: 071-style agreement horizons at many tolerances


def error_curve(grid, ref):
    """(t, max position difference) along two runs on the same time grid."""
    return [(t, max(abs(a - b) for a, b in zip(qa, qb)))
            for (t, qa, _), (_, qb, _) in zip(grid, ref)]


def template_horizon(errors, rtol_template, rtol, tol=1e-2):
    """Where a run at rtol would first leave tol, if its error were the
    template run's error scaled by rtol / rtol_template."""
    s = rtol / rtol_template
    return next((t for t, e in errors if e * s > tol), None)


# ---------------------------------------------------------------------------
# Demo


def main(long=False):
    print('known answers (tangent method, dt = 0.1):')
    curve = tangent_lyapunov(Oscillator, (1.0,), (0.0,), 100.0)
    print(f'  oscillator, t = 100: G = {curve[-1][1]:+.1e}   '
          f'(exactly 0: the flow is a rotation)')
    curve = tangent_lyapunov(Saddle, (0.0,), (0.0,), 20.0)
    lam = (growth_at(curve, 20) - growth_at(curve, 10)) / 10
    print(f'  saddle at its fixed point: (G(20) - G(10)) / 10 = {lam:.9f}   '
          f'(exactly 1)')
    q, v = Kepler.initial(0.5)
    curve = tangent_lyapunov(Kepler, q, v, 200 * math.pi)
    g10 = growth_at(curve, 20 * math.pi)
    g100 = growth_at(curve, 200 * math.pi)
    print(f'  Kepler e = 0.5: growth x{math.exp(g10):.1f} after 10 orbits, '
          f'x{math.exp(g100):.1f} after 100: ratio {math.exp(g100 - g10):.2f} '
          f'(linear growth gives 10)')

    print()
    print('figure-eight (linearly stable):')
    system, q0, v0 = figure_eight()
    P = Planar(system)
    T = FIG8_PERIOD
    curve = tangent_lyapunov(P, q0, v0, 50 * T, dt=T / 20)
    for k in (5, 10, 25, 50):
        g = growth_at(curve, k * T)
        print(f'  {k:>3} periods: growth x{math.exp(g):7.1f}, G/t = {g / (k * T):.4f}')
    print('  (growth linear in t, as for Kepler, so G/t -> 0 like log(t)/t)')

    print()
    print('Pythagorean problem: growth G(t) of a tangent vector, and of a shadow')
    print('orbit started d0 away (both renormalised every 0.1)')
    system, q0, v0 = pythagorean()
    P = Planar(system)
    t_end = 50.0
    tan = tangent_lyapunov(P, q0, v0, t_end, rtol=1e-12)
    shadows = {d0: shadow_lyapunov(P, q0, v0, t_end, rtol=1e-12, d0=d0)
               for d0 in (1e-2, 1e-4, 1e-6, 1e-8, 1e-10)}
    times = (5, 10, 15, 20, 25, 30, 35, 40, 45, 50)
    print(f'  {"t":>16}' + ''.join(f'{t:>7}' for t in times))
    print(f'  {"tangent":>16}' + ''.join(f'{growth_at(tan, t):>7.2f}' for t in times))
    for d0, c in shadows.items():
        print(f'  {"shadow d0=%.0e" % d0:>16}'
              + ''.join(f'{growth_at(c, t):>7.2f}' for t in times))
    _, lam = fit_line([t for t, _ in tan if 5 <= t <= 50],
                      [g for t, g in tan if 5 <= t <= 50])
    print(f'  least-squares slope of the tangent G over [5, 50]: lambda = {lam:.3f} '
          f'(e-folding time {1 / lam:.1f})')
    if long:
        print('  the same with the first coordinate of the start nudged by '
              '1e-15 (G at t = 50):')
        for eps in (1e-15, -1e-15, 2e-15):
            qn = (q0[0] + eps,) + q0[1:]
            a = growth_at(tangent_lyapunov(P, qn, v0, t_end, rtol=1e-12), 50)
            b = growth_at(shadow_lyapunov(P, qn, v0, t_end, rtol=1e-12, d0=1e-6), 50)
            c = growth_at(shadow_lyapunov(P, qn, v0, t_end, rtol=1e-12, d0=1e-8), 50)
            print(f'    nudge {eps:+.0e}: tangent {a:.2f}, shadow 1e-6 {b:.2f}, '
                  f'shadow 1e-8 {c:.2f}')

    print()
    print('referee: plain dopri5 at each rtol against a 1e-13 reference')
    ref = reference_grid(system, q0, v0, t_end, 1e-13, 0.1)
    rtols = (1e-4, 1e-5, 1e-6, 1e-7, 1e-8, 1e-9, 1e-10, 1e-11)
    errors = {r: error_curve(reference_grid(system, q0, v0, t_end, r, 0.1), ref)
              for r in rtols}
    print('  1. at a fixed time the error is proportional to rtol: '
          'log(error / rtol) by time')
    print(f'  {"rtol":>16}' + ''.join(f'{t:>7}' for t in times))
    for r in (1e-7, 1e-9, 1e-11):
        row = []
        for t in times:
            e = errors[r][round(t / 0.1)][1]
            row.append(f'{math.log(e / r):>7.1f}' if e < 1e-2 else f'{"-":>7}')
        print(f'  {"%.0e" % r:>16}' + ''.join(row))
    print(f'  {"G(t)":>16}' + ''.join(f'{growth_at(tan, t):>7.1f}' for t in times))
    xs = [growth_at(tan, t) for t, e in errors[1e-11] if t >= 5]
    ys = [math.log(e) for t, e in errors[1e-11] if t >= 5]
    _, slope = fit_line(xs, ys)
    print(f'  2. log(error) of the 1e-11 run against G(t), t >= 5: slope {slope:.2f} '
          f'(1 if the tangent growth is the whole story), correlation '
          f'{correlation(xs, ys):.3f}')
    print('  3. so the 1e-11 error curve, scaled by rtol, predicts every other '
          'run\'s horizon (threshold 1e-2):')
    print(f'  {"rtol":>7} {"observed":>9} {"predicted":>10}')
    for r in rtols[:-1]:
        ob = next((t for t, e in errors[r] if e > 1e-2), None)
        pr = template_horizon(errors[1e-11], 1e-11, r)
        print(f'  {r:>7.0e} {ob if ob is None else round(ob, 1):>9} '
              f'{pr if pr is None else round(pr, 1):>10}')
    print(f'  071\'s "references at 1e-10 and 1e-13 agree to 1e-3 until 44.7": '
          f'predicted {template_horizon(errors[1e-11], 1e-11, 1e-10, 1e-3):.1f}')


if __name__ == '__main__':
    main(long='--long' in _sys.argv)
