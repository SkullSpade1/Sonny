"""067 -- Invariant candidates (copied verbatim from experiments/067-templates/main.py).

066's Houdini was sound and optimal for its pool, and its one failure was a
missing template.  This experiment keeps Houdini as the pruner and the 065
fixpoint as the referee, and changes only where the candidates come from:

  * fixed   -- 066's generic pool: bounds, orderings, sums, products.
  * mined   -- read off the program text, the way a person derives an
               invariant by hand: the postcondition's conjuncts, the
               postcondition with an input replaced by a loop variable
               ("replace a constant by a variable"), the loop guard relaxed
               (`i < n` becomes `i <= n`), and bounds from initialisation
               and the direction each counter moves.
  * guessed -- Daikon-style: run the program from sample states, record the
               loop-head states, and keep every relation in a large grammar
               (up to three weighted monomials, products included) that holds
               on all samples.  A guess is not a proof; Houdini then throws
               out the guesses the loop does not preserve.

Questions: how small can a pool be and still prove as much?  How many
sampled runs does guessing need before its guesses stop being wrong?  And
what is beyond all three?
"""
import itertools
import random
import time

from hoare import (
    OK, TRUE, Machine, SetSemantics, free_vars, parse_formula, parse_program,
    run, show, subst,
)
from houdini import (
    LoopProblem, candidate_pool, houdini, inputs_of, precondition_family,
    prove, split_loop,
)

# ---------------------------------------------------------------------------
# A faster preimage for 066's LoopProblem.  Same contract (states whose
# body-successor lies in m, the body succeeding), computed with string
# indexing instead of a bit loop; guessing can hand Houdini thousands of
# candidates, and this is where the time went.  Tested against the original.

_slow_preimage = LoopProblem.preimage


def _fast_preimage(self, m):
    cached = self._pre_cache.get(m)
    if cached is not None:
        return cached
    n = len(self.succ)
    bits = format(m, f'0{n}b')[::-1]  # bits[j] == '1' iff state j in m
    out = ''.join('0' if j is None else bits[j] for j in self.succ)
    res = int(out[::-1], 2)
    self._pre_cache[m] = res
    return res


LoopProblem.preimage = _fast_preimage

# ---------------------------------------------------------------------------
# Benchmarks: 066's five, plus three more

BENCHMARKS = {
    'mult': ('r := 0; i := 0; while i < n do r := r + m; i := i + 1 end',
             'r == n * m', 'n >= 0'),
    'countdown': ('i := n; while i > 0 do i := i - 1 end',
                  'i == 0', 'n >= 0'),
    'lockstep': ('i := 0; j := 0; while i < n do i := i + 1; j := j + 1 end',
                 'i == j', 'true'),
    'divide': ('q := 0; r := x; while r >= d do r := r - d; q := q + 1 end',
               'q * d + r == x && r < d', 'd >= 1'),
    'triangle': ('s := 0; i := 0; while i < n do i := i + 1; s := s + i end',
                 's + s == n * (n + 1)', 'n >= 0'),
    'squares': ('s := 0; i := 0; while i < n do s := s + i + i + 1; i := i + 1 end',
                's == n * n', 'n >= 0'),
    'twice': ('i := 0; j := 0; while i < n do i := i + 1; j := j + 2 end',
              'j == n + n', 'n >= 0'),
    'sumdown': ('s := 0; i := n; while i > 0 do s := s + i; i := i - 1 end',
                's + s == n * (n + 1)', 'n >= 0'),
}


