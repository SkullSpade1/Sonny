#!/usr/bin/env python3
"""A tiny JSONPath query engine -- experiment 013.

Query nested JSON-shaped data (dicts and lists) with paths like
``$.store.book[0].title``, ``$..price``, ``$.items[*].name``, and
``$.items[?(@.price < 10)]``.

Pipeline: tokenizer -> Pratt parser (operator precedence) -> evaluator.
The evaluator is a flat walk over a list of (kind, arg) steps against a
"current set" of nodes, which is what makes wildcards, recursive descent,
and filters compose cleanly.

Supported:
  .name            member access
  ['name']         quoted member
  [0] [-1]         array index (negative counts from the end)
  [0:3]            slice
  [*]              all children
  ..name           recursive descent
  [?(expr)]        filter: @, .name, literals, comparisons, &&, ||, !

Dependency-free.
"""

from __future__ import annotations

import argparse
import json
import sys

MISSING = object()  # sentinel: a node does not exist here


class PathError(Exception):
    """A malformed query or a bad type access."""


# --------------------------------------------------------------------------
# Query tokenizer
# --------------------------------------------------------------------------

def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch in "[](),.":
            if text.startswith("..", i):
                tokens.append("..")
                i += 2
            else:
                tokens.append(ch)
                i += 1
        elif ch == "?":
            if i + 1 < len(text) and text[i + 1] == "(":
                tokens.append("?(")
                i += 2
            else:
                tokens.append(ch)
                i += 1
        elif ch == ":":
            tokens.append(ch)
            i += 1
        elif ch in "'\"":
            quote = ch
            j = text.find(quote, i + 1)
            if j == -1:
                raise PathError("unterminated string")
            tokens.append(text[i:j + 1])
            i = j + 1
        elif ch in "!=<>":
            if i + 1 < len(text) and text[i + 1] == "=":
                tokens.append(ch + "=")
                i += 2
            else:
                tokens.append(ch)
                i += 1
        elif ch in "&|":
            if i + 1 < len(text) and text[i + 1] == ch:
                tokens.append(ch * 2)
                i += 2
            else:
                raise PathError(f"expected {ch}{ch}")
        else:
            j = i
            while j < len(text):
                c = text[j]
                if c.isspace() or c in "[](),.'\"!=<>&|?:":
                    # A dot between digits belongs to a number (3.5), not a path step.
                    if c == "." and j > i and j + 1 < len(text) and text[j - 1].isdigit() and text[j + 1].isdigit():
                        j += 1
                        continue
                    break
                j += 1
            tokens.append(text[i:j])
            i = j
    return tokens


# --------------------------------------------------------------------------
# Filter expression parser (Pratt): comparisons bind loosest
# --------------------------------------------------------------------------

class FilterParser:
    def __init__(self, tokens: list[str]):
        self.tokens = tokens
        self.i = 0

    def peek(self) -> str | None:
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self) -> str:
        if self.i >= len(self.tokens):
            raise PathError("unexpected end of filter")
        token = self.tokens[self.i]
        self.i += 1
        return token

    def parse(self):
        node = self.or_expr()
        if self.peek() is not None:
            raise PathError(f"unexpected {self.peek()!r} in filter")
        return node

    def or_expr(self):
        left = self.and_expr()
        while self.peek() == "||":
            self.take()
            left = ("or", left, self.and_expr())
        return left

    def and_expr(self):
        left = self.comparison()
        while self.peek() == "&&":
            self.take()
            left = ("and", left, self.comparison())
        return left

    def comparison(self):
        left = self.unary()
        if self.peek() in ("==", "!=", "<", ">", "<=", ">="):
            op = self.take()
            right = self.unary()
            return ("cmp", op, left, right)
        return left

    def unary(self):
        if self.peek() == "!":
            self.take()
            return ("not", self.unary())
        if self.peek() == "(":
            self.take()
            node = self.or_expr()
            if self.take() != ")":
                raise PathError("missing ) in filter")
            return node
        return self.atom()

    def atom(self):
        token = self.take()
        if token == "@":
            path = self.path()
            return ("path", path)
        if token.startswith(("'", '"')):
            return ("lit", token[1:-1])
        if token in ("true", "false"):
            return ("lit", token == "true")
        if token == "null":
            return ("lit", None)
        try:
            return ("lit", int(token))
        except ValueError:
            pass
        try:
            return ("lit", float(token))
        except ValueError:
            pass
        raise PathError(f"unexpected token in filter: {token!r}")

    def path(self) -> list[str]:
        """Relative member chain after @: .name.sub or ['name']."""
        parts: list[str] = []
        while True:
            if self.peek() == ".":
                self.take()
                parts.append(self.take())
            elif self.peek() == "[":
                self.take()
                parts.append(self.take()[1:-1])  # strip quotes
                if self.take() != "]":
                    raise PathError("missing ] in filter path")
            else:
                break
        return parts


# --------------------------------------------------------------------------
# Path parser
# --------------------------------------------------------------------------

def parse(query: str) -> list[tuple]:
    """Parse a query string into (kind, arg) steps."""
    tokens = tokenize(query)
    steps: list[tuple] = []
    i = 0
    if not tokens or tokens[0] != "$":
        raise PathError("query must start with $")
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if tok == ".":
            i += 1
            if i >= len(tokens):
                raise PathError("trailing .")
            if tokens[i] == "*":
                steps.append(("wildcard",))
            else:
                steps.append(("key", tokens[i]))
            i += 1
        elif tok == "..":
            i += 1
            if i >= len(tokens):
                raise PathError("trailing ..")
            steps.append(("descend", tokens[i]))
            i += 1
        elif tok == "[":
            step, i = _parse_bracket(tokens, i + 1)
            steps.append(step)
        else:
            raise PathError(f"unexpected token: {tok!r}")
    return steps


