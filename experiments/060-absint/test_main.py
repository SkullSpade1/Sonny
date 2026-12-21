"""Tests for 060 -- interval abstract interpretation against concrete runs."""

import itertools
import random
import unittest

import main
from main import (
    AbstractMachine,
    AnalysisResult,
    Assign,
    Assert,
    Bin,
    CFG,
    If,
    Iv,
    Num,
    Skip,
    Step,
    StepLimit,
    Stmt,
    Unknown,
    Var,
    While,
    add,
    and_iv,
    build_cfg,
    concrete_run,
    div,
    eq,
    ge,
    gt,
    join,
    le,
    lt,
    mul,
    ne,
    neg,
    or_iv,
    parse,
    random_expr,
    random_program,
    subset,
    sub,
    vars_of,
    widen,
)

TOP = main.TOP


def sample_values(iv):
    lo = iv.lo if iv.lo is not None else -4
    hi = iv.hi if iv.hi is not None else 4
    return list(range(lo, hi + 1))


class IntervalTests(unittest.TestCase):
    def intervals(self):
        values = [None, -2, -1, 0, 1, 2]
        out = []
        for lo in values:
            for hi in values:
                iv = Iv(lo, hi)
                if not iv.is_empty():
                    out.append(iv)
        return out

    def test_arithmetic_sound_and_exact(self):
        ops = {
            "+": (add, lambda x, y: x + y),
            "-": (sub, lambda x, y: x - y),
            "*": (mul, lambda x, y: x * y),
        }
        for a, b in itertools.product(self.intervals(), repeat=2):
            for name, (abstract_op, concrete_op) in ops.items():
                with self.subTest(op=name, a=a, b=b):
                    result = abstract_op(a, b)
                    values = [concrete_op(x, y)
                              for x in sample_values(a) for y in sample_values(b)]
                    for value in values:
                        self.assertTrue(result.contains(value),
                                        (a, b, value, result))
                    if None not in (a.lo, a.hi, b.lo, b.hi):
                        self.assertEqual((result.lo, result.hi),
                                         (min(values), max(values)))

    def test_division_sound(self):
        for a, b in itertools.product(self.intervals(), repeat=2):
            if b.contains(0):
                self.assertEqual(div(a, b), TOP)
                continue
            with self.subTest(a=a, b=b):
                result = div(a, b)
                values = [x // y
                          for x in sample_values(a) for y in sample_values(b)
                          if y != 0]
                for value in values:
                    self.assertTrue(result.contains(value), (a, b, value, result))
                if None not in (a.lo, a.hi, b.lo, b.hi):
                    # floor division's extrema sit on the corners
                    self.assertEqual((result.lo, result.hi),
                                     (min(values), max(values)))

    def test_join_is_least_upper_bound(self):
        intervals = self.intervals()
        for a, b in itertools.product(intervals, repeat=2):
            joined = join(a, b)
            self.assertTrue(subset(a, joined) and subset(b, joined))
            for candidate in intervals:
                if subset(a, candidate) and subset(b, candidate):
                    self.assertTrue(subset(joined, candidate),
                                    (a, b, joined, candidate))

    def test_widen_is_an_upper_bound_and_stabilizes(self):
        # widen is above the join of its arguments
        intervals = self.intervals()
        for a, b in itertools.product(intervals, repeat=2):
            widened = widen(a, join(a, b))
            self.assertTrue(subset(join(a, b), widened), (a, b, widened))
            # widening an unchanged value changes nothing
            self.assertEqual(widen(a, a), a)
        # an ascending chain reaches a fixpoint in finitely many steps
        chain = [Iv(0, 0), Iv(0, 1), Iv(-1, 1), Iv(-2, 3), Iv(-2, 4)]
        current = chain[0]
        for value in chain[1:]:
            current = widen(current, value)
            self.assertTrue(subset(value, current))
        self.assertEqual(current, TOP)


