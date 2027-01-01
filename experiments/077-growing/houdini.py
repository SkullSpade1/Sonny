"""066 -- Houdini (copied verbatim from experiments/066-houdini/main.py).

065 verified loops with hand-written invariants and measured them against
the exact greatest fixpoint.  This experiment removes the hand: given a
program `prefix; while b do body end`, a precondition P and a postcondition
Q, Houdini infers an invariant from a pool of candidate atoms --

  1. keep the candidates true in every state that reaches the loop head
     from a P-state;
  2. repeatedly drop any candidate that the loop body does not preserve,
     assuming the conjunction of everything still kept;
  3. what survives is inductive; if it also implies Q on exit, {P} prog {Q}
     is proved.

Everything runs over 065's wrapping machine words (hoare.py is a verbatim
copy of 065's main.py), so the answers can be compared with exact ones:

  * soundness: every proved triple must be valid by 065's fixpoint wlp;
  * optimality: Houdini's result must equal the largest inductive subset of
    the pool, found by brute force over all subsets on small pools;
  * reach: the inferred invariant must contain the exact reachable set at
    the loop head, and how much larger it is says how much the pool's
    vocabulary forces it to over-approximate;
  * completeness: over a family of candidate preconditions, how many valid
    triples does Houdini actually prove?
"""
import itertools
import random

from hoare import (
    OK, TRUE, Machine, SetSemantics, holds, parse_formula, parse_program,
    run, show,
)

# ---------------------------------------------------------------------------
# State space as indices, predicates as bitmasks


class Space:
    """All states over `names`, numbered; predicates become int bitmasks."""

    def __init__(self, names, mach):
        self.names = list(names)
        self.mach = mach
        self.states = list(mach.states(self.names))
        self.index = {self.key(st): i for i, st in enumerate(self.states)}
        self.full = (1 << len(self.states)) - 1

    def key(self, st):
        return tuple(st[n] for n in self.names)

    def mask(self, p):
        m = 0
        for i, st in enumerate(self.states):
            if holds(p, st, self.mach):
                m |= 1 << i
        return m

    def members(self, m):
        i = 0
        while m:
            if m & 1:
                yield i
            m >>= 1
            i += 1

    def count(self, m):
        return bin(m).count('1')


def split_loop(prog):
    """prog = prefix; while ... -> (prefix-or-None, loop)."""
    if prog[0] == 'while':
        return None, prog
    if prog[0] == 'seq' and prog[2][0] == 'while':
        return prog[1], prog[2]
    raise ValueError('program must end in a single top-level loop')


class LoopProblem:
    """Everything Houdini needs about one loop, precomputed as bitmasks."""

    def __init__(self, prog, names, mach):
        self.prog = prog
        self.prefix, self.loop = split_loop(prog)
        self.space = Space(names, mach)
        sp = self.space
        _, self.cond, _, self.body, _ = self.loop
        self.b = sp.mask(self.cond)
        # successor of each state through one execution of the body
        # (None when the body fails or diverges)
        self.succ = []
        for st in sp.states:
            r, fin = run(self.body, st, mach)
            self.succ.append(sp.index[sp.key(fin)] if r == OK else None)
        self.body_fails = 0
        for i in sp.members(self.b):
            if self.succ[i] is None:
                self.body_fails |= 1 << i
        self._pre_cache = {}

    def entry(self, pre_mask):
        """States at the loop head reached from pre_mask through the prefix."""
        sp = self.space
        if self.prefix is None:
            return pre_mask, 0
        out = 0
        bad = 0
        for i in sp.members(pre_mask):
            r, fin = run(self.prefix, sp.states[i], sp.mach)
            if r == OK:
                out |= 1 << sp.index[sp.key(fin)]
            else:
                bad |= 1 << i
        return out, bad

    def preimage(self, m):
        """States whose body-successor lies in m (body must succeed)."""
        cached = self._pre_cache.get(m)
        if cached is not None:
            return cached
        out = 0
        for i, j in enumerate(self.succ):
            if j is not None and (m >> j) & 1:
                out |= 1 << i
        self._pre_cache[m] = out
        return out

    def reachable(self, init):
        """Exact set of loop-head states reachable from init."""
        seen = init
        frontier = init
        while frontier:
            nxt = 0
            for i in self.space.members(frontier & self.b):
                j = self.succ[i]
                if j is not None:
                    nxt |= 1 << j
            frontier = nxt & ~seen
            seen |= nxt
        return seen

    def inductive(self, inv, init):
        """inv contains init and is preserved by every b-step from inside it."""
        if init & ~inv:
            return False
        inside = inv & self.b
        if inside & self.body_fails:
            return False
        return inside & ~self.preimage(inv) == 0


# ---------------------------------------------------------------------------
# Candidate pool


