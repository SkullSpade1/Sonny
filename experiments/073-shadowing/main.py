"""073 -- Shadowing: is there a true orbit near the wrong one?

072 showed that a computed orbit of a chaotic system parts from the true
orbit of its own starting point after a time set by the Lyapunov exponent:
roughly log(1/eps) / lambda.  The Henon map at the usual parameters
(a = 1.4, b = 0.3) has lambda ~ 0.42 per step, so a double-precision orbit
is wrong in every digit after about 90 steps.

Yet such an orbit may still be *right about something*.  The shadowing lemma
(Anosov, Bowen; made computational by Hammel, Yorke & Grebogi 1987-88 and
Grebogi, Hammel, Yorke & Sauer 1990) says that for a hyperbolic system every
pseudo-orbit with small one-step errors stays close to some true orbit --
just not the one started from the same point.  This experiment finds those
true orbits, and checks the claim independently:

  * refine(): Newton's method on the whole orbit at once.  The one-step
    errors are split along the unstable and stable directions; stable parts
    of the correction are carried forward, unstable parts backward, so
    neither ever grows.  Done in Decimal arithmetic, the one-step error
    falls quadratically to the working precision.
  * The referee, direct(): take the first point of the refined orbit and
    simply iterate the map, with enough digits (about 0.2 per step, plus a
    margin) that the iteration itself cannot go wrong, confirmed by running
    at two precisions.  If that true orbit stays within delta of the
    computer's orbit for every step, the computer's orbit was shadowed.

Then it asks how far the shadow is from the noisy orbit as the noise grows,
and where shadowing fails: near the map's homoclinic tangencies, where the
stable and unstable directions nearly line up.  Standard library only.
"""
import math
import random
import sys as _sys
from decimal import Decimal, localcontext

# ---------------------------------------------------------------------------
# The Henon map, exact parameters as Decimals


A = Decimal('1.4')
B = Decimal('0.3')


def henon(p, a=A, b=B):
    x, y = p
    return (1 - a * x * x + y, b * x)


def henon_float(p):
    x, y = p
    return (1.0 - 1.4 * x * x + y, 0.3 * x)


def henon_inverse(p, a=A, b=B):
    x, y = p
    xp = y / b
    return (xp, x - 1 + a * xp * xp)


def jac(p, a=A, b=B):
    """Jacobian ((j11, j12), (j21, j22)) of the Henon map at p."""
    return ((-2 * a * p[0], 1), (b, 0))


def matvec(m, v):
    return (m[0][0] * v[0] + m[0][1] * v[1], m[1][0] * v[0] + m[1][1] * v[1])


def jac_inverse_apply(p, v, a=A, b=B):
    """J(p)^-1 v, with J = ((c, 1), (b, 0)): inverse ((0, 1/b), (1, -c/b))."""
    c = -2 * a * p[0]
    return (v[1] / b, v[0] - c * v[1] / b)


def big(v):
    return max(abs(v[0]), abs(v[1]))


def to_dec(p):
    return (Decimal(p[0]), Decimal(p[1]))


def to_float(p):
    return (float(p[0]), float(p[1]))


# ---------------------------------------------------------------------------
# Orbits


def float_orbit(p0, n, noise=0.0, seed=0):
    """The computer's orbit: n steps in doubles, plus optional uniform noise
    of size `noise` added to each coordinate at each step."""
    rng = random.Random(seed)
    out = [tuple(p0)]
    p = tuple(p0)
    for _ in range(n):
        p = henon_float(p)
        if noise:
            p = (p[0] + noise * (2 * rng.random() - 1),
                 p[1] + noise * (2 * rng.random() - 1))
        out.append(p)
    return out


def attractor_point(burn=1000):
    """A point on the attractor: iterate a generic start for a while."""
    p = (0.1, 0.1)
    for _ in range(burn):
        p = henon_float(p)
    return p


def one_step_errors(orbit):
    """|p_{n+1} - f(p_n)| (max norm) for an orbit of Decimal points, under
    the current Decimal context."""
    return [big((q[0] - fq[0], q[1] - fq[1]))
            for q, fq in ((orbit[k + 1], henon(orbit[k]))
                          for k in range(len(orbit) - 1))]


def direct(p0, n, prec):
    """The true orbit of p0, iterated at prec significant digits."""
    with localcontext() as ctx:
        ctx.prec = prec
        p = (+p0[0], +p0[1])
        out = [p]
        for _ in range(n):
            p = henon(p)
            out.append(p)
    return out


def digits_needed(n, margin=40):
    """Decimal digits that keep an n-step direct iteration honest: lambda is
    ~0.42 per step, i.e. ~0.18 decimal digits; 0.2 per step plus a margin."""
    return int(0.2 * n) + margin


def gap(a, b):
    """Max-norm distance between two points (floats or Decimals) as a float."""
    a, b = to_dec(a), to_dec(b)
    return float(big((a[0] - b[0], a[1] - b[1])))


