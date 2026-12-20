"""031 -- Regular expressions as derivatives (Brzozowski).

Differentiate a regular expression by one character and what remains is a
regular expression for the rest of the match.  Membership is then just:
keep taking derivatives, and ask whether the result can match "".

Four independent ways to decide the same language live here:

  - ``naive_matches``:  structural backtracking over the AST
  - ``matches``:        Brzozowski derivatives, one character at a time
  - ``DFA``:            the automaton whose states ARE derivatives
  - Python's ``re``:    the outside opinion, used by the tests

Supported syntax: literals, ``.`` (any character, newline included),
``[abc]`` / ``[a-z]`` / ``[^...]`` classes, ``\\d`` ``\\w`` ``\\s`` (and
their negations outside classes), escapes, ``*`` ``+`` ``?``, ``|``,
grouping ``()``, and the empty group ``()``.  An empty alternative is the
empty string, as in Python (``a|`` matches both ``a`` and ``""``).

Dependency-free.
"""

from __future__ import annotations

import argparse
import random
import string
from dataclasses import dataclass


# --------------------------------------------------------------------------
# AST
#
# Nodes are frozen dataclasses: the smart constructors below keep them in a
# canonical form (Alt operands flattened, deduplicated and sorted; Cat
# flattened; trivial Star collapsed), so structural equality IS language
# equivalence up to what the simplifier can see.
# --------------------------------------------------------------------------

class Node:
    """Base class for regex AST nodes."""


@dataclass(frozen=True)
class Null(Node):
    """The empty language: matches nothing."""


@dataclass(frozen=True)
class Eps(Node):
    """The empty string."""


@dataclass(frozen=True)
class Lit(Node):
    char: str


@dataclass(frozen=True)
class Any(Node):
    """Any single character."""


@dataclass(frozen=True)
class Class(Node):
    chars: frozenset
    negated: bool = False

    def contains(self, c: str) -> bool:
        return (c in self.chars) != self.negated


@dataclass(frozen=True)
class Alt(Node):
    parts: tuple


@dataclass(frozen=True)
class Cat(Node):
    parts: tuple


@dataclass(frozen=True)
class Star(Node):
    inner: Node


NULL = Null()
EPS = Eps()
ANY = Any()


def sort_key(r: Node):
    """A total order on nodes, used to canonicalise Alt operands."""
    if isinstance(r, Null):
        return (0,)
    if isinstance(r, Eps):
        return (1,)
    if isinstance(r, Lit):
        return (2, r.char)
    if isinstance(r, Any):
        return (3,)
    if isinstance(r, Class):
        return (4, tuple(sorted(r.chars)), r.negated)
    if isinstance(r, Alt):
        return (5, tuple(sort_key(p) for p in r.parts))
    if isinstance(r, Cat):
        return (6, tuple(sort_key(p) for p in r.parts))
    if isinstance(r, Star):
        return (7, sort_key(r.inner))
    raise TypeError(r)


def alt(*parts: Node) -> Node:
    """Smart constructor for alternation: flatten, drop NULL, dedupe, sort."""
    flat = []
    for p in parts:
        if isinstance(p, Alt):
            flat.extend(p.parts)
        elif isinstance(p, Null):
            continue
        else:
            flat.append(p)
    # ANY already covers every single-character alternative.
    if any(isinstance(p, Any) for p in flat):
        flat = [p for p in flat if not isinstance(p, (Lit, Class))]
    uniq = []
    seen = set()
    for p in flat:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    if not uniq:
        return NULL
    if len(uniq) == 1:
        return uniq[0]
    uniq.sort(key=sort_key)
    return Alt(tuple(uniq))


def cat(*parts: Node) -> Node:
    """Smart constructor for concatenation: flatten, drop EPS, NULL wins."""
    flat = []
    for p in parts:
        if isinstance(p, Cat):
            flat.extend(p.parts)
        elif isinstance(p, Null):
            return NULL
        elif isinstance(p, Eps):
            continue
        else:
            flat.append(p)
    if not flat:
        return EPS
    if len(flat) == 1:
        return flat[0]
    return Cat(tuple(flat))


def star(r: Node) -> Node:
    if isinstance(r, (Null, Eps)):
        return EPS
    if isinstance(r, Star):
        return r
    return Star(r)


def cls(chars, negated: bool = False) -> Node:
    chars = frozenset(chars)
    if not negated and not chars:
        return NULL
    if negated and not chars:
        return ANY
    return Class(chars, negated)


DIGITS = frozenset(string.digits)
WORD = frozenset(string.ascii_letters + string.digits + "_")
SPACE = frozenset(" \t\n\r\f\v")


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------

class ParseError(ValueError):
    pass


