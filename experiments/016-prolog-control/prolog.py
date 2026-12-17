"""A tiny Prolog with control flow: cut, if-then-else, once, call.

Dependency-free, stdlib only. This is experiment 006's engine, deepened.
006 had unification and backtracking but no way to *prune* the search;
this one adds the missing half of Prolog's control story:

    !              cut -- commit to choices made since the predicate began
    (A ; B)        disjunction
    (C -> T ; E)   if-then-else   (and (C -> T) is (C -> T ; fail))
    once(G)        only the first solution of G
    call(G)        run G transparently: a cut inside G prunes the caller

The interesting part is not the syntax but the bookkeeping. Every
predicate invocation gets a ``CutScope``, and a cut *stamps* that scope
(``cut_mark`` increments). Every backtracking loop records the stamp it
started with and stops asking for alternatives once the stamp changes.
Loops entered *after* the cut see the new stamp and are unaffected --
which is exactly the Prolog rule: a cut prunes the choicepoints created
since the predicate was entered, and nothing to the right of the cut.

Two constructs get an *anonymous* cut, scoped to themselves: the
condition of ``(C -> T ; E)`` and the goal inside ``\\+``/``once``. A cut
inside those never escapes to the enclosing predicate.

The reader is the same recursive-descent one as 006, extended with
``!`` and the control operators, now carrying an associativity per
operator (``,``/``;``/``->`` are right-associative, arithmetic is
left-associative) so clauses parse the way Prolog programmers expect.
"""

from __future__ import annotations

import argparse
import itertools
import operator
import re
import sys
from dataclasses import dataclass, field


class PrologError(Exception):
    """Raised for syntax errors and misuse of builtins."""


# ---------------------------------------------------------------------------
# Terms
# ---------------------------------------------------------------------------

_serials = itertools.count()


@dataclass(frozen=True)
class Atom:
    """A symbolic constant, e.g. ``alice``, ``[]`` or ``!``."""

    name: str

    def __repr__(self) -> str:
        return self.name


@dataclass(frozen=True)
class Var:
    """A logic variable. Same name, different serial = different variable."""

    name: str
    serial: int = field(default_factory=lambda: next(_serials))

    def __repr__(self) -> str:
        return self.name


@dataclass(frozen=True)
class Struct:
    """A compound term: functor plus arguments, e.g. ``parent(alice, bob)``.

    Lists are ordinary compounds: ``[H|T]`` is ``'.'(H, T)`` with ``[]``
    as the empty-list atom. Control constructs are compounds too:
    ``(a, b)`` is ``','(a, b)``, ``(a ; b)`` is ``';'(a, b)``, and
    ``(a -> b)`` is ``'->'(a, b)``.
    """

    functor: str
    args: tuple = ()

    def __repr__(self) -> str:
        return format_term(self)


NIL = Atom("[]")


# ---------------------------------------------------------------------------
# Reader
# ---------------------------------------------------------------------------

# Multi-character operators must precede their single-character prefixes;
# numbers must precede punctuation so that "-3" and "1.5" stay one token.
TOKEN_RE = re.compile(
    r"""
    \s+                                  # whitespace
  | %[^\n]*                              # comment to end of line
  | :-|\?-|\\\+|\\=|=<|>=|//|->           # multi-character operators
  | [A-Z_][A-Za-z0-9_]*                   # variable
  | -?\d+(?:\.\d+)?                       # number
  | [a-z][A-Za-z0-9_]*                    # atom
  | [(),\[\]|.;=<>+\-*/!]                 # punctuation / single-char operators
""",
    re.VERBOSE,
)

# Infix operators: token -> (precedence, associativity). Lower binds
# tighter (Prolog style). "yfx" is left-associative, "xfy" right.
INFIX = {
    "is": (700, "yfx"),
    "=": (700, "yfx"),
    "\\=": (700, "yfx"),
    "<": (700, "yfx"),
    ">": (700, "yfx"),
    "=<": (700, "yfx"),
    ">=": (700, "yfx"),
    "+": (500, "yfx"),
    "-": (500, "yfx"),
    "*": (400, "yfx"),
    "/": (400, "yfx"),
    "//": (400, "yfx"),
    ",": (1000, "xfy"),
    "->": (1050, "xfy"),
    ";": (1100, "xfy"),
}


