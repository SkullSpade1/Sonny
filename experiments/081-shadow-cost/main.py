"""081 -- Comparing integrators by shadow distance at equal cost.

After a while, a run of a chaotic problem is far from the true orbit of its
own start, whatever the integrator, so that error says little.  075 and 080
measured the shadow distance instead: how far the run is from the nearest
true orbit found.  Here three integrators are compared by it on the
Pythagorean problem, over the same window and at the same number of force
evaluations:

  * dopri5 -- 070's adaptive Dormand-Prince;
  * verlet -- 069's Verlet with a step proportional to the shortest pair's
              orbital time, which is 070's naive adaptive Verlet for N bodies;
  * logh   -- 071's logarithmic-Hamiltonian leapfrog.

The refinement and the referee are 075's, and the escape summary and the
true orbit are 080's.  Only the cheap run differs: each integrator runs
without interruption, so that it pays for nothing but its own steps, and the
segments are cut afterwards at steps it took anyway.
"""
import math
import sys as _sys
import time
from decimal import Decimal
from multiprocessing import Pool

import flow_shadow as S
from adaptive import Counted, dopri5
from ejection import escape_summary, named, true_orbit
from taylor import Taylor
from threebody import conservation, escaper, logh_nbody, pythagorean

T_END = 70.0
METHODS = ('dopri5', 'verlet', 'logh')
BUDGETS = (50_000, 100_000, 200_000)

# (method, setting, budget).  The setting is the tolerance, the fraction of
# the pair's orbital time, or the step in fictitious time.  Each was picked
# only for what it spends over the whole window.  The largest budget has two
# settings per method, to show how much the results move at one cost.
ROWS = (
    ('dopri5', 3.25e-8, 50_000), ('verlet', 6.3e-3, 50_000), ('logh', 3.75e-2, 50_000),
    ('dopri5', 1.45e-10, 100_000), ('verlet', 2.88e-3, 100_000), ('logh', 2.25e-2, 100_000),
    ('dopri5', 3.3e-11, 200_000), ('verlet', 1.36e-3, 200_000), ('logh', 9.11e-3, 200_000),
    ('dopri5', 1e-11, 200_000), ('verlet', 1.38e-3, 200_000), ('logh', 8.9e-3, 200_000),
)


# ---------------------------------------------------------------------------
# The cheap runs


def pair_time(sys, q):
    """sqrt(r^3 / (m_i + m_j)) for the pair where it is shortest."""
    return min(math.sqrt(math.dist(sys.body(q, i), sys.body(q, j)) ** 3 / (sys.m[i] + sys.m[j]))
               for i in range(sys.n) for j in range(i + 1, sys.n))


def adaptive_verlet(force, sys, q, v, t_end, eta, observe):
    """069's Verlet with h = eta * pair_time.  The force at the end of a step
    is kept for the next one, so a step costs one evaluation."""
    t, a = 0.0, force(q)
    while t < t_end:
        h = min(eta * pair_time(sys, q), t_end - t)
        half = tuple(x + h / 2 * y for x, y in zip(v, a))
        q = tuple(x + h * y for x, y in zip(q, half))
        a = force(q)
        v = tuple(x + h / 2 * y for x, y in zip(half, a))
        t += h
        observe(t, q, v)


def run(sys, q, v, method, setting, t_end):
    """([(t, q, v)] at the start and after every step, force evaluations).
    logh ends at its first step at or past t_end; the others land on it."""
    path = [(0.0, q, v)]

    def keep(*state):
        path.append(state)
    if method == 'logh':
        return path, logh_nbody(sys, q, v, t_end, setting, observe=keep)[3]
    F = Counted(sys.accel)
    if method == 'dopri5':
        dopri5(F, q, v, t_end, rtol=setting, atol=setting * 1e-2, observe=keep)
    else:
        adaptive_verlet(F, sys, q, v, t_end, setting, keep)
    return path, F.calls


def segments(sys, path, dt=0.2, near=0.02, split=8):
    """Indices that cut a run into 075's segments, at the first step past each
    grid time: dt long, or dt / split where two bodies come within near."""
    cuts, i, last = [0], 0, len(path) - 1

    def first_from(i, t):
        while i < last and path[i][0] < t - 1e-9:
            i += 1
        return i
    k = 1
    while i < last:
        j = max(i + 1, first_from(i, k * dt))
        k = math.floor(path[j][0] / dt + 1e-9) + 1
        if min(sys.min_distance(q) for _, q, _ in path[i:j + 1]) < near:
            t0, span = path[i][0], path[j][0] - path[i][0]
            inner = {first_from(i, t0 + span * c / split) for c in range(1, split)}
            cuts += sorted(inner - {i, j})
        cuts.append(j)
        i = j
    return cuts


