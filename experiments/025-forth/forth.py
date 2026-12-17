#!/usr/bin/env python3
"""A tiny Forth -- experiment 025.

A different compilation model from the Lisp compiler (024):

- **postfix**: words take their arguments from a data stack,
- **threaded code**: a definition is a list of instructions, each a call to
  another word or a literal push,
- **immediate words**: ``IF``/``ELSE``/``THEN``/``BEGIN``/``WHILE``/``REPEAT``
  run *at compile time* and append (and patch) branch instructions,
- **late-ish binding**: ordinary words are bound when compiled, while
  ``RECURSE`` refers to the definition under construction.

The return stack is a separate list (``>R``/``R>``/``R@``); word calls use
the host stack, which is fine for a toy.

Division is symmetric (truncates toward zero), as in Forth -- not Python's
floor division.

Dependency-free.
"""

from __future__ import annotations

import argparse


class ForthError(Exception):
    """Anything a Forth program can do wrong."""


class StackUnderflow(ForthError):
    pass


class UnknownWord(ForthError):
    pass


class Word:
    def __init__(self, name, primitive=None, code=None, immediate=False):
        self.name = name
        self.primitive = primitive  # callable(vm)
        self.code = code if code is not None else []  # threaded instructions
        self.immediate = immediate

    def __repr__(self):
        return f"<{self.name}>"


