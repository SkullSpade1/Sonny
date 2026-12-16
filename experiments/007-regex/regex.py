#!/usr/bin/env python3
"""A tiny regex engine with two matchers -- experiment 007.

One parser, one AST, and two completely independent engines:

- backtracking: recursive descent over the AST, retrying alternatives.
  Simple, greedy, and capable of exponential blowup on adversarial input.
- Thompson NFA: the pattern compiled into an epsilon-NFA, simulated one
  character at a time over a *set* of states. Linear time, always.

Both implement the same language (fullmatch semantics), so they can be
cross-checked against each other: for random patterns and strings they
must always agree. Where they differ is speed -- see ``--bench``.

Supported syntax: literals, ``.`` (any character), ``[abc]`` / ``[a-z]`` /
``[^...]`` classes, ``*`` ``+`` ``?``, alternation ``|``, grouping ``()``.
No anchors, no backreferences -- those are precisely what would break the
equivalence between the two engines.

Dependency-free.
"""

from __future__ import annotations

import argparse
import random
import time

# AST nodes are tuples:
#   ("char", ch) | ("any",) | ("class", frozenset, negate)
#   ("star", node) | ("plus", node) | ("opt", node)
#   ("alt", a, b) | ("seq", (nodes...))


class RegexError(Exception):
    """A malformed pattern."""


# --------------------------------------------------------------------------
# Parser: pattern text -> AST
# --------------------------------------------------------------------------

class Parser:
    def __init__(self, pattern: str):
        self.pattern = pattern
        self.i = 0

    def peek(self) -> str | None:
        return self.pattern[self.i] if self.i < len(self.pattern) else None

    def take(self) -> str:
        ch = self.peek()
        if ch is None:
            raise RegexError("unexpected end of pattern")
        self.i += 1
        return ch

    def parse(self):
        node = self.alt()
        if self.peek() is not None:
            raise RegexError(f"unexpected {self.peek()!r} at position {self.i}")
        return node

    def alt(self):
        node = self.seq()
        while self.peek() == "|":
            self.take()
            node = ("alt", node, self.seq())
        return node

    def seq(self):
        items = []
        while True:
            ch = self.peek()
            if ch is None or ch in "|)":
                break
            items.append(self.term())
        if len(items) == 1:
            return items[0]
        return ("seq", tuple(items))

    def term(self):
        node = self.atom()
        while self.peek() in ("*", "+", "?"):
            op = self.take()
            node = ({"*": "star", "+": "plus", "?": "opt"}[op], node)
        return node

    def atom(self):
        ch = self.take()
        if ch == "(":
            node = self.alt()
            if self.take() != ")":
                raise RegexError("missing )")
            return node
        if ch == ".":
            return ("any",)
        if ch == "[":
            return self.char_class()
        if ch == "\\":
            return ("char", self.take())
        if ch in "*+?":
            raise RegexError(f"nothing to repeat: {ch!r}")
        return ("char", ch)

    def char_class(self):
        negate = False
        if self.peek() == "^":
            self.take()
            negate = True
        content: list[str] = []
        while True:
            ch = self.take()
            if ch == "]":
                break
            content.append(ch)
        chars: set[str] = set()
        i = 0
        while i < len(content):
            if i + 2 < len(content) and content[i + 1] == "-":
                lo, hi = content[i], content[i + 2]
                if ord(hi) < ord(lo):
                    raise RegexError(f"bad range: {lo}-{hi}")
                chars.update(chr(c) for c in range(ord(lo), ord(hi) + 1))
                i += 3
            else:
                chars.add(content[i])
                i += 1
        if not chars and not negate:
            raise RegexError("empty character class")
        return ("class", frozenset(chars), negate)


def parse(pattern: str):
    return Parser(pattern).parse()


# --------------------------------------------------------------------------
# Engine 1: backtracking
# --------------------------------------------------------------------------

def fullmatch_backtrack(node, text: str) -> bool:
    """Match the whole string, retrying on failure. May be exponential."""
    return _match(node, text, 0, lambda pos: pos == len(text))


def _match(node, s: str, pos: int, cont) -> bool:
    kind = node[0]
    if kind == "char":
        return pos < len(s) and s[pos] == node[1] and cont(pos + 1)
    if kind == "any":
        return pos < len(s) and cont(pos + 1)
    if kind == "class":
        _, chars, negate = node
        return pos < len(s) and ((s[pos] in chars) != negate) and cont(pos + 1)
    if kind == "seq":
        items = node[1]

        def step(i: int, p: int) -> bool:
            if i == len(items):
                return cont(p)
            return _match(items[i], s, p, lambda q: step(i + 1, q))

        return step(0, pos)
    if kind == "alt":
        return _match(node[1], s, pos, cont) or _match(node[2], s, pos, cont)
    if kind == "star":
        inner = node[1]

        def more(p: int) -> bool:
            def after(q: int) -> bool:
                # Require progress, or an empty-matching star would loop.
                return more(q) if q > p else cont(q)

            return _match(inner, s, p, after) or cont(p)

        return more(pos)
    if kind == "plus":
        inner = node[1]
        return _match(inner, s, pos, lambda q: _star_after(inner, s, q, cont))
    if kind == "opt":
        return _match(node[1], s, pos, cont) or cont(pos)
    raise RegexError(f"unknown node: {kind}")


def _star_after(inner, s: str, pos: int, cont) -> bool:
    def more(p: int) -> bool:
        def after(q: int) -> bool:
            return more(q) if q > p else cont(q)

        return _match(inner, s, p, after) or cont(p)

    return more(pos)