# ---------------------------------------------------------------------------
# The shadow


def gaps(sys, shadow, path, cuts, lengths, prec=40, order=32):
    """[(shadow time, position gap)] at the start and every step of a run.
    As in 075, a step at fraction s of its segment is paired with the shadow
    at fraction s of the re-timed segment."""
    tay = Taylor(sys.m, prec=prec, order=order)
    d = 2 * sys.n
    out = S.gaps_by_time(shadow[:1], [path[0][1]], [])
    for k, t0 in enumerate(S.grid_times(lengths, len(lengths))[:-1]):
        a, b = cuts[k], cuts[k + 1]
        ta, span = path[a][0], path[b][0] - path[a][0]
        times = [Decimal((path[i][0] - ta) / span) * Decimal(lengths[k])
                 for i in range(a + 1, b + 1)]
        for t, q, true in zip(times, (path[i][1] for i in range(a + 1, b + 1)),
                              S.taylor_at(tay, shadow[k], times)):
            out.append((t0 + float(t), max(abs(float(x - Decimal(y)))
                                           for x, y in zip(true[:d], q))))
    return out


GROW = (10.0, 20.0, 30.0, 40.0, 50.0, 60.0)   # shorter windows for a second try


def refine(sys, cheap, lengths, limit=40, grow=()):
    """075's refinement, started from the cheap run itself, or with grow from
    the refined orbits of ever longer windows: each window's orbit replaces
    the cheap run up to there before the next is tried.  reached is the last
    window refined to 1e-7, which is not yet a shadow.  075's refinement stops
    when an iteration gains less than 2x, so it is resumed from its best orbit
    for as long as a whole pass at least halves the error.  Distances and clock
    shifts are always taken from the cheap run."""
    ends = S.grid_times(lengths, len(lengths))
    orbit, steps, reached = list(cheap), list(lengths), 0.0
    for t in grow:
        n = max((i for i, x in enumerate(ends) if x <= t + 1e-9), default=0)
        if 0 < n < len(lengths):
            r = S.refine_flow(sys, orbit[:n + 1], steps[:n], float_iters=10, taylor_iters=0)
            orbit[:n + 1] = [[float(x) for x in p] for p in r['orbit']]
            steps[:n] = [float(h) for h in r['steps']]
            if r['max_error'] > 1e-7:
                break
            reached = ends[n]
    history, before = [], math.inf
    while True:
        res = S.refine_flow(sys, orbit, steps, float_iters=8, taylor_iters=limit)
        history += res['history']
        used = sum(name == 'taylor' for name, _, _ in res['history']) - 1
        if res['converged'] or used == limit or res['max_error'] > before / 2:
            break
        before = res['max_error']
        orbit = [[float(x) for x in p] for p in res['orbit']]
        steps = [float(h) for h in res['steps']]
    res['history'] = history
    res['reached'] = reached
    res['moved'] = S.position_gap(res['orbit'], cheap)
    res['retimed'] = max(abs(a - b) for a, b in zip(S.grid_times(res['steps'], len(lengths)), ends))
    res['cut_short'] = not res['converged'] and used == limit
    res['converged'] = res['converged'] and res['moved'] <= 0.05
    return res


