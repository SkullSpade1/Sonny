"""062 -- Register allocation: graph colouring vs linear scan.

A tiny 3-address IR over unbounded virtual registers, allocated to K physical
registers (plus spill slots) by two independent allocators:

  * graph colouring (Chaitin-Briggs): liveness -> interference graph ->
    simplify / coalesce / freeze / select, then spill rewriting and
    re-allocation until no temporary spills;
  * linear scan: live intervals over instruction indices, an active list
    ordered by interval end, spilling the interval that ends latest.

Both are held to one contract: the allocated program, executed on a machine
with exactly K registers and a spill stack, must print exactly what the
unbounded-register reference interpreter prints.  Allocation is a
correctness problem before it is a quality problem.
"""
import random
from collections import defaultdict


# --------------------------------------------------------------------------
# IR
#
#   ('const', d, v)          d <- v
#   ('mov',   d, s)          d <- s
#   ('add'|'sub'|'mul', d, a, b)
#   ('jz',    r, label)      jump if r == 0
#   ('jmp',   label)
#   ('print', r)
#   ('halt',)
#   ('label', name)          no-op anchor for jumps
#   ('load',  d, slot)       spill slot -> d          (only after rewriting)
#   ('store', slot, s)       s -> spill slot          (only after rewriting)
# --------------------------------------------------------------------------

BINOPS = ('add', 'sub', 'mul')


def defs_uses(ins):
    """The (defined, used) virtual registers of one instruction."""
    op = ins[0]
    if op == 'const' or op == 'load':
        return {ins[1]}, set()
    if op == 'mov':
        return {ins[1]}, {ins[2]}
    if op in BINOPS:
        return {ins[1]}, {ins[2], ins[3]}
    if op == 'jz' or op == 'print':
        return set(), {ins[1]}
    if op == 'store':
        return set(), {ins[2]}
    return set(), set()  # jmp, halt, label


def all_temps(prog):
    temps = set()
    for ins in prog:
        d, u = defs_uses(ins)
        temps |= d | u
    return temps


def cfg_succ(prog):
    """Successor lists for the instruction-level control-flow graph."""
    labels = {ins[1]: i for i, ins in enumerate(prog) if ins[0] == 'label'}
    succ = []
    for i, ins in enumerate(prog):
        op = ins[0]
        if op == 'jmp':
            succ.append([labels[ins[1]]])
        elif op == 'jz':
            targets = {labels[ins[2]]}
            if i + 1 < len(prog):
                targets.add(i + 1)
            succ.append(sorted(targets))
        elif op == 'halt':
            succ.append([])
        else:
            succ.append([i + 1] if i + 1 < len(prog) else [])
    return succ


def liveness(prog):
    """Backward dataflow fixpoint: live_in[i], live_out[i] per instruction."""
    succ = cfg_succ(prog)
    n = len(prog)
    duse = [defs_uses(ins) for ins in prog]
    live_in = [set() for _ in range(n)]
    live_out = [set() for _ in range(n)]
    changed = True
    while changed:
        changed = False
        for i in range(n - 1, -1, -1):
            out = set()
            for s in succ[i]:
                out |= live_in[s]
            d, u = duse[i]
            inn = u | (out - d)
            if out != live_out[i] or inn != live_in[i]:
                live_out[i] = out
                live_in[i] = inn
                changed = True
    return live_in, live_out


def pressure(prog):
    """Peak register demand if nothing spills.

    The most values an instruction can need at once (everything live after it,
    every operand, the destination).  A good first K to try -- but only a
    heuristic: spilling moves values to memory, so smaller K can still work.
    """
    _, live_out = liveness(prog)
    best = 1
    for i, ins in enumerate(prog):
        d, u = defs_uses(ins)
        best = max(best, len(live_out[i] | u | d))
    return best


