"""Tests for the tiny Forth (experiment 025).

Covers the three layers that can break independently: the data stack and
primitives, compile-time control flow (immediate words patching branches),
and the dictionary (recursion, redefinition, error handling).
"""

import unittest

from forth import ForthError, StackUnderflow, UnknownWord, run


def output(source):
    _, printed = run(source)
    return printed


def stack(source):
    final, _ = run(source)
    return final


class StackAndPrimitiveTests(unittest.TestCase):
    def test_arithmetic(self):
        self.assertEqual(stack("1 2 + 3 *"), [9])
        self.assertEqual(stack("10 3 -"), [7])

    def test_symmetric_division(self):
        # Forth truncates toward zero: -7 / 2 is -3, not Python's -4.
        self.assertEqual(stack("-7 2 /"), [-3])
        self.assertEqual(stack("7 -2 /"), [-3])
        self.assertEqual(stack("-7 2 MOD"), [-1])

    def test_stack_words(self):
        self.assertEqual(stack("1 2 DUP"), [1, 2, 2])
        self.assertEqual(stack("1 2 SWAP"), [2, 1])
        self.assertEqual(stack("1 2 OVER"), [1, 2, 1])
        self.assertEqual(stack("1 2 3 ROT"), [2, 3, 1])
        self.assertEqual(stack("1 2 NIP"), [2])
        self.assertEqual(stack("1 2 2DUP"), [1, 2, 1, 2])
        # ?DUP duplicates a non-zero top; 0 is left alone (not dropped).
        self.assertEqual(stack("0 ?DUP 5 ?DUP"), [0, 5, 5])

    def test_comparisons_push_flags(self):
        self.assertEqual(stack("1 2 <"), [1])
        self.assertEqual(stack("1 2 >"), [0])
        self.assertEqual(stack("2 2 ="), [1])
        self.assertEqual(stack("0 0="), [1])

    def test_output(self):
        self.assertEqual(output("1 2 + ."), "3")
        self.assertEqual(output("65 EMIT 66 EMIT"), "AB")
        self.assertEqual(output("1 . CR 2 ."), "1\n2")

    def test_return_stack(self):
        self.assertEqual(stack("5 >R R@ R> +"), [10])

    def test_depth(self):
        self.assertEqual(stack("1 2 3 DEPTH"), [1, 2, 3, 3])


class ControlFlowTests(unittest.TestCase):
    def test_if_then(self):
        # IF is compile-only, as in standard Forth: it lives in definitions.
        self.assertEqual(stack(": t IF 42 THEN ; 1 t"), [42])
        self.assertEqual(stack(": t IF 42 THEN ; 0 t"), [])

    def test_if_else_then(self):
        self.assertEqual(stack(": t IF 10 ELSE 20 THEN ; 1 t"), [10])
        self.assertEqual(stack(": t IF 10 ELSE 20 THEN ; 0 t"), [20])

    def test_begin_until(self):
        # Count down from 5 to 0.
        self.assertEqual(stack(": down BEGIN DUP 0 > WHILE 1 - REPEAT ; 5 down"), [0])

    def test_begin_until_simple(self):
        self.assertEqual(stack(": inc BEGIN 1 + DUP 5 = UNTIL ; 0 inc"), [5])

    def test_nested_control_flow(self):
        source = ": classify DUP 0 < IF DROP -1 ELSE DUP 0 = IF DROP 0 ELSE DROP 1 THEN THEN ;"
        self.assertEqual(stack(f"{source} -5 classify 0 classify 5 classify"), [-1, 0, 1])


class DictionaryTests(unittest.TestCase):
    def test_colon_definition(self):
        self.assertEqual(stack(": sq DUP * ; 7 sq"), [49])

    def test_recursive_factorial(self):
        source = ": fact DUP 2 < IF DROP 1 ELSE DUP 1 - RECURSE * THEN ;"
        self.assertEqual(stack(f"{source} 6 fact"), [720])

    def test_fibonacci_by_name(self):
        # Early binding: `fib` inside the definition refers to itself.
        source = ": fib DUP 2 < IF ELSE DUP 1 - fib SWAP 2 - fib + THEN ;"
        self.assertEqual(stack(f"{source} 10 fib"), [55])

    def test_redefinition_shadows(self):
        self.assertEqual(stack(": f 1 ; : f 2 ; f"), [2])
        # Early binding: the old definition keeps calling the old f.
        self.assertEqual(stack(": f 1 ; : g f ; : f 2 ; g"), [1])

    def test_words_lists_dictionary(self):
        self.assertIn("DUP", output("WORDS"))


class ErrorTests(unittest.TestCase):
    def test_stack_underflow(self):
        with self.assertRaises(StackUnderflow):
            run("+")

    def test_unknown_word(self):
        with self.assertRaises(UnknownWord):
            run("FOOBARBAZ")

    def test_division_by_zero(self):
        with self.assertRaises(ForthError):
            run("1 0 /")

    def test_unfinished_definition(self):
        with self.assertRaises(ForthError):
            run(": f 1 2 +")

    def test_unbalanced_control(self):
        with self.assertRaises(ForthError):
            run(": f 1 IF 2 ;")

    def test_compile_only_words_in_interpret_mode(self):
        with self.assertRaises(ForthError):
            run("IF")

    def test_return_stack_underflow(self):
        with self.assertRaises(StackUnderflow):
            run("R>")


if __name__ == "__main__":
    unittest.main()
