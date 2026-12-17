#!/usr/bin/env python3
"""A tiny compiler -- experiment 016.

One language, two engines:

- an AST interpreter (walk the tree), and
- a compiler that lowers the same AST to stack-machine bytecode,
  plus a small VM that executes it.

The two must agree on every program -- that is the compiler's
correctness criterion, checked by differential testing on hundreds of
randomly generated programs. A constant-folding optimizer is then held to
the same standard: it must not change what a program prints.

Language
    x = expr;                     assignment
    print expr;                   output
    if (expr) { ... } else { ... }
    while (expr) { ... }
    expressions: + - * / % comparisons && || ! and parentheses,
    C-style truthiness (nonzero is true).

Dependency-free.
"""

from __future__ import annotations

import argparse
import re

# --------------------------------------------------------------------------
# Tokenizer
# --------------------------------------------------------------------------

TOKEN_RE = re.compile(
    r"\s*(?:(\d+)|([A-Za-z_][A-Za-z0-9_]*)|(==|!=|<=|>=|&&|\|\||[-+*/%(){}<>=!;]))"
)


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    pos = 0
    while pos < len(text):
        match = TOKEN_RE.match(text, pos)
        if not match:
            if text[pos:].strip() == "":
                break
            raise SyntaxError(f"unexpected character {text[pos]!r} at {pos}")
        number, ident, symbol = match.groups()
        tokens.append(number or ident or symbol)
        pos = match.end()
    return tokens


# --------------------------------------------------------------------------
# Parser (recursive descent, precedence climbing)
# --------------------------------------------------------------------------

class Parser:
    def __init__(self, tokens: list[str]):
        self.tokens = tokens
        self.i = 0

    def peek(self, offset: int = 0) -> str | None:
        j = self.i + offset
        return self.tokens[j] if j < len(self.tokens) else None

    def take(self) -> str:
        if self.i >= len(self.tokens):
            raise SyntaxError("unexpected end of input")
        token = self.tokens[self.i]
        self.i += 1
        return token

    def expect(self, want: str) -> str:
        token = self.take()
        if token != want:
            raise SyntaxError(f"expected {want!r}, got {token!r}")
        return token

    # -- statements ------------------------------------------------------
    def program(self) -> list[tuple]:
        stmts = []
        while self.peek() is not None:
            stmts.append(self.stmt())
        return stmts

    def stmt(self) -> tuple:
        token = self.peek()
        if token == "if":
            self.take()
            self.expect("(")
            cond = self.expr()
            self.expect(")")
            then = self.block()
            els: list[tuple] = []
            if self.peek() == "else":
                self.take()
                els = self.block()
            return ("if", cond, then, els)
        if token == "while":
            self.take()
            self.expect("(")
            cond = self.expr()
            self.expect(")")
            return ("while", cond, self.block())
        if token == "print":
            self.take()
            e = self.expr()
            self.expect(";")
            return ("print", e)
        name = self.take()
        self.expect("=")
        e = self.expr()
        self.expect(";")
        return ("assign", name, e)

    def block(self) -> list[tuple]:
        self.expect("{")
        stmts = []
        while self.peek() != "}":
            stmts.append(self.stmt())
        self.take()
        return stmts

    # -- expressions -----------------------------------------------------
    def expr(self) -> tuple:
        return self.or_expr()

    def or_expr(self) -> tuple:
        node = self.and_expr()
        while self.peek() == "||":
            self.take()
            node = ("bin", "||", node, self.and_expr())
        return node

    def and_expr(self) -> tuple:
        node = self.cmp_expr()
        while self.peek() == "&&":
            self.take()
            node = ("bin", "&&", node, self.cmp_expr())
        return node

    def cmp_expr(self) -> tuple:
        node = self.add_expr()
        while self.peek() in ("==", "!=", "<", ">", "<=", ">="):
            op = self.take()
            node = ("bin", op, node, self.add_expr())
        return node

    def add_expr(self) -> tuple:
        node = self.mul_expr()
        while self.peek() in ("+", "-"):
            op = self.take()
            node = ("bin", op, node, self.mul_expr())
        return node

    def mul_expr(self) -> tuple:
        node = self.unary()
        while self.peek() in ("*", "/", "%"):
            op = self.take()
            node = ("bin", op, node, self.unary())
        return node

    def unary(self) -> tuple:
        if self.peek() in ("-", "!"):
            op = self.take()
            return ("un", op, self.unary())
        return self.atom()

    def atom(self) -> tuple:
        token = self.take()
        if token == "(":
            node = self.expr()
            self.expect(")")
            return node
        if token.isdigit():
            return ("num", int(token))
        if token[0].isalpha() or token[0] == "_":
            return ("var", token)
        raise SyntaxError(f"unexpected token {token!r}")


