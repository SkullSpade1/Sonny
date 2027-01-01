"""078 -- Growing guesses against ICE-style learning.

077 proves loops by guessing every relation that fits some sampled runs,
pruning with Houdini, and adding one monomial when the proof fails.  Its
counterexamples only filtered relations after they had been enumerated.
ICE-style learning (Garg, Loeding, Madhusudan and Neider, CAV 2014) puts the
counterexamples in charge.  A teacher checks one proposed invariant at a time
and answers with

  * a positive example: an entry state the invariant leaves out;
  * a negative example: an exit it allows that breaks the postcondition;
  * an implication (s, t): it holds at s, and the body leads to t, where it
    does not.

The learner sees only these examples, never the program, and proposes a
conjunction that fits all of them.  It uses 077's grammar, so that the two
methods differ in how they search and not in what they can say.  It looks for a new atom only to exclude one
particular state, stops at the first atom that does, and allows one more
monomial only when no conjunction at the current size fits the examples.

065's fixpoint is the referee and is never consulted by either search.
"""
import itertools
import random
import sys
import time

from growing import (
    COEFFS, CONSTS, MAX_SIZE, RUNS, candidate, grammar_size, grow,
)
from hoare import Machine
from templates import (
    BENCHMARKS, Bench, all_monomial_values, head_samples, satisfiable_family,
)

# ---------------------------------------------------------------------------
# The teacher


def teacher(bench, init, inv, rng):
    """None if inv proves the triple, else one random counterexample
    (kind, state, successor or None).  States are indices."""
    p = bench.problem

    def pick(mask):
        return rng.choice(list(p.space.members(mask)))

    if init & ~inv:
        return 'pos', pick(init & ~inv), None
    bad = inv & ~p.b & ~bench.post_mask | inv & p.b & p.body_fails
    if bad:
        return 'neg', pick(bad), None
    step = inv & p.b & ~p.preimage(inv)
    if step:
        s = pick(step)
        return 'imp', s, p.succ[s]
    return None


# ---------------------------------------------------------------------------
# Atoms


class Bound:
    """x >= c, x <= c or x <= y."""

    def __init__(self, bench, formula):
        self.formula = formula
        self.mask = bench.masks([(None, formula)])[0]  # cached, as in 077
        self.checked = 0  # how many of the learner's positives it has passed

    def at(self, x):
        return bool(self.mask >> x & 1)


class Relation:
    """sum c_i m_i == k; the formula and mask are built only when needed."""

    __slots__ = ('bench', 'rel', 'rows', 'checked')

    def __init__(self, bench, rows, rel):
        self.bench = bench
        self.rel = rel
        self.rows = rows
        self.checked = 0

    def at(self, x):
        cs, idx, k = self.rel
        row = self.rows[x]
        v = -k
        for c, i in zip(cs, idx):
            v += c * row[i]
        return v % (1 << self.bench.mach.bits) == 0

    @property
    def formula(self):
        return candidate(self.bench, *self.rel)[1]

    @property
    def mask(self):
        return self.bench._mask_cache[self.formula]


def base_atoms(bench):
    """Size 0: every ordering and every bound.  077 takes its bounds from the
    samples; a learner without samples has to offer them all."""
    def var(x):
        return ('var', x)
    fs = [('le', var(x), var(y)) for x, y in itertools.permutations(bench.names, 2)]
    for x in bench.names:
        for c in range(bench.mach.lo, bench.mach.hi + 1):
            if c > bench.mach.lo:
                fs.append(('le', ('num', c), var(x)))
            if c < bench.mach.hi:
                fs.append(('le', var(x), ('num', c)))
    return [Bound(bench, f) for f in fs]


# ---------------------------------------------------------------------------
# The learner


