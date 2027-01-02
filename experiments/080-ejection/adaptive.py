"""070 -- Adaptive steps (copied verbatim from experiments/070-adaptive/main.py).

069 compared integrators at a fixed step and found that the symplectic ones
(Verlet, Yoshida) keep the energy bounded for ever while RK4 drifts.  But
nobody runs RK4 at a fixed step on an eccentric orbit: they let the step
adapt, small at periapsis and large far out.  And adapting the step breaks
the very property that made Verlet good.  This experiment puts the two ideas
in the same ring, on Kepler orbits with eccentricity 0.9 and 0.99, where a
fixed step is hopeless:

  * verlet      -- 069's velocity Verlet, fixed step (baseline).
  * dopri5      -- Dormand-Prince 5(4): an embedded Runge-Kutta pair whose
                   two answers' difference estimates the error, driving the
                   step size.  The standard adaptive integrator.
  * naive_av    -- Verlet with the step recomputed each time from the current
                   distance, h = eta * r^(3/2) (the local orbital timescale).
                   Adaptive, but no longer symplectic or reversible.
  * logh        -- the logarithmic-Hamiltonian leapfrog (Mikkola & Tanikawa;
                   Preto & Tremaine): leapfrog in a fictitious time s with
                   dt/ds = 1 / (T - E0) during drifts and 1 / U(q) during
                   kicks.  The step adapts *through* the time transformation,
                   so the map is still symplectic (in extended phase space)
                   and reversible.

All are scored at equal cost (force evaluations per orbit) against 069's
exact Kepler solution at the time each integrator has reached.
"""
import math

from integrators import Kepler, add, norm, scale, verlet

# ---------------------------------------------------------------------------
# Counting force evaluations


class Counted:
    """Wrap a force function and count calls."""

    def __init__(self, force):
        self.force = force
        self.calls = 0

    def __call__(self, q):
        self.calls += 1
        return self.force(q)


# ---------------------------------------------------------------------------
# Dormand-Prince 5(4)

DP_C = (0, 1 / 5, 3 / 10, 4 / 5, 8 / 9, 1, 1)
DP_A = (
    (),
    (1 / 5,),
    (3 / 40, 9 / 40),
    (44 / 45, -56 / 15, 32 / 9),
    (19372 / 6561, -25360 / 2187, 64448 / 6561, -212 / 729),
    (9017 / 3168, -355 / 33, 46732 / 5247, 49 / 176, -5103 / 18656),
    (35 / 384, 0, 500 / 1113, 125 / 192, -2187 / 6784, 11 / 84),
)
DP_B5 = (35 / 384, 0, 500 / 1113, 125 / 192, -2187 / 6784, 11 / 84, 0)
DP_B4 = (5179 / 57600, 0, 7571 / 16695, 393 / 640, -92097 / 339200,
         187 / 2100, 1 / 40)


def dp_step(force, y, h, k1=None):
    """One Dormand-Prince step on y = (q..., p...) for q' = p, p' = force(q).

    Returns (y5, y4, k7): the 5th-order answer, the embedded 4th-order one,
    and the last stage, which equals the first stage of the next step
    (first same as last), so an accepted step costs 6 force evaluations.
    """
    d = len(y) // 2

    def f(v):
        return tuple(v[d:]) + tuple(force(tuple(v[:d])))

    ks = [k1 if k1 is not None else f(y)]
    for i in range(1, 7):
        yi = list(y)
        for j, a in enumerate(DP_A[i]):
            if a:
                yi = [u + h * a * k for u, k in zip(yi, ks[j])]
        ks.append(f(tuple(yi)))
    y5 = tuple(u + h * sum(b * k[n] for b, k in zip(DP_B5, ks))
               for n, u in enumerate(y))
    y4 = tuple(u + h * sum(b * k[n] for b, k in zip(DP_B4, ks))
               for n, u in enumerate(y))
    return y5, y4, ks[6]


def dopri5(force, q, p, t_end, rtol=1e-8, atol=1e-10, h=1e-3, observe=None):
    """Adaptive integration to t_end.  observe(t, q, p) after each step.

    Returns (q, p, accepted, rejected).
    """
    y = tuple(q) + tuple(p)
    d = len(q)
    t = 0.0
    k1 = None
    acc = rej = 0
    while t < t_end:
        h = min(h, t_end - t)
        y5, y4, k7 = dp_step(force, y, h, k1)
        err = max(abs(a - b) / (atol + rtol * max(abs(u), abs(a)))
                  for a, b, u in zip(y5, y4, y))
        if err <= 1.0:
            t += h
            y = y5
            k1 = k7
            acc += 1
            if observe:
                observe(t, y[:d], y[d:])
        else:
            rej += 1
            k1 = k1  # the first stage is still valid for a retry from y
        h *= min(5.0, max(0.2, 0.9 * (err if err > 0 else 1e-10) ** -0.2))
    return y[:d], y[d:], acc, rej


# ---------------------------------------------------------------------------
# Naive adaptive Verlet