def interference(prog, live_out):
    """Interference graph and the move pairs (d, s) a coalescer may merge.

    An edge (x, v) means some instruction defines x while v is live after it,
    so x and v can never share a register.
    """
    temps = all_temps(prog)
    adj = {t: set() for t in temps}
    moves = set()
    for i, ins in enumerate(prog):
        d, _ = defs_uses(ins)
        for x in d:
            for v in live_out[i]:
                if v != x:
                    adj[x].add(v)
                    adj[v].add(x)
        if ins[0] == 'mov' and ins[1] != ins[2]:
            moves.add((ins[1], ins[2]))
    return adj, moves


def reg_key(name):
    """Deterministic, human-friendly ordering: t0 < t2 < t10 < spill1."""
    if name[:1] in ('t', 's') and name[1:].isdigit():
        return (0, int(name[1:]), name)
    return (1, 0, name)


# --------------------------------------------------------------------------
# Allocator 1: Chaitin-Briggs graph colouring
# --------------------------------------------------------------------------

def color_graph(adj, moves, K):
    """Colour an interference graph with at most K colours.

    Returns (regmap, spilled): regmap maps every colourable node to a colour;
    spilled holds the nodes left over (to be rewritten to memory).
    """
    nodes = set(adj)
    adj = {n: set(adj[n]) for n in nodes}
    remaining = set(nodes)
    rep = {n: n for n in nodes}
    stack = []

    move_list = {n: set() for n in nodes}
    for a, b in moves:
        if a != b:
            move_list[a].add((a, b))
            move_list[b].add((a, b))
    worklist = sorted((m for m in moves if m[0] != m[1]),
                      key=lambda m: (reg_key(m[0]), reg_key(m[1])))
    active_moves = set(worklist)

    def find(n):
        while rep[n] != n:
            rep[n] = rep[rep[n]]
            n = rep[n]
        return n

    while remaining:
        # simplify: a node with fewer than K neighbours can always be coloured
        progress = True
        while progress:
            progress = False
            for n in sorted(remaining, key=reg_key):
                if len(adj[n] & remaining) < K:
                    stack.append(n)
                    remaining.discard(n)
                    progress = True
        if not remaining:
            break
        # coalesce a move whose endpoints do not interfere, conservatively
        merged = False
        while worklist and not merged:
            a, b = worklist.pop(0)
            if (a, b) not in active_moves:
                continue
            if a not in remaining or b not in remaining:
                continue
            if b in adj[a]:
                active_moves.discard((a, b))
                continue
            # Briggs-style conservative test: merging must not create a
            # node with K or more remaining neighbours.
            if len((adj[a] | adj[b]) & remaining) < K:
                for nb in adj[b]:
                    if nb != a:
                        adj[nb].discard(b)
                        adj[nb].add(a)
                        adj[a].add(nb)
                adj[a].discard(b)
                adj[b] = set()
                remaining.discard(b)
                rep[b] = a
                for m in move_list[b]:
                    move_list[a].add(m)
                move_list[b] = set()
                merged = True
        if merged:
            continue
        # freeze: give up on the moves of a low-degree node, then simplify it
        froze = False
        for n in sorted(remaining, key=reg_key):
            if len(adj[n] & remaining) < K and (move_list[n] & active_moves):
                for m in list(move_list[n] & active_moves):
                    active_moves.discard(m)
                froze = True
                break
        if froze:
            continue
        # potential spill: everything left is high-degree
        n = max(remaining, key=lambda x: (len(adj[x] & remaining), reg_key(x)))
        stack.append(n)
        remaining.discard(n)

    # select: colour the stack top-down, spilling only when all K are taken
    colored = {}
    for n in reversed(stack):
        used = {colored[m] for m in adj[n] if m in colored}
        c = next((c for c in range(K) if c not in used), None)
        if c is not None:
            colored[n] = c
    regmap = {}
    spilled = set()
    for n in nodes:
        r = find(n)
        if r in colored:
            regmap[n] = colored[r]
        else:
            spilled.add(n)
    return regmap, spilled


# --------------------------------------------------------------------------
# Allocator 2: linear scan
# --------------------------------------------------------------------------