class VM:
    def __init__(self):
        self.stack: list = []
        self.return_stack: list = []
        self.dictionary: dict[str, Word] = {}
        self.output: list[str] = []
        self.control: list[tuple] = []  # compile-time control-flow stack
        self.current: Word | None = None
        self._install()

    # -- stack ----------------------------------------------------------
    def pop(self):
        if not self.stack:
            raise StackUnderflow("data stack is empty")
        return self.stack.pop()

    def push(self, value):
        self.stack.append(value)

    # -- dictionary ------------------------------------------------------
    def define(self, word: Word):
        self.dictionary[word.name.upper()] = word

    def lookup(self, name: str) -> Word:
        word = self.dictionary.get(name.upper())
        if word is None:
            raise UnknownWord(f"unknown word {name!r}")
        return word

    # -- execution -------------------------------------------------------
    def execute(self, word: Word):
        if word.primitive is not None:
            word.primitive(self)
        else:
            self.run_code(word.code)

    def run_code(self, code):
        pc = 0
        while pc < len(code):
            instr = code[pc]
            pc += 1
            kind = instr[0]
            if kind == "push":
                self.push(instr[1])
            elif kind == "call":
                self.execute(instr[1])
            elif kind == "if0":
                if not self.pop():
                    pc = instr[1]
            elif kind == "jmp":
                pc = instr[1]

    # -- reading ---------------------------------------------------------
    def evaluate(self, text: str):
        tokens = text.split()
        i = 0
        while i < len(tokens):
            token = tokens[i]
            i += 1
            if self.current is None and token == ":":
                if i >= len(tokens):
                    raise ForthError(": needs a name")
                self.current = Word(tokens[i])
                i += 1
                # Define it now (as real Forth does, smudged): a definition
                # can then refer to itself by name while being compiled.
                self.define(self.current)
                self.control = []
            elif self.current is None:
                self.interpret(token)
            else:
                self.compile_token(token)
        if self.current is not None:
            raise ForthError(f"unfinished definition {self.current.name!r} (missing ;)")
        if self.control:
            raise ForthError("unbalanced control structure")

    def interpret(self, token: str):
        try:
            self.push(int(token))
            return
        except ValueError:
            pass
        word = self.lookup(token)
        if word.immediate:
            raise ForthError(f"{token.upper()} is compile-only")
        self.execute(word)

    def compile_token(self, token: str):
        current = self.current
        if current is None:
            raise ForthError("no definition in progress")
        if token == ";":
            current.code.append(["exit"])
            self.current = None
            return
        try:
            current.code.append(["push", int(token)])
            return
        except ValueError:
            pass
        word = self.lookup(token)
        if word.immediate:
            self.execute(word)
        else:
            current.code.append(["call", word])

    # -- primitives ------------------------------------------------------
    def _install(self):
        def binary(fn):
            def primitive(vm):
                b, a = vm.pop(), vm.pop()
                vm.push(fn(a, b))
            return primitive

        def divide(vm):
            b, a = vm.pop(), vm.pop()
            if b == 0:
                raise ForthError("division by zero")
            quotient = abs(a) // abs(b)
            vm.push(-quotient if (a < 0) != (b < 0) else quotient)

        def modulo(vm):
            b, a = vm.pop(), vm.pop()
            if b == 0:
                raise ForthError("division by zero")
            quotient = abs(a) // abs(b)
            if (a < 0) != (b < 0):
                quotient = -quotient
            vm.push(a - quotient * b)

        def dup(vm):
            a = vm.pop()
            vm.push(a)
            vm.push(a)

        def drop(vm):
            vm.pop()

        def swap(vm):
            b, a = vm.pop(), vm.pop()
            vm.push(b)
            vm.push(a)

        def over(vm):
            b, a = vm.pop(), vm.pop()
            vm.push(a)
            vm.push(b)
            vm.push(a)

        def rot(vm):
            c, b, a = vm.pop(), vm.pop(), vm.pop()
            vm.push(b)
            vm.push(c)
            vm.push(a)

        def nip(vm):
            b, a = vm.pop(), vm.pop()
            vm.push(b)

        def qdup(vm):
            if vm.stack and vm.stack[-1]:
                vm.push(vm.stack[-1])

        def two_dup(vm):
            b, a = vm.pop(), vm.pop()
            for value in (a, b, a, b):
                vm.push(value)

        def dot(vm):
            vm.output.append(str(vm.pop()))

        def dot_s(vm):
            vm.output.append("<" + " ".join(map(str, vm.stack)) + ">")

        def emit(vm):
            vm.output.append(chr(vm.pop()))

        def cr(vm):
            vm.output.append("\n")

        def to_r(vm):
            vm.return_stack.append(vm.pop())

        def from_r(vm):
            if not vm.return_stack:
                raise StackUnderflow("return stack is empty")
            vm.push(vm.return_stack.pop())

        def r_fetch(vm):
            if not vm.return_stack:
                raise StackUnderflow("return stack is empty")
            vm.push(vm.return_stack[-1])

        def words(vm):
            vm.output.append(" ".join(sorted(vm.dictionary)))

        def depth(vm):
            vm.push(len(vm.stack))

        primitives = {
            "+": binary(lambda a, b: a + b),
            "-": binary(lambda a, b: a - b),
            "*": binary(lambda a, b: a * b),
            "/": divide,
            "MOD": modulo,
            "<": binary(lambda a, b: int(a < b)),
            ">": binary(lambda a, b: int(a > b)),
            "=": binary(lambda a, b: int(a == b)),
            "<>": binary(lambda a, b: int(a != b)),
            "0=": lambda vm: vm.push(int(vm.pop() == 0)),
            "0<": lambda vm: vm.push(int(vm.pop() < 0)),
            "DUP": dup, "DROP": drop, "SWAP": swap, "OVER": over, "ROT": rot,
            "NIP": nip, "?DUP": qdup, "2DUP": two_dup,
            "2DROP": lambda vm: (vm.pop(), vm.pop()),
            "DEPTH": depth,
            ".": dot, ".S": dot_s, "EMIT": emit, "CR": cr,
            ">R": to_r, "R>": from_r, "R@": r_fetch,
            "WORDS": words,
        }
        for name, fn in primitives.items():
            self.define(Word(name, primitive=fn))

        def if_word(vm):
            vm.current.code.append(["if0", None])
            vm.control.append(("if", len(vm.current.code) - 1))

        def else_word(vm):
            if not vm.control or vm.control[-1][0] != "if":
                raise ForthError("ELSE without IF")
            _, index = vm.control.pop()
            vm.current.code.append(["jmp", None])
            vm.control.append(("else", len(vm.current.code) - 1))
            vm.current.code[index][1] = len(vm.current.code)

        def then_word(vm):
            if not vm.control or vm.control[-1][0] not in ("if", "else"):
                raise ForthError("THEN without IF")
            _, index = vm.control.pop()
            vm.current.code[index][1] = len(vm.current.code)

        def begin_word(vm):
            vm.control.append(("begin", len(vm.current.code)))

        def until_word(vm):
            if not vm.control or vm.control[-1][0] != "begin":
                raise ForthError("UNTIL without BEGIN")
            _, index = vm.control.pop()
            vm.current.code.append(["if0", index])

        def while_word(vm):
            if not vm.control or vm.control[-1][0] != "begin":
                raise ForthError("WHILE without BEGIN")
            _, begin = vm.control.pop()
            vm.current.code.append(["if0", None])
            vm.control.append(("while", len(vm.current.code) - 1, begin))

        def repeat_word(vm):
            if not vm.control or vm.control[-1][0] != "while":
                raise ForthError("REPEAT without WHILE")
            _, if0, begin = vm.control.pop()
            vm.current.code.append(["jmp", begin])
            vm.current.code[if0][1] = len(vm.current.code)

        def recurse_word(vm):
            if vm.current is None:
                raise ForthError("RECURSE outside a definition")
            vm.current.code.append(["call", vm.current])

        for name, fn in {
            "IF": if_word, "ELSE": else_word, "THEN": then_word,
            "BEGIN": begin_word, "UNTIL": until_word,
            "WHILE": while_word, "REPEAT": repeat_word,
            "RECURSE": recurse_word,
        }.items():
            self.define(Word(name, primitive=fn, immediate=True))


def run(text: str) -> tuple[list[int], str]:
    """Run source; return (final stack, printed output)."""
    vm = VM()
    vm.evaluate(text)
    return vm.stack, "".join(vm.output)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", default=": sq DUP * ; 7 sq .")
    args = parser.parse_args(argv)
    stack, output = run(args.source)
    print(output, end="")
    if stack:
        print(f"  (stack: {' '.join(map(str, stack))})")


if __name__ == "__main__":
    main()