def naive_adaptive_verlet(force, q, p, t_end, eta, observe=None):
    """Verlet with h = eta * r^(3/2) chosen from the current state."""
    t = 0.0
    steps = 0
    while t < t_end:
        h = min(eta * norm(q) ** 1.5, t_end - t)
        q, p = verlet(force, q, p, h)
        t += h
        steps += 1
        if observe:
            observe(t, q, p)
    return q, p, steps


# ---------------------------------------------------------------------------
# Logarithmic-Hamiltonian leapfrog (Kepler: U = 1/r, T = |p|^2/2)


def logh_step(force, q, p, t, h, E0):
    """One drift-kick-drift step of size h in fictitious time.

    Drift: dt = (h/2) / (T(p) - E0), q += dt p.
    Kick:  dt = h / U(q),           p += dt f(q).
    With the exact orbit, T - E0 = U, so both clocks agree; numerically each
    half uses the quantity it can compute exactly, which is what keeps the
    composition explicit, symplectic and time-symmetric.
    """
    dt = (h / 2) / (0.5 * (p[0] * p[0] + p[1] * p[1]) - E0)
    q = add(q, p, dt)
    t += dt
    f = force(q)
    U = 1.0 / norm(q)
    p = add(p, f, h / U)
    dt = (h / 2) / (0.5 * (p[0] * p[0] + p[1] * p[1]) - E0)
    q = add(q, p, dt)
    t += dt
    return q, p, t


def logh(force, q, p, t_end, h, observe=None):
    """Integrate until physical time t_end (overshoot at most one step)."""
    E0 = Kepler.energy(q, p)
    t = 0.0
    steps = 0
    while t < t_end:
        q, p, t = logh_step(force, q, p, t, h, E0)
        steps += 1
        if observe:
            observe(t, q, p)
    return q, p, t, steps


# ---------------------------------------------------------------------------
# Scoring


