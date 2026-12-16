#!/usr/bin/env python3
"""A stack virtual machine with an assembler -- experiment 009.

The layer underneath the interpreters: instead of walking a tree, a real
machine fetches flat instructions, keeps a stack of values, and jumps
around by address. This one has memory, a call stack, and an assembler
that resolves labels in two passes.

Instruction set
    PUSH n   POP   DUP   SWAP
    ADD SUB MUL DIV MOD
    LOAD a   STORE a          (memory is a dict, addresses are ints)
    JMP t    JZ t   JNZ t      (t = instruction index or label)
    CALL t   RET
    PRINT    HALT

Dependency-free.
"""

from __future__ import annotations

import argparse
import re


class VmError(Exception):
    """A runtime fault: underflow, bad jump, division by zero, ..."""


class AsmError(Exception):
    """A malformed assembly program."""


# opcode -> number of arguments
OPS = {
    "PUSH": 1, "POP": 0, "DUP": 0, "SWAP": 0,
    "ADD": 0, "SUB": 0, "MUL": 0, "DIV": 0, "MOD": 0,
    "LOAD": 1, "STORE": 1,
    "JMP": 1, "JZ": 1, "JNZ": 1, "CALL": 1, "RET": 0,
    "PRINT": 0, "HALT": 0,
}

LABEL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):\s*")


def assemble(text: str) -> list[tuple]:
    """Turn assembly text into a flat list of (op, *args) instructions.

    Two passes: first count instructions to learn every label's address,
    then emit instructions with labels resolved to indices.
    """
    lines: list[str] = []
    for raw in text.splitlines():
        line = raw.split(";", 1)[0].strip()
        if line:
            lines.append(line)

    labels: dict[str, int] = {}
    pc = 0
    for line in lines:
        match = LABEL_RE.match(line)
        if match:
            if match.group(1) in labels:
                raise AsmError(f"duplicate label: {match.group(1)}")
            labels[match.group(1)] = pc
            line = line[match.end():]
        if line:
            pc += 1

    program: list[tuple] = []
    for line in lines:
        match = LABEL_RE.match(line)
        if match:
            line = line[match.end():]
        if not line:
            continue
        parts = line.split()
        op = parts[0].upper()
        if op not in OPS:
            raise AsmError(f"unknown instruction: {parts[0]}")
        if len(parts) - 1 != OPS[op]:
            raise AsmError(f"{op} expects {OPS[op]} argument(s), got {len(parts) - 1}")
        args = []
        for token in parts[1:]:
            if token in labels:
                args.append(labels[token])
            else:
                try:
                    args.append(int(token))
                except ValueError:
                    raise AsmError(f"undefined label: {token}") from None
        program.append((op, *args))
    return program


def disassemble(program: list[tuple]) -> str:
    lines = []
    for i, instr in enumerate(program):
        op, *args = instr
        lines.append(f"{i:>4}  {op:<6} {' '.join(map(str, args))}".rstrip())
    return "\n".join(lines)


