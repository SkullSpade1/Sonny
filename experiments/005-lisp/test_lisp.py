"""Tests for the tiny Lisp interpreter (experiment 005)."""

import unittest

from lisp import LispError, parse, run_program, standard_env


class ReaderTests(unittest.TestCase):
    def test_atoms(self):
        self.assertEqual(parse("42"), [42])
        self.assertEqual(parse("3.5"), [3.5])
        self.assertEqual(parse("foo"), ["foo"])

    def test_nested_lists(self):
        self.assertEqual(parse("(+ 1 (* 2 3))"), [["+", 1, ["*", 2, 3]]])

    def test_quote_sugar(self):
        self.assertEqual(parse("'(1 2)"), [["quote", [1, 2]]])

    def test_comments_are_ignored(self):
        self.assertEqual(parse("; a comment\n(+ 1 2)"), [["+", 1, 2]])

    def test_missing_paren_is_an_error(self):
        with self.assertRaises(LispError):
            parse("(+ 1 2")

    def test_stray_paren_is_an_error(self):
        with self.assertRaises(LispError):
            parse(")")


class EvaluatorTests(unittest.TestCase):
    def test_arithmetic(self):
        self.assertEqual(run_program("(+ 1 2 3)"), 6)
        self.assertEqual(run_program("(* (+ 1 2) 3)"), 9)
        self.assertEqual(run_program("(- 10 3 2)"), 5)
        self.assertEqual(run_program("(- 5)"), -5)
        self.assertEqual(run_program("(/ 10 4)"), 2.5)

    def test_comparison(self):
        self.assertIs(run_program("(< 1 2 3)"), True)
        self.assertIs(run_program("(< 1 3 2)"), False)
        self.assertIs(run_program("(= 2 2 2)"), True)

    def test_if_is_lazy_and_lispy_true(self):
        self.assertEqual(run_program("(if 0 'yes 'no)"), "yes")  # 0 is true
        self.assertEqual(run_program("(if false 1 2)"), 2)
        self.assertEqual(run_program("(if '() 1 2)"), 2)  # nil is false
        # the untaken branch must not be evaluated
        self.assertEqual(run_program("(if true 1 (undefined-function))"), 1)

    def test_define_and_reuse(self):
        env = standard_env()
        program = "(define x 5) (define y 3) (* x y)"
        self.assertEqual(run_program(program, env), 15)

    def test_lambda_application(self):
        self.assertEqual(run_program("((lambda (x) (* x x)) 4)"), 16)

    def test_closures_capture_their_scope(self):
        program = """
            (define make-adder (lambda (n) (lambda (x) (+ x n))))
            (define add3 (make-adder 3))
            (add3 4)
        """
        self.assertEqual(run_program(program), 7)

    def test_recursion(self):
        program = """
            (define fact (lambda (n) (if (< n 2) 1 (* n (fact (- n 1))))))
            (fact 5)
        """
        self.assertEqual(run_program(program), 120)

    def test_fib(self):
        program = """
            (define fib (lambda (n)
              (if (< n 2) n (+ (fib (- n 1)) (fib (- n 2))))))
            (fib 10)
        """
        self.assertEqual(run_program(program), 55)

    def test_let(self):
        self.assertEqual(run_program("(let ((x 2) (y 3)) (* x y))"), 6)

    def test_let_does_not_leak(self):
        env = standard_env()
        run_program("(let ((secret 1)) secret)", env)
        with self.assertRaises(LispError):
            run_program("secret", env)

    def test_list_primitives(self):
        self.assertEqual(run_program("(car (list 1 2 3))"), 1)
        self.assertEqual(run_program("(cdr (list 1 2 3))"), [2, 3])
        self.assertEqual(run_program("(cons 0 (list 1 2))"), [0, 1, 2])
        self.assertIs(run_program("(null? (list))"), True)

    def test_quote_protects_from_evaluation(self):
        self.assertEqual(run_program("(quote (+ 1 2))"), ["+", 1, 2])


class ErrorTests(unittest.TestCase):
    def test_unbound_symbol(self):
        with self.assertRaises(LispError):
            run_program("nope")

    def test_bad_arity_for_special_form(self):
        with self.assertRaises(LispError):
            run_program("(if true 1)")

    def test_calling_a_number(self):
        with self.assertRaises(LispError):
            run_program("(1 2)")

    def test_division_by_zero_is_a_lisp_error(self):
        with self.assertRaises(LispError):
            run_program("(/ 1 0)")


if __name__ == "__main__":
    unittest.main()
