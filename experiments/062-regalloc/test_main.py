"""Tests for 062-regalloc.

The theme is cross-checking: liveness against an independent per-temporary
reachability oracle, every allocation against the interference graph, and
every allocator against the reference interpreter's output.
"""
import random
import unittest

from main import (
    AllocationFailed, allocate, all_temps, allocation_violations, cfg_succ,
    defs_uses, interference, linear_scan, liveness, lower, pressure,
    random_straight_program, run_machine, run_reference,
)


# --------------------------------------------------------------------------
# An independent liveness oracle
#
# Instead of iterating set equations, ask per temporary: from this point, is
# there a path to a use that does not pass through a definition?  A
# definition can be entered (its use still counts) but not traversed.
# --------------------------------------------------------------------------

def oracle_liveness(prog):
    succ = cfg_succ(prog)
    n = len(prog)
    duse = [defs_uses(ins) for ins in prog]
    live_out = [set() for _ in range(n)]
    for t in sorted(all_temps(prog)):
        for i in range(n):
            seen = set()
            stack = list(succ[i])
            while stack:
                j = stack.pop()
                if j in seen:
                    continue
                seen.add(j)
                d, u = duse[j]
                if t in u:
                    live_out[i].add(t)
                if t not in d:
                    stack.extend(succ[j])
    live_in = []
    for i in range(n):
        d, u = duse[i]
        live_in.append(u | (live_out[i] - d))
    return live_in, live_out


def gen_acyclic(seed, depth=3, temps=4):
    """A random acyclic CFG: forward-only jumps via nested diamonds."""
    rng = random.Random(seed)
    counter = [0]

    def label():
        counter[0] += 1
        return f'L{counter[0]}'

    def block(d):
        out = []
        for _ in range(rng.randint(1, 2)):
            if d > 0 and rng.random() < 0.5:
                le, lx = label(), label()
                out.append(('jz', f't{rng.randrange(temps)}', le))
                out += block(d - 1)
                out.append(('jmp', lx))
                out.append(('label', le))
                out += block(d - 1)
                out.append(('label', lx))
            else:
                op = rng.choice(['const', 'mov', 'add', 'sub', 'print'])
                d_ = f't{rng.randrange(temps)}'
                if op == 'const':
                    out.append(('const', d_, rng.randrange(-3, 4)))
                elif op == 'mov':
                    out.append(('mov', d_, f't{rng.randrange(temps)}'))
                elif op in ('add', 'sub'):
                    out.append((op, d_, f't{rng.randrange(temps)}',
                                f't{rng.randrange(temps)}'))
                else:
                    out.append(('print', f't{rng.randrange(temps)}'))
        return out

    return block(depth)


def gen_cyclic(seed, n=8, temps=4):
    """A random CFG with backward jumps -- liveness must still be exact."""
    rng = random.Random(seed)
    prog = []
    for _ in range(n):
        r = rng.random()
        t = f't{rng.randrange(temps)}'
        if r < 0.2:
            prog.append(('jz', t, f'L{rng.randrange(n)}'))
        elif r < 0.3:
            prog.append(('jmp', f'L{rng.randrange(n)}'))
        elif r < 0.5:
            prog.append(('print', t))
        elif r < 0.7:
            prog.append(('const', t, rng.randrange(-3, 4)))
        else:
            prog.append(('add', t, f't{rng.randrange(temps)}',
                         f't{rng.randrange(temps)}'))
    anchors = set()
    for ins in prog:
        for x in ins:
            if isinstance(x, str) and x.startswith('L'):
                anchors.add(int(x[1:]))
    out = []
    for i, ins in enumerate(prog):
        if i in anchors:
            out.append(('label', f'L{i}'))
        out.append(ins)
    return out


# --------------------------------------------------------------------------
# Hand-written programs
# --------------------------------------------------------------------------

STRAIGHT = [
    ('const', 'a', 1),
    ('add', 'b', 'a', 'a'),
    ('print', 'b'),
    ('halt',),
]

DIAMOND = [
    ('const', 'a', 3),
    ('jz', 'a', 'else'),
    ('const', 'b', 10),
    ('mov', 'c', 'b'),
    ('jmp', 'end'),
    ('label', 'else'),
    ('const', 'b', 20),
    ('mov', 'c', 'b'),
    ('label', 'end'),
    ('print', 'c'),
    ('halt',),
]

LOOP = [
    ('const', 'n', 3),
    ('const', 'one', 1),
    ('label', 'L'),
    ('jz', 'n', 'E'),
    ('print', 'n'),
    ('sub', 'n', 'n', 'one'),
    ('jmp', 'L'),
    ('label', 'E'),
    ('halt',),
]