class Bench:
    """One benchmark, with the exact referee precomputed."""

    def __init__(self, name, mach):
        src, post_src, pre_src = BENCHMARKS[name]
        self.name = name
        self.mach = mach
        self.prog = parse_program(src)
        self.post = parse_formula(post_src)
        self.pre = parse_formula(pre_src)
        self.names = sorted(free_vars(self.prog) | free_vars(self.post))
        self.problem = LoopProblem(self.prog, self.names, mach)
        sp = self.problem.space
        sem = SetSemantics(self.names, mach)
        self.exact = 0
        for k in sem.wlp(self.prog, self.post):
            self.exact |= 1 << sp.index[k]
        self.post_mask = sp.mask(self.post)
        self.pre_mask = sp.mask(self.pre)
        self.inputs = [v for v in inputs_of(self.prog) if v in self.names]
        self.prefix, self.loop = split_loop(self.prog)
        self._mask_cache = {}
        self._specs = {}  # grammar guesses: formula -> (coeffs, monomials, k)

    def masks(self, pool):
        """Bitmask per candidate, cached by formula: guessing re-proposes the
        same relations for many preconditions."""
        sp = self.problem.space
        out = []
        for _, f in pool:
            m = self._mask_cache.get(f)
            if m is None:
                spec = self._specs.get(f)
                m = fast_mask(self, *spec) if spec else sp.mask(f)
                self._mask_cache[f] = m
            out.append(m)
        return out

    def prove(self, masks, pre_mask=None):
        pm = self.pre_mask if pre_mask is None else pre_mask
        return prove(self.problem, masks, pm, self.post_mask, self.exact)

    def family(self):
        return precondition_family(self.inputs)


# ---------------------------------------------------------------------------
# Pool 1: fixed (066)


def fixed_pool(bench):
    return candidate_pool(bench.names, {0, 1})


# ---------------------------------------------------------------------------
# Pool 2: mined from the program text


def conjuncts(p):
    if p[0] == 'and':
        return conjuncts(p[1]) + conjuncts(p[2])
    return [p]


def assigned_in(s, acc=None):
    acc = set() if acc is None else acc
    if s is None:
        return acc
    if s[0] == 'assign':
        acc.add(s[1])
    elif s[0] in ('seq',):
        assigned_in(s[1], acc)
        assigned_in(s[2], acc)
    elif s[0] == 'if':
        assigned_in(s[2], acc)
        assigned_in(s[3], acc)
    elif s[0] == 'while':
        assigned_in(s[3], acc)
    return acc


def straight_line(s):
    """Flatten a sequence of statements into a list."""
    if s is None:
        return []
    if s[0] == 'seq':
        return straight_line(s[1]) + straight_line(s[2])
    return [s]


def counter_steps(body):
    """{x: c} for loop variables updated as x := x + c or x := x - c."""
    steps = {}
    for st in straight_line(body):
        if st[0] != 'assign':
            continue
        x, e = st[1], st[2]
        if e[0] in ('add', 'sub') and e[1] == ('var', x) and e[2][0] == 'num':
            c = e[2][1] if e[0] == 'add' else -e[2][1]
            steps[x] = steps.get(x, 0) + c
    return steps


def relax(p):
    """A guard's non-strict version: a < b becomes a <= b."""
    if p[0] == 'lt':
        return ('le', p[1], p[2])
    return p


def mined_pool(bench, pre=None):
    """Candidates read off the program, each tagged with the rule that made it.

    pre is the precondition being proved (default: the benchmark's own); its
    atoms on loop-invariant inputs are candidates too.
    """
    pre = bench.pre if pre is None else pre
    out = []
    seen = set()

    def add(rule, f):
        key = show(f)
        if key not in seen:
            seen.add(key)
            out.append((f'{key}    [{rule}]', f))

    loop_vars = sorted(assigned_in(bench.loop))
    _, guard, _, body, _ = bench.loop

    # (a) the postcondition's conjuncts
    for c in conjuncts(bench.post):
        add('post', c)
    # (b) replace an input by a loop variable, in each conjunct
    for c in conjuncts(bench.post):
        for v in sorted(free_vars(c) & set(bench.inputs)):
            for w in loop_vars:
                add(f'post[{v}:={w}]', subst(c, v, ('var', w)))
    # (c) the guard, relaxed: it holds on every iteration, and its relaxed
    #     form usually survives the last increment
    for c in conjuncts(guard):
        add('guard', relax(c))
    # (d) initialisation: x := e gives x == e, x <= e, e <= x
    for st in straight_line(bench.prefix):
        if st[0] == 'assign':
            x, e = ('var', st[1]), st[2]
            add('init', ('eq', x, e))
            add('init', ('le', x, e))
            add('init', ('le', e, x))
    # (e) direction: a counter that only grows stays >= its start, and one
    #     that only shrinks stays <= it
    starts = {st[1]: st[2] for st in straight_line(bench.prefix) if st[0] == 'assign'}
    for x, c in sorted(counter_steps(body).items()):
        if x in starts and c:
            if c > 0:
                add('direction', ('le', starts[x], ('var', x)))
            else:
                add('direction', ('le', ('var', x), starts[x]))
    # (f) the precondition's own atoms, for inputs the loop never changes
    for c in conjuncts(pre):
        if c != TRUE and not (free_vars(c) & set(loop_vars)):
            add('pre', c)
    return out