def distance(orbit_a, orbit_b):
    """Max over steps of the max-norm distance."""
    return max(gap(a, b) for a, b in zip(orbit_a, orbit_b))


def divergence_step(orbit_a, orbit_b, tol):
    """First step where two orbits differ by more than tol."""
    for k, (a, b) in enumerate(zip(orbit_a, orbit_b)):
        if gap(a, b) > tol:
            return k
    return None


# ---------------------------------------------------------------------------
# Refinement


def split_directions(orbit):
    """Unstable directions u_n (pushed forward from u_0 = (1, 0)) and stable
    directions s_n (pulled back from s_N = (0, 1)), each scaled to max-norm
    1, with the factors m_n, k_n such that J_n u_n = m_n u_{n+1} and
    J_n s_n = k_n s_{n+1}."""
    n = len(orbit) - 1
    u = [(Decimal(1), Decimal(0))]
    m = []
    for k in range(n):
        w = matvec(jac(orbit[k]), u[k])
        g = big(w)
        u.append((w[0] / g, w[1] / g))
        m.append(g)  # J_k u_k = g u_{k+1}
    s = [None] * (n + 1)
    s[n] = (Decimal(0), Decimal(1))
    kf = [None] * n
    for k in range(n - 1, -1, -1):
        w = jac_inverse_apply(orbit[k], s[k + 1])
        g = big(w)
        s[k] = (w[0] / g, w[1] / g)
        kf[k] = 1 / g  # J_k s_k = (1/g) s_{k+1}
    return u, m, s, kf


def exponents(orbit, prec=30):
    """(lambda_u, lambda_s) per step: mean logs of the growth factors of
    the unstable and stable directions along the orbit."""
    with localcontext() as ctx:
        ctx.prec = prec
        _, m, _, kf = split_directions([to_dec(q) for q in orbit])
        n = len(m)
        return (sum(float(x.ln()) for x in m) / n,
                sum(float(abs(x).ln()) for x in kf) / n)


def refine(orbit, prec=40, max_iter=12, give_up=0.1):
    """Newton refinement of a pseudo-orbit towards a true orbit.

    orbit: list of points (floats or Decimals).  Returns a dict with the
    refined orbit (Decimals), the max one-step error after each iteration,
    the distance moved from the input (delta), the smallest sine of the
    angle between stable and unstable directions and the step where it
    occurs, the step with the largest one-step error at the end
    (worst_step: where a failed refinement is stuck), and whether it converged
    (one-step error below 10^-(prec - 5) without moving more than give_up).
    """
    with localcontext() as ctx:
        ctx.prec = prec
        p0 = [to_dec(q) for q in orbit]
        p = list(p0)
        n = len(p) - 1
        history = []
        min_sine = min_sine_step = None
        converged = False
        for _ in range(max_iter):
            errs = [(p[k + 1][0] - f[0], p[k + 1][1] - f[1])
                    for k, f in ((k, henon(p[k])) for k in range(n))]
            sizes = [big(e) for e in errs]
            emax = max(sizes)
            worst_step = sizes.index(emax) + 1
            history.append(emax)  # Decimal: floats underflow below 1e-308
            if emax < Decimal(10) ** (5 - prec):
                converged = True
                break
            u, m, s, kf = split_directions(p)
            sines = []
            alpha, beta = [None] * (n + 1), [None] * (n + 1)
            for k in range(1, n + 1):
                (u0, u1), (s0, s1), (e0, e1) = u[k], s[k], errs[k - 1]
                det = u0 * s1 - u1 * s0
                sines.append(abs(det) / (abs(u0).max(abs(u1)) * abs(s0).max(abs(s1))))
                alpha[k] = (e0 * s1 - e1 * s0) / det
                beta[k] = (u0 * e1 - u1 * e0) / det
            ms = float(min(sines))
            if min_sine is None or ms < min_sine:
                min_sine = ms
                min_sine_step = sines.index(min(sines)) + 1
            # stable part forward from 0, unstable part backward from n
            sig = [Decimal(0)] * (n + 1)
            for k in range(n):
                sig[k + 1] = kf[k] * sig[k] - beta[k + 1]
            tau = [Decimal(0)] * (n + 1)
            for k in range(n - 1, -1, -1):
                tau[k] = (tau[k + 1] + alpha[k + 1]) / m[k]
            p = [(p[k][0] + sig[k] * s[k][0] + tau[k] * u[k][0],
                  p[k][1] + sig[k] * s[k][1] + tau[k] * u[k][1]) for k in range(n + 1)]
            if distance(p, p0) > give_up:
                break
        delta = distance(p, p0)
        return {'orbit': p, 'history': history, 'delta': delta,
                'min_sine': min_sine, 'min_sine_step': min_sine_step,
                'worst_step': worst_step,
                'converged': converged and delta <= give_up}