def linear_scan(prog, live_in, live_out, K):
    """Allocate by live intervals: [first point live, last point live]."""
    start, end = {}, {}
    for i, ins in enumerate(prog):
        d, u = defs_uses(ins)
        for t in set(live_in[i]) | set(live_out[i]) | d | u:
            if t not in start:
                start[t] = i
            end[t] = i
    order = sorted(start, key=lambda t: (start[t], reg_key(t)))
    active = []  # (end, temp, register), kept sorted by end
    free = list(range(K))
    regmap, spilled = {}, set()
    for t in order:
        for item in sorted(active):
            if item[0] < start[t]:
                active.remove(item)
                free.append(item[2])
        free.sort()
        if free:
            r = free.pop(0)
            regmap[t] = r
            active.append((end[t], t, r))
        else:
            active.sort()
            e, x, r = active[-1]
            if e > end[t]:
                active.pop()
                del regmap[x]
                spilled.add(x)
                regmap[t] = r
                active.append((end[t], t, r))
            else:
                spilled.add(t)
    return regmap, spilled


# --------------------------------------------------------------------------
# Spill rewriting and the allocation driver
# --------------------------------------------------------------------------

class AllocationFailed(Exception):
    pass


def rewrite_spills(prog, spilled, slots):
    """Replace each spilled temporary by a fresh one plus load/store code."""
    names = set()
    for ins in prog:
        d, u = defs_uses(ins)
        names |= d | u
    counter = [0]

    def fresh():
        while True:
            counter[0] += 1
            name = f'spill{counter[0]}'
            if name not in names:
                names.add(name)
                return name

    def load(t):
        ft = fresh()
        return ft, ('load', ft, slots[t])

    out = []
    for ins in prog:
        op = ins[0]
        if op == 'mov':
            d, s = ins[1], ins[2]
            pre = []
            if s in spilled:
                s, li = load(s)
                pre.append(li)
            out.extend(pre)
            if d in spilled:
                dt = fresh()
                out.append(('mov', dt, s))
                out.append(('store', slots[d], dt))
            else:
                out.append(('mov', d, s))
        elif op in BINOPS:
            d, a, b = ins[1], ins[2], ins[3]
            if a in spilled:
                a, li = load(a)
                out.append(li)
            if b in spilled:
                b, li = load(b)
                out.append(li)
            if d in spilled:
                dt = fresh()
                out.append((op, dt, a, b))
                out.append(('store', slots[d], dt))
            else:
                out.append((op, d, a, b))
        elif op == 'jz':
            r = ins[1]
            if r in spilled:
                r, li = load(r)
                out.append(li)
            out.append(('jz', r, ins[2]))
        elif op == 'print':
            r = ins[1]
            if r in spilled:
                r, li = load(r)
                out.append(li)
            out.append(('print', r))
        elif op == 'const':
            d = ins[1]
            if d in spilled:
                dt = fresh()
                out.append(('const', dt, ins[2]))
                out.append(('store', slots[d], dt))
            else:
                out.append(ins)
        elif op == 'load':
            d = ins[1]
            if d in spilled:
                dt = fresh()
                out.append(('load', dt, ins[2]))
                out.append(('store', slots[d], dt))
            else:
                out.append(ins)
        elif op == 'store':
            s = ins[2]
            if s in spilled:
                s, li = load(s)
                out.append(li)
            out.append(('store', ins[1], s))
        else:  # jmp, halt, label
            out.append(ins)
    return out


def allocate(prog, K, engine='coloring', max_rounds=30):
    """Allocate until nothing spills. Returns (program, regmap, stats).

    Raises AllocationFailed when no allocation is found within max_rounds:
    each round spills something and the rewrite recreates the same pressure.
    Failure is an honest "I could not do it", not a proof that no K-register
    allocation exists -- spilling can relieve pressure that looks irreducible.
    """
    if K < 2:
        raise ValueError('K must be at least 2: a binary op needs two operands')
    slots = {}
    next_slot = 0
    rounds = 0
    total_spilled = 0
    while True:
        rounds += 1
        if rounds > max_rounds:
            raise AllocationFailed(
                f'{engine}: no convergence after {max_rounds} rounds at K={K}')
        live_in, live_out = liveness(prog)
        adj, moves = interference(prog, live_out)
        if engine == 'coloring':
            regmap, spilled = color_graph(adj, moves, K)
        elif engine == 'linear':
            regmap, spilled = linear_scan(prog, live_in, live_out, K)
        else:
            raise ValueError(engine)
        if not spilled:
            return prog, regmap, {
                'rounds': rounds,
                'spilled': total_spilled,
                'slots': next_slot,
            }
        total_spilled += len(spilled)
        for t in sorted(spilled, key=reg_key):
            if t not in slots:
                slots[t] = next_slot
                next_slot += 1
        prog = rewrite_spills(prog, spilled, slots)


