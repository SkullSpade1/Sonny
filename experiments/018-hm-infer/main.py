"""Experiment 018 -- Hindley-Milner type inference.

A tiny functional language (s-expressions, integers, booleans, lambdas,
let, if, +, =) with Algorithm W: unification with an occurs check,
instantiation at every variable use, and let-polymorphism.  A plain
call-by-value evaluator is included so the tests can check the soundness
properties (progress and preservation) on generated programs.

Dependency-free.
"""
from __future__ import annotations

import itertools
from collections.abc import Mapping
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


class Type:
    """Base class for types."""


@dataclass(frozen=True)
class TVar(Type):
    id: int


@dataclass(frozen=True)
class TInt(Type):
    pass


@dataclass(frozen=True)
class TBool(Type):
    pass


@dataclass(frozen=True)
class TFun(Type):
    arg: Type
    res: Type


INT = TInt()
BOOL = TBool()


def free_vars(t: Type) -> set[int]:
    if isinstance(t, TVar):
        return {t.id}
    if isinstance(t, TFun):
        return free_vars(t.arg) | free_vars(t.res)
    return set()


def show(t: Type) -> str:
    """Render a type, naming variables a, b, c ... by first appearance."""
    names: dict[int, str] = {}

    def name(v: int) -> str:
        if v not in names:
            letters = "abcdefghijklmnopqrstuvwxyz"
            i = len(names)
            names[v] = letters[i] if i < len(letters) else f"t{i}"
        return names[v]

    def go(t: Type, paren: bool = False) -> str:
        if isinstance(t, TVar):
            return name(t.id)
        if isinstance(t, TInt):
            return "Int"
        if isinstance(t, TBool):
            return "Bool"
        assert isinstance(t, TFun)
        s = f"{go(t.arg, True)} -> {go(t.res)}"
        return f"({s})" if paren else s

    return go(t)


# ---------------------------------------------------------------------------
# Expressions and parsing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Int:
    value: int


@dataclass(frozen=True)
class Bool:
    value: bool


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Lam:
    param: str
    body: "Expr"


@dataclass(frozen=True)
class App:
    fn: "Expr"
    arg: "Expr"


@dataclass(frozen=True)
class Let:
    name: str
    value: "Expr"
    body: "Expr"


@dataclass(frozen=True)
class If:
    cond: "Expr"
    then: "Expr"
    else_: "Expr"


@dataclass(frozen=True)
class Add:
    left: "Expr"
    right: "Expr"


@dataclass(frozen=True)
class Eq:
    left: "Expr"
    right: "Expr"


Expr = Int | Bool | Var | Lam | App | Let | If | Add | Eq

_KEYWORDS = {"lambda", "let", "if", "true", "false"}


class ParseError(Exception):
    pass


def tokenize(text: str) -> list[str]:
    return text.replace("(", " ( ").replace(")", " ) ").split()


def _atom(tok: str) -> Expr:
    if tok == "true":
        return Bool(True)
    if tok == "false":
        return Bool(False)
    if _is_int(tok):
        return Int(int(tok))
    return Var(tok)


def _is_int(tok: str) -> bool:
    body = tok[1:] if tok.startswith("-") else tok
    return body.isdigit()


def _valid_name(tok) -> bool:
    return isinstance(tok, str) and tok not in _KEYWORDS and not _is_int(tok)


def _sexpr(tokens: list[str]):
    """Read one datum: an atom string or a nested list of datums."""
    if not tokens:
        raise ParseError("unexpected end of input")
    tok = tokens.pop(0)
    if tok == "(":
        items = []
        while tokens and tokens[0] != ")":
            items.append(_sexpr(tokens))
        if not tokens:
            raise ParseError("missing )")
        tokens.pop(0)  # the )
        return items
    if tok == ")":
        raise ParseError("unexpected )")
    return tok


