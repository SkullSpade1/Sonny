"""080 -- Shadowing through the ejection (copied verbatim from experiments/080-ejection/main.py).

075 found true orbits that stay near cheap Dormand-Prince runs of the
Pythagorean problem, but stopped at t = 30, 40 and 50.  The true orbit
ejects mass 3 at about t = 60.  Here the same three runs go on past that,
with 075's method unchanged, and two questions are asked of each: is it still
shadowed, and does its shadow eject the same body?

A run "ejects" a body when 071's escape test holds at the end of the window.
The test is applied at every integration step, of the cheap run and of the
shadow.  It can flicker at first, because it compares the body's distance
with the size of the pair left behind, which changes along the pair's orbit.

The shadow is the 40-digit Taylor orbit from the refined start, which makes
no other use of the refinement.
"""
import sys as _sys
import time
from decimal import Decimal, localcontext
from multiprocessing import Pool

import flow_shadow as S
from adaptive import dopri5
from taylor import Taylor
from threebody import escaper, pythagorean


def escape_summary(seen):
    """(time the test first names the final body, final body) from
    [(t, body or None)], or (None, None) if it names nobody at the end."""
    last = seen[-1][1]
    if last is None:
        return None, None
    return next(t for t, b in seen if b == last), last


def cheap_escapes(sys, cheap, steps, rtol, d=6):
    """The escape test at every step of the cheap run.  Each segment is
    repeated from its start, which reproduces the run exactly."""
    out, t0 = [], 0.0
    for p, h in zip(cheap, steps):
        dopri5(sys.accel, tuple(p[:d]), tuple(p[d:]), h, rtol=rtol, atol=rtol * 1e-2,
               observe=lambda t, q, v: out.append((t0 + t, escaper(sys, q, v))))
        t0 += h
    return out


def true_orbit(sys, start, steps, prec=40, order=32, d=6):
    """075's referee, with the escape test at every Taylor step.
    Returns (states at segment ends, [(t, body or None)])."""
    tay = Taylor(sys.m, prec=prec, order=order)
    with localcontext() as ctx:
        ctx.prec = prec
        p = [Decimal(x) for x in start]
        orbit, seen, t0 = [p], [], 0.0
        for h in steps:
            q, v, _ = tay.run(p[:d], p[d:], h, observe=lambda t, q, v: seen.append(
                (t0 + float(t), escaper(sys, [float(x) for x in q], [float(x) for x in v]))))
            p = list(q) + list(v)
            orbit.append(p)
            t0 += float(h)
    return orbit, seen


def cheap_run(sys, q0, v0, rtol, t_end):
    """075's cheap run: (segment lengths, states at segment ends)."""
    steps = S.encounter_grid(sys, q0, v0, t_end, rtol)
    return steps, S.pseudo_orbit_on(sys, q0, v0, steps, rtol)


def shadow_case(sys, q0, v0, rtol, t_end, float_iters=8):
    """One cheap run, its shadow, and what each ejects.  taylor_iters is a
    limit: refinement stops as soon as it converges.  075's limit of 4 is too
    low for the longest window."""
    t = time.time()
    steps, cheap = cheap_run(sys, q0, v0, rtol, t_end)
    res = S.refine_flow(sys, cheap, steps, float_iters=float_iters, taylor_iters=8)
    shadow, seen = true_orbit(sys, res['orbit'][0], res['steps'])
    ends = S.gaps_by_time(shadow, cheap, res['steps'])
    gaps = S.every_step(ends, S.gaps_inside(sys, shadow, cheap, steps, res['steps'], rtol))
    at, worst = max(gaps, key=lambda z: z[1])
    return {'rtol': rtol, 't_end': t_end, 'segments': len(steps),
            'history': res['history'], 'converged': res['converged'],
            'retimed': res['retimed'], 'gaps': gaps, 'distance': worst, 'at': at,
            'to_refined': max(g for _, g in S.gaps_by_time(shadow, res['orbit'], res['steps'])),
            'cheap': escape_summary(cheap_escapes(sys, cheap, steps, rtol)),
            'shadow': escape_summary(seen), 'seconds': time.time() - t}


# ---------------------------------------------------------------------------
# Demo

TOLERANCES = (1e-6, 1e-7, 1e-8)       # 075's three runs
ON_TIME = 1e-11                       # a run that ejects at about t = 60
OWN_EJECTION = ((1e-6, 90.0), (1e-7, 90.0), (1e-8, 100.0))


def named(sys, summary):
    t, body = summary
    return 'none' if body is None else f'mass {sys.m[body]:g} (t = {t:.1f})'


def _case(args):
    return shadow_case(*pythagorean(), *args)


def main(long=False):
    sys, q0, v0 = pythagorean()
    print('Body ejected by each cheap run (the true orbit ejects mass 3, t = 59.8)')
    print(f'  {"rtol":>6}  {"by t = 70":<22}by t = 100')
    for rtol in TOLERANCES + (ON_TIME,):
        row = []
        for t_end in (70.0, 100.0):
            steps, cheap = cheap_run(sys, q0, v0, rtol, t_end)
            row.append(named(sys, escape_summary(cheap_escapes(sys, cheap, steps, rtol))))
        print(f'  {rtol:>6.0e}  {row[0]:<22}{row[1]}')
    if not long:
        print('\n(--long looks for the shadows; about 15 minutes on 4 cores)')
        return
    cases = [(r, 70.0) for r in TOLERANCES + (ON_TIME,)] + list(OWN_EJECTION)
    with Pool() as pool:
        results = list(pool.imap(_case, cases, chunksize=1))
    print('\nShadows')
    print(f'  {"rtol":>6} {"window":>7}  converged  {"distance":>8} {"at t":>6}  '
          f'{"clock":>7}  {"cheap run ejects":<20}{"shadow ejects":<20}')
    for r in results:
        print(f'  {r["rtol"]:>6.0e} {"0.." + format(r["t_end"], "g"):>7}  '
              f'{str(r["converged"]):<9}  {r["distance"]:>8.1e} {r["at"]:>6.1f}  '
              f'{r["retimed"]:>7.1e}  {named(sys, r["cheap"]):<20}{named(sys, r["shadow"]):<20}')
    print('\nRefinement, and the referee\'s distance from the refined orbit')
    for r in results:
        print(f'  {r["rtol"]:.0e}, 0..{r["t_end"]:g} ({r["segments"]} segments, '
              f'{r["seconds"]:.0f} s): '
              + ', '.join(f'{e:.0e}' for _, e, _ in r['history'])
              + f'; referee {r["to_refined"]:.0e}')
    print('\nLargest shadow distance in each 10 time units')
    print('  ' + ' ' * 15 + ''.join(f'{"to " + str(b):>8}' for b in range(10, 101, 10)))
    for r in results:
        row = [max((g for t, g in r['gaps'] if b - 10 <= t <= b), default=None)
               for b in range(10, round(r['t_end']) + 1, 10)]
        print(f'  {r["rtol"]:.0e}, 0..{r["t_end"]:<4g}' + ''.join(f'{g:>8.0e}' for g in row))


if __name__ == '__main__':
    main(long='--long' in _sys.argv)
