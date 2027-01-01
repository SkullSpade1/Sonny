"""075 -- Shadowing a flow: is the wrong three-body orbit close to a true one?

073 showed that a double-precision Henon orbit, wrong after 75 steps, stays
within 1e-14 of *some* true orbit for 10,000 steps.  Here the same question
is asked of the Pythagorean three-body problem, where 071 saw Dormand-Prince
at rtol 1e-6 leave the true orbit (by 1e-2) at t = 18.8.

A flow is not a map, so the orbit is cut into segments of length dt and the
time-dt flow map Phi plays the part of the Henon map.  A pseudo-orbit is the
list of grid states p_0..p_N of a cheap run; its one-step errors are
e_k = p_{k+1} - Phi(p_k).  The phase space has 12 dimensions, and several
directions are neither stable nor unstable (energy, momentum, angular
momentum, the shift along the orbit), so 073's stable/unstable splitting does
not apply.  Instead each Newton step takes the *smallest* correction phi that
removes the linearised errors,

    phi_{k+1} - D_k phi_k = -e_k   for every k,    sum |phi_k|^2 minimal,

where D_k is the 12x12 Jacobian of Phi at p_k (from the variational
equations, with 072's analytic Jacobian of the acceleration).  The minimum
norm solution is phi = A^T lambda with (A A^T) lambda = -e, and A A^T is
block tridiagonal, so it costs O(N) 12x12 solves (block Thomas algorithm).

Two things turned out to be necessary on this problem.  Segments that
contain a close encounter are cut into 8 (the flow map is too nonlinear
across a 0.2-long encounter for Newton), and each segment may change its
length a little (Quinlan & Tremaine 1992): an integrator that runs slightly
fast or slow is shadowed by a true orbit on a slightly different clock.

Two phases.  First the errors are measured with a double-precision flow
(Dormand-Prince at rtol 1e-12) until they reach its floor (~1e-12, nearer
1e-9 at the closest encounter).  Then they are measured with 074's Taylor
integrator in Decimal, which takes them to ~1e-23 or below; the Jacobians
stay double precision, recomputed every iteration.

The referee is 074's integrator again: start from the refined p_0 and
integrate at 40 digits, with no reference to the refinement, and measure how
far that true orbit ever gets from the cheap run.
"""
import math
import sys as _sys
from decimal import Decimal, localcontext

from adaptive import dopri5
from lyapunov import Planar
from taylor import Taylor
from threebody import pythagorean, reference_grid

# ---------------------------------------------------------------------------
# Small dense linear algebra on lists of lists (12 x 12 here)


def mat_mul(a, b):
    bt = list(zip(*b))
    return [[sum(x * y for x, y in zip(row, col)) for col in bt] for row in a]


def mat_vec(a, v):
    return [sum(x * y for x, y in zip(row, v)) for row in a]


def transpose(a):
    return [list(r) for r in zip(*a)]


def mat_add(a, b, s=1.0):
    return [[x + s * y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]


def identity(n):
    return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]


def solve(a, b):
    """Solve a x = b for x, where b is a vector or a matrix (list of rows),
    by Gaussian elimination with partial pivoting."""
    n = len(a)
    vec = not isinstance(b[0], list)
    B = [[x] for x in b] if vec else [list(r) for r in b]
    A = [list(r) for r in a]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(A[r][c]))
        A[c], A[piv] = A[piv], A[c]
        B[c], B[piv] = B[piv], B[c]
        p = A[c][c]
        for r in range(c + 1, n):
            f = A[r][c] / p
            if f:
                A[r] = [x - f * y for x, y in zip(A[r], A[c])]
                B[r] = [x - f * y for x, y in zip(B[r], B[c])]
    X = [None] * n
    for r in range(n - 1, -1, -1):
        X[r] = [(bb - sum(A[r][j] * X[j][k] for j in range(r + 1, n))) / A[r][r]
                for k, bb in enumerate(B[r])]
    return [x[0] for x in X] if vec else X