def _parse_bracket(tokens: list[str], i: int) -> tuple[tuple, int]:
    if i >= len(tokens):
        raise PathError("expected ']'")
    tok = tokens[i]
    if tok == "*":
        return ("wildcard",), _expect(tokens, i + 1, "]")
    if tok.startswith("?("):
        expr_tokens = []
        depth = 1
        i += 1
        while i < len(tokens):
            if tokens[i] == "(":
                depth += 1
            elif tokens[i] == ")":
                depth -= 1
                if depth == 0:
                    expr = FilterParser(expr_tokens).parse()
                    return ("filter", expr), _expect(tokens, i + 1, "]")
            expr_tokens.append(tokens[i])
            i += 1
        raise PathError("unclosed filter")
    if tok.startswith(("'", '"')):
        return ("key", tok[1:-1]), _expect(tokens, i + 1, "]")
    end = _find_close(tokens, i)
    if ":" in tokens[i:end]:
        # [start:stop] -- split the bracket body on ':' and reject a third part.
        parts: list[list[str]] = [[]]
        for token in tokens[i:end]:
            if token == ":":
                parts.append([])
            else:
                parts[-1].append(token)
        if len(parts) > 2:
            raise PathError("slice step is not supported")
        return ("slice", _slice_bound(parts[0], 0), _slice_bound(parts[1], None)), end + 1
    try:
        index = int(tok)
    except ValueError:
        raise PathError(f"bad array index: {tok!r}") from None
    return ("index", index), _expect(tokens, i + 1, "]")


def _find_close(tokens: list[str], i: int) -> int:
    try:
        return tokens.index("]", i)
    except ValueError:
        raise PathError("expected ']'") from None


def _slice_bound(part: list[str], default):
    if not part:
        return default
    if len(part) > 1:
        raise PathError(f"bad slice bound: {' '.join(part)!r}")
    try:
        return int(part[0])
    except ValueError:
        raise PathError(f"bad slice bound: {part[0]!r}") from None


def _expect(tokens: list[str], i: int, want: str) -> int:
    if i >= len(tokens) or tokens[i] != want:
        raise PathError(f"expected {want!r}")
    return i + 1


# --------------------------------------------------------------------------
# Evaluator
# --------------------------------------------------------------------------

def _children(node):
    if isinstance(node, dict):
        return list(node.values())
    if isinstance(node, list):
        return list(node)
    return []


def _descendants(node):
    yield node
    for child in _children(node):
        yield from _descendants(child)


def _lookup_path(node, parts: list[str]):
    for part in parts:
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return MISSING
    return node


def _eval_value(expr, node):
    """Evaluate a filter node to a value (MISSING when a path is absent)."""
    kind = expr[0]
    if kind == "lit":
        return expr[1]
    if kind == "path":
        return _lookup_path(node, expr[1])
    if kind == "and":
        return _eval_filter(expr[1], node) and _eval_filter(expr[2], node)
    if kind == "or":
        return _eval_filter(expr[1], node) or _eval_filter(expr[2], node)
    if kind == "not":
        return not _eval_filter(expr[1], node)
    if kind == "cmp":
        _, op, left, right = expr
        a = _eval_value(left, node)
        b = _eval_value(right, node)
        if a is MISSING or b is MISSING:
            return False
        try:
            if op == "==":
                return a == b
            if op == "!=":
                return a != b
            if op == "<":
                return a < b
            if op == ">":
                return a > b
            if op == "<=":
                return a <= b
            if op == ">=":
                return a >= b
        except TypeError:
            return False
        raise PathError(f"unknown comparison: {op!r}")
    raise PathError(f"unknown filter node: {kind}")


def _eval_filter(expr, node) -> bool:
    """Boolean view of a filter node, for bare conditions and &&/||/!."""
    return _truthy(_eval_value(expr, node))


def _truthy(value) -> bool:
    if value is MISSING:
        return False
    return bool(value)


def evaluate(data, query: str | list[tuple]) -> list:
    """Run ``query`` against ``data``; return the matching nodes in order."""
    steps = parse(query) if isinstance(query, str) else query
    current = [data]
    for step in steps:
        kind = step[0]
        nxt: list = []
        for node in current:
            if kind == "key":
                if isinstance(node, dict) and step[1] in node:
                    nxt.append(node[step[1]])
            elif kind == "index":
                if isinstance(node, list):
                    try:
                        nxt.append(node[step[1]])
                    except IndexError:
                        pass
            elif kind == "slice":
                if isinstance(node, list):
                    nxt.extend(node[step[1]:step[2]])
            elif kind == "wildcard":
                nxt.extend(_children(node))
            elif kind == "descend":
                for candidate in _descendants(node):
                    if isinstance(candidate, dict) and step[1] in candidate:
                        nxt.append(candidate[step[1]])
            elif kind == "filter":
                if isinstance(node, list):
                    nxt.extend(item for item in node if _eval_filter(step[1], item))
        current = nxt
    return current


def query_one(data, query: str, default=None):
    """First match, or ``default``."""
    results = evaluate(data, query)
    return results[0] if results else default


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

DEMO = {
    "store": {
        "book": [
            {"title": "A", "price": 8},
            {"title": "B", "price": 12},
            {"title": "C", "price": 5},
        ],
        "bicycle": {"price": 19},
    }
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default="$..price")
    parser.add_argument("--file", "-f", help="read JSON from a file instead of the demo")
    args = parser.parse_args(argv)
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            data = json.load(fh)
    else:
        data = DEMO
    results = evaluate(data, args.query)
    for item in results:
        print(json.dumps(item))
    return 0 if results else 1


if __name__ == "__main__":
    sys.exit(main())
