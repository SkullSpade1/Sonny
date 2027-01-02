"""077 -- Growing the guesses (copied verbatim from experiments/077-growing/main.py).

067 guessed invariants from sampled runs: every relation of up to three
weighted monomials that holds on all samples, pruned by Houdini.  It could
not prove `sumdown`, whose invariant has five monomials.  Here the grammar
starts at one monomial and gains one more only when the proof fails:

  1. guess the relations of this size that hold on the sampled runs;
  2. let Houdini prune everything guessed so far;
  3. if the invariant still admits loop exits that break the postcondition,
     go to the next size.

Two versions of step 1 are compared from the second size on:

  * blind  -- keep every relation that holds on the samples;
  * guided -- keep only those that are false at one or more of the bad exits
              left by the previous size.

A failed proof does not say whether the triple is wrong or the grammar too
small.  A sampled run that exits with the postcondition false settles it:
the triple is refuted and there is nothing to grow for.  Fresh runs are added
before every growth, because growing for a wrong triple is the costly mistake.
065's fixpoint is the referee and is never consulted by the search.
"""
import itertools
import math
import random
import sys
import time

from hoare import Machine, parse_formula, show
from templates import (
    BENCHMARKS, COEFFS, Bench, all_monomial_values, entry_filter, guess,
    head_samples, monomial_columns, monomials, satisfiable_family,
)

MAX_SIZE = 5
CONSTS = (-1, 0, 1)
RUNS = 8


def grammar_size(n_names, terms):
    """Number of relations with exactly `terms` monomials."""
    mons = n_names + n_names * (n_names + 1) // 2
    half = len(COEFFS) ** terms // 2  # the first coefficient is positive
    return math.comb(mons, terms) * half * len(CONSTS)


def wide_mask(bench, cs, idx, target):
    """067's fast_mask for any number of monomials."""
    cols = monomial_columns(bench)
    m = 1 << bench.mach.bits
    t = target % m
    vals = [0] * len(cols[0])
    for c, i in zip(cs, idx):
        vals = [v + c * a for v, a in zip(vals, cols[i])]
    return int(''.join('1' if v % m == t else '0' for v in reversed(vals)), 2)


def relations(bench, samples, terms):
    """Yield (coeffs, monomial indices, k) for every relation with exactly
    `terms` monomials that holds on all samples, modulo the word size."""
    m = 1 << bench.mach.bits
    sp = bench.problem.space
    rows = [all_monomial_values(bench)[sp.index[sp.key(st)]] for st in samples]
    consts = {k % m: k for k in CONSTS}
    signs = [cs for cs in itertools.product(COEFFS, repeat=terms) if cs[0] > 0]
    for idx in itertools.combinations(range(len(rows[0])), terms):
        sub = [[row[i] for i in idx] for row in rows]
        first, rest = sub[0], sub[1:]
        for cs in signs:
            v = sum(map(int.__mul__, cs, first)) % m
            if v in consts and all(
                    sum(map(int.__mul__, cs, r)) % m == v for r in rest):
                yield cs, idx, consts[v]


def candidate(bench, cs, idx, k):
    """The (text, formula) pair for one relation, with its mask cached."""
    mons = monomials(bench.names)
    expr = None
    for c, i in zip(cs, idx):
        term = mons[i][0] if c == 1 else ('mul', ('num', c), mons[i][0])
        expr = term if expr is None else ('add', expr, term)
    f = ('eq', expr, ('num', k))
    if f not in bench._mask_cache:
        bench._specs[f] = (cs, idx, bench.mach.wrap(k))
        bench._mask_cache[f] = wide_mask(bench, cs, idx, k)
    return f'{show(expr)} == {k}', f


class Step:
    """What happened at one grammar size."""

    def __init__(self, size, tried, hold, pool, kept, bad, seconds):
        self.size = size
        self.tried = tried      # relations enumerated at this size
        self.hold = hold        # of those, true on every sample
        self.pool = pool        # candidates given to Houdini, all sizes
        self.kept = kept        # candidates Houdini kept
        self.bad = bad          # bad exits the invariant still admits
        self.seconds = seconds


class Outcome:
    def __init__(self, status, steps, verdict, kept):
        self.status = status    # 'proved', 'refuted' or 'gave up'
        self.steps = steps
        self.verdict = verdict  # of the last proof attempt, or None
        self.kept = kept        # (text, formula) pairs Houdini kept

    @property
    def size(self):
        return self.steps[-1].size if self.steps else 0

    @property
    def unsound(self):
        return self.status == 'proved' and not self.verdict.valid


