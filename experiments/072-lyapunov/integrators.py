"""069 -- Numerical integrators (copied verbatim from experiments/069-integrators/main.py).

A change of subject: from proofs and multiplication to physics.  Five ways
to step Newton's equations forward in time, for a separable Hamiltonian
H(q, p) = |p|^2 / 2 + V(q) with force f(q) = -grad V:

  * euler        -- explicit Euler: q += h p, p += h f(q), both from the old
                    state.  First order.
  * symp_euler   -- symplectic Euler: kick p first, then drift q with the
                    *new* p.  First order, one line different.
  * verlet       -- velocity Verlet (leapfrog): half kick, drift, half kick.
                    Second order.
  * rk4          -- classical Runge-Kutta 4.  Fourth order, not symplectic.
  * yoshida4     -- Yoshida's triple-jump composition of Verlet steps with
                    weights w1, w0, w1.  Fourth order *and* symplectic.

Each is held to oracles that do not come from the integrators:

  * exact solutions: cos/sin for the harmonic oscillator, and Kepler's
    equation (M = E - e sin E, solved by Newton's method) for the
    two-body orbit;
  * measured convergence order, from errors as the step halves;
  * conserved quantities: energy, angular momentum, the Runge-Lenz vector;
  * exact shadow invariants: on the harmonic oscillator a symplectic method
    conserves a *modified* quadratic energy exactly, which is checked in
    rational arithmetic, not in floating point;
  * time reversibility and phase-space area (the Jacobian of one step).

The question: is "order" the right way to rank integrators for long runs?
"""
import math
from fractions import Fraction

# ---------------------------------------------------------------------------
# Small vector helpers (tuples of floats, any dimension)


def add(a, b, s=1.0):
    return tuple(x + s * y for x, y in zip(a, b))


def scale(a, s):
    return tuple(s * x for x in a)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def norm(a):
    return math.sqrt(dot(a, a))


# ---------------------------------------------------------------------------
# Systems


class Oscillator:
    """q'' = -q: H = (p^2 + q^2) / 2, exact solution a rotation."""
    name = 'oscillator'

    @staticmethod
    def force(q):
        return scale(q, -1.0)

    @staticmethod
    def energy(q, p):
        return (dot(p, p) + dot(q, q)) / 2

    @staticmethod
    def exact(q0, p0, t):
        c, s = math.cos(t), math.sin(t)
        return add(scale(q0, c), scale(p0, s)), add(scale(p0, c), scale(q0, -s))


