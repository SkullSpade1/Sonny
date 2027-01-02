"""071 -- Three bodies (copied verbatim from experiments/071-three-body/main.py).

069 and 070 had Kepler's equation as the referee.  The three-body problem
has no closed form, so this experiment has to build its oracle before it can
use it, from three things that do not come from any one integrator:

  * conserved quantities: energy, linear momentum, angular momentum;
  * symmetry: the figure-eight orbit (Chenciner & Montgomery 2000) is a
    *choreography* -- all three bodies chase each other along one curve, a
    third of a period apart -- so x1(t) = x2(t + T/3) = x3(t + 2T/3) can be
    checked against itself, with no reference run at all;
  * convergence: a reference run is trusted only as far as two references
    at very different tolerances agree with each other.

Two problems, with the integrators from 069/070 generalised to N bodies:
the figure-eight (smooth, periodic, linearly stable) and the Pythagorean
problem (Burrau 1913; Szebehely & Peters 1967: masses 3, 4, 5 released at
rest at the corners of a 3-4-5 triangle) -- chaotic, with very close
encounters, ending when one body is ejected.

integrators.py and adaptive.py are verbatim copies of 069's and 070's
main.py; Dormand-Prince comes from adaptive.py unchanged.
"""
import math

from adaptive import Counted, dopri5, dp_step
from integrators import rk4, verlet, yoshida4

# ---------------------------------------------------------------------------
# N-body in the plane: q = (x1, y1, x2, y2, ...), v likewise, G = 1


class NBody:
    def __init__(self, masses):
        self.m = list(masses)
        self.n = len(masses)

    def accel(self, q):
        n, m = self.n, self.m
        a = [0.0] * (2 * n)
        for i in range(n):
            xi, yi = q[2 * i], q[2 * i + 1]
            for j in range(i + 1, n):
                dx = q[2 * j] - xi
                dy = q[2 * j + 1] - yi
                r2 = dx * dx + dy * dy
                inv3 = 1.0 / (r2 * math.sqrt(r2))
                a[2 * i] += m[j] * dx * inv3
                a[2 * i + 1] += m[j] * dy * inv3
                a[2 * j] -= m[i] * dx * inv3
                a[2 * j + 1] -= m[i] * dy * inv3
        return tuple(a)

    def kinetic(self, v):
        return sum(0.5 * self.m[i] * (v[2 * i] ** 2 + v[2 * i + 1] ** 2)
                   for i in range(self.n))

    def potential_u(self, q):
        """U = sum m_i m_j / r_ij  (the potential energy is -U)."""
        u = 0.0
        for i in range(self.n):
            for j in range(i + 1, self.n):
                u += self.m[i] * self.m[j] / math.hypot(q[2 * j] - q[2 * i],
                                                        q[2 * j + 1] - q[2 * i + 1])
        return u

    def energy(self, q, v):
        return self.kinetic(v) - self.potential_u(q)

    def momentum(self, v):
        return (sum(self.m[i] * v[2 * i] for i in range(self.n)),
                sum(self.m[i] * v[2 * i + 1] for i in range(self.n)))

    def angular_momentum(self, q, v):
        return sum(self.m[i] * (q[2 * i] * v[2 * i + 1] - q[2 * i + 1] * v[2 * i])
                   for i in range(self.n))

    def min_distance(self, q):
        return min(math.hypot(q[2 * j] - q[2 * i], q[2 * j + 1] - q[2 * i + 1])
                   for i in range(self.n) for j in range(i + 1, self.n))

    def body(self, q, i):
        return q[2 * i], q[2 * i + 1]


# ---------------------------------------------------------------------------
# The two problems

# Chenciner & Montgomery's figure-eight, with Simo's initial conditions.
FIG8_X1 = (0.97000436, -0.24308753)
FIG8_V3 = (-0.93240737, -0.86473146)
FIG8_PERIOD = 6.32591398


def figure_eight():
    x1 = FIG8_X1
    v3 = FIG8_V3
    v1 = (-v3[0] / 2, -v3[1] / 2)
    q = (x1[0], x1[1], -x1[0], -x1[1], 0.0, 0.0)
    v = (v1[0], v1[1], v1[0], v1[1], v3[0], v3[1])
    return NBody((1.0, 1.0, 1.0)), q, v