def refuted(bench, samples):
    """Did a sampled run leave the loop with the postcondition false?"""
    sp = bench.problem.space
    bad = ~bench.problem.b & ~bench.post_mask
    return any(bad >> sp.index[sp.key(st)] & 1 for st in samples)


def grow(bench, pre_mask, rng, guided=True, runs=RUNS, max_size=MAX_SIZE,
         fresh=True):
    """Try to prove the triple, adding one monomial each time Houdini fails.

    fresh: also add `runs` new sampled runs before each growth."""
    samples = head_samples(bench, pre_mask, runs, rng)
    if refuted(bench, samples):
        return Outcome('refuted', [], None, [])
    # 067's bounds and orderings; no relations yet
    pool = entry_filter(bench, guess(bench, samples, max_terms=0), pre_mask)
    steps = []
    bad = None  # no failed proof to be guided by yet
    for size in range(1, max_size + 1):
        t0 = time.perf_counter()
        if fresh and size > 1:
            samples = samples + [st for st in head_samples(bench, pre_mask, runs, rng)
                                 if st not in samples]
            if refuted(bench, samples):
                return Outcome('refuted', steps, None, [])
        hold = 0
        new = []
        for rel in relations(bench, samples, size):
            hold += 1
            text, f = candidate(bench, *rel)
            if guided and bad is not None and not bad & ~bench._mask_cache[f]:
                continue  # true at every bad exit: cannot repair the proof
            new.append((text, f))
        pool = pool + entry_filter(bench, new, pre_mask)
        v = bench.prove(bench.masks(pool), pre_mask)
        bad = v.result.inv & ~bench.problem.b & ~bench.post_mask
        steps.append(Step(size, grammar_size(len(bench.names), size), hold,
                          len(pool), len(v.result.kept),
                          bench.problem.space.count(bad),
                          time.perf_counter() - t0))
        if v.proved:
            break
    kept = [pool[k] for k in v.result.kept]
    return Outcome('proved' if v.proved else 'gave up', steps, v, kept)


def family(bench, guided, seed):
    """grow() over the benchmark's precondition family:
    [(precondition text, valid by the referee, Outcome)]."""
    out = []
    for src, f in satisfiable_family(bench):
        pm = bench.problem.space.mask(f)
        o = grow(bench, pm, random.Random(seed), guided)
        out.append((src, pm & ~bench.exact == 0, o))
    return out