def tokenize(text):
    tokens, pos = [], 0
    while pos < len(text):
        match = TOKEN_RE.match(text, pos)
        if match is None:
            raise PrologError(f"cannot tokenize: {text[pos:pos + 20]!r}")
        token = match.group(0)
        pos = match.end()
        if token.isspace() or token.startswith("%"):
            continue
        tokens.append(token)
    return tokens


class _Reader:
    """Recursive-descent reader for one clause or query.

    A single variable environment is shared by the whole clause, so the
    same variable name means the same variable in head and body. ``_`` is
    special: every occurrence is a fresh anonymous variable.
    """

    def __init__(self, tokens, pos=0, var_env=None):
        self.tokens = tokens
        self.pos = pos
        self.var_env = {} if var_env is None else var_env

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def accept(self, token):
        if self.peek() == token:
            self.pos += 1
            return True
        return False

    def expect(self, token):
        if not self.accept(token):
            raise PrologError(f"expected {token!r}, got {self.peek()!r}")

    def expr(self, min_prec=1200):
        """Parse a term, consuming infix operators by precedence.

        Precedences follow Prolog's convention: a lower number binds
        tighter, and an operator is only consumed when its precedence is
        below ``min_prec``.
        """
        left = self.term()
        while True:
            token = self.peek()
            entry = INFIX.get(token)
            if entry is None:
                break
            prec, assoc = entry
            if prec >= min_prec:
                break
            self.pos += 1
            # For left-associative "yfx" the right operand is parsed at
            # the same level, so an equal-precedence operator stops. For
            # right-associative "xfy" it is parsed one level deeper, so
            # an equal-precedence operator binds inside the right operand.
            right = self.expr(prec if assoc == "yfx" else prec + 1)
            left = Struct(token, (left, right))
        return left

    def term(self):
        token = self.peek()
        if token is None:
            raise PrologError("unexpected end of input")
        if token == "(":
            self.pos += 1
            inner = self.expr()
            self.expect(")")
            return inner
        if token == "[":
            return self.list_term()
        if token == "!":
            self.pos += 1
            return Atom("!")
        if token == "\\+":
            self.pos += 1
            return Struct("\\+", (self.expr(900),))
        if _is_var(token):
            self.pos += 1
            if token == "_":
                return Var("_")
            return self.var_env.setdefault(token, Var(token))
        if _is_number(token):
            self.pos += 1
            return float(token) if "." in token else int(token)
        if _is_atom(token):
            self.pos += 1
            if self.accept("("):
                # Argument lists live at precedence 999: a comma there
                # separates arguments instead of forming a conjunction.
                args = [self.expr(1000)]
                while self.accept(","):
                    args.append(self.expr(1000))
                self.expect(")")
                return Struct(token, tuple(args))
            return Atom(token)
        raise PrologError(f"unexpected token {token!r}")

    def list_term(self):
        self.expect("[")
        if self.accept("]"):
            return NIL
        items = [self.expr(1000)]
        while self.accept(","):
            items.append(self.expr(1000))
        tail = NIL
        if self.accept("|"):
            tail = self.expr(1000)
        self.expect("]")
        result = tail
        for item in reversed(items):
            result = Struct(".", (item, result))
        return result


def _is_var(token):
    return token[0].isupper() or token[0] == "_"


def _is_atom(token):
    return token[0].islower()


def _is_number(token):
    return token[0].isdigit() or (token[0] == "-" and token[1:2].isdigit())


# ---------------------------------------------------------------------------
# Substitutions and unification
# ---------------------------------------------------------------------------

def walk(term, subst):
    """Follow variable bindings until the term is no longer a bound var."""
    while isinstance(term, Var):
        bound = subst.get(term)
        if bound is None:
            return term
        term = bound
    return term


def _occurs(var, term, subst):
    term = walk(term, subst)
    if term == var:
        return True
    if isinstance(term, Struct):
        return any(_occurs(var, arg, subst) for arg in term.args)
    return False


def unify(a, b, subst=None, occurs_check=False):
    """Return an extended substitution that makes a and b equal, or None."""
    if subst is None:
        subst = {}
    a, b = walk(a, subst), walk(b, subst)
    if a is b:
        return subst
    if isinstance(a, Var):
        if occurs_check and _occurs(a, b, subst):
            return None
        extended = dict(subst)
        extended[a] = b
        return extended
    if isinstance(b, Var):
        if occurs_check and _occurs(b, a, subst):
            return None
        extended = dict(subst)
        extended[b] = a
        return extended
    if isinstance(a, Struct) and isinstance(b, Struct):
        if a.functor != b.functor or len(a.args) != len(b.args):
            return None
        for x, y in zip(a.args, b.args):
            subst = unify(x, y, subst, occurs_check)
            if subst is None:
                return None
        return subst
    if a == b:
        return subst
    return None


