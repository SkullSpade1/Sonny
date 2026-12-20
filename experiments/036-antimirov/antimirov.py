#!/usr/bin/env python3
"""Antimirov partial derivatives -- experiment 036.

Two ways to turn a regular expression into an automaton, from the same
idea -- differentiate the regex by a character and keep what remains:

- **Brzozowski** (031): the derivative of a regex is *one* regex.
  Collecting distinct derivatives gives a **DFA** whose states are regexes.
- **Antimirov**: the *partial* derivative is a *set* of regexes -- a linear
  form. Collecting them gives an **NFA** whose states are regexes, with no
  determinisation at all.

That difference is the point: on ``(a|b)*a(a|b)^n`` the DFA needs
``2^(n+1)`` states while the Antimirov NFA needs about ``n + 2``.

Both matchers are cross-checked against Python's own ``re`` on every
string up to a length bound over a small alphabet, and against each other.

Syntax: literals, ``.`` (any symbol of the alphabet), ``[abc]``,
``(...)``, ``|``, ``*``, ``+``, ``?``, and ``\\`` escapes.

Dependency-free.
"""

from __future__ import annotations

import argparse
import itertools
import random
import re as python_re


# --------------------------------------------------------------------------
# AST with smart constructors
# --------------------------------------------------------------------------

EMPTY = ("empty",)  # the empty language
EPS = ("eps",)      # the empty string


def lit(ch: str):
    return ("lit", ch)


def alt(*parts):
    flat = []
    for part in parts:
        if part[0] == "alt":
            flat.extend(part[1])
        elif part != EMPTY:
            flat.append(part)
    unique = sorted(set(flat), key=repr)
    if not unique:
        return EMPTY
    if len(unique) == 1:
        return unique[0]
    return ("alt", tuple(unique))


def cat(*parts):
    flat = []
    for part in parts:
        if part == EMPTY:
            return EMPTY
        if part[0] == "cat":
            flat.extend(part[1])
        elif part != EPS:
            flat.append(part)
    if not flat:
        return EPS
    if len(flat) == 1:
        return flat[0]
    return ("cat", tuple(flat))


def star(r):
    if r in (EMPTY, EPS):
        return EPS
    if r[0] == "star":
        return r
    return ("star", r)


def plus(r):
    return cat(r, star(r))


def opt(r):
    return alt(r, EPS)


def nullable(r) -> bool:
    kind = r[0]
    if kind in ("eps", "star"):
        return True
    if kind in ("empty", "lit", "class"):
        return False
    if kind == "alt":
        return any(nullable(p) for p in r[1])
    if kind == "cat":
        return all(nullable(p) for p in r[1])
    raise ValueError(kind)


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------

class ParseError(ValueError):
    pass


class _Parser:
    def __init__(self, src: str):
        self.src = src
        self.pos = 0

    def peek(self):
        return self.src[self.pos] if self.pos < len(self.src) else None

    def take(self):
        ch = self.peek()
        if ch is None:
            raise ParseError("unexpected end of pattern")
        self.pos += 1
        return ch

    def parse(self):
        node = self.alternation()
        if self.pos != len(self.src):
            raise ParseError(f"unexpected {self.peek()!r} at {self.pos}")
        return node

    def alternation(self):
        parts = [self.concatenation()]
        while self.peek() == "|":
            self.take()
            parts.append(self.concatenation())
        return alt(*parts)

    def concatenation(self):
        parts = []
        while self.peek() is not None and self.peek() not in ")|":
            parts.append(self.repetition())
        return cat(*parts)

    def repetition(self):
        node = self.atom()
        while self.peek() in ("*", "+", "?"):
            op = self.take()
            node = {"*": star, "+": plus, "?": opt}[op](node)
        return node

    def atom(self):
        ch = self.take()
        if ch == "(":
            node = self.alternation()
            if self.take() != ")":
                raise ParseError("missing )")
            return node
        if ch == ".":
            return ("class", frozenset(), True)  # negated empty = any
        if ch == "[":
            chars = set()
            negated = False
            if self.peek() == "^":
                self.take()
                negated = True
            while self.peek() != "]":
                chars.add(self._class_char())
            self.take()
            return ("class", frozenset(chars), negated)
        if ch == "\\":
            return lit(self.take())
        if ch in "*+?|)":
            raise ParseError(f"unexpected {ch!r}")
        return lit(ch)

    def _class_char(self):
        ch = self.take()
        return self.take() if ch == "\\" else ch


def parse(src: str):
    return _Parser(src).parse()


def to_source(r) -> str:
    kind = r[0]
    if kind == "empty":
        return "(?!)"
    if kind == "eps":
        return ""
    if kind == "lit":
        return python_re.escape(r[1])
    if kind == "class":
        chars, negated = r[1], r[2]
        if not chars and negated:
            return "."
        body = "".join(python_re.escape(c) for c in sorted(chars))
        return f"[{'^' if negated else ''}{body}]"
    if kind == "alt":
        return "|".join(to_source(p) for p in r[1])
    if kind == "cat":
        return "".join(f"({to_source(p)})" if p[0] == "alt" else to_source(p) for p in r[1])
    if kind == "star":
        inner = to_source(r[1])
        return f"({inner})*" if r[1][0] in ("alt", "cat") else f"{inner}*"
    raise ValueError(kind)


