"""Tests for the stack VM and assembler (experiment 009)."""

import unittest

from vm import (
    FACTORIAL,
    FIBONACCI,
    SQUARE,
    AsmError,
    VM,
    VmError,
    assemble,
    disassemble,
)


class AssemblerTests(unittest.TestCase):
    def test_basic_instructions(self):
        self.assertEqual(assemble("PUSH 1\nPUSH 2\nADD"), [("PUSH", 1), ("PUSH", 2), ("ADD",)])

    def test_labels_resolve_to_indices(self):
        program = assemble("loop: PUSH 1\nJMP loop")
        self.assertEqual(program, [("PUSH", 1), ("JMP", 0)])

    def test_forward_labels(self):
        program = assemble("JMP end\nPUSH 9\nend: HALT")
        self.assertEqual(program, [("JMP", 2), ("PUSH", 9), ("HALT",)])

    def test_comments_and_blank_lines(self):
        program = assemble("; comment\n\nPUSH 1 ; trailing\n")
        self.assertEqual(program, [("PUSH", 1)])

    def test_unknown_instruction(self):
        with self.assertRaises(AsmError):
            assemble("FROBNICATE 1")

    def test_wrong_arity(self):
        with self.assertRaises(AsmError):
            assemble("PUSH")
        with self.assertRaises(AsmError):
            assemble("ADD 1")

    def test_undefined_label(self):
        with self.assertRaises(AsmError):
            assemble("JMP nowhere")

    def test_duplicate_label(self):
        with self.assertRaises(AsmError):
            assemble("x: PUSH 1\nx: PUSH 2")

    def test_disassemble(self):
        text = disassemble(assemble("PUSH 5\nHALT"))
        self.assertIn("PUSH", text)
        self.assertIn("5", text)


class MachineTests(unittest.TestCase):
    def execute(self, source):
        return VM().run(assemble(source))

    def test_arithmetic(self):
        self.assertEqual(self.execute("PUSH 2\nPUSH 3\nADD\nPRINT\nHALT"), [5])
        self.assertEqual(self.execute("PUSH 10\nPUSH 3\nSUB\nPRINT\nHALT"), [7])
        self.assertEqual(self.execute("PUSH 10\nPUSH 3\nMOD\nPRINT\nHALT"), [1])

    def test_stack_ops(self):
        self.assertEqual(self.execute("PUSH 1\nDUP\nADD\nPRINT\nHALT"), [2])
        self.assertEqual(self.execute("PUSH 1\nPUSH 2\nSWAP\nPRINT\nPRINT\nHALT"), [1, 2])

    def test_memory(self):
        self.assertEqual(self.execute("PUSH 42\nSTORE 7\nLOAD 7\nPRINT\nHALT"), [42])
        self.assertEqual(self.execute("LOAD 99\nPRINT\nHALT"), [0])  # unset memory reads 0

    def test_factorial(self):
        self.assertEqual(self.execute(FACTORIAL), [120])

    def test_fibonacci(self):
        self.assertEqual(self.execute(FIBONACCI), [55])

    def test_call_and_ret(self):
        self.assertEqual(self.execute(SQUARE), [25])

    def test_jz_jnz(self):
        source = """
            PUSH 0
            JZ zero
            PUSH 111
            PRINT
            HALT
        zero:
            PUSH 222
            PRINT
            HALT
        """
        self.assertEqual(self.execute(source), [222])

    def test_step_limit(self):
        with self.assertRaises(VmError):
            VM().run(assemble("forever: JMP forever"), max_steps=100)

    def test_stack_underflow(self):
        with self.assertRaises(VmError):
            self.execute("POP")

    def test_division_by_zero(self):
        with self.assertRaises(VmError):
            self.execute("PUSH 1\nPUSH 0\nDIV")

    def test_ret_without_call(self):
        with self.assertRaises(VmError):
            self.execute("RET")

    def test_jump_out_of_range(self):
        with self.assertRaises(VmError):
            self.execute("JMP 99")


if __name__ == "__main__":
    unittest.main()