# ---------------------------------------------------------------------------
# Pool 3: guessed from sampled runs (Daikon-style)


def head_samples(bench, pre_mask, runs, rng):
    """Loop-head states visited by `runs` executions from random pre-states."""
    sp = bench.problem.space
    starts = list(sp.members(pre_mask))
    if not starts:
        return []
    mach = bench.mach
    seen = set()
    out = []
    for _ in range(runs):
        st = sp.states[rng.choice(starts)]
        if bench.prefix is not None:
            r, st = run(bench.prefix, st, mach)
            if r != OK:
                continue
        _, guard, _, body, _ = bench.loop
        from hoare import holds
        visited = set()
        while True:
            key = sp.key(st)
            if key in visited:
                break
            visited.add(key)
            if key not in seen:
                seen.add(key)
                out.append(dict(st))
            if not holds(guard, st, mach):
                break
            r, st = run(body, st, mach)
            if r != OK:
                break
    return out


def monomials(names):
    """Variables and products of two variables: (expr, evaluator)."""
    out = [(('var', x), (lambda x: lambda st: st[x])(x)) for x in names]
    for x, y in itertools.combinations_with_replacement(names, 2):
        out.append((('mul', ('var', x), ('var', y)),
                    (lambda x, y: lambda st: st[x] * st[y])(x, y)))
    return out


COEFFS = (1, -1, 2, -2)


def grammar(names, max_terms=3, consts=(-1, 0, 1)):
    """Yield (coefficients, monomial indices, k): sum c_i m_i == k.

    Canonical form: the first coefficient is positive, so x == y and
    -x == -y are not both generated.
    """
    mons = monomials(names)
    for t in range(1, max_terms + 1):
        for idx in itertools.combinations(range(len(mons)), t):
            for cs in itertools.product(COEFFS, repeat=t):
                if cs[0] < 0:
                    continue
                for k in consts:
                    yield cs, idx, k


def all_monomial_values(bench):
    """Monomial values for every state of the space, computed once."""
    if getattr(bench, '_mon_vals', None) is None:
        mons = monomials(bench.names)
        bench._mon_vals = [[ev(st) for _, ev in mons]
                           for st in bench.problem.space.states]
    return bench._mon_vals


def monomial_columns(bench):
    """Per monomial, its value in every state (column-major)."""
    if getattr(bench, '_mon_cols', None) is None:
        bench._mon_cols = [list(col) for col in zip(*all_monomial_values(bench))]
    return bench._mon_cols


def fast_mask(bench, cs, idx, target):
    """Bitmask of `sum c_i m_i == target` over the whole space, without
    walking the formula AST (same answer as Space.mask; tested)."""
    cols = monomial_columns(bench)
    m = 1 << bench.mach.bits
    t = target % m
    if len(idx) == 1:
        (c,), (i,) = cs, idx
        vals = [c * a for a in cols[i]]
    elif len(idx) == 2:
        (c1, c2), (i1, i2) = cs, idx
        vals = [c1 * a + c2 * b for a, b in zip(cols[i1], cols[i2])]
    else:
        (c1, c2, c3), (i1, i2, i3) = cs, idx
        vals = [c1 * a + c2 * b + c3 * c
                for a, b, c in zip(cols[i1], cols[i2], cols[i3])]
    bits = ''.join('1' if v % m == t else '0' for v in reversed(vals))
    return int(bits, 2)