class _Parser:
    def __init__(self, src: str):
        self.src = src
        self.i = 0

    def peek(self, offset: int = 0):
        j = self.i + offset
        return self.src[j] if j < len(self.src) else None

    def next(self):
        c = self.peek()
        if c is not None:
            self.i += 1
        return c

    def eat(self, c: str) -> bool:
        if self.peek() == c:
            self.i += 1
            return True
        return False

    def expect(self, c: str) -> None:
        if not self.eat(c):
            raise ParseError(f"expected {c!r} at {self.i}")

    def parse(self) -> Node:
        r = self.alt()
        if self.i != len(self.src):
            raise ParseError(f"unexpected {self.src[self.i]!r} at {self.i}")
        return r

    def alt(self) -> Node:
        parts = [self.cat()]
        while self.eat("|"):
            parts.append(self.cat())
        return alt(*parts)

    def cat(self) -> Node:
        parts = []
        while self.peek() not in (None, "|", ")"):
            parts.append(self.repeat())
        return cat(*parts)

    def repeat(self) -> Node:
        r = self.atom()
        while True:
            c = self.peek()
            if c == "*":
                self.i += 1
                r = star(r)
            elif c == "+":
                self.i += 1
                r = cat(r, star(r))
            elif c == "?":
                self.i += 1
                r = alt(r, EPS)
            else:
                return r

    def atom(self) -> Node:
        c = self.next()
        if c is None:
            raise ParseError("unexpected end of pattern")
        if c == "(":
            r = self.alt()
            self.expect(")")
            return r
        if c == "[":
            return self.char_class()
        if c == ".":
            return ANY
        if c == "\\":
            return self.escape()
        if c in "|)*+?":
            raise ParseError(f"nothing to repeat before {c!r} at {self.i - 1}")
        return Lit(c)

    def escape(self) -> Node:
        c = self.next()
        if c is None:
            raise ParseError("trailing backslash")
        if c == "d":
            return cls(DIGITS)
        if c == "w":
            return cls(WORD)
        if c == "s":
            return cls(SPACE)
        if c == "D":
            return cls(DIGITS, negated=True)
        if c == "W":
            return cls(WORD, negated=True)
        if c == "S":
            return cls(SPACE, negated=True)
        if c == "n":
            return Lit("\n")
        if c == "t":
            return Lit("\t")
        if c == "r":
            return Lit("\r")
        return Lit(c)

    def char_class(self) -> Node:
        negated = self.eat("^")
        chars = set()
        first = True
        while True:
            c = self.next()
            if c is None:
                raise ParseError("unterminated character class")
            if c == "]" and not first:
                break
            first = False
            if c == "\\":
                item = self.escape()
                if isinstance(item, Lit):
                    chars.add(item.char)
                elif isinstance(item, Class) and not item.negated:
                    chars |= item.chars
                else:
                    raise ParseError(
                        "negated shorthand inside a character class is not supported")
                continue
            if self.peek() == "-" and self.peek(1) not in (None, "]"):
                self.i += 1  # the '-'
                hi = self.next()
                if hi is None:
                    raise ParseError("unterminated range")
                if hi == "\\":
                    raise ParseError("range endpoint must be a plain character")
                if ord(hi) < ord(c):
                    raise ParseError(f"bad range {c!r}-{hi!r}")
                chars.update(chr(x) for x in range(ord(c), ord(hi) + 1))
            else:
                chars.add(c)
        return cls(frozenset(chars), negated)


def parse(src: str) -> Node:
    return _Parser(src).parse()


# --------------------------------------------------------------------------
# Printing: a node back to source both this module and re can read
# --------------------------------------------------------------------------

def _escape_char(c: str) -> str:
    if c == "\n":
        return "\\n"
    if c == "\t":
        return "\\t"
    if c == "\r":
        return "\\r"
    if c in "()[]{}|\\*+?.-^$":
        return "\\" + c
    return c


def _escape_in_class(c: str) -> str:
    if c == "\n":
        return "\\n"
    if c == "\t":
        return "\\t"
    if c == "\r":
        return "\\r"
    if c in "\\]^-[":
        return "\\" + c
    return c


def to_source(r: Node) -> str:
    if isinstance(r, Null):
        return "(?!)"
    if isinstance(r, Eps):
        return "()"
    if isinstance(r, Lit):
        return _escape_char(r.char)
    if isinstance(r, Any):
        return "."
    if isinstance(r, Class):
        body = "".join(_escape_in_class(c) for c in sorted(r.chars))
        return "[" + ("^" if r.negated else "") + body + "]"
    if isinstance(r, Alt):
        return "(" + "|".join(to_source(p) for p in r.parts) + ")"
    if isinstance(r, Cat):
        return "(" + "".join(to_source(p) for p in r.parts) + ")"
    if isinstance(r, Star):
        return "(" + to_source(r.inner) + ")*"
    raise TypeError(r)