def parse_program(text: str) -> list[tuple]:
    return Parser(tokenize(text)).program()


# --------------------------------------------------------------------------
# C integer semantics (truncating division), shared by both engines
# --------------------------------------------------------------------------

def c_div(a: int, b: int) -> int:
    if b == 0:
        raise ZeroDivisionError("division by zero")
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def c_mod(a: int, b: int) -> int:
    return a - c_div(a, b) * b


# --------------------------------------------------------------------------
# Engine 1: AST interpreter
# --------------------------------------------------------------------------

class StepLimit(Exception):
    pass


def interpret(program: list[tuple], max_steps: int = 100_000) -> list[int]:
    env: dict[str, int] = {}
    out: list[int] = []
    steps = 0

    def tick() -> None:
        nonlocal steps
        steps += 1
        if steps > max_steps:
            raise StepLimit(f"step limit exceeded ({max_steps})")

    def ev(e: tuple) -> int:
        tick()
        kind = e[0]
        if kind == "num":
            return e[1]
        if kind == "var":
            return env.get(e[1], 0)
        if kind == "un":
            value = ev(e[2])
            return -value if e[1] == "-" else int(not value)
        op, left, right = e[1], e[2], e[3]
        if op == "&&":
            return int(bool(ev(left)) and bool(ev(right))) if ev(left) else 0
        if op == "||":
            return 1 if ev(left) else int(bool(ev(right)))
        a, b = ev(left), ev(right)
        return APPLY[op](a, b)

    def run_stmts(stmts: list[tuple]) -> None:
        for s in stmts:
            tick()
            if s[0] == "assign":
                env[s[1]] = ev(s[2])
            elif s[0] == "print":
                out.append(ev(s[1]))
            elif s[0] == "block":
                run_stmts(s[1])
            elif s[0] == "if":
                run_stmts(s[2] if ev(s[1]) else s[3])
            elif s[0] == "while":
                while ev(s[1]):
                    run_stmts(s[2])

    run_stmts(program)
    return out


APPLY = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": c_div,
    "%": c_mod,
    "==": lambda a, b: int(a == b),
    "!=": lambda a, b: int(a != b),
    "<": lambda a, b: int(a < b),
    ">": lambda a, b: int(a > b),
    "<=": lambda a, b: int(a <= b),
    ">=": lambda a, b: int(a >= b),
}


# --------------------------------------------------------------------------
# Engine 2: compiler to stack bytecode + VM
# --------------------------------------------------------------------------

OPCODES = {
    "+": "add", "-": "sub", "*": "mul", "/": "div", "%": "mod",
    "==": "eq", "!=": "ne", "<": "lt", ">": "gt", "<=": "le", ">=": "ge",
}


def compile_program(program: list[tuple]) -> list[tuple]:
    code: list[tuple] = []
    for stmt in program:
        compile_stmt(stmt, code)
    code.append(("halt",))
    return code


def compile_stmt(s: tuple, code: list[tuple]) -> None:
    kind = s[0]
    if kind == "assign":
        compile_expr(s[2], code)
        code.append(("store", s[1]))
    elif kind == "print":
        compile_expr(s[1], code)
        code.append(("print",))
    elif kind == "block":
        for inner in s[1]:
            compile_stmt(inner, code)
    elif kind == "if":
        compile_expr(s[1], code)
        jump_false = len(code)
        code.append(("jz", None))
        for inner in s[2]:
            compile_stmt(inner, code)
        jump_end = len(code)
        code.append(("jmp", None))
        code[jump_false] = ("jz", len(code))
        for inner in s[3]:
            compile_stmt(inner, code)
        code[jump_end] = ("jmp", len(code))
    elif kind == "while":
        top = len(code)
        compile_expr(s[1], code)
        jump_out = len(code)
        code.append(("jz", None))
        for inner in s[2]:
            compile_stmt(inner, code)
        code.append(("jmp", top))
        code[jump_out] = ("jz", len(code))


def compile_expr(e: tuple, code: list[tuple]) -> None:
    kind = e[0]
    if kind == "num":
        code.append(("push", e[1]))
    elif kind == "var":
        code.append(("load", e[1]))
    elif kind == "un":
        compile_expr(e[2], code)
        code.append(("neg",) if e[1] == "-" else ("not",))
    elif kind == "bin":
        op = e[1]
        if op in ("&&", "||"):
            # Short-circuit: branch around the right-hand side.
            compile_expr(e[2], code)
            branch = len(code)
            code.append(("jz" if op == "&&" else "jnz", None))
            compile_expr(e[3], code)
            code.append(("truth",))
            end = len(code)
            code.append(("jmp", None))
            code[branch] = (code[branch][0], len(code))
            code.append(("push", 0 if op == "&&" else 1))
            code[end] = ("jmp", len(code))
        else:
            compile_expr(e[2], code)
            compile_expr(e[3], code)
            code.append((OPCODES[op],))


