#!/usr/bin/env python3
"""A spreadsheet engine -- experiment 026.

Cells hold formulas (``=A1+B2*2``, ``=SUM(A1:B3)``), references form a
dependency graph, and values are computed in topological order.

The interesting part is **incremental recomputation**: when one cell
changes, only it and its transitive dependents are re-evaluated -- in
dependency order -- while everything else keeps its cached value. Cycles
are detected with Kahn's algorithm; cells in or downstream of a cycle
hold ``#CYCLE!``.

The property the tests lean on: after any sequence of edits, the
incremental values equal a from-scratch evaluation of the same formulas.

Numbers are Python ints/floats (``/`` yields a float); errors are strings
that propagate through arithmetic: ``#PARSE!``, ``#DIV/0!``, ``#CYCLE!``.

Dependency-free.
"""

from __future__ import annotations

import argparse
import re


class ParseError(Exception):
    pass


ERRORS = ("#PARSE!", "#DIV/0!", "#CYCLE!")

CELL_RE = re.compile(r"^[A-Z]+[0-9]+$")
REF_RE = re.compile(r"^[A-Za-z]+[0-9]+$")


def normalize(cell: str) -> str:
    return cell.upper()


def column_index(letters: str) -> int:
    index = 0
    for ch in letters.upper():
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index - 1