# --------------------------------------------------------------------------
# Engine 2: Thompson NFA
# --------------------------------------------------------------------------

class NFA:
    """States are dicts: eps transitions, an optional char predicate, or match."""

    def __init__(self):
        self.states: list[dict] = []

    def new_state(self) -> int:
        self.states.append({"eps": [], "pred": None, "next": None, "match": False})
        return len(self.states) - 1

    def build(self, node) -> tuple[int, int]:
        """Compile ``node`` into a fragment; return (start, end)."""
        kind = node[0]
        if kind == "char":
            return self._char_state(lambda c, x=node[1]: c == x)
        if kind == "any":
            return self._char_state(lambda c: True)
        if kind == "class":
            _, chars, negate = node
            if negate:
                return self._char_state(lambda c: c not in chars)
            return self._char_state(lambda c: c in chars)
        if kind == "seq":
            items = node[1]
            if not items:
                s = self.new_state()
                return s, s
            start, end = self.build(items[0])
            for item in items[1:]:
                s, e = self.build(item)
                self.states[end]["eps"].append(s)
                end = e
            return start, end
        if kind == "alt":
            s, e = self.new_state(), self.new_state()
            for branch in node[1:]:
                bs, be = self.build(branch)
                self.states[s]["eps"].append(bs)
                self.states[be]["eps"].append(e)
            return s, e
        if kind in ("star", "plus", "opt"):
            s, e = self.new_state(), self.new_state()
            inner_s, inner_e = self.build(node[1])
            self.states[s]["eps"].append(inner_s)
            if kind == "opt":
                self.states[s]["eps"].append(e)
                self.states[inner_e]["eps"].append(e)
            elif kind == "star":
                self.states[s]["eps"].append(e)
                self.states[inner_e]["eps"].extend([inner_s, e])
            else:  # plus: must go through the inner fragment once
                self.states[inner_e]["eps"].extend([inner_s, e])
            return s, e
        raise RegexError(f"unknown node: {kind}")

    def _char_state(self, pred) -> tuple[int, int]:
        s, e = self.new_state(), self.new_state()
        self.states[s]["pred"] = pred
        self.states[s]["next"] = e
        return s, e

    def closure(self, states: set[int]) -> set[int]:
        stack = list(states)
        seen = set(states)
        while stack:
            st = stack.pop()
            for nxt in self.states[st]["eps"]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen


def fullmatch_nfa(node, text: str) -> bool:
    """Match the whole string by simulating every state at once. Linear time."""
    nfa = NFA()
    start, end = nfa.build(node)
    nfa.states[end]["match"] = True
    current = nfa.closure({start})
    for ch in text:
        nxt = set()
        for st in current:
            state = nfa.states[st]
            if state["pred"] is not None and state["pred"](ch):
                nxt.add(state["next"])
        current = nfa.closure(nxt)
        if not current:
            return False
    return any(nfa.states[st]["match"] for st in current)


# --------------------------------------------------------------------------
# Demo: the classic exponential blowup
# --------------------------------------------------------------------------

BLOWUP_PATTERN = "(a|a)*b"


def bench(max_n: int = 18) -> None:
    """Time both engines on a pattern that defeats backtracking."""
    node = parse(BLOWUP_PATTERN)
    print(f"pattern {BLOWUP_PATTERN!r} against 'a'*n (no match: no 'b' present)")
    print(f"{'n':>4} {'backtrack':>12} {'nfa':>12} {'offending chars':>16}")
    for n in range(8, max_n + 1, 2):
        text = "a" * n
        t0 = time.perf_counter()
        bt = fullmatch_backtrack(node, text)
        bt_time = time.perf_counter() - t0
        t0 = time.perf_counter()
        nfa = fullmatch_nfa(node, text)
        nfa_time = time.perf_counter() - t0
        assert bt == nfa, "the engines disagree!"
        print(f"{n:>4} {bt_time:>11.4f}s {nfa_time:>11.4f}s {2 ** n:>16,}")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def show(node, depth: int = 0) -> str:
    """Pretty-print an AST."""
    kind = node[0]
    pad = "  " * depth
    if kind == "char":
        return f"{pad}char {node[1]!r}"
    if kind == "any":
        return f"{pad}any"
    if kind == "class":
        _, chars, negate = node
        body = "".join(sorted(chars))
        return f"{pad}class [{'^' if negate else ''}{body}]"
    if kind in ("star", "plus", "opt"):
        return f"{pad}{kind}\n" + show(node[1], depth + 1)
    if kind == "alt":
        return f"{pad}alt\n{show(node[1], depth + 1)}\n{show(node[2], depth + 1)}"
    if kind == "seq":
        return f"{pad}seq\n" + "\n".join(show(item, depth + 1) for item in node[1])
    return f"{pad}{kind}?"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pattern", nargs="?")
    parser.add_argument("text", nargs="?", default="")
    parser.add_argument("--bench", action="store_true", help="run the blowup demo")
    parser.add_argument("--show-ast", action="store_true")
    args = parser.parse_args(argv)

    if args.bench:
        bench()
        return
    if args.pattern is None:
        parser.error("a pattern is required (or use --bench)")
    node = parse(args.pattern)
    if args.show_ast:
        print(show(node))
        return
    print(f"backtrack: {fullmatch_backtrack(node, args.text)}")
    print(f"nfa      : {fullmatch_nfa(node, args.text)}")


if __name__ == "__main__":
    main()