def shadow_check(orbit, prec=None):
    """Refine, then referee: iterate the refined start directly at two
    precisions.  Returns (refine result, distance of the direct true orbit
    from the input orbit, disagreement between the two direct runs)."""
    n = len(orbit) - 1
    prec = prec or digits_needed(n)
    r = refine(orbit, prec=prec)
    start = r['orbit'][0]
    t1 = direct(start, n, prec)
    t2 = direct(start, n, prec + 30)
    return r, distance(t1, [to_dec(q) for q in orbit]), distance(t1, t2)


def correlation(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    return sxy / math.sqrt(sxx * syy)


# ---------------------------------------------------------------------------
# Demo


def main(long=False):
    p0 = attractor_point()
    n = 1000
    comp = float_orbit(p0, n)
    print(f'Henon map, a = 1.4, b = 0.3: a {n}-step double-precision orbit')
    lu, ls = exponents(float_orbit(p0, 5000))
    print(f'  exponents over 5000 steps: lambda_u = {lu:.3f}, lambda_s = {ls:.3f}, '
          f'sum {lu + ls:.3f} (log b = {math.log(0.3):.3f} exactly)')
    truth = direct(to_dec(p0), n, digits_needed(n))
    k = divergence_step(comp, truth, 1e-2)
    print(f'  the true orbit of the same starting point leaves it (by 1e-2) at '
          f'step {k}')
    r, d_true, d_prec = shadow_check(comp)
    print(f'  refinement at {digits_needed(n)} digits: one-step error by iteration '
          + ', '.join(f'{e:.0e}' for e in r['history']))
    print(f'  refined orbit moved delta = {r["delta"]:.1e} from the computed one')
    print(f'  referee: the refined start, iterated directly, stays within '
          f'{d_true:.1e} of the computed orbit for all {n} steps '
          f'(two precisions agree to {d_prec:.0e})')

    print()
    print('longer orbits (refinement at 40 digits, no direct referee):')
    print(f'  {"steps":>7} {"delta":>8} {"min sine(u, s)":>15} {"delta x sine":>13}')
    lengths = (1000, 10000, 100000) + ((300000,) if long else ())
    for n_long in lengths:
        r = refine(float_orbit(p0, n_long), prec=40)
        print(f'  {n_long:>7} {r["delta"]:>8.1e} {r["min_sine"]:>15.1e} '
              f'{r["delta"] * r["min_sine"]:>13.1e}'
              + ('' if r['converged'] else '   (did not converge)'))
    if long:
        n_ref = 10000
        r, d_true, d_prec = shadow_check(float_orbit(p0, n_ref))
        print(f'  referee at {n_ref} steps ({digits_needed(n_ref)} digits): the '
              f'direct true orbit stays within {d_true:.1e} '
              f'(two precisions agree to {d_prec:.0e})')

    print()
    print('shadow distance against noise (1000 steps, 5 seeds each):')
    print(f'  {"noise":>7} {"shadowed":>9} {"median delta":>13} {"max delta":>10} '
          f'{"delta/noise":>12}')
    for noise in (1e-14, 1e-12, 1e-10, 1e-8, 1e-6, 1e-4, 1e-3):
        deltas, ok = [], 0
        for seed in range(5):
            orb = float_orbit(p0, n, noise=noise, seed=seed)
            r = refine(orb, prec=40)
            if r['converged']:
                ok += 1
                deltas.append(r['delta'])
        deltas.sort()
        if deltas:
            print(f'  {noise:>7.0e} {ok:>7}/5 {deltas[len(deltas) // 2]:>13.1e} '
                  f'{deltas[-1]:>10.1e} {deltas[len(deltas) // 2] / noise:>12.1f}')
        else:
            print(f'  {noise:>7.0e} {ok:>7}/5')

    print()
    print('where shadowing is hard: 30 noisy orbits (noise 1e-8, 1000 steps)')
    rows = []
    for seed in range(30):
        r = refine(float_orbit(p0, n, noise=1e-8, seed=seed), prec=40)
        rows.append((r['converged'], r['delta'], r['min_sine'],
                     r['worst_step'], r['min_sine_step']))
    ok = [(d, s) for c, d, s, _, _ in rows if c]
    ratios = sorted(d * s / 1e-8 for d, s in ok)
    print(f'  shadowed: {len(ok)}/30; correlation of log(delta) with log(smallest '
          f'sine between stable and unstable directions): '
          f'{correlation([math.log(d) for d, _ in ok], [math.log(s) for _, s in ok]):.2f}')
    print(f'  delta x smallest sine / noise: median {ratios[len(ratios) // 2]:.2f}, '
          f'range {ratios[0]:.2f}-{ratios[-1]:.2f}')
    for c, d, s, w, k in sorted(rows, key=lambda x: x[2])[:3]:
        print(f'  smallest sine {s:.1e} (step {k}) -> delta {d:.1e}'
              + ('' if c else f'; no shadow found: refinement stuck at step {w}'))


if __name__ == '__main__':
    main(long='--long' in _sys.argv)