def candidate_pool(names, consts, products=True, sums=True):
    """Atoms Houdini may keep or drop: (text, formula) pairs."""
    pool = []

    def add(src):
        pool.append((src, parse_formula(src)))

    for x in names:
        for c in sorted(set(consts)):
            lit = f'{c}' if c >= 0 else f'(0 - {-c})'
            add(f'{x} >= {lit}')
            add(f'{x} <= {lit}')
    for x, y in itertools.permutations(names, 2):
        add(f'{x} <= {y}')
        if x < y:
            add(f'{x} == {y}')
    if sums:
        for x in names:
            for y, z in itertools.combinations_with_replacement(names, 2):
                if x not in (y, z):
                    add(f'{x} == {y} + {z}')
    if products:
        for x in names:
            for y, z in itertools.combinations_with_replacement(names, 2):
                if x not in (y, z):
                    add(f'{x} == {y} * {z}')
                    for w in names:
                        if w not in (x, y, z):
                            add(f'{x} == {y} * {z} + {w}')
    return pool


# ---------------------------------------------------------------------------
# Houdini


class HoudiniResult:
    def __init__(self, kept, inv, rounds, dropped_init, dropped_step):
        self.kept = kept            # indices into the pool
        self.inv = inv              # bitmask of the conjunction
        self.rounds = rounds
        self.dropped_init = dropped_init
        self.dropped_step = dropped_step


def houdini(problem, pool_masks, init):
    """Largest inductive conjunction of the pool (or None if even `true` fails).

    Returns a HoudiniResult; kept is the surviving candidate set.
    """
    sp = problem.space
    kept = [k for k, m in enumerate(pool_masks) if init & ~m == 0]
    dropped_init = len(pool_masks) - len(kept)
    dropped_step = 0
    rounds = 0
    while True:
        rounds += 1
        inv = sp.full
        for k in kept:
            inv &= pool_masks[k]
        inside = inv & problem.b
        if inside & problem.body_fails:
            # The body fails somewhere every candidate set allows: weakening
            # cannot repair that, so there is no inductive conjunction.
            return None
        # A candidate survives only if every b-step from inside inv lands
        # inside it.
        survivors = [k for k in kept
                     if inside & ~problem.preimage(pool_masks[k]) == 0]
        if len(survivors) == len(kept):
            return HoudiniResult(kept, inv, rounds, dropped_init, dropped_step)
        dropped_step += len(kept) - len(survivors)
        kept = survivors


def brute_force_largest(problem, pool_masks, init):
    """All inductive subsets of a (small) pool, and the largest one.

    Returns (largest, union_of_all_inductive): Houdini's theorem says the
    union of inductive subsets is itself inductive, so the two coincide.
    """
    sp = problem.space
    n = len(pool_masks)
    best = None
    union = set()
    for bits in range(1 << n):
        subset = [k for k in range(n) if bits >> k & 1]
        inv = sp.full
        for k in subset:
            inv &= pool_masks[k]
        if problem.inductive(inv, init):
            union |= set(subset)
            if best is None or len(subset) > len(best):
                best = subset
    return best, sorted(union)


# ---------------------------------------------------------------------------
# Proving triples


class Verdict:
    def __init__(self, proved, valid, result, reach, init_ok, exit_ok):
        self.proved = proved
        self.valid = valid
        self.result = result
        self.reach = reach
        self.init_ok = init_ok
        self.exit_ok = exit_ok


def prove(problem, pool_masks, pre_mask, post_mask, exact_wlp):
    """Try to prove {pre} prog {post} with a Houdini invariant."""
    init, prefix_bad = problem.entry(pre_mask)
    valid = pre_mask & ~exact_wlp == 0
    res = houdini(problem, pool_masks, init) if not prefix_bad else None
    reach = problem.reachable(init)
    if res is None:
        return Verdict(False, valid, None, reach, prefix_bad == 0, False)
    exit_states = res.inv & ~problem.b
    exit_ok = exit_states & ~post_mask == 0
    return Verdict(exit_ok, valid, res, reach, True, exit_ok)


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
}


def setup(name, mach):
    src, post_src, pre_src = BENCHMARKS[name]
    prog = parse_program(src)
    post = parse_formula(post_src)
    pre = parse_formula(pre_src)
    from hoare import free_vars
    names = sorted(free_vars(prog) | free_vars(post))
    problem = LoopProblem(prog, names, mach)
    consts = {0, 1}
    pool = candidate_pool(names, consts)
    masks = [problem.space.mask(f) for _, f in pool]
    sem = SetSemantics(names, mach)
    exact = sem.wlp(prog, post)
    exact_mask = 0
    for k in exact:
        exact_mask |= 1 << problem.space.index[k]
    return dict(prog=prog, post=post, pre=pre, names=names, problem=problem,
                pool=pool, masks=masks, exact=exact_mask,
                post_mask=problem.space.mask(post),
                pre_mask=problem.space.mask(pre))