class ParserTests(unittest.TestCase):
    def test_precedence(self):
        [stmt] = parse("x = 1 + 2 * 3;")
        self.assertEqual(stmt.name, "x")
        self.assertEqual(stmt.expr, Bin("+", Num(1), Bin("*", Num(2), Num(3))))

    def test_boolean_precedence(self):
        [stmt] = parse("assert(1 + 2 < 4 && x == 0 || y != 1);")
        self.assertEqual(
            stmt.cond,
            Bin("||",
                Bin("&&",
                    Bin("<", Bin("+", Num(1), Num(2)), Num(4)),
                    Bin("==", Var("x"), Num(0))),
                Bin("!=", Var("y"), Num(1))))

    def test_unary_desugar(self):
        [stmt] = parse("x = -1;")
        self.assertEqual(stmt.expr, Bin("-", Num(0), Num(1)))
        [stmt] = parse("assert(!x);")
        self.assertEqual(stmt.cond, Bin("==", Var("x"), Num(0)))


class ConcreteTests(unittest.TestCase):
    def machine(self, text):
        machine = AbstractMachine(parse(text))
        return machine, {name: 0 for name in machine.vars}

    def test_final_state_and_control_flow(self):
        machine, env = self.machine(
            "x = 5; y = x * 2; if (y > 5) { x = y - 1; } else { x = 0; } "
            "while (x < 12) { x = x + 2; }")
        run = concrete_run(machine.cfg, env)
        self.assertEqual(run.outcome, "exit")
        self.assertEqual(run.env["x"], 13)
        self.assertEqual(run.env["y"], 10)

    def test_assert_div0_and_timeout_outcomes(self):
        machine, env = self.machine("x = 1; assert(x > 100);")
        self.assertEqual(concrete_run(machine.cfg, env).outcome, "assert")
        machine, env = self.machine("x = 1; y = 1 / (x - x);")
        self.assertEqual(concrete_run(machine.cfg, env).outcome, "div0")
        machine, env = self.machine("while (1) { skip; }")
        self.assertEqual(concrete_run(machine.cfg, env, max_steps=50).outcome,
                         "timeout")


