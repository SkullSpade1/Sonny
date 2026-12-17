"""Tests for the Lisp -> VM compiler (experiment 024).

The centrepiece is differential testing: the tree-walking interpreter and
the compiled bytecode must agree on hundreds of randomly generated,
always-terminating programs. Closure conversion gets its own targeted
tests, since it is the part that can go subtly wrong.
"""

import random
import unittest

from lispvm import (
    Compiler,
    LispError,
    UnboundError,
    VMError,
    disassemble,
    evaluate,
    free_vars,
    read,
    run,
    to_ast,
)


def compile_source(source):
    ast = to_ast(read(source))
    code, slots = Compiler().compile(ast)
    return code, slots


def run_both(source):
    ast = to_ast(read(source))
    interpreted = evaluate(ast, [])
    code, slots = compile_source(source)
    return interpreted, run(code, slots)


class ReaderTests(unittest.TestCase):
    def test_atoms_and_lists(self):
        self.assertEqual(read("42"), 42)
        self.assertEqual(read("(+ 1 2)"), ["+", 1, 2])
        self.assertEqual(read("(f (g 1) 2)"), ["f", ["g", 1], 2])

    def test_errors(self):
        for bad in ["(", ")", "(1 2", "1 2"]:
            with self.assertRaises(LispError, msg=bad):
                read(bad)


class FreeVariableTests(unittest.TestCase):
    def test_lambda_binds_params(self):
        ast = to_ast(read("(lambda (x) (+ x y))"))
        self.assertEqual(free_vars(ast), {"y"})

    def test_let_binds_body_not_bindings(self):
        ast = to_ast(read("(let ((x 1)) (+ x y))"))
        self.assertEqual(free_vars(ast), {"y"})
        ast = to_ast(read("(let ((x 1)) x)"))
        self.assertEqual(free_vars(ast), set())

    def test_let_is_sequential(self):
        # The second binding sees the first (let* semantics).
        ast = to_ast(read("(let ((a 1) (b a)) b)"))
        self.assertEqual(free_vars(ast), set())

    def test_nested_lambdas(self):
        ast = to_ast(read("(lambda (x) (lambda (y) (+ x y)))"))
        self.assertEqual(free_vars(ast), set())


class InterpreterTests(unittest.TestCase):
    def test_arithmetic(self):
        ast = to_ast(read("(* (+ 2 3) (- 10 4))"))
        self.assertEqual(evaluate(ast, []), 30)

    def test_let_star(self):
        ast = to_ast(read("(let ((a 2) (b (* a 3))) (+ a b))"))
        self.assertEqual(evaluate(ast, []), 8)

    def test_shadowing(self):
        ast = to_ast(read("(let ((x 1)) (let ((x 2)) x))"))
        self.assertEqual(evaluate(ast, []), 2)

    def test_lambda_and_closure(self):
        # A lambda returning a lambda: the inner function keeps x alive.
        inner = evaluate(to_ast(read("((lambda (x) (lambda (y) (+ x y))) 10)")), [])
        self.assertEqual(inner[0], "func")
        self.assertEqual(inner[3], [{"x": 10}])  # x lives in the closure env
        self.assertEqual(evaluate(to_ast(read("(((lambda (x) (lambda (y) (+ x y))) 10) 5)")), []), 15)

    def test_unbound(self):
        with self.assertRaises(UnboundError):
            evaluate(to_ast(read("(foo 1)")), [])

    def test_applying_non_function(self):
        with self.assertRaises(LispError):
            evaluate(to_ast(read("(1 2)")), [])


