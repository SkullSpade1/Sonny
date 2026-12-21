"""Tests for 065-hoare.

Three engines answer the same question -- from which states is a program
safe? -- and are held to each other exhaustively over machine-word states:
the syntactic predicate transformer, the set-based fixpoint transformer,
and an interpreter that decides divergence by cycle detection.  On
loop-free code the syntactic precondition must be *exactly* the safe set
(sound and weakest).  With loops it must be sound whenever its verification
conditions are valid, and the tests show what it gives away and what goes
wrong when the VCs are skipped.
"""
import random
import unittest

from main import (
    DIVERGE, EXAMPLES, FAIL, OK, TRUE, Machine, SetSemantics, check_vcs,
    exec_sets, free_vars, holds, parse_formula, parse_program, random_formula,
    random_program, run, show, state_key, subst, valid, wp_syntactic,
)

M4 = Machine(4)
M3 = Machine(3)


def triple(name):
    src, post, pre = EXAMPLES[name]
    prog = parse_program(src)
    post = parse_formula(post)
    names = sorted(free_vars(prog) | free_vars(post)
                   | (free_vars(parse_formula(pre)) if pre else set()))
    return prog, post, pre, names


class TestMachine(unittest.TestCase):
    def test_wrap(self):
        self.assertEqual((M4.lo, M4.hi), (-8, 7))
        self.assertEqual(M4.wrap(8), -8)
        self.assertEqual(M4.wrap(-9), 7)
        self.assertEqual(M4.wrap(7 * 7), 1)
        self.assertEqual([M4.wrap(v) for v in M4.values()], list(M4.values()))
        with self.assertRaises(ValueError):
            Machine(1)

    def test_states_enumerates_product(self):
        states = list(M3.states(['a', 'b']))
        self.assertEqual(len(states), 64)
        self.assertEqual(len({(s['a'], s['b']) for s in states}), 64)


class TestSyntax(unittest.TestCase):
    def test_parse_program(self):
        p = parse_program('x := 1; if x < y then y := x * 2 + 1 else skip end')
        self.assertEqual(p[0], 'seq')
        self.assertEqual(p[1], ('assign', 'x', ('num', 1)))
        self.assertEqual(p[2][2], ('assign', 'y', ('add', ('mul', ('var', 'x'), ('num', 2)), ('num', 1))))

    def test_formula_precedence(self):
        f = parse_formula('a < b || b < c && c < d => !(a == d)')
        self.assertEqual(f[0], 'imp')
        self.assertEqual(f[1][0], 'or')
        self.assertEqual(f[1][2][0], 'and')
        self.assertEqual(f[2], ('not', ('eq', ('var', 'a'), ('var', 'd'))))

    def test_parenthesised_expression_in_formula(self):
        f = parse_formula('(x + 1) * 2 > y')
        self.assertEqual(f, ('lt', ('var', 'y'), ('mul', ('add', ('var', 'x'), ('num', 1)), ('num', 2))))

    def test_while_annotations(self):
        p = parse_program('while i < n invariant i <= n variant n - i do i := i + 1 end')
        _, b, inv, body, var = p
        self.assertEqual(inv, ('le', ('var', 'i'), ('var', 'n')))
        self.assertEqual(var, ('sub', ('var', 'n'), ('var', 'i')))

    def test_syntax_errors(self):
        for bad in ('x := ', 'if x then y := 1 end', 'x := 1 $', 'while x < 1 do skip'):
            with self.assertRaises(SyntaxError):
                parse_program(bad)

    def test_subst_and_show(self):
        f = parse_formula('x + y == x')
        g = subst(f, 'x', parse_program('z := y * 2')[2])
        self.assertEqual(show(g), '(((y * 2) + y) == (y * 2))')


class TestRun(unittest.TestCase):
    def test_ok_fail_diverge(self):
        p = parse_program('while x != 0 do x := x - 2 end')
        self.assertEqual(run(p, {'x': 4}, M4), (OK, {'x': 0}))
        self.assertEqual(run(p, {'x': -8}, M4), (OK, {'x': 0}))  # wraps round
        self.assertEqual(run(p, {'x': 3}, M4), (DIVERGE, None))
        q = parse_program('x := x + 1; assert x > 0')
        self.assertEqual(run(q, {'x': 7}, M4), (FAIL, None))  # 7 + 1 wraps to -8

    def test_nested_loop_divergence_propagates(self):
        p = parse_program('while y < 3 do y := y + 1; while x == 1 do skip end end')
        self.assertEqual(run(p, {'x': 1, 'y': 0}, M4)[0], DIVERGE)
        self.assertEqual(run(p, {'x': 0, 'y': 0}, M4), (OK, {'x': 0, 'y': 3}))


class TestLoopFreeExactness(unittest.TestCase):
    """Without loops the syntactic wp is the exact safe set: sound and weakest."""

    def test_random_battery(self):
        rng = random.Random(1)
        names = ['x', 'y']
        for _ in range(150):
            prog = random_program(rng, names, 4)
            post = random_formula(rng, names, 2)
            pre, vcs = wp_syntactic(prog, post)
            self.assertEqual(vcs, [])
            sem = SetSemantics(names, M3)
            wlp_exec, wp_exec = exec_sets(prog, post, names, M3)
            self.assertEqual(sem.where(pre), wlp_exec, show(pre))
            self.assertEqual(sem.wlp(prog, post), wlp_exec)
            # no loops: nothing diverges, so wlp == wp
            self.assertEqual(wlp_exec, wp_exec)

    def test_weakest_means_every_excluded_state_fails_concretely(self):
        prog, post, _, names = triple('abs')
        pre, _ = wp_syntactic(prog, post)
        excluded = [st for st in M4.states(names) if not holds(pre, st, M4)]
        self.assertEqual(len(excluded), 16)
        for st in excluded:
            self.assertEqual(st['x'], -8)
            r, fin = run(prog, st, M4)
            self.assertEqual(r, OK)
            self.assertFalse(holds(post, fin, M4))

    def test_swap_proved_with_overflow(self):
        prog, post, pre_src, names = triple('swap')
        for mach in (M3, M4):
            pre, _ = wp_syntactic(prog, post)
            ok, cex = valid(('imp', parse_formula(pre_src), pre), names, mach)
            self.assertTrue(ok, cex)

    def test_assert_strengthens(self):
        prog = parse_program('assert x > 0; x := x - 1')
        pre, _ = wp_syntactic(prog, parse_formula('x >= 0'))
        sem = SetSemantics(['x'], M4)
        self.assertEqual(sorted(k[0] for k in sem.where(pre)), list(range(1, 8)))