def allocation_violations(prog, regmap, K):
    """Independent audit: no def shares a register with anything live after it."""
    bad = []
    live_in, live_out = liveness(prog)
    for i, ins in enumerate(prog):
        d, _ = defs_uses(ins)
        for x in d:
            for v in live_out[i]:
                if v != x and regmap.get(x) == regmap.get(v):
                    bad.append((i, x, v))
    for t, r in regmap.items():
        if not 0 <= r < K:
            bad.append((None, t, r))
    return bad


# --------------------------------------------------------------------------
# Two machines: the reference interpreter and the allocated register machine
# --------------------------------------------------------------------------

def _labels(prog):
    return {ins[1]: i for i, ins in enumerate(prog) if ins[0] == 'label'}


def run_reference(prog, limit=200_000):
    """Execute with unbounded virtual registers; returns the printed values."""
    labels = _labels(prog)
    regs = {}
    output = []
    pc = 0
    steps = 0

    def get(name):
        if name not in regs:
            raise RuntimeError(f'read of undefined register {name}')
        return regs[name]

    while pc < len(prog):
        steps += 1
        if steps > limit:
            raise RuntimeError('step limit exceeded')
        ins = prog[pc]
        op = ins[0]
        if op == 'label':
            pc += 1
        elif op == 'const':
            regs[ins[1]] = ins[2]
            pc += 1
        elif op == 'mov':
            regs[ins[1]] = get(ins[2])
            pc += 1
        elif op in BINOPS:
            a, b = get(ins[2]), get(ins[3])
            regs[ins[1]] = a + b if op == 'add' else a - b if op == 'sub' else a * b
            pc += 1
        elif op == 'jmp':
            pc = labels[ins[1]]
        elif op == 'jz':
            pc = labels[ins[2]] if get(ins[1]) == 0 else pc + 1
        elif op == 'print':
            output.append(get(ins[1]))
            pc += 1
        elif op == 'halt':
            break
        else:
            raise RuntimeError(f'reference cannot execute {ins}')
    return output


def lower(prog, regmap):
    """Rewrite virtual registers to physical ones; drop no-op moves."""
    out = []
    for ins in prog:
        op = ins[0]
        if op in ('label', 'jmp', 'halt'):
            out.append(ins)
        elif op == 'const':
            out.append(('const', regmap[ins[1]], ins[2]))
        elif op == 'mov':
            d, s = regmap[ins[1]], regmap[ins[2]]
            if d != s:
                out.append(('mov', d, s))
        elif op in BINOPS:
            out.append((op, regmap[ins[1]], regmap[ins[2]], regmap[ins[3]]))
        elif op == 'jz':
            out.append(('jz', regmap[ins[1]], ins[2]))
        elif op == 'print':
            out.append(('print', regmap[ins[1]]))
        elif op == 'load':
            out.append(('load', regmap[ins[1]], ins[2]))
        elif op == 'store':
            out.append(('store', ins[1], regmap[ins[2]]))
        else:
            raise RuntimeError(op)
    return out