def precondition_family(names_in, consts=(0, 1)):
    """Atoms over the program's inputs, and their pairwise conjunctions."""
    atoms = ['true']
    for x in names_in:
        for c in consts:
            atoms += [f'{x} >= {c}', f'{x} == {c}', f'{x} <= {c}']
        for c in consts:
            if c:
                atoms.append(f'{x} <= (0 - {c})')
    fam = list(atoms)
    for a, b in itertools.combinations(atoms[1:], 2):
        fam.append(f'{a} && {b}')
    return fam


def inputs_of(prog):
    """Variables read before they are written: the program's real inputs.

    Walks the straight-line prefix in order; everything the loop reads that
    the prefix never wrote is an input too.
    """
    from hoare import free_vars
    prefix, loop = split_loop(prog)
    written, inputs = set(), set()
    stack = [prefix] if prefix else []
    order = []
    while stack:
        t = stack.pop()
        if t[0] == 'seq':
            stack += [t[2], t[1]]
        else:
            order.append(t)
    for t in order:
        if t[0] != 'assign':
            raise ValueError('prefix must be straight-line assignments')
        inputs |= free_vars(t[2]) - written
        written.add(t[1])
    inputs |= free_vars(loop) - written
    return sorted(inputs)


def completeness(bench, mach):
    """Over the precondition family: valid triples, proved triples, unsound."""
    d = setup(bench, mach)
    problem = d['problem']
    ins = [v for v in inputs_of(d['prog']) if v in d['names']]
    fam = precondition_family(ins)
    valid = proved = unsound = 0
    for src in fam:
        pm = problem.space.mask(parse_formula(src))
        v = prove(problem, d['masks'], pm, d['post_mask'], d['exact'])
        valid += v.valid
        proved += v.proved
        unsound += v.proved and not v.valid
    return len(fam), valid, proved, unsound


def main():
    mach = Machine(3)
    print(f'machine: {mach.bits}-bit words, values {mach.lo}..{mach.hi}, '
          f'arithmetic wraps')
    print()
    for name in BENCHMARKS:
        d = setup(name, mach)
        problem = d['problem']
        sp = problem.space
        v = prove(problem, d['masks'], d['pre_mask'], d['post_mask'], d['exact'])
        src, post_src, pre_src = BENCHMARKS[name]
        print(f'{name}: {{{pre_src}}} {src} {{{post_src}}}')
        print(f'  pool: {len(d["pool"])} candidates over {", ".join(d["names"])}')
        if v.result is None:
            print('  houdini: no inductive conjunction')
        else:
            r = v.result
            kept = [d['pool'][k][0] for k in r.kept]
            print(f'  houdini: kept {len(kept)} in {r.rounds} rounds '
                  f'(dropped {r.dropped_init} at entry, {r.dropped_step} by steps)')
            key = [t for t in kept if '*' in t or '==' in t or '<=' in t][:6]
            print(f'  e.g. {"; ".join(key)}')
            print(f'  invariant covers {sp.count(r.inv)} states; exact reachable '
                  f'set {sp.count(v.reach)}; contains it: '
                  f'{v.reach & ~r.inv == 0}')
        print(f'  triple valid (065 fixpoint): {v.valid}; proved: {v.proved}')
        if v.valid and not v.proved and v.result is not None:
            bad = v.result.inv & ~problem.b & ~d['post_mask']
            i = next(sp.members(bad))
            print(f'  exit fails at {sp.states[i]}: the pool cannot say what '
                  f'the loop maintains')
        print()

    print('triangle again, with one more template in the pool: s + s == i * (i + 1)')
    d = setup('triangle', mach)
    extra = parse_formula('s + s == i * (i + 1)')
    masks = d['masks'] + [d['problem'].space.mask(extra)]
    v = prove(d['problem'], masks, d['pre_mask'], d['post_mask'], d['exact'])
    print(f'  proved: {v.proved}; invariant covers '
          f'{d["problem"].space.count(v.result.inv)} states '
          f'(reachable {d["problem"].space.count(v.reach)})')
    print()

    print('completeness over a precondition family (atoms over inputs and '
          'their pairwise conjunctions):')
    print(f'  {"bench":<10} {"pres":>5} {"valid":>6} {"proved":>7} {"unsound":>8}')
    for name in BENCHMARKS:
        n, valid, proved, unsound = completeness(name, mach)
        print(f'  {name:<10} {n:>5} {valid:>6} {proved:>7} {unsound:>8}')

    print()
    rng = random.Random(66)
    agree = 0
    trials = 40
    for _ in range(trials):
        name = rng.choice(list(BENCHMARKS))
        d = setup(name, mach)
        problem = d['problem']
        idx = rng.sample(range(len(d['pool'])), 10)
        sub = [d['masks'][k] for k in idx]
        init, _ = problem.entry(d['pre_mask'])
        res = houdini(problem, sub, init)
        best, union = brute_force_largest(problem, sub, init)
        if res is None:
            agree += best is None
        else:
            agree += sorted(res.kept) == sorted(best) == union
    print(f'houdini == largest inductive subset (brute force over 2^10 subsets): '
          f'{agree}/{trials}')


if __name__ == '__main__':
    main()