class VM:
    """Stack machine: value stack, memory dict, call stack, program counter."""

    def __init__(self):
        self.stack: list[int] = []
        self.memory: dict[int, int] = {}
        self.calls: list[int] = []
        self.ip = 0
        self.output: list[int] = []

    # -- stack helpers --------------------------------------------------
    def push(self, value: int) -> None:
        self.stack.append(value)

    def pop(self) -> int:
        if not self.stack:
            raise VmError("stack underflow")
        return self.stack.pop()

    def run(self, program: list[tuple], max_steps: int = 100_000) -> list[int]:
        self.ip, self.stack, self.calls, self.output = 0, [], [], []
        for _ in range(max_steps):
            if not self.step(program):
                return self.output
        raise VmError(f"step limit exceeded ({max_steps})")

    def step(self, program: list[tuple]) -> bool:
        """Execute one instruction; return False when the machine halts."""
        if not 0 <= self.ip < len(program):
            raise VmError(f"instruction pointer out of range: {self.ip}")
        op, *args = program[self.ip]
        self.ip += 1
        handler = getattr(self, f"op_{op.lower()}", None)
        if handler is None:
            raise VmError(f"unknown instruction: {op}")
        return handler(*args)

    # -- instructions ---------------------------------------------------
    def op_push(self, value: int) -> bool:
        self.push(value)
        return True

    def op_pop(self) -> bool:
        self.pop()
        return True

    def op_dup(self) -> bool:
        if not self.stack:
            raise VmError("stack underflow")
        self.push(self.stack[-1])
        return True

    def op_swap(self) -> bool:
        if len(self.stack) < 2:
            raise VmError("stack underflow")
        self.stack[-1], self.stack[-2] = self.stack[-2], self.stack[-1]
        return True

    def op_add(self) -> bool:
        b, a = self.pop(), self.pop()
        self.push(a + b)
        return True

    def op_sub(self) -> bool:
        b, a = self.pop(), self.pop()
        self.push(a - b)
        return True

    def op_mul(self) -> bool:
        b, a = self.pop(), self.pop()
        self.push(a * b)
        return True

    def op_div(self) -> bool:
        b, a = self.pop(), self.pop()
        if b == 0:
            raise VmError("division by zero")
        self.push(a // b)
        return True

    def op_mod(self) -> bool:
        b, a = self.pop(), self.pop()
        if b == 0:
            raise VmError("division by zero")
        self.push(a % b)
        return True

    def op_load(self, address: int) -> bool:
        self.push(self.memory.get(address, 0))
        return True

    def op_store(self, address: int) -> bool:
        self.memory[address] = self.pop()
        return True

    def op_jmp(self, target: int) -> bool:
        self.ip = target
        return True

    def op_jz(self, target: int) -> bool:
        if self.pop() == 0:
            self.ip = target
        return True

    def op_jnz(self, target: int) -> bool:
        if self.pop() != 0:
            self.ip = target
        return True

    def op_call(self, target: int) -> bool:
        self.calls.append(self.ip)
        self.ip = target
        return True

    def op_ret(self) -> bool:
        if not self.calls:
            raise VmError("RET without CALL")
        self.ip = self.calls.pop()
        return True

    def op_print(self) -> bool:
        self.output.append(self.pop())
        return True

    def op_halt(self) -> bool:
        return False


# --------------------------------------------------------------------------
# Example programs
# --------------------------------------------------------------------------

FACTORIAL = """
; 5! = 120
  PUSH 5
  STORE 0     ; n
  PUSH 1
  STORE 1     ; accumulator
loop:
  LOAD 0
  JZ done
  LOAD 1
  LOAD 0
  MUL
  STORE 1
  LOAD 0
  PUSH 1
  SUB
  STORE 0
  JMP loop
done:
  LOAD 1
  PRINT
  HALT
"""

FIBONACCI = """
; fib(10) = 55, iteratively
  PUSH 10
  STORE 0     ; n
  PUSH 0
  STORE 1     ; a
  PUSH 1
  STORE 2     ; b
loop:
  LOAD 0
  JZ done
  LOAD 1
  LOAD 2
  ADD
  STORE 3     ; tmp = a + b
  LOAD 2
  STORE 1     ; a = b
  LOAD 3
  STORE 2     ; b = tmp
  LOAD 0
  PUSH 1
  SUB
  STORE 0
  JMP loop
done:
  LOAD 1
  PRINT
  HALT
"""

SQUARE = """
; a subroutine: square the top of the stack
  PUSH 5
  CALL square
  PRINT
  HALT
square:
  DUP
  MUL
  RET
"""

PROGRAMS = {"factorial": FACTORIAL, "fib": FIBONACCI, "square": SQUARE}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", nargs="?", choices=sorted(PROGRAMS), default="factorial")
    parser.add_argument("--disasm", action="store_true", help="show the assembled program")
    args = parser.parse_args(argv)

    program = assemble(PROGRAMS[args.program])
    if args.disasm:
        print(disassemble(program))
        return
    output = VM().run(program)
    print(f"output: {output}")


if __name__ == "__main__":
    main()
