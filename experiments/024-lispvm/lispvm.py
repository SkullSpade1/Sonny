#!/usr/bin/env python3
"""Compile a Lisp to a stack VM -- experiment 024.

Combines 005 (a Lisp) and 009 (a stack machine) into the thing in between:
a compiler. Two engines, one language:

- a tree-walking interpreter (environments as a chain of dicts), and
- a compiler to stack bytecode with **flat closures**: each lambda becomes
  a code address plus the values it captured, and inside a function every
  variable -- parameter, let-binding or captured -- is a slot in the
  current frame, addressed by index.

The interesting part is closure conversion:

- free-variable analysis decides what a lambda must capture,
- the captures become *locals* of the lambda's frame (params, then
  captures, then let-slots), so variable access inside a function is
  always ``load <slot>`` -- no environment walking at runtime,
- creating a closure loads the captured values from the enclosing frame
  and pairs them with the code address.

Language
    e := n | x | (+ e e) | (- e e) | (* e e) | (< e e) | (= e e)
       | (if e e e) | (let ((x e) ...) e) | (lambda (x ...) e) | (e e ...)
    let is sequential (let*): each binding sees the previous ones.

Dependency-free.
"""

from __future__ import annotations

import argparse
import re


class LispError(Exception):
    """Reader, compiler or runtime error."""


class UnboundError(LispError):
    """A variable used with no binding in scope."""


class VMError(LispError):
    """Bad bytecode-level operation (applying a non-function, arity)."""


# --------------------------------------------------------------------------
# Reader
# --------------------------------------------------------------------------

TOKEN_RE = re.compile(r"\(|\)|[^\s()]+")


def read(text: str):
    tokens = TOKEN_RE.findall(text)
    pos = 0

    def parse():
        nonlocal pos
        if pos >= len(tokens):
            raise LispError("unexpected end of input")
        token = tokens[pos]
        pos += 1
        if token == "(":
            items = []
            while pos < len(tokens) and tokens[pos] != ")":
                items.append(parse())
            if pos >= len(tokens):
                raise LispError("missing )")
            pos += 1
            return items
        if token == ")":
            raise LispError("unexpected )")
        return int(token) if token.lstrip("-").isdigit() else token

    expr = parse()
    if pos != len(tokens):
        raise LispError("trailing tokens")
    return expr


# --------------------------------------------------------------------------
# AST
# --------------------------------------------------------------------------

BINOPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
          "<": lambda a, b: int(a < b), "=": lambda a, b: int(a == b)}


def to_ast(node):
    if isinstance(node, int):
        return ("num", node)
    if isinstance(node, str):
        return ("var", node)
    if not node:
        raise LispError("empty application")
    head = node[0]
    if head == "if":
        if len(node) != 4:
            raise LispError("if takes 3 arguments")
        return ("if", to_ast(node[1]), to_ast(node[2]), to_ast(node[3]))
    if head == "lambda":
        params = node[1]
        if not isinstance(params, list) or not all(isinstance(p, str) for p in params):
            raise LispError("lambda parameters must be names")
        if len(node) != 3:
            raise LispError("lambda takes one body")
        return ("lambda", tuple(params), to_ast(node[2]))
    if head == "let":
        bindings = []
        for binding in node[1]:
            if not isinstance(binding, list) or len(binding) != 2 or not isinstance(binding[0], str):
                raise LispError("bad let binding")
            bindings.append((binding[0], to_ast(binding[1])))
        if len(node) != 3:
            raise LispError("let takes one body")
        return ("let", tuple(bindings), to_ast(node[2]))
    if isinstance(head, str) and head in BINOPS and len(node) == 3:
        return ("bin", head, to_ast(node[1]), to_ast(node[2]))
    return ("app", to_ast(node[0]), tuple(to_ast(a) for a in node[1:]))


# --------------------------------------------------------------------------
# Engine 1: tree-walking interpreter
# --------------------------------------------------------------------------