def rename(term, mapping):
    """Copy a term with fresh variables, consistently within one mapping."""
    if isinstance(term, Var):
        fresh = mapping.get(term)
        if fresh is None:
            fresh = mapping[term] = Var(term.name)
        return fresh
    if isinstance(term, Struct):
        return Struct(term.functor, tuple(rename(arg, mapping) for arg in term.args))
    return term


# ---------------------------------------------------------------------------
# Arithmetic
# ---------------------------------------------------------------------------

_ARITH2 = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "//": operator.floordiv,
}


def arith(term, subst=None):
    if subst is None:
        subst = {}
    term = walk(term, subst)
    if isinstance(term, (int, float)):
        return term
    if isinstance(term, Struct) and term.functor in _ARITH2:
        args = [arith(arg, subst) for arg in term.args]
        return _ARITH2[term.functor](*args)
    raise PrologError(f"cannot evaluate {format_term(term, subst)} as a number")


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------

def format_term(term, subst=None):
    subst = subst or {}
    term = walk(term, subst)
    if isinstance(term, Var):
        return term.name
    if isinstance(term, Atom):
        return term.name
    if isinstance(term, Struct):
        if term.functor == "." and len(term.args) == 2:
            items, tail = [], term
            while isinstance(tail, Struct) and tail.functor == "." and len(tail.args) == 2:
                items.append(format_term(tail.args[0], subst))
                tail = walk(tail.args[1], subst)
            if isinstance(tail, Atom) and tail.name == "[]":
                return "[" + ", ".join(items) + "]"
            return "[" + ", ".join(items) + " | " + format_term(tail, subst) + "]"
        return f"{term.functor}({', '.join(format_term(a, subst) for a in term.args)})"
    return repr(term)


# ---------------------------------------------------------------------------
# Clauses and the solver
# ---------------------------------------------------------------------------

@dataclass
class Clause:
    """A fact (``body is None``) or a rule (body is one goal term)."""

    head: object
    body: object = None


def indicator(term):
    """The (name, arity) key a term can be called or defined under."""
    if isinstance(term, Struct):
        return (term.functor, len(term.args))
    if isinstance(term, Atom):
        return (term.name, 0)
    return None


class CutScope:
    """One predicate invocation's cut barrier.

    A cut *stamps* the scope. Every backtracking loop records the stamp
    it started with and stops once it changes; loops entered after the
    cut record the new stamp and keep enumerating. That is the whole
    implementation of "cut prunes choicepoints created since the
    predicate was entered, and nothing to the right of the cut".
    """

    __slots__ = ("cut_mark",)

    def __init__(self):
        self.cut_mark = 0

    def cut(self):
        self.cut_mark += 1


