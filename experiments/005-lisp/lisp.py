#!/usr/bin/env python3
"""A tiny Lisp interpreter -- experiment 005.

Enough Lisp to be real: s-expressions, lexical scoping, closures,
recursion, and a handful of special forms (quote, if, define, lambda,
let, begin). Numbers are Python ints/floats, symbols are strings, lists
are Python lists, and () is nil.

Falsiness follows the Lisp tradition: only #f (False) and () are false.
Everything else -- including 0 -- is true.

Dependency-free.
"""

from __future__ import annotations

import argparse
import math
import sys

Symbol = str
Expr = int | float | str | list


class LispError(Exception):
    """A user-level Lisp mistake (unbound symbol, bad arity, ...)."""


# --------------------------------------------------------------------------
# Reader: text -> nested lists
# --------------------------------------------------------------------------

def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
        elif ch == ";":  # comment to end of line
            while i < len(text) and text[i] != "\n":
                i += 1
        elif ch in "()'":
            tokens.append(ch)
            i += 1
        else:
            j = i
            while j < len(text) and text[j] not in " \t\r\n()'":
                j += 1
            tokens.append(text[i:j])
            i = j
    return tokens


def atom(token: str) -> Expr:
    for convert in (int, float):
        try:
            return convert(token)
        except ValueError:
            pass
    return token  # a symbol


def parse(text: str) -> list[Expr]:
    """Read every expression in ``text``."""
    exprs, pos = _parse_all(tokenize(text), 0)
    return exprs


def _parse_all(tokens: list[str], pos: int) -> tuple[list[Expr], int]:
    out: list[Expr] = []
    while pos < len(tokens):
        expr, pos = _parse(tokens, pos)
        out.append(expr)
    return out, pos


def _parse(tokens: list[str], pos: int) -> tuple[Expr, int]:
    if pos >= len(tokens):
        raise LispError("unexpected end of input")
    tok = tokens[pos]
    if tok == "(":
        items: list[Expr] = []
        pos += 1
        while pos < len(tokens) and tokens[pos] != ")":
            expr, pos = _parse(tokens, pos)
            items.append(expr)
        if pos >= len(tokens):
            raise LispError("missing )")
        return items, pos + 1
    if tok == ")":
        raise LispError("unexpected )")
    if tok == "'":
        expr, pos = _parse(tokens, pos + 1)
        return ["quote", expr], pos
    return atom(tok), pos + 1


# --------------------------------------------------------------------------
# Environment and evaluator
# --------------------------------------------------------------------------

class Env:
    """A chain of scopes; lookups walk outward."""

    def __init__(self, params=(), args=(), outer: Env | None = None):
        self.data = dict(zip(params, args))
        self.outer = outer

    def lookup(self, name: str):
        if name in self.data:
            return self.data[name]
        if self.outer is not None:
            return self.outer.lookup(name)
        raise LispError(f"unbound symbol: {name}")

    def define(self, name: str, value) -> None:
        self.data[name] = value


class Procedure:
    """A closure: parameter names, a body, and the scope it was born in."""

    def __init__(self, params: list[str], body: Expr, env: Env):
        self.params = params
        self.body = body
        self.env = env

    def __call__(self, args: list):
        if len(args) != len(self.params):
            raise LispError(
                f"procedure expected {len(self.params)} argument(s), got {len(args)}"
            )
        return evaluate(self.body, Env(self.params, args, self.env))

    def __repr__(self) -> str:
        return f"<procedure ({' '.join(self.params)})>"


def truthy(value) -> bool:
    """Lisp falsiness: only False and () are false. 0 is true."""
    return value is not False and value != []


SPECIAL_FORMS = {"quote", "if", "define", "lambda", "let", "begin"}