# --------------------------------------------------------------------------
# Nullability and derivatives
# --------------------------------------------------------------------------

def nullable(r: Node) -> bool:
    """Can r match the empty string?"""
    if isinstance(r, (Null, Lit, Any, Class)):
        return False
    if isinstance(r, Eps):
        return True
    if isinstance(r, Alt):
        return any(nullable(p) for p in r.parts)
    if isinstance(r, Cat):
        return all(nullable(p) for p in r.parts)
    if isinstance(r, Star):
        return True
    raise TypeError(r)


def deriv(r: Node, c: str) -> Node:
    """The derivative of r with respect to the character c."""
    if isinstance(r, (Null, Eps)):
        return NULL
    if isinstance(r, Lit):
        return EPS if r.char == c else NULL
    if isinstance(r, Any):
        return EPS
    if isinstance(r, Class):
        return EPS if r.contains(c) else NULL
    if isinstance(r, Alt):
        return alt(*(deriv(p, c) for p in r.parts))
    if isinstance(r, Cat):
        head, rest = r.parts[0], cat(*r.parts[1:])
        d = cat(deriv(head, c), rest)
        return alt(d, deriv(rest, c)) if nullable(head) else d
    if isinstance(r, Star):
        return cat(deriv(r.inner, c), r)
    raise TypeError(r)


def derivs(r: Node, s: str) -> Node:
    for c in s:
        r = deriv(r, c)
    return r


def matches(r: Node, s: str) -> bool:
    """Membership by derivatives: match the whole string (fullmatch)."""
    return nullable(derivs(r, s))


# --------------------------------------------------------------------------
# Independent engine 1: naive structural backtracking
# --------------------------------------------------------------------------

def naive_matches(r: Node, s: str) -> bool:
    """Match by walking the AST; returns the set of reachable end positions."""

    def ends(node: Node, i: int) -> set:
        if isinstance(node, Null):
            return set()
        if isinstance(node, Eps):
            return {i}
        if isinstance(node, Lit):
            return {i + 1} if i < len(s) and s[i] == node.char else set()
        if isinstance(node, Any):
            return {i + 1} if i < len(s) else set()
        if isinstance(node, Class):
            return {i + 1} if i < len(s) and node.contains(s[i]) else set()
        if isinstance(node, Alt):
            out = set()
            for p in node.parts:
                out |= ends(p, i)
            return out
        if isinstance(node, Cat):
            positions = {i}
            for p in node.parts:
                nxt = set()
                for j in positions:
                    nxt |= ends(p, j)
                positions = nxt
            return positions
        if isinstance(node, Star):
            seen = {i}
            frontier = {i}
            while frontier:
                nxt = set()
                for j in frontier:
                    nxt |= ends(node.inner, j)
                frontier = nxt - seen
                seen |= frontier
            return seen
        raise TypeError(node)

    return len(s) in ends(r, 0)


# --------------------------------------------------------------------------
# Independent engine 2: the DFA whose states are derivatives
# --------------------------------------------------------------------------

class DFA:
    """Lazily built derivative automaton: states are regexes (canonical ASTs)."""

    def __init__(self, start: Node):
        self.start = start
        self.states = {start}
        self.order = [start]
        self.trans: dict[Node, dict[str, Node]] = {}

    def step(self, state: Node, c: str) -> Node:
        row = self.trans.setdefault(state, {})
        if c not in row:
            nxt = deriv(state, c)
            row[c] = nxt
            if nxt not in self.states:
                self.states.add(nxt)
                self.order.append(nxt)
        return row[c]

    def explore(self, alphabet) -> "DFA":
        i = 0
        while i < len(self.order):
            state = self.order[i]
            for c in alphabet:
                self.step(state, c)
            i += 1
        return self

    def accepts(self, s: str) -> bool:
        state = self.start
        for c in s:
            state = self.step(state, c)
        return nullable(state)

    def accepting(self):
        return {q for q in self.order if nullable(q)}

    def alphabet(self):
        chars = set()
        for row in self.trans.values():
            chars |= set(row)
        return chars


class MiniDFA:
    def __init__(self, start, accepting, trans):
        self.start = start
        self.accepting = accepting
        self.trans = trans
        self.size = len(trans)

    def accepts(self, s: str) -> bool:
        q = self.start
        for c in s:
            q = self.trans.get(q, {}).get(c)
            if q is None:
                return False
        return q in self.accepting