def guess(bench, samples, max_terms=3):
    """Every grammar relation (plus simple bounds) true on all samples."""
    mach = bench.mach
    mons = monomials(bench.names)
    if not samples:
        return []
    # monomial values per sample, computed once
    vals = [[ev(st) for _, ev in mons] for st in samples]
    out = []
    for cs, idx, k in grammar(bench.names, max_terms):
        target = mach.wrap(k)
        ok = True
        for row in vals:
            if mach.wrap(sum(c * row[i] for c, i in zip(cs, idx))) != target:
                ok = False
                break
        if ok:
            expr = None
            for c, i in zip(cs, idx):
                term = mons[i][0]
                if c != 1:
                    term = ('mul', ('num', c), term)
                expr = term if expr is None else ('add', expr, term)
            f = ('eq', expr, ('num', k))
            bench._specs[f] = (cs, idx, target)
            out.append((f'{show(expr)} == {k}', f))
    # bounds and orderings observed on every sample
    for x in bench.names:
        lo = min(st[x] for st in samples)
        hi = max(st[x] for st in samples)
        out.append((f'{x} >= {lo}', ('le', ('num', lo), ('var', x))))
        out.append((f'{x} <= {hi}', ('le', ('var', x), ('num', hi))))
    for x, y in itertools.permutations(bench.names, 2):
        if all(st[x] <= st[y] for st in samples):
            out.append((f'{x} <= {y}', ('le', ('var', x), ('var', y))))
    return out


def entry_filter(bench, pool, pre_mask):
    """Houdini's first step, done cheaply: keep candidates true on every
    loop-entry state.  Houdini would drop the rest in its first pass anyway,
    so its result is unchanged; this only avoids building full-space masks
    for thousands of guesses that the entry states already refute."""
    init, _ = bench.problem.entry(pre_mask)
    sp = bench.problem.space
    rows = all_monomial_values(bench)
    idxs = list(sp.members(init))
    wrap = bench.mach.wrap
    out = []
    for text, f in pool:
        spec = bench._specs.get(f)
        if spec:
            cs, ix, target = spec
            if all(wrap(sum(c * rows[j][i] for c, i in zip(cs, ix))) == target
                   for j in idxs):
                out.append((text, f))
        elif init & ~bench.masks([(text, f)])[0] == 0:
            out.append((text, f))
    return out


def guessed_pool(bench, pre_mask, runs, rng, max_terms=3):
    """Guesses from sampled runs, already cut down to those true at entry."""
    guesses = guess(bench, head_samples(bench, pre_mask, runs, rng), max_terms)
    return entry_filter(bench, guesses, pre_mask)


# ---------------------------------------------------------------------------
# Scoring


def satisfiable_family(bench):
    """The precondition family minus contradictions (n == 0 && n >= 1 ...).

    Those are vacuously valid, and a guesser has no runs to learn from, so
    they say nothing about where candidates come from.
    """
    sp = bench.problem.space
    out = []
    for src in bench.family():
        f = parse_formula(src)
        if sp.mask(f):
            out.append((src, f))
    return out


def family_score(bench, pool_for_pre):
    """(precondition count, valid, proved, unsound, mean pool size).

    pool_for_pre(pre_formula, pre_mask) -> pool.
    """
    fam = satisfiable_family(bench)
    sp = bench.problem.space
    valid = proved = unsound = 0
    sizes = []
    for src, f in fam:
        pm = sp.mask(f)
        pool = pool_for_pre(f, pm)
        sizes.append(len(pool))
        v = bench.prove(bench.masks(pool), pm)
        valid += v.valid
        proved += v.proved
        unsound += v.proved and not v.valid
    return len(fam), valid, proved, unsound, sum(sizes) / len(sizes)