BRANCH_EXEC = [
    ('const', 'a', 1),
    ('const', 'c', 7),
    ('jz', 'a', 'else'),
    ('add', 'c', 'c', 'a'),
    ('jmp', 'end'),
    ('label', 'else'),
    ('sub', 'c', 'c', 'a'),
    ('label', 'end'),
    ('print', 'c'),
    ('halt',),
]


def chain_program(k=8):
    """k constants all live at once, then summed left to right."""
    prog = [('const', f't{i}', i + 1) for i in range(k)]
    prev = 't0'
    for i in range(1, k):
        name = f's{i}'
        prog.append(('add', name, prev, f't{i}'))
        prev = name
    prog.append(('print', prev))
    prog.append(('halt',))
    return prog


# --------------------------------------------------------------------------
# Liveness
# --------------------------------------------------------------------------

class LivenessTests(unittest.TestCase):
    def test_straight_line(self):
        live_in, live_out = liveness(STRAIGHT)
        self.assertEqual(live_out[0], {'a'})
        self.assertEqual(live_in[0], set())
        self.assertEqual(live_out[1], {'b'})
        self.assertEqual(live_in[1], {'a'})
        self.assertEqual(live_in[2], {'b'})

    def test_diamond_merges_both_arms(self):
        live_in, live_out = liveness(DIAMOND)
        self.assertEqual(live_in[1], {'a'})
        self.assertEqual(live_out[1], set())      # a is used, then dead
        self.assertEqual(live_out[4], {'c'})      # c is live across the jump
        self.assertEqual(live_in[3], {'b'})

    def test_loop_carried_value(self):
        live_in, live_out = liveness(LOOP)
        self.assertEqual(live_in[2], {'n', 'one'})
        # n is redefined at 5 yet live again after it: the loop carries it
        self.assertEqual(live_out[5], {'n', 'one'})

    def test_matches_reachability_oracle(self):
        programs = [STRAIGHT, DIAMOND, LOOP, BRANCH_EXEC, chain_program(5)]
        programs += [gen_acyclic(seed) for seed in range(40)]
        programs += [gen_cyclic(seed) for seed in range(40)]
        for prog in programs:
            with self.subTest(prog=prog[:3]):
                got_in, got_out = liveness(prog)
                want_in, want_out = oracle_liveness(prog)
                self.assertEqual(got_in, want_in)
                self.assertEqual(got_out, want_out)

    def test_is_a_fixpoint(self):
        prog = DIAMOND
        succ = cfg_succ(prog)
        live_in, live_out = liveness(prog)
        for i, ins in enumerate(prog):
            d, u = defs_uses(ins)
            out = set()
            for s in succ[i]:
                out |= live_in[s]
            self.assertEqual(out, live_out[i])
            self.assertEqual(u | (out - d), live_in[i])


# --------------------------------------------------------------------------
# Allocation invariants
# --------------------------------------------------------------------------