def minimize(dfa: DFA, alphabet) -> MiniDFA:
    """Partition refinement (Moore) over the explored derivative automaton."""
    chars = sorted(alphabet)
    sink = object()

    def move(q, c):
        if q is sink:
            return sink
        return dfa.trans[q].get(c, sink)

    states = list(dfa.order) + [sink]
    accepting = {q for q in dfa.order if nullable(q)}
    block = {q: (0 if q in accepting else 1) for q in states}
    while True:
        ids = {}
        newblock = {}
        for q in states:
            sig = (block[q], tuple(block[move(q, c)] for c in chars))
            if sig not in ids:
                ids[sig] = len(ids)
            newblock[q] = ids[sig]
        if len(set(newblock.values())) == len(set(block.values())):
            block = newblock
            break
        block = newblock
    start = block[dfa.start]
    accept = {block[q] for q in dfa.order if nullable(q)}
    trans: dict[int, dict[str, int]] = {}
    for q in dfa.order:
        row = trans.setdefault(block[q], {})
        for c in chars:
            row[c] = block[move(q, c)]
    return MiniDFA(start, accept, trans)


# --------------------------------------------------------------------------
# String generation (used by the demo and to cross-check with re)
# --------------------------------------------------------------------------

SAMPLE = string.ascii_letters + string.digits + " _-"


def generate(r: Node, rng: random.Random) -> str:
    """A random string r matches -- raises ValueError if r is empty language."""
    if isinstance(r, Null):
        raise ValueError("cannot generate from the empty language")
    if isinstance(r, Eps):
        return ""
    if isinstance(r, Lit):
        return r.char
    if isinstance(r, Any):
        return rng.choice(SAMPLE)
    if isinstance(r, Class):
        if r.negated:
            pool = [c for c in SAMPLE if r.contains(c)]
        else:
            pool = sorted(r.chars)
        if not pool:
            raise ValueError("empty character class")
        return rng.choice(pool)
    if isinstance(r, Alt):
        return generate(rng.choice(r.parts), rng)
    if isinstance(r, Cat):
        return "".join(generate(p, rng) for p in r.parts)
    if isinstance(r, Star):
        return "".join(generate(r.inner, rng) for _ in range(rng.randint(0, 3)))
    raise TypeError(r)


def sample_strings(r: Node, n: int, seed: int = 0) -> list[str]:
    """Up to n distinct random strings r matches (fewer if the language is small)."""
    rng = random.Random(seed)
    out = []
    seen = set()
    tries = 0
    while len(out) < n and tries < 50 * n:
        tries += 1
        try:
            s = generate(r, rng)
        except ValueError:
            break
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def alphabet(r: Node) -> list[str]:
    """Characters the pattern can tell apart.

    Every literal and class member it mentions, plus one representative of
    "everything else" when it can match characters outside that set (Any or
    a negated class).  Two characters that appear nowhere in the pattern have
    identical derivatives in every state, so one representative is enough.
    """
    chars = set()
    needs_other = False

    def walk(node: Node) -> None:
        nonlocal needs_other
        if isinstance(node, Lit):
            chars.add(node.char)
        elif isinstance(node, Any):
            needs_other = True
        elif isinstance(node, Class):
            chars.update(node.chars)
            if node.negated:
                needs_other = True
        elif isinstance(node, Alt):
            for p in node.parts:
                walk(p)
        elif isinstance(node, Cat):
            for p in node.parts:
                walk(p)
        elif isinstance(node, Star):
            walk(node.inner)

    walk(r)
    if needs_other:
        chars.add(next(c for c in "zq_0 " if c not in chars))
    return sorted(chars)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pattern")
    ap.add_argument("string", nargs="?")
    ap.add_argument("--dfa", action="store_true", help="show the derivative DFA")
    ap.add_argument("--min", action="store_true", help="also minimise it")
    ap.add_argument("--gen", type=int, default=0, metavar="N",
                    help="generate N strings the pattern matches")
    args = ap.parse_args(argv)

    r = parse(args.pattern)

    if args.gen:
        for s in sample_strings(r, args.gen):
            print(repr(s))
        return

    if args.dfa:
        chars = alphabet(r)
        dfa = DFA(r).explore(chars)
        print(f"{len(dfa.order)} derivative states, "
              f"{sum(len(row) for row in dfa.trans.values())} transitions "
              f"over {''.join(chars)!r}")
        for i, state in enumerate(dfa.order):
            mark = "*" if nullable(state) else " "
            print(f"  {mark} q{i}: {to_source(state)}")
            row = dfa.trans.get(state, {})
            for c in sorted(row):
                j = dfa.order.index(row[c])
                print(f"      {c!r} -> q{j}")
        if args.min:
            mini = minimize(dfa, chars)
            print(f"minimised: {mini.size} states")
        return

    s = args.string if args.string is not None else ""
    print(f"pattern:   {to_source(r)}")
    print(f"string:    {s!r}")
    state = r
    for i, c in enumerate(s):
        state = deriv(state, c)
        print(f"  d_{c!r:<6} {to_source(state)}")
    print(f"nullable:  {nullable(state)}")
    print(f"matches:   {matches(r, s)}")
    print(f"naive:     {naive_matches(r, s)}")


if __name__ == "__main__":
    main()