def pythagorean():
    """Masses 3, 4, 5 at rest at the corners of a 3-4-5 right triangle, each
    opposite the side of its own length; centre of mass at the origin."""
    sys = NBody((3.0, 4.0, 5.0))
    q = (1.0, 3.0, -2.0, -1.0, 1.0, -1.0)
    return sys, q, (0.0,) * 6


# ---------------------------------------------------------------------------
# Integrators for N bodies (velocity form: q' = v, v' = a(q))


def fixed(method, sys, q, v, h, n, observe=None, every=1):
    step = {'verlet': verlet, 'yoshida4': yoshida4, 'rk4': rk4}[method]
    F = Counted(sys.accel)
    for k in range(n):
        q, v = step(F, q, v, h)
        if observe and (k + 1) % every == 0:
            observe((k + 1) * h, q, v)
    evals = {'verlet': 1, 'yoshida4': 3, 'rk4': 4}[method] * n
    return q, v, evals


def logh_nbody(sys, q, v, t_end, h, observe=None):
    """Logarithmic-Hamiltonian leapfrog (Mikkola-Tanikawa algorithmic
    regularisation) for N bodies: drift with dt = (h/2)/(T(v) - E0), kick
    with dt = h / U(q).  Explicit, symplectic in extended phase space, and
    time-symmetric; close encounters get small physical steps automatically
    because U blows up there."""
    E0 = sys.energy(q, v)
    t = 0.0
    steps = 0
    while t < t_end:
        dt = (h / 2) / (sys.kinetic(v) - E0)
        q = tuple(x + dt * u for x, u in zip(q, v))
        t += dt
        a = sys.accel(q)
        dtk = h / sys.potential_u(q)
        v = tuple(u + dtk * w for u, w in zip(v, a))
        dt = (h / 2) / (sys.kinetic(v) - E0)
        q = tuple(x + dt * u for x, u in zip(q, v))
        t += dt
        steps += 1
        if observe:
            observe(t, q, v)
    return q, v, t, steps


def adaptive_rk(sys, q, v, t_end, rtol, observe=None):
    F = Counted(sys.accel)
    q, v, acc, rej = dopri5(F, q, v, t_end, rtol=rtol, atol=rtol * 1e-2,
                            observe=observe)
    return q, v, F.calls


# ---------------------------------------------------------------------------
# Oracles that need no integrator


def choreography_defect(samples, period):
    """How far a run is from a choreography.

    samples: list of (t, q) on a uniform grid covering at least one period
    and divisible into thirds.  Compares body 1 at t with body 2 at t + T/3
    and body 3 at t + 2T/3, across the first period.
    """
    n = len(samples)
    dt = samples[1][0] - samples[0][0]
    shift = round(period / 3 / dt)
    worst = 0.0
    for k in range(n - 2 * shift):
        _, q0 = samples[k]
        _, q1 = samples[k + shift]
        _, q2 = samples[k + 2 * shift]
        worst = max(worst,
                    math.hypot(q0[0] - q1[2], q0[1] - q1[3]),
                    math.hypot(q0[0] - q2[4], q0[1] - q2[5]))
    return worst


def return_defect(q0, v0, q, v):
    return max(abs(a - b) for a, b in zip(q0 + v0, q + v))


def conservation(sys, q0, v0):
    """A callable that tracks the worst drift of E, P and L from (q0, v0)."""
    E0 = sys.energy(q0, v0)
    P0 = sys.momentum(v0)
    L0 = sys.angular_momentum(q0, v0)
    worst = {'E': 0.0, 'P': 0.0, 'L': 0.0, 'rmin': float('inf')}

    def observe(t, q, v):
        worst['E'] = max(worst['E'], abs(sys.energy(q, v) - E0))
        P = sys.momentum(v)
        worst['P'] = max(worst['P'], abs(P[0] - P0[0]), abs(P[1] - P0[1]))
        worst['L'] = max(worst['L'], abs(sys.angular_momentum(q, v) - L0))
        worst['rmin'] = min(worst['rmin'], sys.min_distance(q))
    return observe, worst


# ---------------------------------------------------------------------------
# References on a time grid, and how far they agree