class CompilerTests(unittest.TestCase):
    def test_both_engines_agree_on_small_programs(self):
        programs = [
            "42",
            "(+ 1 2)",
            "(if (< 1 2) 10 20)",
            "(let ((x 4)) ((lambda (y) (* x y)) 3))",
            "(((lambda (x) (lambda (y) (+ x y))) 10) 5)",
            "(let ((f (lambda (n) (* n n)))) (+ (f 3) (f 4)))",
            "(let ((x 1)) (let ((x 2)) (+ x 1)))",
            "((((lambda (a) (lambda (b) (lambda (c) (+ a (+ b c))))) 1) 2) 3)",
        ]
        for source in programs:
            with self.subTest(source=source):
                interpreted, compiled = run_both(source)
                self.assertEqual(interpreted, compiled)

    def test_closure_captures_let_binding(self):
        self.assertEqual(run_both("(let ((n 7)) ((lambda () n)))"), (7, 7))

    def test_nested_capture_chain(self):
        # Each lambda captures a variable the previous one captured:
        # 1 -> (lambda (b) ...) -> (lambda (c) ...) -> 6.
        source = "((((lambda (a) (lambda (b) (lambda (c) (+ a (+ b c))))) 1) 2) 3)"
        self.assertEqual(run_both(source), (6, 6))

    def test_unbound_at_compile_time(self):
        with self.assertRaises(UnboundError):
            compile_source("(+ x 1)")

    def test_arity_mismatch_at_runtime(self):
        code, slots = compile_source("((lambda (x y) x) 1)")
        with self.assertRaises(VMError):
            run(code, slots)

    def test_disassembly_lists_every_instruction(self):
        code, _ = compile_source("(let ((x 1)) (+ x 2))")
        self.assertEqual(len(disassemble(code).splitlines()), len(code))

    def test_lambda_body_is_jumped_over(self):
        # The closure body must not execute inline when the lambda is made.
        code, slots = compile_source("(lambda (x) (+ x 1))")
        self.assertEqual(run(code, slots)[0], "closure")


# --------------------------------------------------------------------------
# Random programs: well-scoped, terminating (no recursion)
# --------------------------------------------------------------------------

def gen_expr(rng, scope, depth):
    if depth <= 0 or rng.random() < 0.35:
        options = [str(rng.randint(0, 9))]
        if scope:
            options.append(rng.choice(scope))
        return rng.choice(options)
    kind = rng.choice(["bin", "if", "let", "lambda", "app"])
    if kind == "bin":
        op = rng.choice(["+", "-", "*", "<", "="])
        return f"({op} {gen_expr(rng, scope, depth - 1)} {gen_expr(rng, scope, depth - 1)})"
    if kind == "if":
        return f"(if {gen_expr(rng, scope, depth - 1)} {gen_expr(rng, scope, depth - 1)} {gen_expr(rng, scope, depth - 1)})"
    if kind == "let":
        name = f"v{rng.randint(0, 999)}"
        binding = gen_expr(rng, scope, depth - 1)
        body = gen_expr(rng, scope + [name], depth - 1)
        return f"(let (({name} {binding})) {body})"
    if kind == "lambda":
        param = f"p{rng.randint(0, 999)}"
        body = gen_expr(rng, scope + [param], depth - 1)
        return f"(lambda ({param}) {body})"
    # application of a lambda literal: can never get stuck
    param = f"p{rng.randint(0, 999)}"
    body = gen_expr(rng, scope + [param], depth - 1)
    arg = gen_expr(rng, scope, depth - 1)
    return f"((lambda ({param}) {body}) {arg})"


class DifferentialTests(unittest.TestCase):
    def interpreted_outcome(self, source):
        """(ok, value) or (error, type name) -- both engines must agree."""
        try:
            return ("ok", evaluate(to_ast(read(source)), []))
        except Exception as exc:  # noqa: BLE001 - the point is to compare failure kinds
            return ("error", type(exc).__name__)

    def compiled_outcome(self, source):
        try:
            code, slots = compile_source(source)
            return ("ok", run(code, slots))
        except Exception as exc:  # noqa: BLE001
            return ("error", type(exc).__name__)

    def test_three_hundred_random_programs(self):
        rng = random.Random(20261218)
        for i in range(300):
            # Force an integer result: the two engines represent *functions*
            # differently (('func', ...) vs ('closure', ...)), so comparing
            # function values would compare representations, not behaviour.
            source = f"(if {gen_expr(rng, [], 4)} {rng.randint(0, 9)} {rng.randint(0, 9)})"
            with self.subTest(i=i, source=source):
                self.assertEqual(self.interpreted_outcome(source), self.compiled_outcome(source), source)


if __name__ == "__main__":
    unittest.main()