def main():
    mach = Machine(3)
    print(f'machine: {mach.bits}-bit words, {RUNS} sampled runs per proof, '
          f'grammar sizes 1..{MAX_SIZE}')
    print()

    print('sumdown {n >= 0}, one grammar size at a time:')
    need = parse_formula('s + s + i * (i + 1) == n * (n + 1)')
    for label, guided in (('blind', False), ('guided', True)):
        b = Bench('sumdown', mach)  # fresh, so no mask is already cached
        o = grow(b, b.pre_mask, random.Random(77), guided)
        print(f'  {label}: {o.status} at size {o.size}, '
              f'valid by the referee: {o.verdict.valid}')
        print(f'    {"size":>4} {"tried":>8} {"hold":>6} {"pool":>6} '
              f'{"kept":>6} {"bad exits":>10} {"seconds":>8}')
        for s in o.steps:
            print(f'    {s.size:>4} {s.tried:>8} {s.hold:>6} {s.pool:>6} '
                  f'{s.kept:>6} {s.bad:>10} {s.seconds:>8.2f}')
        target = b.problem.space.mask(need)
        same = [t for t, f in o.kept if b.masks([(t, f)])[0] == target]
        print(f'    kept relations equivalent to {show(need)}: {len(same)}')
        for t in same[:3]:
            print(f'      {t}')
    print()

    print('all eight benchmarks over their precondition families:')
    for label, guided in (('blind', False), ('guided', True)):
        print(f'  {label}')
        print(f'    {"bench":<10} {"valid":>5} {"proved":>6}  '
              f'{"proved at size 1/2/3/4/5":<25} {"invalid":>7} {"refuted":>7} '
              f'{"gave up":>7} {"unsound":>7} {"max pool":>8} {"seconds":>8}')
        tot = [0] * 6
        secs = 0.0
        missed = []
        for name in BENCHMARKS:
            b = Bench(name, mach)
            t0 = time.perf_counter()
            rows = family(b, guided, 77)
            dt = time.perf_counter() - t0
            at = [sum(o.status == 'proved' and o.size == k for _, _, o in rows)
                  for k in range(1, MAX_SIZE + 1)]
            cells = [sum(v for _, v, _ in rows), sum(at),
                     sum(not v for _, v, _ in rows),
                     sum(o.status == 'refuted' for _, _, o in rows),
                     sum(o.status == 'gave up' for _, _, o in rows),
                     sum(o.unsound for _, _, o in rows)]
            tot = [a + c for a, c in zip(tot, cells)]
            secs += dt
            pool = max((s.pool for _, _, o in rows for s in o.steps), default=0)
            print(f'    {name:<10} {cells[0]:>5} {cells[1]:>6}  '
                  f'{"/".join(map(str, at)):<25} {cells[2]:>7} {cells[3]:>7} '
                  f'{cells[4]:>7} {cells[5]:>7} {pool:>8} {dt:>8.1f}')
            missed += [(name, src, 'valid' if v else 'invalid')
                       for src, v, o in rows if o.status == 'gave up']
        print(f'    {"total":<10} {tot[0]:>5} {tot[1]:>6}  {"":<25} '
              f'{tot[2]:>7} {tot[3]:>7} {tot[4]:>7} {tot[5]:>7} {"":>8} '
              f'{secs:>8.1f}')
        for name, src, v in missed:
            print(f'    gave up: {name} {{{src}}} ({v})')
    print()

    print('the same, guided, with other sampling seeds:')
    print(f'  {"seed":>4} {"proved":>6} {"refuted":>7} {"gave up":>7} {"unsound":>7}')
    benches = [Bench(name, mach) for name in BENCHMARKS]
    for seed in range(5):
        rows = [o for b in benches for _, _, o in family(b, True, seed)]
        cells = [sum(o.status == st for o in rows)
                 for st in ('proved', 'refuted', 'gave up')]
        print(f'  {seed:>4} {cells[0]:>6} {cells[1]:>7} {cells[2]:>7} '
              f'{sum(o.unsound for o in rows):>7}')
    print()

    print('sumdown {n >= 0} with fewer runs, 20 seeds each:')
    print(f'  {"runs":>4} {"":<7} {"proved":>6} {"median pool":>12} '
          f'{"max pool":>9} {"seconds":>8}')
    for runs in (1, 2, 8):
        for label, guided in (('blind', False), ('guided', True)):
            b = Bench('sumdown', mach)
            t0 = time.perf_counter()
            os = [grow(b, b.pre_mask, random.Random(seed), guided, runs)
                  for seed in range(20)]
            pools = sorted(o.steps[-1].pool for o in os)
            print(f'  {runs:>4} {label:<7} {sum(o.status == "proved" for o in os):>3}/20 '
                  f'{(pools[9] + pools[10]) / 2:>12.1f} {pools[-1]:>9} '
                  f'{time.perf_counter() - t0:>8.1f}')
    print()

    print('relations at each grammar size, by number of variables:')
    print(f'  {"vars":>4} ' + ''.join(f'{s:>13}' for s in range(1, 8)))
    for n in (2, 3, 4, 5):
        print(f'  {n:>4} ' + ''.join(f'{grammar_size(n, s):>13}'
                                     for s in range(1, 8)))


def long_main():
    """The cost of growing for a wrong triple that the first runs missed."""
    b = Bench('mult', Machine(3))
    pm = b.problem.space.mask(parse_formula('m >= 0 && n <= 0'))
    print('mult {m >= 0 && n <= 0}, invalid, guided:')
    for fresh in (True, False):
        t0 = time.perf_counter()
        o = grow(b, pm, random.Random(77), fresh=fresh)
        print(f'  fresh runs before each growth: {fresh}: {o.status} after '
              f'{len(o.steps)} failed proofs, {time.perf_counter() - t0:.1f}s')
        for s in o.steps:
            print(f'    size {s.size}: {s.tried} tried, {s.hold} hold, '
                  f'pool {s.pool}, {s.seconds:.2f}s', flush=True)


if __name__ == '__main__':
    long_main() if '--long' in sys.argv[1:] else main()