def evaluate(expr, env):
    kind = expr[0]
    if kind == "num":
        return expr[1]
    if kind == "var":
        for scope in reversed(env):
            if expr[1] in scope:
                return scope[expr[1]]
        raise UnboundError(f"unbound variable {expr[1]!r}")
    if kind == "if":
        return evaluate(expr[2] if evaluate(expr[1], env) else expr[3], env)
    if kind == "bin":
        return BINOPS[expr[1]](evaluate(expr[2], env), evaluate(expr[3], env))
    if kind == "let":
        local: dict = {}
        extended = env + [local]
        for name, binding in expr[1]:
            local[name] = evaluate(binding, extended)  # let*: sees earlier names
        return evaluate(expr[2], extended)
    if kind == "lambda":
        return ("func", expr[1], expr[2], env)
    if kind == "app":
        fn = evaluate(expr[1], env)
        if not (isinstance(fn, tuple) and fn[0] == "func"):
            raise LispError("applying a non-function")
        args = [evaluate(a, env) for a in expr[2]]
        _, params, body, closure_env = fn
        if len(args) != len(params):
            raise LispError(f"expected {len(params)} arguments, got {len(args)}")
        return evaluate(body, closure_env + [dict(zip(params, args))])
    raise LispError(f"unknown expression {kind}")


# --------------------------------------------------------------------------
# Free-variable analysis
# --------------------------------------------------------------------------

def free_vars(expr, bound: frozenset = frozenset()) -> set[str]:
    kind = expr[0]
    if kind == "num":
        return set()
    if kind == "var":
        return set() if expr[1] in bound else {expr[1]}
    if kind == "if":
        return free_vars(expr[1], bound) | free_vars(expr[2], bound) | free_vars(expr[3], bound)
    if kind == "bin":
        return free_vars(expr[2], bound) | free_vars(expr[3], bound)
    if kind == "lambda":
        return free_vars(expr[2], bound | set(expr[1]))
    if kind == "let":
        result: set = set()
        inner = set(bound)
        for name, binding in expr[1]:
            result |= free_vars(binding, frozenset(inner))
            inner.add(name)
        return result | free_vars(expr[2], frozenset(inner))
    if kind == "app":
        result = free_vars(expr[1], bound)
        for arg in expr[2]:
            result |= free_vars(arg, bound)
        return result
    raise LispError(f"unknown expression {kind}")


# --------------------------------------------------------------------------
# Engine 2: compiler to stack bytecode
# --------------------------------------------------------------------------

class FunctionInfo:
    """Compile-time view of one function's frame: scopes and next slot."""

    def __init__(self, params: tuple[str, ...] = (), captures: tuple[str, ...] = ()):
        self.scopes: list[dict[str, int]] = [{}]
        slot = 0
        for name in params:
            self.scopes[0][name] = slot
            slot += 1
        for name in captures:
            self.scopes[0][name] = slot
            slot += 1
        self.next_slot = slot

    def resolve(self, name: str) -> int:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        raise UnboundError(f"unbound variable {name!r}")

    def alloc(self, name: str) -> int:
        slot = self.next_slot
        self.next_slot += 1
        self.scopes.append({name: slot})
        return slot


OPCODES = {"+": "add", "-": "sub", "*": "mul", "<": "lt", "=": "eq"}


class Compiler:
    def __init__(self):
        self.code: list[tuple] = []
        self.functions: list[FunctionInfo] = [FunctionInfo()]

    def emit(self, instr: tuple) -> int:
        self.code.append(instr)
        return len(self.code) - 1

    def compile(self, expr) -> tuple[list[tuple], int]:
        self.expr(expr)
        self.emit(("halt",))
        return self.code, self.functions[0].next_slot

    def expr(self, expr) -> None:
        kind = expr[0]
        fn = self.functions[-1]
        if kind == "num":
            self.emit(("const", expr[1]))
        elif kind == "var":
            self.emit(("load", fn.resolve(expr[1])))
        elif kind == "if":
            self.expr(expr[1])
            jump_else = self.emit(("jz", None))
            self.expr(expr[2])
            jump_end = self.emit(("jmp", None))
            self.code[jump_else] = ("jz", len(self.code))
            self.expr(expr[3])
            self.code[jump_end] = ("jmp", len(self.code))
        elif kind == "bin":
            self.expr(expr[2])
            self.expr(expr[3])
            self.emit((OPCODES[expr[1]],))
        elif kind == "let":
            pushed = 0
            for name, binding in expr[1]:
                self.expr(binding)
                slot = fn.alloc(name)
                self.emit(("store", slot))
                pushed += 1
            self.expr(expr[2])
            if pushed:
                del fn.scopes[-pushed:]
        elif kind == "lambda":
            params, body = expr[1], expr[2]
            captured = tuple(sorted(
                name for name in free_vars(body, frozenset(params))
                if self._bound_here(name)
            ))
            for name in captured:  # load captures from the enclosing frame
                self.emit(("load", fn.resolve(name)))
            make = self.emit(("closure", None, len(captured), len(params)))
            jump = self.emit(("jmp", None))
            body_addr = len(self.code)
            self.functions.append(FunctionInfo(params, captured))
            prologue = self.emit(("frame", None))
            self.expr(body)
            self.emit(("ret",))
            inner = self.functions.pop()
            self.code[prologue] = ("frame", inner.next_slot)
            self.code[make] = ("closure", body_addr, len(captured), len(params))
            self.code[jump] = ("jmp", len(self.code))
        elif kind == "app":
            self.expr(expr[1])
            for arg in expr[2]:
                self.expr(arg)
            self.emit(("call", len(expr[2])))
        else:
            raise LispError(f"unknown expression {kind}")

    def _bound_here(self, name: str) -> bool:
        try:
            self.functions[-1].resolve(name)
            return True
        except UnboundError:
            return False