def column_name(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(ord("A") + remainder) + name
    return name


def split_cell(cell: str) -> tuple[int, int]:
    match = re.match(r"^([A-Z]+)([0-9]+)$", cell.upper())
    if not match:
        raise ParseError(f"bad cell name {cell!r}")
    return column_index(match.group(1)), int(match.group(2))


def expand_range(low: str, high: str) -> list[str]:
    c1, r1 = split_cell(low)
    c2, r2 = split_cell(high)
    return [f"{column_name(c)}{r}" for r in range(min(r1, r2), max(r1, r2) + 1)
            for c in range(min(c1, c2), max(c1, c2) + 1)]


# --------------------------------------------------------------------------
# Tokenizer and parser
# --------------------------------------------------------------------------

def tokenize(text: str) -> list[tuple[str, object]]:
    tokens = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch.isdigit():
            j = i
            while j < len(text) and text[j].isdigit():
                j += 1
            tokens.append(("num", int(text[i:j])))
            i = j
        elif ch.isalpha():
            j = i
            while j < len(text) and text[j].isalnum():
                j += 1
            tokens.append(("name", text[i:j].upper()))
            i = j
        elif ch in "+-*/(),:":
            tokens.append((ch, ch))
            i += 1
        else:
            raise ParseError(f"unexpected character {ch!r}")
    return tokens


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else (None, None)

    def expect(self, kind):
        token = self.peek()
        if token[0] != kind:
            raise ParseError(f"expected {kind}, got {token[0]!r}")
        self.pos += 1
        return token

    def parse(self):
        expr = self.expr()
        if self.pos != len(self.tokens):
            raise ParseError("trailing tokens")
        return expr

    def expr(self):
        left = self.term()
        while self.peek()[0] in ("+", "-"):
            op = self.peek()[0]
            self.pos += 1
            left = ("bin", op, left, self.term())
        return left

    def term(self):
        left = self.factor()
        while self.peek()[0] in ("*", "/"):
            op = self.peek()[0]
            self.pos += 1
            left = ("bin", op, left, self.factor())
        return left

    def factor(self):
        kind, value = self.peek()
        if kind == "num":
            self.pos += 1
            return ("num", value)
        if kind == "(":
            self.pos += 1
            inner = self.expr()
            self.expect(")")
            return inner
        if kind == "name":
            self.pos += 1
            if REF_RE.match(str(value)):
                return ("ref", normalize(str(value)))
            if value == "SUM":
                return self.sum_call()
            raise ParseError(f"unknown name {value!r}")
        raise ParseError(f"unexpected token {kind!r}")

    def sum_call(self):
        self.expect("(")
        args = []
        while True:
            kind, value = self.peek()
            if kind == "name" and self.tokens[self.pos + 1:self.pos + 2] == [(":", ":")]:
                low = normalize(str(value))
                self.pos += 2
                high = normalize(str(self.expect("name")[1]))
                args.append(("range", low, high))
            else:
                args.append(self.expr())
            if self.peek()[0] == ",":
                self.pos += 1
                continue
            self.expect(")")
            return ("sum", tuple(args))


def parse_formula(text: str):
    return Parser(tokenize(text)).parse()


def refs_in(ast) -> set[str]:
    kind = ast[0]
    if kind == "num":
        return set()
    if kind == "ref":
        return {ast[1]}
    if kind == "range":
        return set(expand_range(ast[1], ast[2]))
    if kind == "sum":
        result: set = set()
        for arg in ast[1]:
            result |= refs_in(arg)
        return result
    if kind == "bin":
        return refs_in(ast[2]) | refs_in(ast[3])
    raise ParseError(f"unknown node {kind}")


# --------------------------------------------------------------------------
# Arithmetic with error propagation
# --------------------------------------------------------------------------

def arith(op: str, a, b):
    for value in (a, b):
        if isinstance(value, str):
            return value  # errors win and propagate
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        if b == 0:
            return "#DIV/0!"
        return a / b
    raise ParseError(f"bad operator {op!r}")


def eval_ast(ast, lookup):
    kind = ast[0]
    if kind == "num":
        return ast[1]
    if kind == "ref":
        return lookup(ast[1])
    if kind == "range":
        return [lookup(cell) for cell in expand_range(ast[1], ast[2])]
    if kind == "sum":
        total = 0
        for arg in ast[1]:
            value = eval_ast(arg, lookup)
            for item in value if isinstance(value, list) else [value]:
                total = arith("+", total, item)
        return total
    if kind == "bin":
        return arith(ast[1], eval_ast(ast[2], lookup), eval_ast(ast[3], lookup))
    raise ParseError(f"unknown node {kind}")


# --------------------------------------------------------------------------
# The sheet
# --------------------------------------------------------------------------

class Sheet:
    def __init__(self):
        self.formulas: dict[str, str] = {}
        self.deps: dict[str, set[str]] = {}
        self.dependents: dict[str, set[str]] = {}
        self.values: dict[str, object] = {}

    # -- public API ------------------------------------------------------
    def set_cell(self, cell: str, formula: str) -> None:
        cell = normalize(cell)
        if not CELL_RE.match(cell):
            raise ParseError(f"bad cell name {cell!r}")
        formula = formula.strip()
        if not formula:
            self.formulas.pop(cell, None)
            self.deps[cell] = set()
            self._rebuild_dependents()
            self._recompute([cell])
            return
        self.formulas[cell] = formula
        try:
            ast = parse_formula(formula.lstrip("="))
            self.deps[cell] = refs_in(ast)
        except ParseError:
            self.deps[cell] = set()
        self._rebuild_dependents()
        self._recompute([cell])

    def get(self, cell: str):
        value = self.values.get(normalize(cell))
        return 0 if value is None else value

    def snapshot(self) -> dict[str, object]:
        return dict(sorted(self.values.items()))

    def evaluate_all(self) -> None:
        self._rebuild_dependents()
        order, cycle = self._topo(set(self.formulas))
        for cell in order:
            self.values[cell] = self._eval(cell)
        for cell in cycle:
            self.values[cell] = "#CYCLE!"

    # -- internals -------------------------------------------------------
    def _rebuild_dependents(self) -> None:
        self.dependents = {}
        for cell, deps in self.deps.items():
            for dep in deps:
                self.dependents.setdefault(dep, set()).add(cell)

    def _closure(self, roots) -> set[str]:
        affected: set[str] = set()
        stack = list(roots)
        while stack:
            cell = stack.pop()
            if cell in affected:
                continue
            affected.add(cell)
            stack.extend(self.dependents.get(cell, ()))
        return affected

    def _topo(self, roots) -> tuple[list[str], set[str]]:
        """Kahn over the affected subgraph: (order, cells stuck in a cycle)."""
        affected = self._closure(roots)
        indegree = {cell: len(self.deps.get(cell, set()) & affected) for cell in affected}
        ready = [cell for cell in affected if indegree[cell] == 0]
        order = []
        while ready:
            cell = ready.pop()
            order.append(cell)
            for dependent in self.dependents.get(cell, ()):
                if dependent in affected:
                    indegree[dependent] -= 1
                    if indegree[dependent] == 0:
                        ready.append(dependent)
        return order, affected - set(order)

    def _recompute(self, roots) -> None:
        order, cycle = self._topo(roots)
        for cell in order:
            self.values[cell] = self._eval(cell)
        for cell in cycle:
            self.values[cell] = "#CYCLE!"

    def _eval(self, cell: str):
        formula = self.formulas.get(cell)
        if not formula:
            return 0
        try:
            ast = parse_formula(formula.lstrip("="))
        except ParseError:
            return "#PARSE!"
        return eval_ast(ast, self.get)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=4)
    parser.add_argument("--cols", type=int, default=4)
    parser.add_argument("lines", nargs="*", help='edits like "A1 = 5" or "B1 = =A1*2"')
    args = parser.parse_args(argv)
    sheet = Sheet()
    for line in args.lines:
        cell, _, formula = line.partition("=")
        # "B1 = =A1*2": the first = is the assignment; a leading = in the
        # formula is optional and kept as-is.
        sheet.set_cell(cell.strip(), formula.strip())
    for row in range(1, args.rows + 1):
        cells = []
        for col in range(args.cols):
            cell = f"{column_name(col)}{row}"
            cells.append(f"{cell}={sheet.get(cell)}")
        print("  ".join(cells))


if __name__ == "__main__":
    main()
