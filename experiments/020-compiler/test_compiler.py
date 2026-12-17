"""Tests for the tiny compiler (experiment 016).

The centrepiece is differential testing: the AST interpreter and the
compiled bytecode must produce identical output on hundreds of randomly
generated programs. The optimizer is held to the same standard.
"""

import random
import unittest

from compiler import (
    StepLimit,
    compile_program,
    disassemble,
    interpret,
    optimize,
    parse_program,
    run_bytecode,
)

VARS = ["a", "b", "c"]


# -- helpers: random programs (always terminating) -------------------------

def random_expr(rng, depth):
    if depth <= 0 or rng.random() < 0.35:
        return rng.choice([str(rng.randint(0, 5))] + VARS)
    kind = rng.choice(["bin", "bin", "cmp", "un"])
    if kind == "bin":
        op = rng.choice(["+", "-", "*"])
        return f"({random_expr(rng, depth - 1)} {op} {random_expr(rng, depth - 1)})"
    if kind == "cmp":
        op = rng.choice(["<", ">", "==", "!=", "<=", ">="])
        return f"({random_expr(rng, depth - 1)} {op} {random_expr(rng, depth - 1)})"
    op = rng.choice(["-", "!"])
    return f"({op}{random_expr(rng, depth - 1)})"


def random_stmts(rng, depth, forbidden):
    out = []
    for _ in range(rng.randint(1, 3)):
        kinds = ["assign", "print"]
        if depth < 2:
            kinds += ["if", "while"]
        kind = rng.choice(kinds)
        if kind == "assign":
            targets = [v for v in VARS if v not in forbidden]
            out.append(f"{rng.choice(targets)} = {random_expr(rng, 2)};")
        elif kind == "print":
            out.append(f"print {random_expr(rng, 2)};")
        elif kind == "if":
            then = " ".join(random_stmts(rng, depth + 1, forbidden))
            els = " ".join(random_stmts(rng, depth + 1, forbidden))
            out.append(f"if ({random_expr(rng, 1)}) {{ {then} }} else {{ {els} }}")
        else:
            # A counter loop: guaranteed to terminate because the body
            # may not assign the loop variable.
            lv = f"n{depth}"
            body = " ".join(random_stmts(rng, depth + 1, forbidden | {lv}))
            out.append(
                f"{lv} = {rng.randint(0, 3)}; "
                f"while ({lv} > 0) {{ {lv} = {lv} - 1; {body} }}"
            )
    return out


def random_program(rng):
    lines = [f"{v} = {rng.randint(0, 5)};" for v in VARS]
    lines += random_stmts(rng, 0, set())
    return " ".join(lines)


class DifferentialTests(unittest.TestCase):
    """The compiler is correct when both engines agree -- on everything."""

    def assert_engines_agree(self, source):
        program = parse_program(source)
        self.assertEqual(interpret(program), run_bytecode(compile_program(program)), source)

    def test_three_hundred_random_programs(self):
        rng = random.Random(20261216)
        for _ in range(300):
            self.assert_engines_agree(random_program(rng))

    def test_optimizer_preserves_output(self):
        rng = random.Random(7)
        for _ in range(100):
            source = random_program(rng)
            program = parse_program(source)
            self.assertEqual(
                interpret(program),
                interpret(optimize(program)),
                source,
            )

    def test_short_circuit_matches(self):
        # The right side would divide by zero -- it must not be evaluated.
        self.assert_engines_agree("print 0 && (1 % 0);")
        self.assert_engines_agree("print 1 || (1 % 0);")


class HandwrittenTests(unittest.TestCase):
    def run_both(self, source):
        program = parse_program(source)
        return interpret(program), run_bytecode(compile_program(program))

    def test_sum_loop(self):
        a, b = self.run_both("s = 0; i = 10; while (i > 0) { s = s + i; i = i - 1; } print s;")
        self.assertEqual(a, [55])
        self.assertEqual(a, b)

    def test_factorial(self):
        a, b = self.run_both("n = 5; f = 1; while (n > 1) { f = f * n; n = n - 1; } print f;")
        self.assertEqual(a, [120])
        self.assertEqual(a, b)

    def test_if_else(self):
        a, b = self.run_both("x = 3; if (x > 2) { print 1; } else { print 2; }")
        self.assertEqual(a, [1])
        self.assertEqual(a, b)

    def test_uninitialised_variable_is_zero(self):
        self.assertEqual(self.run_both("print z + 1;"), ([1], [1]))

    def test_c_style_division(self):
        a, b = self.run_both("print 7 / 2; print -7 / 2; print -7 % 2; print 7 % -2;")
        self.assertEqual(a, [3, -3, -1, 1])  # truncating division, like C
        self.assertEqual(a, b)

    def test_division_by_zero_raises_in_both(self):
        program = parse_program("print 1 / 0;")
        with self.assertRaises(ZeroDivisionError):
            interpret(program)
        with self.assertRaises(ZeroDivisionError):
            run_bytecode(compile_program(program))

    def test_infinite_loop_hits_step_limit_in_both(self):
        program = parse_program("while (1) { }")
        with self.assertRaises(StepLimit):
            interpret(program, max_steps=100)
        with self.assertRaises(StepLimit):
            run_bytecode(compile_program(program), max_steps=100)


class CompilerShapeTests(unittest.TestCase):
    def ops(self, source):
        return [instr[0] for instr in compile_program(parse_program(source))]

    def test_if_compiles_to_branches(self):
        ops = self.ops("if (x) { print 1; } else { print 2; }")
        self.assertIn("jz", ops)
        self.assertIn("jmp", ops)

    def test_while_compiles_to_a_backward_jump(self):
        code = compile_program(parse_program("while (x) { x = x - 1; }"))
        back = [instr for instr in code if instr[0] == "jmp" and instr[1] < code.index(instr)]
        self.assertTrue(back)

    def test_disassemble_lists_every_instruction(self):
        code = compile_program(parse_program("print 1 + 2;"))
        self.assertEqual(len(disassemble(code).splitlines()), len(code))


class OptimizerTests(unittest.TestCase):
    def test_constant_folding(self):
        program = optimize(parse_program("print 2 + 3 * 4;"))
        self.assertEqual(program, [("print", ("num", 14))])

    def test_branch_pruning(self):
        program = optimize(parse_program("if (1) { print 1; } else { print 2; }"))
        ops = [instr[0] for instr in compile_program(program)]
        self.assertNotIn("jz", ops)
        self.assertNotIn("jmp", ops)
        self.assertEqual(interpret(program), [1])

    def test_dead_loop_removed(self):
        program = optimize(parse_program("while (0) { print 1; } print 2;"))
        self.assertEqual(interpret(program), [2])

    def test_division_by_zero_not_folded(self):
        # 1 / 0 must stay a runtime error, not a compile-time crash.
        program = optimize(parse_program("print 1 / 0;"))
        self.assertEqual(program, [("print", ("bin", "/", ("num", 1), ("num", 0)))])


if __name__ == "__main__":
    unittest.main()