class Learner:
    def __init__(self, bench, order=None):
        """order: the order in which monomials are combined (default: 077's)."""
        self.bench = bench
        self.rows = all_monomial_values(bench)
        self.order = order or range(len(self.rows[0]))
        self.pos = []     # states every invariant must contain
        self.neg = []     # states no invariant may contain
        self.imp = {}     # s -> t: containing s means containing t
        self.size = 0
        self.live = base_atoms(bench)  # atoms looked at and not yet refuted
        self.tried = len(self.live)
        self.stream = iter(())         # atoms of this size not yet looked at
        self.adopted = []              # the current conjunction

    # -- examples

    def positive(self, s):
        while s is not None and s not in self.pos:
            self.pos.append(s)
            s = self.imp.get(s)

    def negative(self, s):
        if s not in self.neg:
            self.neg.append(s)
            for a, b in self.imp.items():
                if b == s:
                    self.negative(a)

    def implication(self, s, t):
        self.imp[s] = t
        if s in self.pos:
            self.positive(t)
        if t in self.neg:
            self.negative(s)

    @property
    def refuted(self):
        """A state that must be in the invariant and must not be: a real run
        leads from an entry state to an exit that breaks the postcondition."""
        return not set(self.pos).isdisjoint(self.neg)

    # -- atoms

    def widen(self):
        """Allow one more monomial."""
        self.size += 1
        self.stream = self.enumerate(self.size)

    def enumerate(self, terms):
        """Look at every relation with exactly `terms` monomials, yielding
        (and keeping) those true at every positive state so far."""
        m = 1 << self.bench.mach.bits
        consts = {k % m: k for k in CONSTS}
        signs = [cs for cs in itertools.product(COEFFS, repeat=terms) if cs[0] > 0]
        for idx in itertools.combinations(self.order, terms):
            for cs in signs:
                self.tried += len(CONSTS)
                if self.pos:  # the first positive state settles the constant
                    row = self.rows[self.pos[0]]
                    k = consts.get(sum(c * row[i] for c, i in zip(cs, idx)) % m)
                    ks = () if k is None else (k,)
                else:
                    ks = CONSTS
                for k in ks:
                    a = Relation(self.bench, self.rows, (cs, idx, k))
                    if self.fits(a):
                        self.live.append(a)
                        yield a

    def fits(self, a):
        """Is the atom true at every positive state?  Remembers how far it
        got, because positives are only ever added."""
        while a.checked < len(self.pos):
            if not a.at(self.pos[a.checked]):
                return False
            a.checked += 1
        return True

    def excluder(self, x, assumed):
        """An atom false at x and true at every positive and assumed state."""
        dead = False
        found = None
        for i, a in enumerate(self.live):
            if a.at(x):
                continue
            if not self.fits(a):
                self.live[i] = None
                dead = True
            elif all(a.at(s) for s in assumed):
                found = a
                break
        if dead:
            self.live = [a for a in self.live if a is not None]
        if found is not None:
            return found
        for a in self.stream:
            if not a.at(x) and all(a.at(s) for s in assumed):
                return a
        return None

    # -- hypotheses

    def hypothesis(self):
        """The mask of a conjunction that fits every example, or None if no
        conjunction of atoms up to the current size does.

        A state that no atom can exclude lies in every such conjunction, so
        it is assumed positive, and so is everything it implies."""
        assumed = []
        while True:
            inv = self.bench.problem.space.full
            self.adopted = [a for a in self.adopted if self.fits(a)
                            and all(a.at(s) for s in assumed)]
            for a in self.adopted:
                inv &= a.mask
            x = next((s for s in self.neg if inv >> s & 1), None)
            must = x is not None
            if not must:
                x = next((s for s, t in self.imp.items()
                          if inv >> s & 1 and not inv >> t & 1), None)
                if x is None:
                    return inv
            a = self.excluder(x, assumed)
            if a is not None:
                self.adopted.append(a)
            elif must:
                return None
            else:
                while x is not None and x not in assumed:
                    assumed.append(x)
                    x = self.imp.get(x)


class Outcome:
    def __init__(self, status, learner, checks):
        self.status = status    # 'proved', 'refuted' or 'gave up'
        self.size = learner.size
        self.tried = learner.tried
        self.checks = checks    # invariants the teacher was asked about
        self.learner = learner


def ice(bench, pre_mask, rng, runs=0, max_size=MAX_SIZE, order=None,
        watch=None):
    """Try to prove the triple by learning from counterexamples.

    runs: sampled runs handed over as positive examples at the start and
    before each growth, as 077 does.  0 is plain ICE."""
    sp = bench.problem.space
    init, _ = bench.problem.entry(pre_mask)
    bad = ~bench.problem.b & ~bench.post_mask
    ln = Learner(bench, order)
    checks = 0

    def sample():
        for st in head_samples(bench, pre_mask, runs, rng):
            s = sp.index[sp.key(st)]
            ln.positive(s)
            if bad >> s & 1:
                ln.negative(s)

    sample()
    while not ln.refuted:
        inv = ln.hypothesis()
        if inv is None:
            if ln.size == max_size:
                return Outcome('gave up', ln, checks)
            sample()
            ln.widen()
            continue
        if watch:
            watch(ln, inv)
        checks += 1
        answer = teacher(bench, init, inv, rng)
        if answer is None:
            return Outcome('proved', ln, checks)
        kind, s, t = answer
        if kind == 'pos':
            ln.positive(s)
        elif kind == 'neg':
            ln.negative(s)
        else:
            ln.implication(s, t)
    return Outcome('refuted', ln, checks)


# ---------------------------------------------------------------------------
# Scoring


def tried_by_growing(bench, outcome):
    """Candidates 077 looked at: two bounds per variable and the orderings,
    then every relation of each size it reached."""
    if not outcome.steps:
        return 0  # refuted by the samples before guessing anything
    n = len(bench.names)
    return 2 * n + n * (n - 1) + sum(s.tried for s in outcome.steps)