# --------------------------------------------------------------------------
# The VM
# --------------------------------------------------------------------------

def run(code: list[tuple], top_slots: int = 0):
    stack: list = []
    frame: list = [None] * top_slots
    frames: list = []  # (saved frame, return pc)
    pc = 0
    while True:
        instr = code[pc]
        pc += 1
        op = instr[0]
        if op == "const":
            stack.append(instr[1])
        elif op == "load":
            stack.append(frame[instr[1]])
        elif op == "store":
            frame[instr[1]] = stack.pop()
        elif op == "jmp":
            pc = instr[1]
        elif op == "jz":
            # Truthiness, not `== 0`: the interpreter branches on `if value`,
            # and e.g. () is falsy but is not equal to 0.
            if not stack.pop():
                pc = instr[1]
        elif op == "add":
            b, a = stack.pop(), stack.pop()
            stack.append(a + b)
        elif op == "sub":
            b, a = stack.pop(), stack.pop()
            stack.append(a - b)
        elif op == "mul":
            b, a = stack.pop(), stack.pop()
            stack.append(a * b)
        elif op == "lt":
            b, a = stack.pop(), stack.pop()
            stack.append(int(a < b))
        elif op == "eq":
            b, a = stack.pop(), stack.pop()
            stack.append(int(a == b))
        elif op == "closure":
            _, addr, ncaptures, arity = instr
            captured = tuple(stack[len(stack) - ncaptures:]) if ncaptures else ()
            if ncaptures:
                del stack[len(stack) - ncaptures:]
            stack.append(("closure", addr, captured, arity))
        elif op == "call":
            nargs = instr[1]
            args = stack[len(stack) - nargs:] if nargs else []
            if nargs:
                del stack[len(stack) - nargs:]
            fn = stack.pop()
            if not (isinstance(fn, tuple) and fn[0] == "closure"):
                raise VMError("applying a non-function")
            if fn[3] != nargs:
                raise VMError(f"expected {fn[3]} arguments, got {nargs}")
            frames.append((frame, pc))
            frame = list(args) + list(fn[2])
            pc = fn[1]
        elif op == "frame":
            frame = frame + [None] * (instr[1] - len(frame))
        elif op == "ret":
            value = stack.pop()
            frame, pc = frames.pop()
            stack.append(value)
        elif op == "halt":
            return stack[-1] if stack else None
        else:
            raise VMError(f"bad instruction {op}")


def disassemble(code: list[tuple]) -> str:
    lines = []
    for i, instr in enumerate(code):
        op, *args = instr
        lines.append(f"{i:>4}  {op:<8} {' '.join(map(str, args))}".rstrip())
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def run_both(source: str):
    ast = to_ast(read(source))
    interpreted = evaluate(ast, [])
    code, top_slots = Compiler().compile(ast)
    return interpreted, run(code, top_slots), code


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", default="(let ((x 4)) ((lambda (y) (* x y)) 3))")
    parser.add_argument("--dump", action="store_true", help="show the bytecode")
    args = parser.parse_args(argv)
    interpreted, compiled, code = run_both(args.source)
    if args.dump:
        print(disassemble(code))
    print(f"interpreter: {interpreted}")
    print(f"vm:          {compiled}")
    raise SystemExit(0 if interpreted == compiled else 1)


if __name__ == "__main__":
    main()