class AllocationInvariantTests(unittest.TestCase):
    def check(self, prog, K, engine):
        allocated, regmap, stats = allocate(prog, K, engine)
        self.assertEqual([], allocation_violations(allocated, regmap, K),
                         (engine, K, allocated))
        # every temporary in the final program is allocated
        self.assertTrue(all_temps(allocated) <= set(regmap))
        for r in regmap.values():
            self.assertTrue(0 <= r < K)
        # the machine agrees with the reference interpreter
        self.assertEqual(run_reference(prog),
                         run_machine(lower(allocated, regmap), K),
                         (engine, K))
        return allocated, regmap, stats

    def test_both_engines_on_random_programs(self):
        for seed in range(12):
            prog = random_straight_program(seed)
            for K in (pressure(prog), pressure(prog) + 1):
                for engine in ('coloring', 'linear'):
                    with self.subTest(seed=seed, K=K, engine=engine):
                        self.check(prog, K, engine)

    def test_branch_and_loop_programs(self):
        for prog in (BRANCH_EXEC, LOOP, DIAMOND):
            for K in (2, 3, 4):
                for engine in ('coloring', 'linear'):
                    with self.subTest(prog=prog[:2], K=K, engine=engine):
                        self.check(prog, K, engine)

    def test_no_spill_when_k_covers_everything(self):
        prog = random_straight_program(3)
        for engine in ('coloring', 'linear'):
            _, _, stats = self.check(prog, len(all_temps(prog)), engine)
            self.assertEqual(stats['spilled'], 0)
            self.assertEqual(stats['rounds'], 1)

    def test_spills_are_real_and_still_correct(self):
        prog = chain_program(8)
        for engine in ('coloring', 'linear'):
            allocated, _, stats = self.check(prog, 3, engine)
            self.assertGreater(stats['spilled'], 0, engine)
            self.assertGreater(stats['rounds'], 1, engine)
            self.assertTrue(any(ins[0] in ('load', 'store') for ins in allocated),
                            engine)

    def test_linear_scan_can_fail_where_coloring_succeeds(self):
        # three values are needed at once; linear scan cannot recover at K=2,
        # while colouring spills to memory and finds a two-register allocation
        prog = [
            ('const', 'a', 1),
            ('const', 'b', 2),
            ('add', 'd', 'a', 'b'),
            ('print', 'a'),
            ('print', 'b'),
            ('halt',),
        ]
        self.assertEqual(pressure(prog), 3)
        with self.assertRaises(AllocationFailed):
            allocate(prog, 2, 'linear')
        allocated, regmap, stats = allocate(prog, 2, 'coloring')
        self.assertGreater(stats['spilled'], 0)
        self.assertEqual(run_reference(prog),
                         run_machine(lower(allocated, regmap), 2))

    def test_never_wrong_when_it_converges(self):
        # at tight K an allocator may admit failure, but must never miscompile
        for seed in range(10):
            prog = random_straight_program(seed)
            for K in (2, 3):
                for engine in ('coloring', 'linear'):
                    with self.subTest(seed=seed, K=K, engine=engine):
                        try:
                            allocated, regmap, _ = allocate(prog, K, engine)
                        except AllocationFailed:
                            continue
                        self.assertEqual(
                            run_reference(prog),
                            run_machine(lower(allocated, regmap), K))

    def test_k_below_two_rejected(self):
        with self.assertRaises(ValueError):
            allocate(STRAIGHT, 1)

    def test_empty_program(self):
        for engine in ('coloring', 'linear'):
            allocated, regmap, stats = allocate([], 3, engine)
            self.assertEqual(allocated, [])
            self.assertEqual(regmap, {})

    def test_deterministic(self):
        prog = random_straight_program(7)
        for engine in ('coloring', 'linear'):
            first = allocate(prog, 4, engine)
            second = allocate(prog, 4, engine)
            self.assertEqual(first, second, engine)

    def test_move_is_coalesced_when_safe(self):
        prog = [
            ('const', 't0', 1),
            ('mov', 't1', 't0'),
            ('print', 't1'),
            ('halt',),
        ]
        allocated, regmap, _ = allocate(prog, 2, 'coloring')
        self.assertEqual(regmap['t0'], regmap['t1'])
        self.assertFalse(any(ins[0] == 'mov' for ins in lower(allocated, regmap)))
        # ... and the pair never interferes in the first place
        _, live_out = liveness(prog)
        adj, moves = interference(prog, live_out)
        self.assertIn(('t1', 't0'), moves)
        self.assertNotIn('t0', adj['t1'])

    def test_linear_scan_intervals_do_not_overlap_per_register(self):
        prog = random_straight_program(5)
        allocated, regmap, _ = allocate(prog, 4, 'linear')
        live_in, live_out = liveness(allocated)
        start, end = {}, {}
        for i, ins in enumerate(allocated):
            d, u = defs_uses(ins)
            for t in set(live_in[i]) | set(live_out[i]) | d | u:
                start.setdefault(t, i)
                end[t] = i
        by_reg = {}
        for t, r in regmap.items():
            by_reg.setdefault(r, []).append(t)
        for r, temps in by_reg.items():
            for x in range(len(temps)):
                for y in range(x + 1, len(temps)):
                    a, b = temps[x], temps[y]
                    overlap = start[a] <= end[b] and start[b] <= end[a]
                    self.assertFalse(overlap, (r, a, b))

    def test_violation_checker_is_not_vacuous(self):
        # a checker that never fires is worthless: break a good allocation
        prog = chain_program(4)
        allocated, regmap, _ = allocate(prog, 3, 'coloring')
        _, live_out = liveness(allocated)
        edge = None
        for i, ins in enumerate(allocated):
            d, _ = defs_uses(ins)
            for x in d:
                for v in live_out[i]:
                    if v != x:
                        edge = (x, v)
        self.assertIsNotNone(edge)
        x, v = edge
        broken = dict(regmap)
        broken[v] = broken[x]
        self.assertNotEqual([], allocation_violations(allocated, broken, 3))


# --------------------------------------------------------------------------
# Quality: the classic claim that linear scan spills more
# --------------------------------------------------------------------------

class QualityTests(unittest.TestCase):
    def test_coloring_spills_no_more_in_total(self):
        totals = {'coloring': 0, 'linear': 0}
        for seed in range(30):
            prog = random_straight_program(seed)
            K = pressure(prog)
            for engine in totals:
                allocated, regmap, stats = allocate(prog, K, engine)
                self.assertEqual(run_reference(prog),
                                 run_machine(lower(allocated, regmap), K))
                totals[engine] += stats['spilled']
        self.assertLessEqual(totals['coloring'], totals['linear'], totals)


if __name__ == '__main__':
    unittest.main()