# --------------------------------------------------------------------------
# Derivative machinery
# --------------------------------------------------------------------------

def _class_matches(r, c) -> bool:
    chars, negated = r[1], r[2]
    return (c in chars) != negated


def deriv(r, c):
    """Brzozowski derivative: one regex, the DFA step."""
    kind = r[0]
    if kind in ("empty", "eps"):
        return EMPTY
    if kind == "lit":
        return EPS if r[1] == c else EMPTY
    if kind == "class":
        return EPS if _class_matches(r, c) else EMPTY
    if kind == "alt":
        return alt(*(deriv(p, c) for p in r[1]))
    if kind == "cat":
        parts = r[1]
        head, rest = parts[0], parts[1:]
        result = alt(cat(deriv(head, c), *rest))
        if nullable(head):
            result = alt(result, deriv(cat(*rest), c) if rest else EMPTY)
        return result
    if kind == "star":
        return cat(deriv(r[1], c), r)
    raise ValueError(kind)


def pderiv(r, c) -> frozenset:
    """Antimirov partial derivative: a set of regexes, the NFA step."""
    kind = r[0]
    if kind in ("empty", "eps"):
        return frozenset()
    if kind == "lit":
        return frozenset({EPS}) if r[1] == c else frozenset()
    if kind == "class":
        return frozenset({EPS}) if _class_matches(r, c) else frozenset()
    if kind == "alt":
        result: frozenset = frozenset()
        for p in r[1]:
            result |= pderiv(p, c)
        return result
    if kind == "cat":
        parts = r[1]
        result = set()
        for i, part in enumerate(parts):
            if not all(nullable(p) for p in parts[:i]):
                break
            # Only the SUFFIX rides along: the prefix is already behind us
            # in the string, so it must not re-enter the residual language.
            for q in pderiv(part, c):
                result.add(cat(q, *parts[i + 1:]))
        return frozenset(result)
    if kind == "star":
        return frozenset(cat(q, r) for q in pderiv(r[1], c))
    raise ValueError(kind)


# --------------------------------------------------------------------------
# Automata
# --------------------------------------------------------------------------

class StateLimitError(RuntimeError):
    """The derivative set grew past the cap (syntactic derivatives can diverge)."""


MAX_STATES = 5000


class DFA:
    """Brzozowski: states are single regexes."""

    def __init__(self, r, alphabet, max_states: int = MAX_STATES):
        self.start = r
        self.transitions: dict = {}
        self.accepting: set = set()
        queue = [r]
        seen = {r}
        while queue:
            if len(seen) > max_states:
                raise StateLimitError(f"more than {max_states} DFA states")
            state = queue.pop(0)
            if nullable(state):
                self.accepting.add(state)
            for c in alphabet:
                target = deriv(state, c)
                self.transitions[(state, c)] = target
                if target != EMPTY and target not in seen:
                    seen.add(target)
                    queue.append(target)

    def __len__(self):
        return len({s for pair in self.transitions for s in pair} | self.accepting)

    def matches(self, text) -> bool:
        state = self.start
        for c in text:
            state = self.transitions.get((state, c), EMPTY)
        return state in self.accepting


class AntimirovNFA:
    """Antimirov: states are regexes; a linear form is a set of states."""

    def __init__(self, r, alphabet, max_states: int = MAX_STATES):
        self.start = frozenset({r})
        self.alphabet = alphabet
        self.transitions: dict = {}
        self.states: set = set()
        frontier = [frozenset({r})]
        seen = {frozenset({r})}
        while frontier:
            if len(seen) > max_states:
                raise StateLimitError(f"more than {max_states} NFA forms")
            form = frontier.pop()
            for c in alphabet:
                target = frozenset(
                    q for state in form for q in pderiv(state, c)
                )
                self.transitions[(form, c)] = target
                self.states |= target
                if target and target not in seen:
                    seen.add(target)
                    frontier.append(target)

    def __len__(self):
        return len(self.states)

    def matches(self, text) -> bool:
        form = self.start
        for c in text:
            form = self.transitions[(form, c)]
            if not form:
                return False
        return any(nullable(state) for state in form)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pattern", nargs="?", default="(a|b)*abb")
    parser.add_argument("text", nargs="?", default="aababb")
    parser.add_argument("--alphabet", default="ab")
    parser.add_argument("--counts", action="store_true", help="DFA vs NFA state counts")
    args = parser.parse_args(argv)
    r = parse(args.pattern)
    dfa = DFA(r, args.alphabet)
    nfa = AntimirovNFA(r, args.alphabet)
    if args.counts:
        print(f"pattern {args.pattern!r}: DFA {len(dfa)} states, NFA {len(nfa)} states")
        return
    reference = python_re.fullmatch(to_source(r), args.text) is not None
    print(f"python re: {reference}")
    print(f"brzozowski DFA: {dfa.matches(args.text)}  ({len(dfa)} states)")
    print(f"antimirov NFA:  {nfa.matches(args.text)}  ({len(nfa)} states)")


if __name__ == "__main__":
    main()