def min_norm_corrections(D, e, F=None):
    """The smallest phi_0..phi_N with phi_{k+1} - D_k phi_k = -e_k.

    D: list of N matrices, e: list of N vectors.  Builds the block
    tridiagonal A A^T (diagonal D_k D_k^T + I, off-diagonal -D_{k+1}^T
    above and -D_{k+1} below) and solves it by the block Thomas algorithm.

    With F (the vector field f_k at the end of each segment), segment k may
    also change its length by tau_k: the constraint becomes
    phi_{k+1} - D_k phi_k - f_k tau_k = -e_k, the diagonal gains f_k f_k^T,
    and tau_k = -f_k . lambda_k.  Returns (phi, tau) in that case.
    """
    n = len(D)
    d = len(e[0])
    I = identity(d)
    r = [[-x for x in ek] for ek in e]
    diag = [mat_add(mat_mul(Dk, transpose(Dk)), I) for Dk in D]
    if F is not None:
        diag = [mat_add(B, [[a * b for b in f] for a in f]) for B, f in zip(diag, F)]
    # forward elimination: lower block (k, k-1) is -D_k, upper (k-1, k) is -D_k^T
    Bp = [diag[0]]
    rp = [r[0]]
    for k in range(1, n):
        lower = [[-x for x in row] for row in D[k]]
        upper = transpose(lower)
        m = transpose(solve(Bp[k - 1], transpose(lower)))  # lower @ Bp^-1 (Bp symmetric)
        Bp.append(mat_add(diag[k], mat_mul(m, upper), -1.0))
        rp.append([a - b for a, b in zip(r[k], mat_vec(m, rp[k - 1]))])
    lam = [None] * n
    lam[n - 1] = solve(Bp[n - 1], rp[n - 1])
    for k in range(n - 2, -1, -1):
        upper = transpose([[-x for x in row] for row in D[k + 1]])
        rhs = [a - b for a, b in zip(rp[k], mat_vec(upper, lam[k + 1]))]
        lam[k] = solve(Bp[k], rhs)
    # phi = A^T lambda: phi_k = -D_k^T lambda_k + lambda_{k-1}
    phi = []
    for k in range(n + 1):
        v = [0.0] * d
        if k < n:
            v = [-x for x in mat_vec(transpose(D[k]), lam[k])]
        if k > 0:
            v = [a + b for a, b in zip(v, lam[k - 1])]
        phi.append(v)
    if F is not None:
        return phi, [-sum(a * b for a, b in zip(f, l)) for f, l in zip(F, lam)]
    return phi


# ---------------------------------------------------------------------------
# Flow maps and their Jacobians


def flow(sys, state, dt, rtol=1e-12):
    """The time-dt flow of a 12-vector state (q..., v...) in doubles."""
    d = len(state) // 2
    q, v, _, _ = dopri5(sys.accel, tuple(state[:d]), tuple(state[d:]), dt,
                        rtol=rtol, atol=rtol * 1e-2)
    return list(q) + list(v)


def flow_jacobian(sys, state, dt, rtol=1e-11):
    """D = d Phi / d state from the variational equations: the state plus
    one tangent vector per coordinate, integrated together."""
    P = Planar(sys)
    d = len(state) // 2
    n2 = 2 * d

    def force(Q):
        q = Q[:d]
        out = list(P.accel(q))
        for j in range(n2):
            out.extend(P.jvp(q, Q[d * (j + 1):d * (j + 2)]))
        return tuple(out)

    Q0 = list(state[:d])
    V0 = list(state[d:])
    for j in range(n2):
        e = [0.0] * n2
        e[j] = 1.0
        Q0 += e[:d]
        V0 += e[d:]
    Q, V, _, _ = dopri5(force, tuple(Q0), tuple(V0), dt, rtol=rtol, atol=rtol * 1e-2)
    cols = [list(Q[d * (j + 1):d * (j + 2)]) + list(V[d * (j + 1):d * (j + 2)])
            for j in range(n2)]
    return transpose(cols)