def reference_grid(sys, q, v, t_end, rtol, dt_grid, observe=None):
    """Dense output the cheap way: integrate grid point to grid point.

    observe is called after every integration step, for extremes that fall
    between grid points; its t counts from the last grid point."""
    out = [(0.0, q, v)]
    t = 0.0
    n = round(t_end / dt_grid)
    for k in range(1, n + 1):
        q, v, _, _ = dopri5(sys.accel, q, v, dt_grid, rtol=rtol, atol=rtol * 1e-2,
                            observe=observe)
        out.append((k * dt_grid, q, v))
    return out


def agreement_horizon(grid_a, grid_b, tol):
    """First grid time at which two runs differ by more than tol in
    position (None if they never do)."""
    for (t, qa, _), (_, qb, _) in zip(grid_a, grid_b):
        if max(abs(x - y) for x, y in zip(qa, qb)) > tol:
            return t
    return None


def escaper(sys, q, v):
    """Which body has been ejected, or None.

    Body i counts as ejected when (a) the other two form a bound pair,
    (b) body i is unbound from that pair's centre of mass (positive two-body
    energy of the relative motion) and moving away, and (c) it is far from
    the pair compared with the pair's own size (more than 10x).  Without (a)
    and (c), a body swinging out of a close triple encounter reads as
    "unbound" for a moment while the three still interact strongly.
    """
    m = sys.m
    for i in range(3):
        j, k = [x for x in range(3) if x != i]
        M = m[j] + m[k]
        sep = math.hypot(q[2 * k] - q[2 * j], q[2 * k + 1] - q[2 * j + 1])
        wx = v[2 * k] - v[2 * j]
        wy = v[2 * k + 1] - v[2 * j + 1]
        pair_e = 0.5 * m[j] * m[k] / M * (wx * wx + wy * wy) - m[j] * m[k] / sep
        cx = (m[j] * q[2 * j] + m[k] * q[2 * k]) / M
        cy = (m[j] * q[2 * j + 1] + m[k] * q[2 * k + 1]) / M
        cvx = (m[j] * v[2 * j] + m[k] * v[2 * k]) / M
        cvy = (m[j] * v[2 * j + 1] + m[k] * v[2 * k + 1]) / M
        rx, ry = q[2 * i] - cx, q[2 * i + 1] - cy
        ux, uy = v[2 * i] - cvx, v[2 * i + 1] - cvy
        mu = m[i] * M / (m[i] + M)
        r = math.hypot(rx, ry)
        e = 0.5 * mu * (ux * ux + uy * uy) - m[i] * M / r
        if pair_e < 0 and e > 0 and rx * ux + ry * uy > 0 and r > 10 * sep:
            return i
    return None


def escape_watch(sys, dt_grid, observe=None):
    """An observer for reference_grid that notes when the escape test first
    passes, at any integration step: it can pass and fail again between two
    grid points.  Returns (observer, [time or None]); calls observe too."""
    first, k, last = [None], [0], [0.0]

    def watch(t, q, v):
        if t <= last[0]:  # t counts from the last grid point
            k[0] += 1
        last[0] = t
        if first[0] is None and escaper(sys, q, v) is not None:
            first[0] = k[0] * dt_grid + t
        if observe:
            observe(t, q, v)
    return watch, first


# ---------------------------------------------------------------------------
# Demo