class AnalysisTests(unittest.TestCase):
    def test_straight_line_matches_direct_evaluation(self):
        rng = random.Random(5)
        for _ in range(15):
            program = [Assign(rng.choice(main.VARS), random_expr(rng, 2))
                       for _ in range(rng.randint(1, 5))]
            machine = AbstractMachine(program)
            result = machine.run()
            expected = machine.init_state()
            for stmt in program:
                node = next(n for n in machine.cfg.nodes
                            if machine.cfg.stmt_of.get(n) is stmt)
                self.assertEqual(result.state_in[node], expected)
                expected = dict(expected)
                expected[stmt.name] = machine.eval_expr(stmt.expr, expected, set())
            self.assertEqual(result.widen_count, 0)

    def test_random_programs_agree_with_concrete_runs(self):
        stats = main.soundness_fuzz(programs=50, runs=8, seed=11)
        self.assertEqual(stats["problems"], [])
        self.assertGreater(stats["checked"], 1000)
        # the generator must exercise the interesting outcomes
        self.assertGreater(stats["outcomes"]["assert"], 0)
        self.assertGreater(stats["outcomes"]["div0"], 0)

    def test_dead_code_behind_constant_false_guard(self):
        machine = AbstractMachine(parse("while (0) { x = 1; }"))
        result = machine.run()
        assigns = [n for n in machine.cfg.nodes
                   if isinstance(machine.cfg.stmt_of.get(n), Assign)]
        self.assertEqual(len(assigns), 1)
        self.assertIsNone(result.state_in[assigns[0]])
        run = concrete_run(machine.cfg, {"x": 0})
        self.assertNotIn(assigns[0], [node for node, _ in run.visited])

    def test_widening_makes_the_ascending_chain_terminate(self):
        program = parse("x = 0; while (x >= 0) { x = x + 1; }")
        result = AbstractMachine(program).run()
        heads = [n for n in result.state_in if n in AbstractMachine(program).cfg.loop_heads]
        self.assertEqual(len(heads), 1)
        self.assertIsNone(result.state_in[heads[0]]["x"].hi)
        self.assertGreater(result.widen_count, 0)
        with self.assertRaises(StepLimit):
            AbstractMachine(program, widen_after=None, max_steps=200).run()

    def test_widening_keeps_the_loop_exit_precise(self):
        machine = AbstractMachine(parse("x = 0; while (x < 10) { x = x + 1; }"))
        result = machine.run()
        exit_state = result.state_in[machine.cfg.exit]
        self.assertTrue(exit_state["x"].contains(10))
        self.assertFalse(exit_state["x"].contains(9))

    def test_assert_statuses(self):
        machine = AbstractMachine(parse(
            "x = 0;"
            "assert(x == 0);"
            "assert(x > 0);"
            "unknown(x);"
            "if (x == 0) { y = 1; } else { y = 2; }"
            "assert(y >= 1);"
            "assert(y == 1);"
            "if (0) { assert(1 == 2); }"))
        result = machine.run()
        asserts = [n for n in machine.cfg.nodes
                   if isinstance(machine.cfg.stmt_of.get(n), Assert)]
        self.assertEqual([result.assert_status.get(n) for n in asserts],
                         ["proven", "fails", "proven", "may-fail", None])

    def test_division_alarms(self):
        machine = AbstractMachine(parse(
            "unknown(x);"
            "a = 100 / x;"
            "if (x > 0) { b = 100 / x; }"
            "x = 5;"
            "c = 100 / x;"
            "d = 1 / (x - x);"))
        result = machine.run()
        assigns = [n for n in machine.cfg.nodes
                   if isinstance(machine.cfg.stmt_of.get(n), Assign)]
        # a, b, x = 5, c, d -- in program order
        flags = ["div0" in result.alarms.get(n, set()) for n in assigns]
        self.assertEqual(flags, [True, False, False, False, True])

    def test_result_is_a_fixpoint(self):
        rng = random.Random(3)
        for _ in range(10):
            machine = AbstractMachine(random_program(rng))
            result = machine.run()
            for node in machine.cfg.nodes:
                state = result.state_in[node]
                if state is None:
                    continue
                step = machine.transfer(node, state)
                for succ, out in step.succs.items():
                    self.assertIsNotNone(result.state_in[succ])
                    self.assertTrue(main.state_subset(out, result.state_in[succ]),
                                    (node, succ, out, result.state_in[succ]))

    def test_deterministic(self):
        rng = random.Random(7)
        program = random_program(rng)
        first = AbstractMachine(program).run()
        second = AbstractMachine(program).run()
        self.assertEqual(first.state_in, second.state_in)
        self.assertEqual(first.alarms, second.alarms)
        self.assertEqual(first.assert_status, second.assert_status)

    def test_while_false_runs_no_iterations(self):
        machine = AbstractMachine(parse("x = 3; while (0) { x = 9; } assert(x == 3);"))
        result = machine.run()
        self.assertEqual(list(result.assert_status.values()), ["proven"])
        self.assertEqual(result.state_in[machine.cfg.exit]["x"], Iv(3, 3))

    def test_refine_directly(self):
        machine = AbstractMachine(parse("skip;"))
        self.assertIsNone(
            machine.refine(Bin("<", Var("x"), Num(3)), {"x": Iv(5, 8)}, True))
        self.assertEqual(
            machine.refine(Bin("<", Var("x"), Num(3)), {"x": Iv(5, 8)}, False),
            {"x": Iv(5, 8)})
        self.assertEqual(
            machine.refine(Bin("<", Var("x"), Num(3)), {"x": Iv(0, 10)}, False),
            {"x": Iv(3, 10)})
        self.assertEqual(
            machine.refine(Bin("==", Var("x"), Num(4)), {"x": Iv(0, 10)}, True),
            {"x": Iv(4, 4)})
        self.assertEqual(
            machine.refine(Bin(">", Var("x"), Num(0)), {"x": TOP}, True),
            {"x": Iv(1, None)})
        self.assertEqual(
            machine.refine(Bin("!=", Var("x"), Num(0)), {"x": TOP}, False),
            {"x": Iv(0, 0)})
        state = {"x": TOP, "y": TOP}
        narrowed = machine.refine(
            Bin("&&", Bin("<", Var("x"), Num(3)), Bin(">", Var("y"), Num(0))),
            state, True)
        self.assertEqual(narrowed["x"], Iv(None, 2))
        self.assertEqual(narrowed["y"], Iv(1, None))
        narrowed = machine.refine(
            Bin("||", Bin("<", Var("x"), Num(3)), Bin(">", Var("y"), Num(0))),
            state, False)
        self.assertEqual(narrowed["x"], Iv(3, None))
        self.assertEqual(narrowed["y"], Iv(None, 0))


if __name__ == "__main__":
    unittest.main()