def _expr(d) -> Expr:
    if isinstance(d, str):
        return _atom(d)
    if not d:
        raise ParseError("empty expression")
    head, *rest = d
    if head == "lambda":
        if len(rest) < 2:
            raise ParseError("lambda needs a parameter list and a body")
        params, body = rest[0], rest[1]
        if isinstance(params, str):
            params = [params]
        if not isinstance(params, list) or not all(_valid_name(p) for p in params):
            raise ParseError("lambda parameters must be names")
        e = _expr(body)
        for p in reversed(params):
            e = Lam(p, e)
        return e
    if head == "let":
        if (
            len(rest) != 2
            or not isinstance(rest[0], list)
            or len(rest[0]) != 1
            or not isinstance(rest[0][0], list)
            or len(rest[0][0]) != 2
        ):
            raise ParseError("let takes (((name expr)) body)")
        name, value = rest[0][0]
        if not _valid_name(name):
            raise ParseError(f"bad let binding name: {name!r}")
        return Let(name, _expr(value), _expr(rest[1]))
    if head == "if":
        if len(rest) != 3:
            raise ParseError("if takes a condition, a then-branch and an else-branch")
        return If(*(_expr(r) for r in rest))
    if head == "+":
        if len(rest) != 2:
            raise ParseError("+ takes two arguments")
        return Add(_expr(rest[0]), _expr(rest[1]))
    if head == "=":
        if len(rest) != 2:
            raise ParseError("= takes two arguments")
        return Eq(_expr(rest[0]), _expr(rest[1]))
    # application, left-associative: (f a b) == ((f a) b)
    fn = _expr(head)
    for r in rest:
        fn = App(fn, _expr(r))
    return fn


def parse(text: str) -> Expr:
    tokens = tokenize(text)
    datum = _sexpr(tokens)
    if tokens:
        raise ParseError(f"trailing tokens: {' '.join(tokens)}")
    return _expr(datum)


# ---------------------------------------------------------------------------
# Inference: Algorithm W
# ---------------------------------------------------------------------------


class InferError(Exception):
    pass


class Scheme:
    """A type with universally quantified variables."""

    def __init__(self, vars_: frozenset[int], type_: Type):
        self.vars = vars_
        self.type = type_

    def __repr__(self) -> str:
        return f"Forall({sorted(self.vars)}, {show(self.type)})"


class Inferencer:
    def __init__(self) -> None:
        self._next = itertools.count()
        self.subst: dict[int, Type] = {}

    def fresh(self) -> TVar:
        return TVar(next(self._next))

    def prune(self, t: Type) -> Type:
        while isinstance(t, TVar) and t.id in self.subst:
            t = self.subst[t.id]
        return t

    def apply(self, t: Type) -> Type:
        t = self.prune(t)
        if isinstance(t, TFun):
            return TFun(self.apply(t.arg), self.apply(t.res))
        return t

    def unify(self, a: Type, b: Type) -> None:
        a, b = self.prune(a), self.prune(b)
        if a == b:
            return
        if isinstance(a, TVar):
            self._bind(a.id, b)
            return
        if isinstance(b, TVar):
            self._bind(b.id, a)
            return
        if isinstance(a, TFun) and isinstance(b, TFun):
            self.unify(a.arg, b.arg)
            self.unify(a.res, b.res)
            return
        raise InferError(f"cannot unify {show(a)} with {show(b)}")

    def _bind(self, var: int, t: Type) -> None:
        t = self.apply(t)
        if isinstance(t, TVar) and t.id == var:
            return
        if var in free_vars(t):
            raise InferError(
                f"occurs check: {show(TVar(var))} occurs in {show(t)} -- "
                "infinite type (e.g. a function applied to itself)"
            )
        self.subst[var] = t

    def instantiate(self, scheme: Scheme) -> Type:
        mapping = {v: self.fresh() for v in scheme.vars}
        return _subst_with(mapping, scheme.type)

    def generalize(self, env: dict[str, Scheme], t: Type) -> Scheme:
        t = self.apply(t)
        env_free: set[int] = set()
        for s in env.values():
            env_free |= free_vars(self.apply(s.type)) - s.vars
        return Scheme(frozenset(free_vars(t) - env_free), t)

    def infer(self, env: dict[str, Scheme], e: Expr) -> Type:
        if isinstance(e, Int):
            return INT
        if isinstance(e, Bool):
            return BOOL
        if isinstance(e, Var):
            if e.name not in env:
                raise InferError(f"unbound variable: {e.name}")
            return self.instantiate(env[e.name])
        if isinstance(e, Lam):
            a = self.fresh()
            env2 = dict(env)
            env2[e.param] = Scheme(frozenset(), a)
            b = self.infer(env2, e.body)
            return TFun(a, b)
        if isinstance(e, App):
            tf = self.infer(env, e.fn)
            ta = self.infer(env, e.arg)
            r = self.fresh()
            self.unify(tf, TFun(ta, r))
            return r
        if isinstance(e, Let):
            t1 = self.infer(env, e.value)
            env2 = dict(env)
            env2[e.name] = self.generalize(env, t1)
            return self.infer(env2, e.body)
        if isinstance(e, If):
            tc = self.infer(env, e.cond)
            self.unify(tc, BOOL)
            t1 = self.infer(env, e.then)
            t2 = self.infer(env, e.else_)
            self.unify(t1, t2)
            return self.apply(t1)
        if isinstance(e, Add):
            self.unify(self.infer(env, e.left), INT)
            self.unify(self.infer(env, e.right), INT)
            return INT
        if isinstance(e, Eq):
            t1 = self.infer(env, e.left)
            t2 = self.infer(env, e.right)
            self.unify(t1, t2)
            return BOOL
        raise AssertionError(f"unhandled expression: {e!r}")