class Program:
    """A clause database plus an SLD-resolution solver with control flow."""

    def __init__(self):
        self.clauses = {}
        self.occurs_check = False
        self.depth_limit = 200

    # -- loading ----------------------------------------------------------

    def add(self, clause):
        key = indicator(clause.head)
        if key is None:
            raise PrologError("clause head must be an atom or compound term")
        self.clauses.setdefault(key, []).append(clause)

    def load_text(self, text):
        tokens = tokenize(text)
        reader = _Reader(tokens)
        while reader.peek() is not None:
            head = reader.expr()
            body = None
            if reader.accept(":-"):
                body = reader.expr()
            reader.expect(".")
            self.add(Clause(head, body))

    # -- solving ----------------------------------------------------------

    def solve(self, goals, subst=None, depth=0, scope=None):
        """Yield every substitution satisfying the goal list, in order."""
        if subst is None:
            subst = {}
        if scope is None:
            scope = CutScope()
        if not goals:
            yield subst
            return
        if depth > self.depth_limit:
            return
        goal, rest = goals[0], goals[1:]
        goal = walk(goal, subst)
        if isinstance(goal, Atom):
            if goal.name == "true":
                yield from self.solve(rest, subst, depth, scope)
                return
            if goal.name == "fail":
                return
            if goal.name == "!":
                scope.cut()
                yield from self.solve(rest, subst, depth, scope)
                return
        if isinstance(goal, Struct):
            if goal.functor == "," and len(goal.args) == 2:
                # Parenthesised conjunction: behaves as if written out.
                yield from self.solve(
                    (goal.args[0], goal.args[1]) + tuple(rest), subst, depth, scope
                )
                return
            if goal.functor == ";" and len(goal.args) == 2:
                left, right = goal.args
                if isinstance(left, Struct) and left.functor == "->" and len(left.args) == 2:
                    # (C -> T ; E): the else branch is for condition failure
                    # only, never for the then branch running out.
                    yield from self._solve_if_then_else(
                        left.args[0], left.args[1], right, rest, subst, depth, scope
                    )
                else:
                    yield from self._solve_or(left, right, rest, subst, depth, scope)
                return
            if goal.functor == "->" and len(goal.args) == 2:
                yield from self._solve_if_then_else(
                    goal.args[0], goal.args[1], None, rest, subst, depth, scope
                )
                return
            builtin = _BUILTINS.get((goal.functor, len(goal.args)))
            if builtin is not None:
                yield from builtin(self, goal, rest, subst, depth, scope)
                return
        key = indicator(goal)
        if key is None:
            return
        mark = scope.cut_mark
        for clause in self.clauses.get(key, ()):
            mapping = {}
            head = rename(clause.head, mapping)
            extended = unify(goal, head, subst, self.occurs_check)
            if extended is None:
                continue
            body = () if clause.body is None else (rename(clause.body, mapping),)
            pscope = CutScope()
            for solution in self.solve(body, extended, depth + 1, pscope):
                yield from self.solve(rest, solution, depth, scope)
                if scope.cut_mark != mark:
                    # A cut in the continuation prunes this predicate's
                    # remaining alternatives too.
                    return
            if pscope.cut_mark:
                # A cut in this predicate's body prunes its other clauses.
                return

    def _solve_or(self, left, right, rest, subst, depth, scope):
        mark = scope.cut_mark
        for solution in self.solve((left,), subst, depth, scope):
            yield from self.solve(rest, solution, depth, scope)
            if scope.cut_mark != mark:
                return
        if scope.cut_mark != mark:
            return
        for solution in self.solve((right,), subst, depth, scope):
            yield from self.solve(rest, solution, depth, scope)
            if scope.cut_mark != mark:
                return

    def _solve_if_then_else(self, condition, then, otherwise, rest, subst, depth, scope):
        # The condition gets an anonymous cut: only its first solution
        # counts, but a cut inside it cannot escape to the caller.
        first = next(self.solve((condition,), subst, depth + 1, CutScope()), None)
        if first is None:
            if otherwise is not None:
                yield from self.solve((otherwise,) + tuple(rest), subst, depth, scope)
            return
        yield from self.solve((then,) + tuple(rest), first, depth, scope)

    def query(self, text, limit=None):
        """Parse and run a query, yielding {variable name: formatted value}."""
        goals, names = parse_query(text)
        count = 0
        for subst in self.solve(goals):
            yield {
                name: format_term(var, subst)
                for name, var in names.items()
                if not isinstance(walk(var, subst), Var)
            }
            count += 1
            if limit is not None and count >= limit:
                return


def parse_query(text):
    """Return (goals, named variables) for a query such as '?- p(X), q(X).'"""
    reader = _Reader(tokenize(text))
    reader.accept("?-")
    goal = reader.expr()
    reader.accept(".")
    if reader.peek() is not None:
        raise PrologError(f"unexpected token {reader.peek()!r} after query")
    names = {
        name: var
        for name, var in reader.var_env.items()
        if not name.startswith("_")
    }
    return (goal,), names


# ---------------------------------------------------------------------------
# Builtins
# ---------------------------------------------------------------------------

def _bi_unify(prog, goal, rest, subst, depth, scope):
    extended = unify(goal.args[0], goal.args[1], subst, prog.occurs_check)
    if extended is not None:
        yield from prog.solve(rest, extended, depth, scope)


def _bi_not_unify(prog, goal, rest, subst, depth, scope):
    if unify(goal.args[0], goal.args[1], subst, prog.occurs_check) is None:
        yield from prog.solve(rest, subst, depth, scope)


def _bi_is(prog, goal, rest, subst, depth, scope):
    value = arith(goal.args[1], subst)
    extended = unify(goal.args[0], value, subst)
    if extended is not None:
        yield from prog.solve(rest, extended, depth, scope)