def taylor_flow(tay, state, dt):
    """The time-dt flow in Decimal (074's integrator)."""
    d = len(state) // 2
    q, v, _ = tay.run(state[:d], state[d:], dt)
    return list(q) + list(v)


# ---------------------------------------------------------------------------
# Refinement


def pseudo_orbit(sys, q0, v0, t_end, dt, rtol):
    """The cheap run: Dormand-Prince at rtol, sampled every dt."""
    return [list(q) + list(v) for _, q, v in reference_grid(sys, q0, v0, t_end, rtol, dt)]


def steps_of(dt, n):
    """Segment lengths: dt is one number for a uniform grid, or a list."""
    return [dt] * n if isinstance(dt, (int, float)) else list(dt)


def errors_float(sys, orbit, dt):
    h = steps_of(dt, len(orbit) - 1)
    return [[a - b for a, b in zip(orbit[k + 1], flow(sys, orbit[k], float(h[k])))]
            for k in range(len(orbit) - 1)]


def errors_taylor(tay, orbit, dt):
    h = steps_of(dt, len(orbit) - 1)
    with localcontext() as ctx:
        ctx.prec = tay.prec
        return [[a - b for a, b in zip(orbit[k + 1], taylor_flow(tay, orbit[k], h[k]))]
                for k in range(len(orbit) - 1)]


def encounter_grid(sys, q0, v0, t_end, rtol, dt=0.2, near=0.02, split=8):
    """Segment lengths: dt, except that a segment in which the cheap run
    brings two bodies within `near` is cut into `split` pieces.  Close
    encounters make the segment flow map strongly nonlinear, and Newton's
    linearisation then fails on long segments."""
    out = []
    q, v = tuple(q0), tuple(v0)
    for _ in range(round(t_end / dt)):
        rmin = [float('inf')]

        def ob(t, qq, vv):
            rmin[0] = min(rmin[0], sys.min_distance(qq))
        q, v, _, _ = dopri5(sys.accel, q, v, dt, rtol=rtol, atol=rtol * 1e-2, observe=ob)
        out += [dt / split] * split if rmin[0] < near else [dt]
    return out


def pseudo_orbit_on(sys, q0, v0, steps, rtol):
    """The cheap run, restarted at each grid point of a non-uniform grid."""
    q, v = tuple(q0), tuple(v0)
    out = [list(q) + list(v)]
    for h in steps:
        q, v, _, _ = dopri5(sys.accel, q, v, h, rtol=rtol, atol=rtol * 1e-2)
        out.append(list(q) + list(v))
    return out


def biggest(e):
    """(size, segment) of the largest one-step error."""
    sizes = [max(abs(x) for x in ek) for ek in e]
    k = max(range(len(sizes)), key=lambda i: sizes[i])
    return sizes[k], k


def vector_field(sys, state):
    d = len(state) // 2
    return list(state[d:]) + list(sys.accel(tuple(state[:d])))