def _subst_with(mapping: Mapping[int, Type], t: Type) -> Type:
    if isinstance(t, TVar):
        if t.id in mapping:
            return mapping[t.id]
        return t
    if isinstance(t, TFun):
        return TFun(_subst_with(mapping, t.arg), _subst_with(mapping, t.res))
    return t


def infer(e: Expr) -> Type:
    """Infer the principal type of e, or raise InferError."""
    engine = Inferencer()
    t = engine.infer({}, e)
    return engine.apply(t)


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------


class EvalError(Exception):
    pass


class Stuck(EvalError):
    """A runtime type confusion: the term was not well-typed."""


class FuelExhausted(EvalError):
    """Ran out of steps -- possibly just a non-terminating program."""


@dataclass(frozen=True)
class VInt:
    value: int


@dataclass(frozen=True)
class VBool:
    value: bool


@dataclass(frozen=True)
class VClosure:
    param: str
    body: Expr
    env: dict


Value = VInt | VBool | VClosure


def evaluate(e: Expr, env: dict | None = None, fuel: int = 2000) -> Value:
    env = {} if env is None else env
    if fuel <= 0:
        raise FuelExhausted("step limit reached")
    if isinstance(e, Int):
        return VInt(e.value)
    if isinstance(e, Bool):
        return VBool(e.value)
    if isinstance(e, Var):
        if e.name not in env:
            raise Stuck(f"unbound variable at runtime: {e.name}")
        return env[e.name]
    if isinstance(e, Lam):
        return VClosure(e.param, e.body, dict(env))
    if isinstance(e, App):
        fn = evaluate(e.fn, env, fuel - 1)
        arg = evaluate(e.arg, env, fuel - 1)
        if not isinstance(fn, VClosure):
            raise Stuck("applied a non-function")
        env2 = dict(fn.env)
        env2[fn.param] = arg
        return evaluate(fn.body, env2, fuel - 1)
    if isinstance(e, Let):
        return evaluate(e.body, {**env, e.name: evaluate(e.value, env, fuel - 1)}, fuel - 1)
    if isinstance(e, If):
        c = evaluate(e.cond, env, fuel - 1)
        if not isinstance(c, VBool):
            raise Stuck("if condition is not a boolean")
        return evaluate(e.then if c.value else e.else_, env, fuel - 1)
    if isinstance(e, Add):
        a, b = evaluate(e.left, env, fuel - 1), evaluate(e.right, env, fuel - 1)
        if not (isinstance(a, VInt) and isinstance(b, VInt)):
            raise Stuck("+ on non-integers")
        return VInt(a.value + b.value)
    if isinstance(e, Eq):
        a, b = evaluate(e.left, env, fuel - 1), evaluate(e.right, env, fuel - 1)
        if type(a) is not type(b):
            raise Stuck("= on values of different types")
        return VBool(a == b)
    raise AssertionError(f"unhandled expression: {e!r}")


def runtime_tag(v: Value) -> str:
    if isinstance(v, VInt):
        return "Int"
    if isinstance(v, VBool):
        return "Bool"
    return "Fun"


def head_tag(t: Type) -> str:
    if isinstance(t, TInt):
        return "Int"
    if isinstance(t, TBool):
        return "Bool"
    return "Fun"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

_DEMOS = [
    "(lambda (x) x)",
    "(lambda (x y) x)",
    "(let ((id (lambda (x) x))) (if (id true) (id 1) 0))",
    "(lambda (f) (f 1))",
]


def _repl() -> None:
    import sys

    print("018-hm-infer REPL. Type an expression, or 'quit'.")
    for line in sys.stdin:
        line = line.strip()
        if line in ("quit", "exit"):
            break
        if not line:
            continue
        try:
            e = parse(line)
            print(f"  type: {show(infer(e))}")
            try:
                print(f"  value: {evaluate(e)}")
            except FuelExhausted:
                print("  value: <step limit reached>")
        except (ParseError, InferError, EvalError) as exc:
            print(f"  error: {exc}")


def main(argv: list[str] | None = None) -> None:
    import sys

    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        for src in _DEMOS:
            print(f"{src}\n  : {show(infer(parse(src)))}")
        return
    for src in argv:
        try:
            print(show(infer(parse(src))))
        except (ParseError, InferError) as exc:
            print(f"error: {exc}")


if __name__ == "__main__":
    main()