def main(long=False):
    sys, q0, v0 = figure_eight()
    T = FIG8_PERIOD
    print('figure-eight: E = %.10f, P = (%.1e, %.1e), L = %.1e'
          % ((sys.energy(q0, v0),) + sys.momentum(v0) + (sys.angular_momentum(q0, v0),)))

    print()
    print('the oracle without an integrator: choreography and return after one period')
    for rtol in (1e-8, 1e-11):
        n = 300
        grid = reference_grid(sys, q0, v0, T, rtol, T / n)
        samples = [(t, q) for t, q, _ in grid]
        _, qT, vT = grid[-1]
        print(f'  dopri5 rtol={rtol:.0e}: choreography defect '
              f'{choreography_defect(samples, T):.1e}, return defect '
              f'{return_defect(q0, v0, qT, vT):.1e}')
    print('  (the return defect bottoms out at the 8-digit precision of the '
          'published initial conditions and period)')

    print()
    orbits = 100
    budget = 600  # force evaluations per period
    rtol = None  # the one dopri5 was tuned to
    print(f'figure-eight, {orbits} periods, ~{budget} force evaluations per period:')
    print(f'  {"method":<9} {"evals/T":>8} {"max|dE|":>9} {"max|dL|":>9} '
          f'{"max|dP|":>9} {"choreo @end":>12} {"return @end":>12}')
    for method in ('verlet', 'yoshida4', 'rk4', 'dopri5', 'logh'):
        r = fig8_run(method, orbits, budget)
        rtol = r.get('rtol', rtol)
        print(f'  {method:<9} {r["evals"]:>8.0f} {r["E"]:>9.1e} {r["L"]:>9.1e} '
              f'{r["P"]:>9.1e} {r["choreo"]:>12.1e} {r["return"]:>12.1e}')
    print('  (choreography defect over the last period; logh lands on its own '
          'time grid, so only its return is scored; dopri5 rtol tuned to the '
          f'budget: {rtol:.1e})')

    print()
    print('Pythagorean problem (masses 3, 4, 5 at rest), to t = 70:')
    sys, q0, v0 = pythagorean()
    print(f'  E = {sys.energy(q0, v0):.6f}')
    obs, worst = conservation(sys, q0, v0)  # of the 1e-13 run, at every step
    watch, t_esc = escape_watch(sys, 0.1, obs)
    grids = {1e-10: reference_grid(sys, q0, v0, 70.0, 1e-10, 0.1),
             1e-13: reference_grid(sys, q0, v0, 70.0, 1e-13, 0.1, observe=watch)}
    hz = agreement_horizon(grids[1e-10], grids[1e-13], 1e-3)
    print(f'  references at rtol 1e-10 and 1e-13 agree to 1e-3 until t = '
          f'{hz if hz is not None else "70 (all of it)"}')
    _, qf, vf = grids[1e-13][-1]
    print('  reference (1e-13): first unbound at t = '
          + (f'{t_esc[0]:.2f}' if t_esc[0] is not None else 'never'))
    print(f'  reference (1e-13): ejected body = mass '
          f'{sys.m[escaper(sys, qf, vf)] if escaper(sys, qf, vf) is not None else "none"}, '
          f'closest approach {worst["rmin"]:.1e}, max|dE| {worst["E"]:.1e}')

    print()
    print('  each method vs the reference: how long it stays within 1e-2, and '
          'the final outcome')
    print(f'  {"method":<9} {"setting":>14} {"evals":>9} {"agrees until":>13} '
          f'{"max|dE|":>9} {"ejected":>8}')
    ref = grids[1e-13]
    runs = [('verlet', 1e-3), ('verlet', 1e-4), ('rk4', 1e-3),
            ('yoshida4', 1e-3), ('dopri5', 1e-6), ('dopri5', 1e-9),
            ('logh', 2e-3), ('logh', 6e-4)]
    if long:
        runs.append(('logh', 2e-4))
    for method, setting in runs:
        res = pyth_run(sys, q0, v0, method, setting, ref)
        print(f'  {method:<9} {setting:>14.0e} {res["evals"]:>9} '
              f'{res["horizon"]:>13} {res["dE"]:>9.1e} {res["ejected"]:>8}')


def fig8_run(method, orbits, budget):
    """Run one method on the figure-eight at ~budget force evaluations per
    period.  Returns the evaluations spent per period, the worst drift of E,
    L and P, the choreography defect of the last period and the return
    defect at the end."""
    sys, q0, v0 = figure_eight()
    T = FIG8_PERIOD
    obs, worst = conservation(sys, q0, v0)
    samples = []
    if method in ('verlet', 'yoshida4', 'rk4'):
        per = {'verlet': 1, 'yoshida4': 3, 'rk4': 4}[method]
        n_per = budget // per
        # round to a multiple of 3 so the choreography shift is exact
        n_per -= n_per % 3
        h = T / n_per

        def ob(t, q, v):
            obs(t, q, v)
            if t > (orbits - 1) * T - 1e-9:
                samples.append((t, q))
        q, v, evals = fixed(method, sys, q0, v0, h, n_per * orbits, observe=ob)
    elif method == 'dopri5':
        rtol = dopri_rtol_for(sys, q0, v0, orbits * T, budget * orbits)
        F = Counted(sys.accel)
        n = 300
        prev = (0.0, q0 + v0)

        def ob(t, q, v):
            # Sample inside each step with a shorter step from its start.
            # That is only for scoring, so it is not counted and does not
            # touch the run.
            nonlocal prev
            obs(t, q, v)
            ta, ya = prev
            while len(samples) <= n:
                tg = (orbits - 1 + len(samples) / n) * T
                if tg > t + 1e-9:
                    break
                y, _, _ = dp_step(sys.accel, ya, tg - ta)
                samples.append((tg, y[:len(q)]))
            prev = (t, q + v)
        q, v, _, _ = dopri5(F, q0, v0, orbits * T, rtol=rtol, atol=rtol * 1e-2,
                            observe=ob)
        evals = F.calls
    else:
        h = logh_h_for(sys, q0, v0, T, budget)
        q, v, t, evals = logh_nbody(sys, q0, v0, orbits * T, h, observe=obs)
    ch = choreography_defect(samples, T) if len(samples) > 3 else float('nan')
    out = {'evals': evals / orbits, 'E': worst['E'], 'L': worst['L'],
           'P': worst['P'], 'choreo': ch, 'return': return_defect(q0, v0, q, v)}
    if method == 'dopri5':
        out['rtol'] = rtol
    return out