def refine_flow(sys, orbit, dt, float_iters=6, taylor_iters=4,
                prec=34, order=28, give_up=0.05, retime=True, log=None):
    """Two-phase Newton refinement of a pseudo-orbit (list of 12-vectors).

    Each iteration recomputes the Jacobians at the current orbit (full
    Newton).  Newton's error is not monotone -- the first step on a long
    window often makes the largest one-step error *bigger* before the next
    step collapses it -- so a full step is taken unless it makes that error
    more than 10x worse (then it is halved), the best orbit seen is kept, and
    a phase ends when an iteration gains less than 2x.  Phase 1 measures
    errors with the double-precision flow, whose floor is ~1e-12 (higher at
    close encounters); phase 2 with 074's Taylor flow.

    With retime, each segment's length may change too (Quinlan & Tremaine
    1992): a pseudo-orbit that runs slightly fast or slow, as every
    energy-drifting integrator does, is then shadowed by a true orbit
    sampled at slightly different times, instead of one forced to the same
    clock, whose position correction grows along the orbit.

    Returns a dict: refined orbit (Decimals), the segment lengths, the error history
    [(phase, max error, worst segment)], delta (max distance in position
    from the input), and converged (errors below 10^(12 - prec) without
    moving more than give_up).
    """
    tay = Taylor(sys.m, prec=prec, order=order)
    hist = []
    steps = steps_of(dt, len(orbit) - 1)

    def run_phase(name, p, errors_of, iters, add, target):
        nonlocal steps
        e = errors_of(p, steps)
        size, k = biggest(e)
        size = float(size)  # Decimal in the Taylor phase; compare as floats
        hist.append((name, size, k))
        if log:
            log(hist[-1])
        best = (size, p, steps)
        gained = True
        for it in range(iters):
            if size < target or position_gap(p, orbit) > give_up:
                break
            if it >= 3 and not gained:
                break
            pf = [[float(x) for x in pk] for pk in p]
            D = [flow_jacobian(sys, pk, float(hk)) for pk, hk in zip(pf[:-1], steps)]
            ef = [[float(x) for x in ek] for ek in e]
            if retime:
                F = [vector_field(sys, pk) for pk in pf[1:]]
                phi, tau = min_norm_corrections(D, ef, F)
            else:
                phi, tau = min_norm_corrections(D, ef), [0.0] * len(D)
            step = 1.0
            for _ in range(6):
                trial = [add(pk, fk, step) for pk, fk in zip(p, phi)]
                trial_steps = [h + type(h)(step) * type(h)(t) for h, t in zip(steps, tau)]
                e_t = errors_of(trial, trial_steps)
                size_t, k_t = biggest(e_t)
                size_t = float(size_t)
                if size_t < 10 * size:
                    break
                step /= 2
            gained = size_t < 0.5 * size
            p, e, size, k, steps = trial, e_t, size_t, k_t, trial_steps
            hist.append((name, size, k))
            if log:
                log(hist[-1])
            if size < best[0]:
                best = (size, p, steps)
        steps = best[2]
        return best[1], best[0]

    p = [list(x) for x in orbit]
    p, _ = run_phase('double', p, lambda p, h: errors_float(sys, p, h), float_iters,
                     lambda pk, fk, s: [a + s * b for a, b in zip(pk, fk)], 3e-12)
    with localcontext() as ctx:
        ctx.prec = prec
        target = 10.0 ** (12 - prec)
        pd = [[Decimal(x) for x in pk] for pk in p]
        # segment lengths need the digits too, but rounded to the working
        # precision: Decimal(0.2) has 55 digits, and Taylor.run's loop
        # `while t < t_end` never ends if t_end has more digits than t can hold
        steps = [+Decimal(h) for h in steps]
        pd, size = run_phase(
            'taylor', pd, lambda p, h: errors_taylor(tay, p, h), taylor_iters,
            lambda pk, fk, s: [a + Decimal(s) * Decimal(b) for a, b in zip(pk, fk)],
            target)
    delta = position_gap(pd, orbit)
    return {'orbit': pd, 'steps': steps, 'history': hist, 'delta': delta,
            'max_error': float(size),
            'retimed': max(abs(float(a) - b) for a, b in zip(grid_times(steps, len(steps)),
                                                         grid_times(dt, len(steps)))),
            'converged': size < target and delta <= give_up}


def position_gap(a, b, d=6):
    """Max over the grid of the max position difference (as a float)."""
    return max(float(max(abs(Decimal(x) - Decimal(y)) for x, y in zip(pa[:d], pb[:d])))
               for pa, pb in zip(a, b))