class Score:
    """Track energy error and the worst position error vs the exact orbit."""

    def __init__(self, e, orbits, window=None):
        self.e = e
        q0, p0 = Kepler.initial(e)
        self.E0 = Kepler.energy(q0, p0)
        self.L0 = Kepler.angular_momentum(q0, p0)
        self.T = orbits * 2 * math.pi
        self.window = window if window is not None else max(1, orbits // 10) * 2 * math.pi
        self.first = 0.0
        self.last = 0.0
        self.max_dL = 0.0

    def __call__(self, t, q, p):
        dE = abs(Kepler.energy(q, p) - self.E0)
        if t <= self.window:
            self.first = max(self.first, dE)
        if t >= self.T - self.window:
            self.last = max(self.last, dE)
        self.max_dL = max(self.max_dL, abs(Kepler.angular_momentum(q, p) - self.L0))

    def pos_err(self, t, q):
        qe, _ = Kepler.exact(self.e, t)
        return norm(add(q, qe, -1.0))

    def shape_err(self, q, p):
        """Distance of the final state's orbit from the true ellipse:
        |dE| plus the drift of the eccentricity vector's length."""
        A = Kepler.runge_lenz(q, p)
        return abs(math.hypot(*A) - self.e)


def run(method, e, orbits, budget):
    """Run one method at roughly `budget` force evaluations per orbit.

    Returns a dict: evals per orbit, max |dE| in first / last window,
    final position error, eccentricity drift, max |dL|.
    """
    q0, p0 = Kepler.initial(e)
    T = orbits * 2 * math.pi
    sc = Score(e, orbits)
    F = Counted(Kepler.force)
    if method == 'verlet':
        n = budget * orbits
        h = T / n
        q, p = q0, p0
        t = 0.0
        F.calls = 0
        # Verlet reuses the end-of-step force as the next start: count 1/step
        for k in range(n):
            q, p = verlet(Kepler.force, q, p, h)
            t = (k + 1) * h
            sc(t, q, p)
        evals = n
    elif method == 'dopri5':
        # pick the tolerance whose cost matches the budget (searched once)
        rtol = dopri_tolerance_for(e, budget, orbits)
        res = {}

        def obs(t, q, p):
            sc(t, q, p)
            res['t'] = t
        q, p, acc, rej = dopri5(F, q0, p0, T, rtol=rtol, atol=rtol * 1e-2, observe=obs)
        t = res['t']
        evals = F.calls
    elif method == 'naive_av':
        eta = naive_eta_for(e, budget, orbits)
        res = {}

        def obs(t, q, p):
            sc(t, q, p)
            res['t'] = t
        q, p, steps = naive_adaptive_verlet(Kepler.force, q0, p0, T, eta, observe=obs)
        t = res['t']
        evals = steps
    elif method == 'logh':
        h = 2 * math.pi / budget
        res = {}

        def obs(t, q, p):
            sc(t, q, p)
            res['t'] = t
        q, p, t, steps = logh(Kepler.force, q0, p0, T, h, observe=obs)
        evals = steps
    else:
        raise ValueError(method)
    return dict(evals=evals / orbits, first=sc.first, last=sc.last,
                pos=sc.pos_err(t, q), shape=sc.shape_err(q, p), dL=sc.max_dL)


_TOL_CACHE = {}


def dopri_tolerance_for(e, budget, orbits=2):
    """The rtol at which dopri5 spends about `budget` evaluations per orbit
    (bisection on log rtol over a trial of `orbits` orbits).  Tune over the
    run being scored: as its energy drifts, so does its cost per orbit."""
    key = (e, budget, orbits)
    if key in _TOL_CACHE:
        return _TOL_CACHE[key]
    q0, p0 = Kepler.initial(e)
    lo, hi, rounds = -14.0, -2.0, 18  # log10 rtol
    if orbits > 2:  # long trials are slow: search near the two-orbit answer
        mid = math.log10(dopri_tolerance_for(e, budget))
        lo, hi, rounds = mid - 0.3, mid + 0.3, 10
    for _ in range(rounds):
        mid = (lo + hi) / 2
        F = Counted(Kepler.force)
        dopri5(F, q0, p0, orbits * 2 * math.pi, rtol=10 ** mid, atol=10 ** mid * 1e-2)
        if F.calls / orbits > budget:
            lo = mid
        else:
            hi = mid
    _TOL_CACHE[key] = 10 ** hi
    return 10 ** hi


def naive_eta_for(e, budget, orbits=2):
    """The eta at which naive adaptive Verlet takes about `budget` steps per
    orbit (bisection on log eta over a trial of `orbits` orbits)."""
    key = ('naive', e, budget, orbits)
    if key in _TOL_CACHE:
        return _TOL_CACHE[key]
    q0, p0 = Kepler.initial(e)
    lo, hi, rounds = -6.0, 0.0, 30  # log10 eta
    if orbits > 2:  # long trials are slow: search near the two-orbit answer
        mid = math.log10(naive_eta_for(e, budget))
        lo, hi, rounds = mid - 0.3, mid + 0.3, 10
    for _ in range(rounds):
        mid = (lo + hi) / 2
        _, _, steps = naive_adaptive_verlet(Kepler.force, q0, p0, orbits * 2 * math.pi, 10 ** mid)
        if steps / orbits > budget:
            lo = mid
        else:
            hi = mid
    _TOL_CACHE[key] = 10 ** hi
    return 10 ** hi


def reversibility(method, e=0.9, budget=400, orbits=2):
    """Integrate forward, flip the momentum, integrate back the same span."""
    q0, p0 = Kepler.initial(e)
    T = orbits * 2 * math.pi
    if method == 'logh':
        h = 2 * math.pi / budget
        E0 = Kepler.energy(q0, p0)
        q, p, t = q0, p0, 0.0
        n = 0
        while t < T:
            q, p, t = logh_step(Kepler.force, q, p, t, h, E0)
            n += 1
        p = scale(p, -1.0)
        for _ in range(n):
            q, p, t = logh_step(Kepler.force, q, p, t, h, E0)
    elif method == 'naive_av':
        eta = naive_eta_for(e, budget)
        q, p, n = naive_adaptive_verlet(Kepler.force, q0, p0, T, eta)
        q, p, _ = naive_adaptive_verlet(Kepler.force, q, scale(p, -1.0), T, eta)
    elif method == 'dopri5':
        rtol = dopri_tolerance_for(e, budget)
        q, p, _, _ = dopri5(Kepler.force, q0, p0, T, rtol=rtol, atol=rtol * 1e-2)
        q, p, _, _ = dopri5(Kepler.force, q, scale(p, -1.0), T, rtol=rtol, atol=rtol * 1e-2)
    else:
        raise ValueError(method)
    return norm(add(q, q0, -1.0)) + norm(add(scale(p, -1.0), p0, -1.0))


METHODS = ('verlet', 'dopri5', 'naive_av', 'logh')


def main():
    for e, budget, orbits in ((0.9, 400, 300), (0.99, 1000, 100)):
        print(f'e = {e}, ~{budget} force evaluations per orbit, {orbits} orbits:')
        print(f'  {"method":<9} {"evals/orbit":>11} {"max|dE| first":>14} '
              f'{"max|dE| last":>13} {"ecc drift":>10} {"pos err":>9} {"max|dL|":>9}')
        for m in METHODS:
            r = run(m, e, orbits, budget)
            print(f'  {m:<9} {r["evals"]:>11.0f} {r["first"]:>14.1e} {r["last"]:>13.1e} '
                  f'{r["shape"]:>10.1e} {r["pos"]:>9.1e} {r["dL"]:>9.1e}')
        print(f'  (first / last = the first and last tenth of the run; '
              f'dopri5 rtol tuned to the budget: {dopri_tolerance_for(e, budget, orbits):.1e})')
        print()

    print('time reversibility, e = 0.9, two orbits out and back:')
    for m in ('dopri5', 'naive_av', 'logh'):
        print(f'  {m:<9} distance from start {reversibility(m):.1e}')


if __name__ == '__main__':
    main()