def run_bytecode(code: list[tuple], max_steps: int = 100_000) -> list[int]:
    stack: list[int] = []
    env: dict[str, int] = {}
    out: list[int] = []
    pc = 0
    for _ in range(max_steps):
        if pc >= len(code):
            break
        instr = code[pc]
        pc += 1
        op = instr[0]
        if op == "push":
            stack.append(instr[1])
        elif op == "load":
            stack.append(env.get(instr[1], 0))
        elif op == "store":
            env[instr[1]] = stack.pop()
        elif op == "print":
            out.append(stack.pop())
        elif op == "jmp":
            pc = instr[1]
        elif op == "jz":
            if stack.pop() == 0:
                pc = instr[1]
        elif op == "jnz":
            if stack.pop() != 0:
                pc = instr[1]
        elif op == "truth":
            stack.append(int(bool(stack.pop())))
        elif op == "neg":
            stack.append(-stack.pop())
        elif op == "not":
            stack.append(int(not stack.pop()))
        elif op == "halt":
            break
        else:
            b, a = stack.pop(), stack.pop()
            stack.append(APPLY_BYTECODE[op](a, b))
    else:
        raise StepLimit(f"step limit exceeded ({max_steps})")
    return out


APPLY_BYTECODE = {
    "add": lambda a, b: a + b,
    "sub": lambda a, b: a - b,
    "mul": lambda a, b: a * b,
    "div": c_div,
    "mod": c_mod,
    "eq": lambda a, b: int(a == b),
    "ne": lambda a, b: int(a != b),
    "lt": lambda a, b: int(a < b),
    "gt": lambda a, b: int(a > b),
    "le": lambda a, b: int(a <= b),
    "ge": lambda a, b: int(a >= b),
}


def disassemble(code: list[tuple]) -> str:
    lines = []
    for i, instr in enumerate(code):
        op, *args = instr
        lines.append(f"{i:>4}  {op:<6} {' '.join(map(str, args))}".rstrip())
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Optimizer: constant folding
# --------------------------------------------------------------------------

def optimize(program: list[tuple]) -> list[tuple]:
    return [opt_stmt(s) for s in program]


def opt_stmt(s: tuple) -> tuple:
    kind = s[0]
    if kind == "assign":
        return ("assign", s[1], opt_expr(s[2]))
    if kind == "print":
        return ("print", opt_expr(s[1]))
    if kind == "block":
        return ("block", optimize(s[1]))
    if kind == "if":
        cond = opt_expr(s[1])
        if cond[0] == "num":
            return ("block", optimize(s[2] if cond[1] else s[3]))
        return ("if", cond, optimize(s[2]), optimize(s[3]))
    if kind == "while":
        cond = opt_expr(s[1])
        if cond == ("num", 0):
            return ("block", [])
        return ("while", cond, optimize(s[2]))
    raise AssertionError(f"unknown statement: {kind}")


def opt_expr(e: tuple) -> tuple:
    kind = e[0]
    if kind == "bin":
        a, b = opt_expr(e[2]), opt_expr(e[3])
        if a[0] == "num" and b[0] == "num" and not (e[1] in ("/", "%") and b[1] == 0):
            return ("num", _fold(e[1], a[1], b[1]))
        return ("bin", e[1], a, b)
    if kind == "un":
        x = opt_expr(e[2])
        if x[0] == "num":
            return ("num", -x[1] if e[1] == "-" else int(not x[1]))
        return ("un", e[1], x)
    return e


def _fold(op: str, a: int, b: int) -> int:
    if op == "&&":
        return int(bool(a) and bool(b))
    if op == "||":
        return int(bool(a) or bool(b))
    return APPLY[op](a, b)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

DEMO = """
total = 0;
i = 10;
while (i > 0) {
    total = total + i;
    i = i - 1;
}
print total;
"""


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", help="source file (default: a small demo)")
    parser.add_argument("--dump", action="store_true", help="show the bytecode")
    parser.add_argument("--optimize", action="store_true", help="fold constants first")
    args = parser.parse_args(argv)

    source = open(args.file, encoding="utf-8").read() if args.file else DEMO
    program = parse_program(source)
    if args.optimize:
        program = optimize(program)
    code = compile_program(program)
    if args.dump:
        print(disassemble(code))
    print(f"interpreter: {interpret(program)}")
    print(f"vm:          {run_bytecode(code)}")


if __name__ == "__main__":
    main()