def referee(sys, start, t_end, dt, prec=40, order=32):
    """The true orbit from `start`, at prec digits, on the same grid (dt a
    number or a list of segment lengths), one Taylor run per segment."""
    tay = Taylor(sys.m, prec=prec, order=order)
    h = steps_of(dt, round(t_end / dt) if isinstance(dt, (int, float)) else len(dt))
    with localcontext() as ctx:
        ctx.prec = prec
        p = [Decimal(x) if not isinstance(x, Decimal) else x for x in start]
        out = [p]
        for hk in h:
            p = taylor_flow(tay, p, hk)
            out.append(p)
    return out


def grid_times(dt, n):
    t, out = 0.0, [0.0]
    for h in steps_of(dt, n):
        t += float(h)
        out.append(round(t, 9))
    return out


def gaps_by_time(a, b, dt, d=6):
    times = grid_times(dt, min(len(a), len(b)) - 1)
    return [(t, float(max(abs(Decimal(x) - Decimal(y)) for x, y in zip(pa[:d], pb[:d]))))
            for t, pa, pb in zip(times, a, b)]


def taylor_at(tay, state, times):
    """Positions of the true orbit from `state` at increasing times (floats
    or Decimals, all >= 0), read off the Taylor polynomials."""
    d = len(state) // 2
    with localcontext() as ctx:
        ctx.prec = tay.prec
        q, v = list(state[:d]), list(state[d:])
        t, out, todo = Decimal(0), [], [+Decimal(s) for s in times]
        while len(out) < len(todo):
            X, V = tay.coefficients(q, v)
            h = tay.step_size(X, V)
            while len(out) < len(todo) and todo[len(out)] <= t + h:
                out.append([tay.evaluate(x, todo[len(out)] - t) for x in X])
            q = [tay.evaluate(x, h) for x in X]
            v = [tay.evaluate(u, h) for u in V]
            t += h
    return out