def main():
    mach = Machine(3)
    print(f'machine: {mach.bits}-bit words, values {mach.lo}..{mach.hi}')
    print()

    benches = {name: Bench(name, mach) for name in BENCHMARKS}

    print('the mined pool, and what Houdini keeps of it, per benchmark:')
    for name, b in benches.items():
        pool = mined_pool(b)
        v = b.prove(b.masks(pool))
        kept = [pool[k][0] for k in v.result.kept] if v.result else []
        print(f'  {name}: {len(pool)} candidates, kept {len(kept)}, '
              f'proved {{{BENCHMARKS[name][2]}}}: {v.proved}')
        for t in kept:
            print(f'      {t}')
    print()

    print('completeness over each benchmark\'s precondition family, '
          'contradictions removed (valid triples proved):')
    print(f'  {"bench":<10} {"pres":>5} {"valid":>6} {"fixed":>12} {"mined":>12} '
          f'{"guessed":>12} {"union":>6}')
    rng = random.Random(67)
    totals = [0, 0, 0, 0, 0]
    unsound = 0
    t_pool = {'fixed': 0.0, 'mined': 0.0, 'guessed': 0.0}
    for name, b in benches.items():
        fixed = fixed_pool(b)
        t0 = time.perf_counter()
        n, valid, pf, uf, sf = family_score(b, lambda f, pm: fixed)
        t_pool['fixed'] += time.perf_counter() - t0
        t0 = time.perf_counter()
        _, _, pm_, um, sm = family_score(b, lambda f, pm: mined_pool(b, f))
        t_pool['mined'] += time.perf_counter() - t0
        t0 = time.perf_counter()
        _, _, pg, ug, sg = family_score(
            b, lambda f, pm: guessed_pool(b, pm, 8, rng))
        t_pool['guessed'] += time.perf_counter() - t0
        _, _, pu, uu, _ = family_score(
            b, lambda f, pm: mined_pool(b, f) + fixed + guessed_pool(b, pm, 8, rng))
        unsound += uf + um + ug + uu
        totals = [t + x for t, x in zip(totals, (valid, pf, pm_, pg, pu))]
        print(f'  {name:<10} {n:>5} {valid:>6} {pf:>5} ({sf:>4.0f}) {pm_:>5} ({sm:>4.0f}) '
              f'{pg:>5} ({sg:>4.0f}) {pu:>6}')
    print(f'  {"total":<10} {"":>5} {totals[0]:>6} {totals[1]:>12} {totals[2]:>12} '
          f'{totals[3]:>12} {totals[4]:>6}')
    print(f'  (pool sizes in parentheses; guessed uses 8 sampled runs per '
          f'precondition; unsound proofs across all four: {unsound})')
    print(f'  time: ' + ', '.join(f'{k} {v:.1f}s' for k, v in t_pool.items()))
    print()

    print('how many sampled runs does guessing need? (benchmark precondition, '
          '20 seeds each)')
    print(f'  {"bench":<10} ' + ''.join(f'{"runs=" + str(r):>14}' for r in (1, 2, 3, 4, 8)))
    for name in ('mult', 'triangle', 'squares', 'divide'):
        b = benches[name]
        cells = []
        for runs in (1, 2, 3, 4, 8):
            proved = spurious = 0
            for seed in range(20):
                pool = guessed_pool(b, b.pre_mask, runs, random.Random(seed))
                v = b.prove(b.masks(pool))
                proved += v.proved
                kept = len(v.result.kept) if v.result else 0
                spurious += len(pool) - kept
            cells.append(f'{proved:>2}/20 ({spurious / 20:>4.0f})')
        print(f'  {name:<10} ' + ''.join(f'{c:>14}' for c in cells))
    print('  (proved out of 20; mean guesses Houdini had to drop)')
    print()

    b = benches['sumdown']
    print('sumdown is beyond all three: its invariant is '
          's + s + i * (i + 1) == n * (n + 1)')
    need = parse_formula('s + s + i * (i + 1) == n * (n + 1)')
    for label, pool in (('mined', mined_pool(b)), ('fixed', fixed_pool(b))):
        v = b.prove(b.masks(pool + [('needed', need)]))
        print(f'  {label} pool + that one atom: proved {v.proved}')
    print('  in monomials it is 2s + i*i + i - n*n - n == 0: five terms, and the '
          'guessing grammar stops at three')


if __name__ == '__main__':
    main()