def logh_h_for(sys, q0, v0, T, budget):
    """Fictitious step giving ~budget steps per period (bisection)."""
    lo, hi = -6.0, 0.0
    for _ in range(25):
        mid = (lo + hi) / 2
        _, _, _, steps = logh_nbody(sys, q0, v0, T, 10 ** mid)
        if steps > budget:
            lo = mid
        else:
            hi = mid
    return 10 ** hi


def dopri_rtol_for(sys, q0, v0, t_end, evals):
    """The rtol at which dopri5 spends ~evals force evaluations to t_end
    (bisection over the whole run)."""
    lo, hi = -12.0, -4.0
    for _ in range(18):
        mid = (lo + hi) / 2
        if adaptive_rk(sys, q0, v0, t_end, 10 ** mid)[2] > evals:
            lo = mid
        else:
            hi = mid
    return 10 ** hi


def pyth_run(sys, q0, v0, method, setting, ref, t_end=70.0, tol=1e-2):
    """Run one method on the Pythagorean problem; compare on ref's grid."""
    obs, worst = conservation(sys, q0, v0)
    dtg = ref[1][0] - ref[0][0]
    horizon = None
    evals = 0
    q, v, t = q0, v0, 0.0

    def check(k, q):
        nonlocal horizon
        if horizon is None:
            qr = ref[k][1]
            if max(abs(a - b) for a, b in zip(q, qr)) > tol:
                horizon = ref[k][0]

    if method in ('verlet', 'yoshida4', 'rk4'):
        h = setting
        per = round(dtg / h)
        for k in range(1, len(ref)):
            q, v, ev = fixed(method, sys, q, v, dtg / per, per, observe=obs)
            evals += ev
            check(k, q)
            if not all(math.isfinite(x) for x in q):
                break
    elif method == 'dopri5':
        F = Counted(sys.accel)
        for k in range(1, len(ref)):
            q, v, _, _ = dopri5(F, q, v, dtg, rtol=setting, atol=setting * 1e-2,
                                observe=obs)
            check(k, q)
        evals = F.calls
    elif method == 'logh':
        # step in fictitious time; sample when physical time crosses each grid
        # point by linear interpolation of positions between steps
        E0 = sys.energy(q0, v0)
        k = 1
        h = setting
        while k < len(ref):
            qa, ta = q, t
            dt = (h / 2) / (sys.kinetic(v) - E0)
            q = tuple(x + dt * u for x, u in zip(q, v))
            t += dt
            a = sys.accel(q)
            evals += 1
            dtk = h / sys.potential_u(q)
            v = tuple(u + dtk * w for u, w in zip(v, a))
            dt = (h / 2) / (sys.kinetic(v) - E0)
            q = tuple(x + dt * u for x, u in zip(q, v))
            t += dt
            obs(t, q, v)
            while k < len(ref) and ref[k][0] <= t:
                s = (ref[k][0] - ta) / (t - ta)
                check(k, tuple(x + s * (y - x) for x, y in zip(qa, q)))
                k += 1
    ej = escaper(sys, q, v)
    return dict(evals=evals, horizon=f'{horizon:.1f}' if horizon is not None else f'{t_end:g} (all)',
                dE=worst['E'], ejected=f'm={sys.m[ej]:g}' if ej is not None else 'none')


if __name__ == '__main__':
    import sys as _sys
    main(long='--long' in _sys.argv)