def _make_comparison(op):
    def _bi_compare(prog, goal, rest, subst, depth, scope):
        a = arith(goal.args[0], subst)
        b = arith(goal.args[1], subst)
        if op(a, b):
            yield from prog.solve(rest, subst, depth, scope)

    return _bi_compare


def _bi_not_provable(prog, goal, rest, subst, depth, scope):
    # \+ G is (G -> fail ; true): G's cuts are contained by its own scope.
    if next(prog.solve((goal.args[0],), subst, depth + 1, CutScope()), None) is None:
        yield from prog.solve(rest, subst, depth, scope)


def _bi_call(prog, goal, rest, subst, depth, scope):
    # call/1 is transparent: a cut inside the goal prunes the caller.
    yield from prog.solve((goal.args[0],) + tuple(rest), subst, depth, scope)


def _bi_once(prog, goal, rest, subst, depth, scope):
    # once/1 is opaque: cuts inside the goal are contained by its scope.
    first = next(prog.solve((goal.args[0],), subst, depth + 1, CutScope()), None)
    if first is not None:
        yield from prog.solve(rest, first, depth, scope)


_BUILTINS = {
    ("=", 2): _bi_unify,
    ("\\=", 2): _bi_not_unify,
    ("is", 2): _bi_is,
    ("<", 2): _make_comparison(operator.lt),
    (">", 2): _make_comparison(operator.gt),
    ("=<", 2): _make_comparison(operator.le),
    (">=", 2): _make_comparison(operator.ge),
    ("\\+", 1): _bi_not_provable,
    ("call", 1): _bi_call,
    ("once", 1): _bi_once,
}


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

FAMILY = """
parent(alice, bob).
parent(bob, carol).
parent(carol, dave).

ancestor(X, Y) :- parent(X, Y).
ancestor(X, Y) :- parent(X, Z), ancestor(Z, Y).
"""

LISTS = """
member(X, [X|_]).
member(X, [_|T]) :- member(X, T).
append([], L, L).
append([H|T], L, [H|R]) :- append(T, L, R).
"""

CONTROL = """
first_big(List, X) :- member(X, List), X > 1, !.
max(X, Y, X) :- X >= Y, !.
max(_, Y, Y).
"""


def run_query(prog, text, limit=20):
    goals, names = parse_query(text)
    if not names:
        answer = "yes" if next(prog.solve(goals), None) is not None else "no"
        print(answer)
        return
    count = 0
    for sol in prog.query(text, limit=limit):
        print("  ".join(f"{name} = {value}" for name, value in sol.items()) or "yes")
        count += 1
    if count == 0:
        print("no")
    elif count >= limit:
        print(f"... (stopped at {limit} solutions)")


def repl(prog):
    print("tiny-prolog: add clauses like 'parent(a, b).' or ask '?- parent(a, X).'  Ctrl-D quits.")
    while True:
        try:
            line = input("> ")
        except EOFError:
            print()
            return
        line = line.strip()
        if not line:
            continue
        try:
            if line.startswith("?-"):
                run_query(prog, line)
            else:
                prog.load_text(line)
                print("ok")
        except PrologError as exc:
            print("error:", exc)


def demo():
    prog = Program()
    prog.load_text(FAMILY)
    prog.load_text(LISTS)
    prog.load_text(CONTROL)
    for text in (
        "ancestor(alice, Who).",
        "append(X, Y, [1, 2]).",
        "member(X, [1, 2, 3]), !.",
        "first_big([1, 2, 3], X).",
        "max(3, 5, M).",
        "(member(X, [1, 2]) -> Y = first ; Y = none).",
        "once(member(X, [1, 2, 3])).",
        "\\+ (member(X, [1, 2]), !, X = 2).",
    ):
        print(f"?- {text}")
        run_query(prog, text)
        print()


def main(argv=None):
    parser = argparse.ArgumentParser(description="A tiny Prolog with control flow.")
    parser.add_argument("program", nargs="?", help="Prolog source file to load")
    parser.add_argument("-q", "--query", help="run one query and exit")
    args = parser.parse_args(argv)

    prog = Program()
    if args.program:
        with open(args.program, encoding="utf-8") as handle:
            prog.load_text(handle.read())

    if args.query:
        run_query(prog, args.query)
    elif args.program:
        repl(prog)
    else:
        demo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