def evaluate(expr: Expr, env: Env):
    if isinstance(expr, Symbol):
        return env.lookup(expr)
    if not isinstance(expr, list):  # a number
        return expr
    if not expr:  # () is nil
        return []

    head = expr[0]
    if head == "quote":
        _arity(expr, 2, "quote")
        return expr[1]
    if head == "if":
        _arity(expr, 4, "if")
        return evaluate(expr[2] if truthy(evaluate(expr[1], env)) else expr[3], env)
    if head == "define":
        _arity(expr, 3, "define")
        if not isinstance(expr[1], str):
            raise LispError(f"define needs a symbol name, got {expr[1]!r}")
        env.define(expr[1], evaluate(expr[2], env))
        return expr[1]
    if head == "lambda":
        _arity(expr, 3, "lambda")
        params = expr[1]
        if not isinstance(params, list) or not all(isinstance(p, str) for p in params):
            raise LispError("lambda parameters must be a list of symbols")
        return Procedure(params, expr[2], env)
    if head == "let":
        _arity(expr, 3, "let")
        bindings = expr[1]
        if not isinstance(bindings, list):
            raise LispError("let bindings must be a list of (name value) pairs")
        inner = Env(outer=env)
        for binding in bindings:
            if (not isinstance(binding, list) or len(binding) != 2
                    or not isinstance(binding[0], str)):
                raise LispError(f"bad let binding: {binding!r}")
            inner.define(binding[0], evaluate(binding[1], env))
        return evaluate(expr[2], inner)
    if head == "begin":
        result = None
        for sub in expr[1:]:
            result = evaluate(sub, env)
        return result

    proc = evaluate(head, env)
    args = [evaluate(a, env) for a in expr[1:]]
    return apply_proc(proc, args)


def _arity(expr: list, want: int, form: str) -> None:
    if len(expr) != want:
        raise LispError(f"{form} expects {want - 1} argument(s), got {len(expr) - 1}")


def apply_proc(proc, args: list):
    if isinstance(proc, Procedure):
        return proc(args)
    if callable(proc):
        try:
            return proc(*args)
        except TypeError as exc:
            raise LispError(f"bad call: {exc}") from exc
        except (IndexError, ZeroDivisionError, ValueError) as exc:
            raise LispError(str(exc)) from exc
    raise LispError(f"not callable: {proc!r}")


# --------------------------------------------------------------------------
# Standard environment
# --------------------------------------------------------------------------

def _sub(x, *rest):
    return x - sum(rest) if rest else -x


def _eq(*args) -> bool:
    return all(a == b for a, b in zip(args, args[1:]))


def standard_env() -> Env:
    env = Env()
    env.data.update({
        "+": lambda *a: sum(a),
        "-": _sub,
        "*": lambda *a: math.prod(a),
        "/": lambda x, y: x / y,
        "<": lambda *a: all(x < y for x, y in zip(a, a[1:])),
        ">": lambda *a: all(x > y for x, y in zip(a, a[1:])),
        "=": _eq,
        "not": lambda x: not truthy(x),
        "list": lambda *a: list(a),
        "car": lambda seq: seq[0],
        "cdr": lambda seq: list(seq[1:]),
        "cons": lambda item, seq: [item] + list(seq),
        "null?": lambda seq: seq == [],
        "length": len,
        "display": lambda *a: print(*a, sep=" "),
        "true": True,
        "false": False,
    })
    return env


def run_program(text: str, env: Env | None = None):
    """Evaluate every expression in ``text``; return the last value."""
    env = env if env is not None else standard_env()
    result = None
    for expr in parse(text):
        result = evaluate(expr, env)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-e", "--expr", help="evaluate an expression and print the result")
    parser.add_argument("file", nargs="?", help="file of expressions (default: stdin)")
    args = parser.parse_args(argv)

    env = standard_env()
    if args.expr is not None:
        print(run_program(args.expr, env))
        return
    source = open(args.file, encoding="utf-8").read() if args.file else sys.stdin.read()
    try:
        for line in source.splitlines():
            if line.strip():
                print(run_program(line, env))
    except LispError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