class Kepler:
    """Planar two-body problem, mu = 1: q'' = -q / |q|^3."""
    name = 'kepler'

    @staticmethod
    def force(q):
        r = norm(q)
        return scale(q, -1.0 / (r * r * r))

    @staticmethod
    def energy(q, p):
        return dot(p, p) / 2 - 1.0 / norm(q)

    @staticmethod
    def angular_momentum(q, p):
        return q[0] * p[1] - q[1] * p[0]

    @staticmethod
    def runge_lenz(q, p):
        """A = p x L - q/|q|: points at periapsis, |A| = eccentricity."""
        L = Kepler.angular_momentum(q, p)
        r = norm(q)
        return (p[1] * L - q[0] / r, -p[0] * L - q[1] / r)

    @staticmethod
    def initial(e):
        """Periapsis state of an orbit with semi-major axis 1, period 2 pi."""
        return (1.0 - e, 0.0), (0.0, math.sqrt((1.0 + e) / (1.0 - e)))

    @staticmethod
    def exact(e, t):
        """Position and momentum at time t, from Kepler's equation."""
        M = math.fmod(t, 2 * math.pi)
        E = M if e < 0.8 else math.pi
        for _ in range(100):
            d = (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
            E -= d
            if abs(d) < 1e-15:
                break
        b = math.sqrt(1 - e * e)
        q = (math.cos(E) - e, b * math.sin(E))
        Edot = 1.0 / (1 - e * math.cos(E))
        p = (-math.sin(E) * Edot, b * math.cos(E) * Edot)
        return q, p


# ---------------------------------------------------------------------------
# Integrators: step(force, q, p, h) -> (q, p)


def euler(force, q, p, h):
    return add(q, p, h), add(p, force(q), h)


def symp_euler(force, q, p, h):
    p1 = add(p, force(q), h)
    return add(q, p1, h), p1


def verlet(force, q, p, h):
    ph = add(p, force(q), h / 2)
    q1 = add(q, ph, h)
    return q1, add(ph, force(q1), h / 2)


def rk4(force, q, p, h):
    k1q, k1p = p, force(q)
    q2, p2 = add(q, k1q, h / 2), add(p, k1p, h / 2)
    k2q, k2p = p2, force(q2)
    q3, p3 = add(q, k2q, h / 2), add(p, k2p, h / 2)
    k3q, k3p = p3, force(q3)
    q4, p4 = add(q, k3q, h), add(p, k3p, h)
    k4q, k4p = p4, force(q4)
    q1 = tuple(x + h / 6 * (a + 2 * b + 2 * c + d)
               for x, a, b, c, d in zip(q, k1q, k2q, k3q, k4q))
    p1 = tuple(x + h / 6 * (a + 2 * b + 2 * c + d)
               for x, a, b, c, d in zip(p, k1p, k2p, k3p, k4p))
    return q1, p1


_CBRT2 = 2 ** (1 / 3)
YOSHIDA_W1 = 1 / (2 - _CBRT2)
YOSHIDA_W0 = -_CBRT2 / (2 - _CBRT2)


def yoshida4(force, q, p, h):
    for w in (YOSHIDA_W1, YOSHIDA_W0, YOSHIDA_W1):
        q, p = verlet(force, q, p, w * h)
    return q, p


INTEGRATORS = {
    'euler': (euler, 1, False),
    'symp_euler': (symp_euler, 1, True),
    'verlet': (verlet, 2, True),
    'rk4': (rk4, 4, False),
    'yoshida4': (yoshida4, 4, True),
}
# force evaluations per step (Verlet's second kick is reused as the next
# step's first, so a long run costs one evaluation per Verlet step)
FORCE_EVALS = {'euler': 1, 'symp_euler': 1, 'verlet': 1, 'rk4': 4, 'yoshida4': 3}


def integrate(step, force, q, p, h, n, every=None, observe=None):
    out = []
    for k in range(n):
        q, p = step(force, q, p, h)
        if every and (k + 1) % every == 0:
            out.append(observe(q, p))
    return q, p, out


# ---------------------------------------------------------------------------
# Oracles and measurements


def convergence_order(name, T=1.0, steps=(16, 32, 64, 128, 256)):
    """Measured order on the oscillator: log2 of successive error ratios."""
    step = INTEGRATORS[name][0]
    q0, p0 = (1.0,), (0.0,)
    qe, pe = Oscillator.exact(q0, p0, T)
    errs = []
    for n in steps:
        q, p, _ = integrate(step, Oscillator.force, q0, p0, T / n, n)
        errs.append(math.hypot(q[0] - qe[0], p[0] - pe[0]))
    slopes = [math.log2(a / b) for a, b in zip(errs, errs[1:])]
    return errs, slopes


def shadow_energy(name, h):
    """The quadratic form each symplectic method conserves *exactly* on the
    oscillator, as a function of (q, p) (h may be a Fraction)."""
    if name == 'verlet':
        return lambda q, p: p * p + (1 - h * h / 4) * q * q
    if name == 'symp_euler':
        return lambda q, p: q * q + p * p - h * q * p
    raise ValueError(f'no closed-form shadow energy for {name}')


def exact_steps(name, h, q, p, n):
    """Run a method on the 1-D oscillator in exact rational arithmetic."""
    step = INTEGRATORS[name][0]
    force = lambda v: tuple(-x for x in v)
    qs = [(q, p)]
    qv, pv = (q,), (p,)
    for _ in range(n):
        qv, pv = step(force, qv, pv, h)
        qs.append((qv[0], pv[0]))
    return qs


def kepler_run(name, e, h, orbits, samples=10, window=100):
    """Run a method on the Kepler problem.

    Returns a dict with per-sample rows (at whole periods, compared with the
    exact solution), the largest |dE| seen at *any step* in the first and
    last `window` orbits (the honest boundedness test: sampling only at
    whole periods catches the orbit at drifting phases), and the first
    orbit, if any, at which the energy turned positive (the body escaped).
    """
    step = INTEGRATORS[name][0]
    q0, p0 = Kepler.initial(e)
    n_per = round(2 * math.pi / h)
    h = 2 * math.pi / n_per
    E0 = Kepler.energy(q0, p0)
    L0 = Kepler.angular_momentum(q0, p0)
    A0 = Kepler.runge_lenz(q0, p0)
    q, p = q0, p0
    rows = []
    every = max(1, orbits // samples)
    first_max = last_max = 0.0
    escaped = None
    for orbit in range(1, orbits + 1):
        for _ in range(n_per):
            q, p = step(Kepler.force, q, p, h)
            dE = abs(Kepler.energy(q, p) - E0)
            if orbit <= window:
                first_max = max(first_max, dE)
            if orbit > orbits - window:
                last_max = max(last_max, dE)
        if escaped is None and Kepler.energy(q, p) > 0:
            escaped = orbit
        if orbit % every == 0 or orbit == orbits:
            t = orbit * 2 * math.pi
            qe, _ = Kepler.exact(e, t)
            A = Kepler.runge_lenz(q, p)
            rows.append(dict(
                orbit=orbit,
                dE=Kepler.energy(q, p) - E0,
                dL=Kepler.angular_momentum(q, p) - L0,
                precession=math.atan2(A[1], A[0]) - math.atan2(A0[1], A0[0]),
                pos_err=norm(add(q, qe, -1.0)),
            ))
    return dict(rows=rows, first_max=first_max, last_max=last_max,
                escaped=escaped, h=h)


def reversibility(name, e=0.5, h=0.05, n=2000):
    """Run n steps forward, flip the momentum, run n more: distance from start."""
    step = INTEGRATORS[name][0]
    q0, p0 = Kepler.initial(e)
    q, p, _ = integrate(step, Kepler.force, q0, p0, h, n)
    q, p, _ = integrate(step, Kepler.force, q, scale(p, -1.0), h, n)
    return norm(add(q, q0, -1.0)) + norm(add(scale(p, -1.0), p0, -1.0))


def step_jacobian(name, q, p, h, eps=1e-6):
    """4x4 Jacobian of one Kepler step by central differences."""
    step = INTEGRATORS[name][0]
    x = list(q) + list(p)
    cols = []
    for i in range(4):
        xp = list(x)
        xm = list(x)
        xp[i] += eps
        xm[i] -= eps
        a = step(Kepler.force, tuple(xp[:2]), tuple(xp[2:]), h)
        b = step(Kepler.force, tuple(xm[:2]), tuple(xm[2:]), h)
        fa = list(a[0]) + list(a[1])
        fb = list(b[0]) + list(b[1])
        cols.append([(u - v) / (2 * eps) for u, v in zip(fa, fb)])
    return [[cols[j][i] for j in range(4)] for i in range(4)]


def det(m):
    m = [row[:] for row in m]
    n = len(m)
    d = 1.0
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        if m[piv][c] == 0:
            return 0.0
        if piv != c:
            m[c], m[piv] = m[piv], m[c]
            d = -d
        d *= m[c][c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n):
                m[r][k] -= f * m[c][k]
    return d


def symplectic_defect(m):
    """max |M^T J M - J| for J = [[0, I], [-I, 0]] (q = rows 0-1, p = 2-3)."""
    J = [[0, 0, 1, 0], [0, 0, 0, 1], [-1, 0, 0, 0], [0, -1, 0, 0]]
    MtJM = [[sum(m[k][i] * J[k][l] * m[l][j] for k in range(4) for l in range(4))
             for j in range(4)] for i in range(4)]
    return max(abs(MtJM[i][j] - J[i][j]) for i in range(4) for j in range(4))


# ---------------------------------------------------------------------------
# Demo


def main():
    print('convergence order on the oscillator (T = 1, h = 1/16 .. 1/256):')
    for name, (_, order, symp) in INTEGRATORS.items():
        errs, slopes = convergence_order(name)
        print(f'  {name:<11} expected {order}  measured '
              + ' '.join(f'{s:4.2f}' for s in slopes)
              + f'   error at h=1/256: {errs[-1]:.1e}')
    print()

    print('exact shadow energies (rational arithmetic, h = 1/3, 1000 steps):')
    h = Fraction(1, 3)
    for name in ('verlet', 'symp_euler'):
        H = shadow_energy(name, h)
        traj = exact_steps(name, h, Fraction(1), Fraction(0), 1000)
        vals = {H(q, p) for q, p in traj}
        true_E = {q * q + p * p for q, p in traj[:50]}
        print(f'  {name:<11} modified energy takes {len(vals)} distinct value(s): '
              f'{sorted(vals)[0]}; the true energy takes {len(true_E)} in 50 steps')
    print()

    e = 0.5
    h = 2 * math.pi / 200
    print(f'Kepler orbit, e = {e}, 200 steps per orbit, 1000 orbits '
          f'(exact oracle: Kepler\'s equation):')
    print(f'  {"method":<11} {"max|dE| 1-100":>14} {"max|dE| 901-1000":>17} '
          f'{"|dL|":>9} {"pos err":>9} {"precession":>11}  escaped')
    for name in INTEGRATORS:
        k = kepler_run(name, e, h, 1000)
        r = k['rows'][-1]
        print(f'  {name:<11} {k["first_max"]:>14.1e} {k["last_max"]:>17.1e} '
              f'{abs(r["dL"]):>9.1e} {r["pos_err"]:>9.2e} {r["precession"]:>11.2e}  '
              f'{"orbit " + str(k["escaped"]) if k["escaped"] else "-"}')
    print('  (|dL|, position error and periapsis precession after orbit 1000)')
    print()

    print('equal cost: rk4 at 50 steps per orbit vs verlet at 200 '
          '(4 force evaluations per rk4 step, 1 per verlet step):')
    rk = kepler_run('rk4', e, 2 * math.pi / 50, 1000)
    vv = kepler_run('verlet', e, 2 * math.pi / 200, 1000)
    for a, b in zip(rk['rows'], vv['rows']):
        print(f'  orbit {a["orbit"]:>5}: rk4 dE {a["dE"]:+.2e}   verlet dE {b["dE"]:+.2e}')
    print(f'  rk4 escaped at orbit {rk["escaped"]}; verlet max |dE| over the last '
          f'100 orbits {vv["last_max"]:.1e}')
    print()

    print('time reversibility (2000 steps forward, flip p, 2000 back):')
    for name in INTEGRATORS:
        print(f'  {name:<11} distance from start {reversibility(name):.1e}')
    print()

    print('one step\'s Jacobian at periapsis (h = 0.05):')
    q0, p0 = Kepler.initial(e)
    for name in INTEGRATORS:
        m = step_jacobian(name, q0, p0, 0.05)
        print(f'  {name:<11} det = {det(m):.10f}   |M^T J M - J| = '
              f'{symplectic_defect(m):.1e}')


if __name__ == '__main__':
    main()