def run_machine(prog, K, limit=200_000):
    """Execute a lowered program on exactly K registers plus a spill stack."""
    labels = _labels(prog)
    regs = [None] * K
    stack = {}
    output = []
    pc = 0
    steps = 0

    def get(r):
        if not 0 <= r < K:
            raise RuntimeError(f'register {r} out of range (K={K})')
        if regs[r] is None:
            raise RuntimeError(f'read of undefined register r{r}')
        return regs[r]

    while pc < len(prog):
        steps += 1
        if steps > limit:
            raise RuntimeError('step limit exceeded')
        ins = prog[pc]
        op = ins[0]
        if op == 'label':
            pc += 1
        elif op == 'const':
            regs[ins[1]] = ins[2]
            pc += 1
        elif op == 'mov':
            regs[ins[1]] = get(ins[2])
            pc += 1
        elif op in BINOPS:
            a, b = get(ins[2]), get(ins[3])
            regs[ins[1]] = a + b if op == 'add' else a - b if op == 'sub' else a * b
            pc += 1
        elif op == 'jmp':
            pc = labels[ins[1]]
        elif op == 'jz':
            pc = labels[ins[2]] if get(ins[1]) == 0 else pc + 1
        elif op == 'print':
            output.append(get(ins[1]))
            pc += 1
        elif op == 'load':
            regs[ins[1]] = stack[ins[2]]
            pc += 1
        elif op == 'store':
            stack[ins[1]] = get(ins[2])
            pc += 1
        elif op == 'halt':
            break
        else:
            raise RuntimeError(f'machine cannot execute {ins}')
    return output


# --------------------------------------------------------------------------
# Random programs (used by the demo and the tests)
# --------------------------------------------------------------------------

def random_straight_program(seed, n=18, pool=6):
    """A straight-line program over a small register pool, redefinitions included."""
    rng = random.Random(seed)
    names = [f't{i}' for i in range(pool)]
    prog = []
    defined = []
    for _ in range(n):
        if not defined:
            d = rng.choice(names)
            prog.append(('const', d, rng.randrange(-5, 6)))
            defined.append(d)
            continue
        op = rng.choice(['const', 'mov', 'add', 'sub', 'mul', 'mov', 'add', 'print'])
        if op == 'print':
            prog.append(('print', rng.choice(defined)))
            continue
        if rng.random() < 0.5 or len(defined) == pool:
            d = rng.choice(defined)          # redefine
        else:
            d = rng.choice([x for x in names if x not in defined])
        # operands come only from registers defined *before* this instruction
        if op == 'const':
            prog.append(('const', d, rng.randrange(-5, 6)))
        elif op == 'mov':
            prog.append(('mov', d, rng.choice(defined)))
        else:
            prog.append((op, d, rng.choice(defined), rng.choice(defined)))
        if d not in defined:
            defined.append(d)
    prog.append(('halt',))
    return prog


# --------------------------------------------------------------------------
# Demo
# --------------------------------------------------------------------------

def demo_program():
    """acc = sum(1..n) by a counting loop; n is read down to 0."""
    return [
        ('const', 'n', 6),
        ('const', 'i', 0),
        ('const', 'acc', 0),
        ('label', 'loop'),
        ('sub', 'k', 'n', 'i'),
        ('jz', 'k', 'done'),
        ('add', 'acc', 'acc', 'k'),
        ('const', 'one', 1),
        ('add', 'i', 'i', 'one'),
        ('jmp', 'loop'),
        ('label', 'done'),
        ('print', 'acc'),
        ('halt',),
    ]


def main():
    prog = demo_program()
    expected = run_reference(prog)
    print('reference output:', expected)
    for engine in ('coloring', 'linear'):
        for K in (3, 4):
            allocated, regmap, stats = allocate(prog, K, engine)
            got = run_machine(lower(allocated, regmap), K)
            assert got == expected, (engine, K, got, expected)
            print(f'{engine:9s} K={K}  rounds={stats["rounds"]}  '
                  f'spill events={stats["spilled"]:2d}  slots={stats["slots"]}  '
                  f'output={got}')

    print()
    print('30 random straight-line programs at K = peak pressure:')
    totals = {'coloring': 0, 'linear': 0}
    for engine in totals:
        for seed in range(30):
            p = random_straight_program(seed)
            K = pressure(p)
            allocated, regmap, stats = allocate(p, K, engine)
            assert run_machine(lower(allocated, regmap), K) == run_reference(p)
            totals[engine] += stats['spilled']
    for engine, total in totals.items():
        print(f'  {engine:9s} total spill events: {total}')


if __name__ == '__main__':
    main()