METHODS = {
    '077': lambda b, pm, rng: grow(b, pm, rng),
    'ICE': lambda b, pm, rng: ice(b, pm, rng, RUNS),
    'plain ICE': lambda b, pm, rng: ice(b, pm, rng),
}


def shuffled(n_names, seed):
    """A random order in which to combine the monomials."""
    n = n_names + n_names * (n_names + 1) // 2
    return random.Random(seed).sample(range(n), n)


class Score:
    """One method over one benchmark's precondition family."""

    def __init__(self, name, mach, method, seed, order_seed=None):
        b = Bench(name, mach)  # fresh, so no method inherits cached masks
        triples = [b.problem.space.mask(f) for _, f in satisfiable_family(b)]
        t0 = time.perf_counter()
        if order_seed is None:
            outs = [METHODS[method](b, pm, random.Random(seed)) for pm in triples]
        else:
            order = shuffled(len(b.names), order_seed)
            outs = [ice(b, pm, random.Random(seed), RUNS, order=order)
                    for pm in triples]
        self.seconds = time.perf_counter() - t0
        ok = [pm & ~b.exact == 0 for pm in triples]
        if method == '077':
            self.tried = sum(tried_by_growing(b, o) for o in outs)
            self.checks = sum(len(o.steps) for o in outs)
        else:
            self.tried = sum(o.tried for o in outs)
            self.checks = sum(o.checks for o in outs)
        self.valid = sum(ok)
        self.proved = sum(o.status == 'proved' for o in outs)
        self.refuted = sum(o.status == 'refuted' for o in outs)
        self.gave_up = sum(o.status == 'gave up' for o in outs)
        self.wrong = sum(o.status == 'proved' and not v
                         or o.status == 'refuted' and v
                         for o, v in zip(outs, ok))


FIELDS = ('valid', 'proved', 'refuted', 'gave_up', 'wrong', 'tried', 'checks',
          'seconds')


def row(label, cells):
    nums = ' '.join(f'{c:>{w}}' for c, w in zip(cells[:-1], (5, 6, 7, 7, 5, 9, 6)))
    print(f'  {label:<20} {nums} {cells[-1]:>7.2f}', flush=True)


def main(methods):
    mach = Machine(3)
    print(f'machine: {mach.bits}-bit words; 077 and ICE get {RUNS} sampled runs '
          f'at the start and before each growth, plain ICE none')
    print()
    print('all eight benchmarks over their precondition families:')
    print(f'  {"":<20} {"valid":>5} {"proved":>6} {"refuted":>7} {"gave up":>7} '
          f'{"wrong":>5} {"tried":>9} {"checks":>6} {"seconds":>7}')
    totals = {m: [0] * len(FIELDS) for m in methods}
    for name in BENCHMARKS:
        for m in methods:
            s = Score(name, mach, m, 77)
            cells = [getattr(s, f) for f in FIELDS]
            totals[m] = [a + c for a, c in zip(totals[m], cells)]
            row(f'{name} {m}', cells)
    for m in methods:
        row(f'total {m}', totals[m])
    print('  (wrong: proofs of invalid triples and refutations of valid ones)')
    print()

    print('totals with other sampling seeds, then ICE with the monomials shuffled:')
    for label, m, seed, order_seed in (
            [(f'seed {k} {m}', m, k, None) for k in range(3) for m in ('077', 'ICE')]
            + [(f'shuffle {k} ICE', 'ICE', 77, k) for k in range(5)]):
        ss = [Score(name, mach, m, seed, order_seed) for name in BENCHMARKS]
        row(label, [sum(getattr(s, f) for s in ss) for f in FIELDS])
    print()

    print('sumdown {n >= 0}: where the candidates go')
    b = Bench('sumdown', mach)
    o = ice(b, b.pre_mask, random.Random(77), RUNS)
    smaller = len(base_atoms(b)) + sum(grammar_size(3, k) for k in range(1, 5))
    last = grammar_size(3, 5)
    print(f'  ICE is {o.status} at size {o.size}: {o.tried} tried, '
          f'{smaller} of them at smaller sizes (all there are) and '
          f'{o.tried - smaller} of {last} at size 5')
    at_last = []
    for seed in range(20):
        o = ice(b, b.pre_mask, random.Random(77), RUNS, order=shuffled(3, seed))
        assert (o.status, o.size) == ('proved', 5)
        at_last.append(o.tried - smaller)
    at_last.sort()
    print(f'  monomials in 20 shuffled orders, tried at size 5: '
          f'min {at_last[0]}, median {(at_last[9] + at_last[10]) / 2:.0f}, '
          f'max {at_last[-1]}')


if __name__ == '__main__':
    # plain ICE spends most of its time giving up on invalid triples
    main(('077', 'ICE', 'plain ICE') if '--long' in sys.argv[1:] else ('077', 'ICE'))