def shadow_case(method, setting, t_end, limit=40, grow=GROW):
    """One run, what it spent and ejected, and its shadow if one is found.
    A run that cannot be refined directly is tried again over growing windows.
    Refinement stops when it converges or stops gaining.  If it was still going
    at the limit of high-precision iterations, cut_short is set, and the result
    says nothing either way."""
    began = time.time()
    sys, q0, v0 = pythagorean()
    path, evals = run(sys, q0, v0, method, setting, t_end)
    watch, worst = conservation(sys, q0, v0)
    for state in path:
        watch(*state)
    cuts = segments(sys, path)
    lengths = [path[b][0] - path[a][0] for a, b in zip(cuts, cuts[1:])]
    cheap = [list(path[i][1]) + list(path[i][2]) for i in cuts]
    res = refine(sys, cheap, lengths, limit)
    grown = not res['converged'] and not res['cut_short']
    if grown:
        res = refine(sys, cheap, lengths, limit, grow)
    out = {'method': method, 'setting': setting, 'evals': evals, 'steps': len(path) - 1,
           'dE': worst['E'], 'segments': len(lengths), 'history': res['history'],
           'converged': res['converged'],
           'cut_short': res['cut_short'], 'grown': grown, 'reached': res['reached'], 'moved': res['moved'],
           'ejects': escape_summary([(t, escaper(sys, q, v)) for t, q, v in path]),
           'distance': None, 'shadow': None}
    if res['converged']:
        shadow, seen = true_orbit(sys, res['orbit'][0], res['steps'])
        every = gaps(sys, shadow, path, cuts, res['steps'])
        at, distance = max(every, key=lambda z: z[1])
        out.update(gaps=every, distance=distance, at=at, clock=res['retimed'],
                   at_ends=max(g for _, g in S.gaps_by_time(shadow, cheap, res['steps'])),
                   to_refined=max(g for _, g in S.gaps_by_time(shadow, res['orbit'],
                                                               res['steps'])),
                   shadow=escape_summary(seen))
    out['seconds'] = time.time() - began
    return out


# ---------------------------------------------------------------------------
# Demo


def _outcome(row):
    sys, q, v = pythagorean()
    path, evals = run(sys, q, v, row[0], row[1], T_END)
    watch, worst = conservation(sys, q, v)
    for state in path:
        watch(*state)
    return row, evals, worst['E'], escape_summary([(t, escaper(sys, *s)) for t, *s in path])


def _case(row):
    return row[2], shadow_case(row[0], row[1], T_END)


def main(long=False):
    sys, _, _ = pythagorean()
    print(f'Pythagorean problem, t = 0..{T_END:g} (the true orbit ejects mass 3, t = 59.8)')
    if not long:
        print(f'  {"budget":>7} {"method":<7} {"setting":>8} {"spent":>7} {"max|dE|":>8}  ejects')
        with Pool() as pool:
            for (m, x, b), evals, dE, seen in pool.imap(_outcome, ROWS, chunksize=1):
                print(f'  {b:>7} {m:<7} {x:>8.2e} {evals:>7} {dE:>8.1e}  {named(sys, seen)}')
        print('\n(--long looks for the shadows; over an hour on 4 cores)')
        return
    print(f'  {"budget":>7} {"method":<7} {"setting":>8} {"spent":>7} {"max|dE|":>8}  shadowed  '
          f'{"distance":>8} {"at t":>5} {"clock":>8}  {"run ejects":<19}shadow ejects')
    results = []
    with Pool() as pool:
        for b, r in pool.imap(_case, ROWS, chunksize=1):
            results.append((b, r))
            found = (f'{r["distance"]:>8.1e} {r["at"]:>5.1f} {r["clock"]:>8.1e}'
                     if r['converged'] else f'{"-":>8} {"-":>5} {"-":>8}')
            print(f'  {b:>7} {r["method"]:<7} {r["setting"]:>8.2e} {r["evals"]:>7} {r["dE"]:>8.1e}  '
                  f'{"yes" if r["converged"] else "cut off" if r["cut_short"] else "no":<8}  {found}  {named(sys, r["ejects"]):<19}'
                  + (named(sys, r['shadow']) if r['converged'] else '-'), flush=True)
    print('\nRefinement: largest one-step error after each iteration')
    for b, r in results:
        print(f'  {b} {r["method"]} {r["setting"]:.2e} ({r["segments"]} segments, {r["seconds"]:.0f} s'
              + (', over growing windows): ' if r['grown'] else '): ')
              + ', '.join(f'{e:.0e}' for _, e, _ in r['history'])
              + (f'; referee {r["to_refined"]:.0e}' if r['converged']
                 else f'; windows refined to 1e-7: 0..{r["reached"]:.0f}'))
    print('\nLargest shadow distance in each 10 time units')
    for b, r in results:
        if r['converged']:
            print(f'  {b:>7} {r["method"]:<7} {r["setting"]:>8.2e}' + ''.join(
                f'{max(g for t, g in r["gaps"] if e - 10 <= t <= e + 0.1):>8.0e}'
                for e in range(10, round(T_END) + 1, 10)))


if __name__ == '__main__':
    main(long='--long' in _sys.argv)