def gaps_inside(sys, shadow, cheap, steps, retimed, rtol, prec=40, order=32, d=6):
    """Compare the two orbits at every integration step of the cheap run, not
    only at segment ends: [(shadow time, gap, apart, pair_gap)].  gap is the
    position gap of gaps_by_time, apart is the distance between the cheap
    run's two closest bodies, and pair_gap is how far that pair's separation
    vector is from the shadow's (largest component).

    Each segment of the cheap run is repeated from its start, which
    reproduces it exactly.  A step at fraction s of the cheap segment is
    paired with the shadow at fraction s of the re-timed segment, so at a
    segment end the pairing is the one gaps_by_time uses."""
    tay = Taylor(sys.m, prec=prec, order=order)
    starts = grid_times(retimed, len(retimed))
    out = []
    for k, (h, hr) in enumerate(zip(steps, retimed)):
        seen = []
        dopri5(sys.accel, tuple(cheap[k][:d]), tuple(cheap[k][d:]), h, rtol=rtol,
               atol=rtol * 1e-2, observe=lambda t, q, v: seen.append((t / h, q)))
        times = [Decimal(s) * Decimal(hr) for s, _ in seen]
        for t, (_, q), true_q in zip(times, seen, taylor_at(tay, shadow[k], times)):
            off = [float(a - Decimal(b)) for a, b in zip(true_q, q)]
            apart, i, j = min((math.hypot(q[2 * j] - q[2 * i], q[2 * j + 1] - q[2 * i + 1]), i, j)
                              for i in range(d // 2) for j in range(i + 1, d // 2))
            out.append((starts[k] + float(t), max(abs(x) for x in off), apart,
                        max(abs(off[2 * j + c] - off[2 * i + c]) for c in (0, 1))))
    return out


def every_step(ends, inside):
    """All measured (time, gap) points: segment ends, the start included,
    and the cheap run's steps inside the segments."""
    return sorted(ends + [(t, g) for t, g, _, _ in inside])


# ---------------------------------------------------------------------------
# Demo


def nearest(gaps, t):
    return min(gaps, key=lambda z: abs(z[0] - t))[1]


def shadow_run(sys, q0, v0, rtol, t_end, split=True, retime=True, log=None):
    """Cheap run at rtol, refined, then refereed.  Returns a dict."""
    steps = encounter_grid(sys, q0, v0, t_end, rtol) if split else [0.2] * round(t_end / 0.2)
    cheap = pseudo_orbit_on(sys, q0, v0, steps, rtol)
    res = refine_flow(sys, cheap, steps, float_iters=8, retime=retime, log=log)
    shadow = referee(sys, res['orbit'][0], t_end, res['steps'])
    truth = referee(sys, list(q0) + list(v0), t_end, steps)
    return {'res': res, 'segments': len(steps),
            'inside': gaps_inside(sys, shadow, cheap, steps, res['steps'], rtol),
            'to_cheap': gaps_by_time(shadow, cheap, res['steps']),
            'to_refined': max(g for _, g in gaps_by_time(shadow, res['orbit'], res['steps'])),
            'same_start': gaps_by_time(truth, cheap, steps)}


def main(long=False):
    sys, q0, v0 = pythagorean()
    print('Pythagorean problem: cheap Dormand-Prince runs, and true orbits that shadow them')
    print('(segments of 0.2, cut into 8 where two bodies come within 0.02; '
          'segment lengths re-timed)')
    cases = [(1e-6, 30.0)] + ([(1e-7, 40.0), (1e-8, 50.0)] if long else [])
    for rtol, t_end in cases:
        out = shadow_run(sys, q0, v0, rtol, t_end)
        res = out['res']
        print(f'\n  rtol {rtol:.0e}, t = 0..{t_end:g} ({out["segments"]} segments):')
        print('    refinement, largest one-step error: '
              + ', '.join(f'{e:.0e}' for _, e, _ in res['history']))
        print(f'    converged: {res["converged"]}; segment times moved by at most '
              f'{res["retimed"]:.1e}')
        print(f'    referee: the 40-digit true orbit from the refined start is within '
              f'{out["to_refined"]:.0e} of the refined orbit')
        ss = next((t for t, g in out['same_start'] if g > 1e-2), None)
        print(f'    the true orbit of the cheap run\'s own start leaves it (1e-2) at t = {ss}')
        times = [t for t in range(0, int(t_end) + 1, 5)]
        print('    distance from the cheap run:   t ' + ''.join(f'{t:>7}' for t in times))
        print('      same-start true orbit         '
              + ''.join(f'{nearest(out["same_start"], t):>7.0e}' for t in times))
        print('      shadowing true orbit          '
              + ''.join(f'{nearest(out["to_cheap"], t):>7.0e}' for t in times))
        for name, gaps in (('at segment ends', out['to_cheap']),
                           ('at every step', every_step(out['to_cheap'], out['inside']))):
            print(f'    shadow distance {name:<16}max {max(g for _, g in gaps):.1e}, '
                  f'min {min(g for _, g in gaps):.1e} ({len(gaps)} points)')
        t, g, apart, pair_gap = min(out['inside'], key=lambda z: z[2])
        print(f'    closest encounter, t = {t:.1f}: bodies {apart:.1e} apart, shadow {g:.1e} away, '
              f'separation off by {pair_gap:.1e}')
    if long:
        print('\n  without the two fixes (uniform 0.2 segments, no re-timing), rtol 1e-6:')
        out = shadow_run(sys, q0, v0, 1e-6, 30.0, split=False, retime=False)
        res = out['res']
        print('    refinement, largest one-step error: '
              + ', '.join(f'{e:.0e}@t={k * 0.2:.1f}' for _, e, k in res['history']))
        print(f'    converged: {res["converged"]}')


if __name__ == '__main__':
    main(long='--long' in _sys.argv)