class TestFixpoints(unittest.TestCase):
    def test_random_loops_match_execution(self):
        rng = random.Random(2)
        names = ['x', 'y']
        loops = 0
        for _ in range(150):
            prog = random_program(rng, names, 4, loops=True)
            loops += 'while' in repr(prog)
            post = random_formula(rng, names, 2)
            sem = SetSemantics(names, M3)
            wlp_exec, wp_exec = exec_sets(prog, post, names, M3)
            wlp = sem.wlp(prog, post)
            wp = sem.wp(prog, post)
            self.assertEqual(wlp, wlp_exec)
            self.assertEqual(wp, wp_exec)
            self.assertLessEqual(wp, wlp)
            # the gap between them is exactly the diverging states
            div = {state_key(st, names) for st in M3.states(names)
                   if run(prog, st, M3)[0] == DIVERGE}
            self.assertEqual(wlp - wp, frozenset(div))
        self.assertGreater(loops, 30)

    def test_greatest_vs_least_fixpoint(self):
        prog = parse_program('while x != 0 do x := x - 2 end')
        post = parse_formula('x == 0')
        sem = SetSemantics(['x'], M4)
        self.assertEqual(len(sem.wlp(prog, post)), 16)
        self.assertEqual(sorted(k[0] for k in sem.wp(prog, post)), [-8, -6, -4, -2, 0, 2, 4, 6])


class TestInvariants(unittest.TestCase):
    def test_mult_vcs_valid_and_pre_sound(self):
        prog, post, _, names = triple('mult')
        pre, vcs = wp_syntactic(prog, post)
        self.assertTrue(all(ok for _, ok, _ in check_vcs(vcs, names, M4)))
        sem = SetSemantics(names, M4)
        syn, exact = sem.where(pre), sem.wlp(prog, post)
        self.assertLess(syn, exact)  # sound, but strictly stronger
        for k in exact - syn:
            st = sem.as_state(k)
            self.assertLess(st['n'], 0)
            self.assertEqual(M4.wrap(st['n'] * st['m']), 0)

    def test_mult_total(self):
        prog, post, _, names = triple('mult')
        pre, vcs = wp_syntactic(prog, post, total=True)
        self.assertTrue(all(ok for _, ok, _ in check_vcs(vcs, names, M4)))
        sem = SetSemantics(names, M4)
        self.assertLessEqual(sem.where(pre), sem.wp(prog, post))

    def test_total_needs_variant(self):
        with self.assertRaises(ValueError):
            wp_syntactic(parse_program('while x < 1 do x := x + 1 end'), TRUE, total=True)

    def test_bad_variant_is_caught(self):
        # i := i + 1 with variant i: increases, so the decrease VC must fail.
        prog = parse_program('while i < n invariant true variant i do i := i + 1 end')
        _, vcs = wp_syntactic(prog, TRUE, total=True)
        results = {n: ok for n, ok, _ in check_vcs(vcs, ['i', 'n'], M4)}
        self.assertFalse(results['preserved+decreases'])

    def test_wrong_invariant_is_unsound_without_vcs(self):
        prog = parse_program('r := 0; i := 0; while i < n invariant r == i * m && 0 <= i '
                             'do r := r + m; i := i + 2 end')
        post = parse_formula('r == n * m')
        names = ['i', 'm', 'n', 'r']
        pre, vcs = wp_syntactic(prog, post)
        self.assertFalse(all(ok for _, ok, _ in check_vcs(vcs, names, M4)))
        sem = SetSemantics(names, M4)
        unsound = sem.where(pre) - sem.wlp(prog, post)
        self.assertTrue(unsound)
        for k in list(unsound)[:50]:
            r, fin = run(prog, sem.as_state(k), M4)
            self.assertTrue(r == FAIL or (r == OK and not holds(post, fin, M4)))

    def test_random_invariants_sound_when_vcs_valid(self):
        # Random loops with random candidate invariants: whenever every VC is
        # valid, the syntactic precondition must lie inside the exact wlp.
        rng = random.Random(3)
        names = ['x', 'y']
        checked = 0
        for _ in range(400):
            b = random_formula(rng, names, 0)
            body = random_program(rng, names, 2)
            inv = random_formula(rng, names, 1) if rng.random() < 0.8 else TRUE
            loop = ('while', b, inv, body, None)
            prog = ('seq', random_program(rng, names, 1), loop)
            post = random_formula(rng, names, 1)
            pre, vcs = wp_syntactic(prog, post)
            if all(ok for _, ok, _ in check_vcs(vcs, names, M3)):
                checked += 1
                sem = SetSemantics(names, M3)
                self.assertLessEqual(sem.where(pre), sem.wlp(prog, post))
        self.assertGreater(checked, 20)


if __name__ == '__main__':
    unittest.main()
