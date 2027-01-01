"""060 -- abstract interpretation (copied verbatim from experiments/060-absint/main.py).

One small imperative language, two semantics:

- ``concrete_run``: executes a program on a given initial environment over
  the control-flow graph, recording the state before every statement it
  visits;
- ``AbstractMachine``: a fixpoint over the same graph in the interval
  domain (every variable over-approximated by ``[lo, hi]``), with widening
  at loop heads so ascending chains terminate.

The contract between the two is *containment*, checked by the tests:

- every concrete state at a visited node lies inside that node's abstract
  state (and a visited node is never abstractly unreachable);
- an assert the analysis proves can never fail;
- a division the analysis does not flag can never divide by zero.

Boolean operators (``&&``, ``||``) evaluate both operands in both
semantics -- no short-circuit -- so the alarms line up exactly.

Statements compare by identity: the CFG keys nodes on them, and two
textually identical statements are still two different program points.
"""

import random
import re

VARS = ("x", "y", "z")

# ---------------------------------------------------------------------------
# syntax
# ---------------------------------------------------------------------------


class Expr:
    pass


class Num(Expr):
    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return isinstance(other, Num) and other.value == self.value

    def __hash__(self):
        return hash(("num", self.value))

    def __repr__(self):
        return repr(self.value)


class Var(Expr):
    def __init__(self, name):
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Var) and other.name == self.name

    def __hash__(self):
        return hash(("var", self.name))

    def __repr__(self):
        return self.name


class Bin(Expr):
    def __init__(self, op, left, right):
        self.op, self.left, self.right = op, left, right

    def __eq__(self, other):
        return (isinstance(other, Bin) and other.op == self.op
                and other.left == self.left and other.right == self.right)

    def __hash__(self):
        return hash(("bin", self.op, self.left, self.right))

    def __repr__(self):
        return "({} {} {})".format(self.left, self.op, self.right)


class Stmt:
    """Statements compare by identity: the CFG keys nodes on them."""


class Assign(Stmt):
    def __init__(self, name, expr):
        self.name, self.expr = name, expr


class Assert(Stmt):
    def __init__(self, cond):
        self.cond = cond


class If(Stmt):
    def __init__(self, cond, then_body, else_body):
        self.cond, self.then_body, self.else_body = cond, then_body, else_body


class While(Stmt):
    def __init__(self, cond, body):
        self.cond, self.body = cond, body


class Unknown(Stmt):
    """Nondeterministic input: the concrete run keeps the given value, the
    abstract one sets the variable to TOP."""

    def __init__(self, name):
        self.name = name


class Skip(Stmt):
    pass


_TOKEN_RE = re.compile(
    r"\s*(\d+|[A-Za-z_][A-Za-z_0-9]*|==|!=|<=|>=|&&|\|\||[-+*/<>(){};=!])"
)

_CMP = ("<", "<=", ">", ">=", "==", "!=")


def tokenize(text):
    tokens = []
    pos = 0
    while pos < len(text):
        match = _TOKEN_RE.match(text, pos)
        if match is None:
            if text[pos:].strip() == "":
                break
            raise SyntaxError("bad character {!r} at offset {}".format(text[pos], pos))
        tokens.append(match.group(1))
        pos = match.end()
    return tokens


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def take(self, expected=None):
        token = self.peek()
        if expected is not None and token != expected:
            raise SyntaxError("expected {!r}, got {!r}".format(expected, token))
        self.pos += 1
        return token

    def program(self):
        stmts = []
        while self.peek() is not None:
            stmts.append(self.stmt())
        return stmts

    def block(self):
        self.take("{")
        stmts = []
        while self.peek() != "}":
            stmts.append(self.stmt())
        self.take("}")
        return stmts

    def stmt(self):
        token = self.peek()
        if token == "if":
            self.take()
            self.take("(")
            cond = self.expr()
            self.take(")")
            then_body = self.block()
            else_body = []
            if self.peek() == "else":
                self.take()
                else_body = self.block()
            return If(cond, then_body, else_body)
        if token == "while":
            self.take()
            self.take("(")
            cond = self.expr()
            self.take(")")
            return While(cond, self.block())
        if token == "assert":
            self.take()
            self.take("(")
            cond = self.expr()
            self.take(")")
            self.take(";")
            return Assert(cond)
        if token == "skip":
            self.take()
            self.take(";")
            return Skip()
        if token == "unknown":
            self.take()
            self.take("(")
            name = self.take()
            self.take(")")
            self.take(";")
            return Unknown(name)
        name = self.take()
        self.take("=")
        value = self.expr()
        self.take(";")
        return Assign(name, value)

    def expr(self):
        return self.or_expr()

    def or_expr(self):
        left = self.and_expr()
        while self.peek() == "||":
            self.take()
            left = Bin("||", left, self.and_expr())
        return left

    def and_expr(self):
        left = self.cmp_expr()
        while self.peek() == "&&":
            self.take()
            left = Bin("&&", left, self.cmp_expr())
        return left

    def cmp_expr(self):
        left = self.add_expr()
        if self.peek() in _CMP:
            op = self.take()
            left = Bin(op, left, self.add_expr())
        return left

    def add_expr(self):
        left = self.mul_expr()
        while self.peek() in ("+", "-"):
            op = self.take()
            left = Bin(op, left, self.mul_expr())
        return left

    def mul_expr(self):
        left = self.unary()
        while self.peek() in ("*", "/"):
            op = self.take()
            left = Bin(op, left, self.unary())
        return left

    def unary(self):
        if self.peek() == "!":
            self.take()
            return Bin("==", self.unary(), Num(0))
        if self.peek() == "-":
            self.take()
            return Bin("-", Num(0), self.unary())
        return self.atom()

    def atom(self):
        token = self.take()
        if token == "(":
            inner = self.expr()
            self.take(")")
            return inner
        if token is not None and token.isdigit():
            return Num(int(token))
        return Var(token)


def parse(text):
    return Parser(tokenize(text)).program()


def vars_of(program):
    names = set()

    def walk_expr(expr):
        if isinstance(expr, Var):
            names.add(expr.name)
        elif isinstance(expr, Bin):
            walk_expr(expr.left)
            walk_expr(expr.right)

    def walk(stmts):
        for stmt in stmts:
            if isinstance(stmt, Assign):
                names.add(stmt.name)
                walk_expr(stmt.expr)
            elif isinstance(stmt, Assert):
                walk_expr(stmt.cond)
            elif isinstance(stmt, Unknown):
                names.add(stmt.name)
            elif isinstance(stmt, If):
                walk_expr(stmt.cond)
                walk(stmt.then_body)
                walk(stmt.else_body)
            elif isinstance(stmt, While):
                walk_expr(stmt.cond)
                walk(stmt.body)

    walk(program)
    return names


# ---------------------------------------------------------------------------
# the interval domain
# ---------------------------------------------------------------------------

NEG_INF = float("-inf")
POS_INF = float("inf")


class Iv:
    """An integer interval; ``None`` bounds stand for -inf / +inf."""

    __slots__ = ("lo", "hi")

    def __init__(self, lo, hi):
        self.lo, self.hi = lo, hi

    def __eq__(self, other):
        return isinstance(other, Iv) and (self.lo, self.hi) == (other.lo, other.hi)

    def __hash__(self):
        return hash((self.lo, self.hi))

    def __repr__(self):
        return "[{}, {}]".format("-inf" if self.lo is None else self.lo,
                                "+inf" if self.hi is None else self.hi)

    def contains(self, value):
        return ((self.lo is None or value >= self.lo)
                and (self.hi is None or value <= self.hi))

    def is_empty(self):
        return self.lo is not None and self.hi is not None and self.lo > self.hi


TOP = Iv(None, None)


def join(a, b):
    if a.lo is None or b.lo is None:
        lo = None
    else:
        lo = min(a.lo, b.lo)
    if a.hi is None or b.hi is None:
        hi = None
    else:
        hi = max(a.hi, b.hi)
    return Iv(lo, hi)


def widen(a, b):
    """a ▽ b: a bound that moved jumps straight to infinity."""
    if b.lo is None or (a.lo is not None and b.lo < a.lo):
        lo = None
    else:
        lo = a.lo
    if b.hi is None or (a.hi is not None and b.hi > a.hi):
        hi = None
    else:
        hi = a.hi
    return Iv(lo, hi)


def subset(a, b):
    """Every value of a lies in b."""
    if b.lo is not None and (a.lo is None or a.lo < b.lo):
        return False
    if b.hi is not None and (a.hi is None or a.hi > b.hi):
        return False
    return True


def add(a, b):
    lo = None if a.lo is None or b.lo is None else a.lo + b.lo
    hi = None if a.hi is None or b.hi is None else a.hi + b.hi
    return Iv(lo, hi)


def neg(a):
    return Iv(None if a.hi is None else -a.hi, None if a.lo is None else -a.lo)


def sub(a, b):
    return add(a, neg(b))


def _ext(value, lower):
    """A bound as an extended real: float infinities for ``None``."""
    if value is not None:
        return value
    return NEG_INF if lower else POS_INF


def _mul_bound(x, y):
    # 0 * inf is taken as 0: the interval-arithmetic convention
    if x == 0 or y == 0:
        return 0
    return x * y


def _from_lo(value):
    if value == NEG_INF or value == POS_INF:
        return None
    return int(value)


def _from_hi(value):
    if value == POS_INF or value == NEG_INF:
        return None
    return int(value)


def mul(a, b):
    xs = (_ext(a.lo, True), _ext(a.hi, False))
    ys = (_ext(b.lo, True), _ext(b.hi, False))
    products = [_mul_bound(x, y) for x in xs for y in ys]
    return Iv(_from_lo(min(products)), _from_hi(max(products)))


def div(a, b):
    if b.contains(0):
        return TOP
    xs = (_ext(a.lo, True), _ext(a.hi, False))
    ys = (_ext(b.lo, True), _ext(b.hi, False))
    quotients = []
    for x in xs:
        for y in ys:
            if isinstance(x, float) or isinstance(y, float):
                q = x / y
                if q != q:  # inf / inf: the corner is indeterminate
                    return TOP
                quotients.append(q)
            else:
                quotients.append(x // y)
    return Iv(_from_lo(min(quotients)), _from_hi(max(quotients)))


def lt(a, b):
    if a.hi is not None and b.lo is not None and a.hi < b.lo:
        return Iv(1, 1)
    if a.lo is not None and b.hi is not None and a.lo >= b.hi:
        return Iv(0, 0)
    return Iv(0, 1)


def le(a, b):
    if a.hi is not None and b.lo is not None and a.hi <= b.lo:
        return Iv(1, 1)
    if a.lo is not None and b.hi is not None and a.lo > b.hi:
        return Iv(0, 0)
    return Iv(0, 1)


def gt(a, b):
    return lt(b, a)


def ge(a, b):
    return le(b, a)


def eq(a, b):
    if (a.lo is not None and a.lo == a.hi
            and b.lo is not None and b.lo == b.hi and a.lo == b.lo):
        return Iv(1, 1)
    if a.hi is not None and b.lo is not None and a.hi < b.lo:
        return Iv(0, 0)
    if b.hi is not None and a.lo is not None and b.hi < a.lo:
        return Iv(0, 0)
    return Iv(0, 1)


def ne(a, b):
    value = eq(a, b)
    return Iv(1 - value.hi, 1 - value.lo)


def and_iv(a, b):
    if definitely_false(a) or definitely_false(b):
        return Iv(0, 0)
    if definitely_true(a) and definitely_true(b):
        return Iv(1, 1)
    return Iv(0, 1)


def or_iv(a, b):
    if definitely_true(a) or definitely_true(b):
        return Iv(1, 1)
    if definitely_false(a) and definitely_false(b):
        return Iv(0, 0)
    return Iv(0, 1)


def definitely_true(iv):
    return iv.lo is not None and iv.lo >= 1


def definitely_false(iv):
    return iv.lo == 0 and iv.hi == 0


# ---------------------------------------------------------------------------
# control-flow graph
# ---------------------------------------------------------------------------


class CFG:
    def __init__(self):
        self.nodes = []
        self.succ = {}
        self.pred = {}
        self.stmt_of = {}
        self.branch = {}      # if node -> (then_entry, else_entry)
        self.loop_body = {}   # while node -> body entry
        self.loop_heads = set()
        self.entry = None
        self.exit = None


def build_cfg(program):
    cfg = CFG()
    counter = [0]

    def fresh(kind):
        node = (kind, counter[0])
        counter[0] += 1
        cfg.nodes.append(node)
        cfg.succ[node] = []
        cfg.pred[node] = []
        return node

    def link(src, dst):
        if dst not in cfg.succ[src]:
            cfg.succ[src].append(dst)
            cfg.pred[dst].append(src)

    cfg.entry = fresh("entry")
    cfg.exit = fresh("exit")

    def build_list(stmts):
        if not stmts:
            node = fresh("skip")
            cfg.stmt_of[node] = Skip()
            return node, [node]
        first = None
        exits = None
        for stmt in stmts:
            entry, outs = build_stmt(stmt)
            if first is None:
                first = entry
            else:
                for prev in exits:
                    link(prev, entry)
            exits = outs
        return first, exits

    def build_stmt(stmt):
        if isinstance(stmt, If):
            node = fresh("if")
            cfg.stmt_of[node] = stmt
            then_entry, then_exits = build_list(stmt.then_body)
            link(node, then_entry)
            merge = fresh("join")
            for out in then_exits:
                link(out, merge)
            if stmt.else_body:
                else_entry, else_exits = build_list(stmt.else_body)
                link(node, else_entry)
                for out in else_exits:
                    link(out, merge)
                cfg.branch[node] = (then_entry, else_entry)
            else:
                link(node, merge)
                cfg.branch[node] = (then_entry, merge)
            return node, [merge]
        if isinstance(stmt, While):
            node = fresh("while")
            cfg.stmt_of[node] = stmt
            cfg.loop_heads.add(node)
            body_entry, body_exits = build_list(stmt.body)
            link(node, body_entry)
            for out in body_exits:
                link(out, node)
            cfg.loop_body[node] = body_entry
            return node, [node]
        node = fresh("stmt")
        cfg.stmt_of[node] = stmt
        return node, [node]

    first, exits = build_list(program)
    link(cfg.entry, first)
    for out in exits:
        link(out, cfg.exit)
    return cfg


# ---------------------------------------------------------------------------
# concrete semantics
# ---------------------------------------------------------------------------


class DivZero(Exception):
    pass


def ceval(expr, env):
    if isinstance(expr, Num):
        return expr.value
    if isinstance(expr, Var):
        return env[expr.name]
    left = ceval(expr.left, env)
    right = ceval(expr.right, env)
    op = expr.op
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        if right == 0:
            raise DivZero()
        return left // right
    if op == "<":
        return int(left < right)
    if op == "<=":
        return int(left <= right)
    if op == ">":
        return int(left > right)
    if op == ">=":
        return int(left >= right)
    if op == "==":
        return int(left == right)
    if op == "!=":
        return int(left != right)
    if op == "&&":
        return int(bool(left) and bool(right))
    if op == "||":
        return int(bool(left) or bool(right))
    raise ValueError("unknown operator {!r}".format(op))


class ConcreteRun:
    def __init__(self):
        self.visited = []   # (node, env snapshot)
        self.outcome = "exit"  # exit | assert | div0 | timeout
        self.at = None
        self.steps = 0
        self.env = None


def concrete_run(cfg, env, max_steps=2000, rng=None):
    """Execute ``cfg`` from ``env``.

    With an ``rng``, an ``unknown(x)`` statement draws a fresh value for x
    (a nondeterministic input); without one it keeps the current value.
    """
    env = dict(env)
    run = ConcreteRun()
    node = cfg.entry
    while node is not cfg.exit:
        run.steps += 1
        if run.steps > max_steps:
            run.outcome = "timeout"
            run.at = node
            break
        run.visited.append((node, dict(env)))
        stmt = cfg.stmt_of.get(node)
        try:
            if node is cfg.entry:
                node = cfg.succ[node][0]
            elif isinstance(stmt, Assign):
                env[stmt.name] = ceval(stmt.expr, env)
                node = cfg.succ[node][0]
            elif isinstance(stmt, Assert):
                if not ceval(stmt.cond, env):
                    run.outcome = "assert"
                    run.at = node
                    break
                node = cfg.succ[node][0]
            elif isinstance(stmt, Unknown):
                if rng is not None:
                    env[stmt.name] = rng.randint(-5, 5)
                node = cfg.succ[node][0]
            elif isinstance(stmt, If):
                then_entry, else_entry = cfg.branch[node]
                node = then_entry if ceval(stmt.cond, env) else else_entry
            elif isinstance(stmt, While):
                body = cfg.loop_body[node]
                if ceval(stmt.cond, env):
                    node = body
                else:
                    node = next(s for s in cfg.succ[node] if s is not body)
            else:  # Skip
                node = cfg.succ[node][0]
        except DivZero:
            run.outcome = "div0"
            run.at = node
            break
    run.env = env
    return run


# ---------------------------------------------------------------------------
# abstract semantics
# ---------------------------------------------------------------------------


class StepLimit(Exception):
    pass


class Step:
    """One abstract step: successor states, raised alarms, assert value."""

    __slots__ = ("succs", "alarms", "assert_value")

    def __init__(self, succs, alarms, assert_value=None):
        self.succs = succs
        self.alarms = alarms
        self.assert_value = assert_value


class AnalysisResult:
    def __init__(self, state_in, alarms, assert_status, widen_count, steps):
        self.state_in = state_in
        self.alarms = alarms
        self.assert_status = assert_status
        self.widen_count = widen_count
        self.steps = steps


def join_state(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return {name: join(a[name], b[name]) for name in a}


def widen_state(a, b):
    return {name: widen(a[name], b[name]) for name in a}


def state_subset(a, b):
    return all(name in b and subset(a[name], b[name]) for name in a)


class AbstractMachine:
    def __init__(self, program, widen_after=2, max_steps=10000):
        self.cfg = build_cfg(program)
        self.vars = sorted(vars_of(program))
        self.widen_after = widen_after
        self.max_steps = max_steps

    def init_state(self):
        # Variables are arbitrary inputs at entry; `unknown(x)` re-injects
        # nondeterminism mid-program.
        return {name: TOP for name in self.vars}

    # -- expression evaluation -------------------------------------------

    def eval_expr(self, expr, state, alarms):
        if isinstance(expr, Num):
            return Iv(expr.value, expr.value)
        if isinstance(expr, Var):
            return state[expr.name]
        left = self.eval_expr(expr.left, state, alarms)
        right = self.eval_expr(expr.right, state, alarms)
        op = expr.op
        if op == "+":
            return add(left, right)
        if op == "-":
            return sub(left, right)
        if op == "*":
            return mul(left, right)
        if op == "/":
            if right.contains(0):
                alarms.add("div0")
                return TOP
            return div(left, right)
        if op == "<":
            return lt(left, right)
        if op == "<=":
            return le(left, right)
        if op == ">":
            return gt(left, right)
        if op == ">=":
            return ge(left, right)
        if op == "==":
            return eq(left, right)
        if op == "!=":
            return ne(left, right)
        if op == "&&":
            return and_iv(left, right)
        if op == "||":
            return or_iv(left, right)
        raise ValueError("unknown operator {!r}".format(op))

    # -- branch refinement -----------------------------------------------

    def refine(self, cond, state, truth):
        """Narrow ``state`` assuming ``cond`` evaluates to ``truth``.

        Returns ``None`` when the assumption is impossible.
        """
        if isinstance(cond, Bin) and cond.op in ("&&", "||"):
            if cond.op == "&&" and truth:
                narrowed = self.refine(cond.left, state, True)
                if narrowed is None:
                    return None
                return self.refine(cond.right, narrowed, True)
            if cond.op == "||" and not truth:
                narrowed = self.refine(cond.left, state, False)
                if narrowed is None:
                    return None
                return self.refine(cond.right, narrowed, False)
            return state
        if isinstance(cond, Bin) and cond.op in _CMP:
            return self.refine_cmp(cond.op, cond.left, cond.right, state, truth)
        return state

    def refine_cmp(self, op, left, right, state, truth):
        a = self.eval_expr(left, state, set())
        b = self.eval_expr(right, state, set())
        if isinstance(left, Var) and b.lo is not None and b.lo == b.hi:
            return self.restrict(left.name, op, b.lo, state, truth)
        if isinstance(right, Var) and a.lo is not None and a.lo == a.hi:
            flipped = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}
            return self.restrict(right.name, flipped[op], a.lo, state, truth)
        return state

    def restrict(self, name, op, k, state, truth):
        if op == "<":
            bound = Iv(None, k - 1) if truth else Iv(k, None)
        elif op == "<=":
            bound = Iv(None, k) if truth else Iv(k + 1, None)
        elif op == ">":
            bound = Iv(k + 1, None) if truth else Iv(None, k)
        elif op == ">=":
            bound = Iv(k, None) if truth else Iv(None, k - 1)
        elif op == "==":
            if not truth:
                return state
            bound = Iv(k, k)
        elif op == "!=":
            if truth:
                return state
            bound = Iv(k, k)
        else:
            return state
        current = state[name]
        lo = bound.lo if current.lo is None else (
            current.lo if bound.lo is None else max(current.lo, bound.lo))
        hi = bound.hi if current.hi is None else (
            current.hi if bound.hi is None else min(current.hi, bound.hi))
        narrowed = Iv(lo, hi)
        if narrowed.is_empty():
            return None
        out = dict(state)
        out[name] = narrowed
        return out

    # -- one step --------------------------------------------------------

    def transfer(self, node, state):
        cfg = self.cfg
        alarms = set()
        stmt = cfg.stmt_of.get(node)
        if node is cfg.entry:
            return Step({s: dict(state) for s in cfg.succ[node]}, alarms)
        if node is cfg.exit:
            return Step({}, alarms)
        if isinstance(stmt, Assign):
            out = dict(state)
            out[stmt.name] = self.eval_expr(stmt.expr, state, alarms)
            return Step({s: out for s in cfg.succ[node]}, alarms)
        if isinstance(stmt, Unknown):
            out = dict(state)
            out[stmt.name] = TOP
            return Step({s: out for s in cfg.succ[node]}, alarms)
        if isinstance(stmt, Assert):
            value = self.eval_expr(stmt.cond, state, alarms)
            return Step({s: state for s in cfg.succ[node]}, alarms, value)
        if isinstance(stmt, If):
            value = self.eval_expr(stmt.cond, state, alarms)
            then_entry, _ = cfg.branch[node]
            succs = {}
            for succ in cfg.succ[node]:
                truth = succ is then_entry
                if truth and definitely_false(value):
                    continue
                if not truth and definitely_true(value):
                    continue
                narrowed = self.refine(stmt.cond, state, truth)
                if narrowed is not None:
                    succs[succ] = narrowed
            return Step(succs, alarms)
        if isinstance(stmt, While):
            value = self.eval_expr(stmt.cond, state, alarms)
            body = cfg.loop_body[node]
            succs = {}
            for succ in cfg.succ[node]:
                truth = succ is body
                if truth and definitely_false(value):
                    continue
                if not truth and definitely_true(value):
                    continue
                narrowed = self.refine(stmt.cond, state, truth)
                if narrowed is not None:
                    succs[succ] = narrowed
            return Step(succs, alarms)
        return Step({s: state for s in cfg.succ[node]}, alarms)

    # -- fixpoint --------------------------------------------------------

    def run(self):
        cfg = self.cfg
        in_state = {node: None for node in cfg.nodes}
        in_state[cfg.entry] = self.init_state()
        worklist = [cfg.entry]
        queued = {cfg.entry}
        counts = {node: 0 for node in cfg.nodes}
        alarms = {}
        assert_status = {}
        widen_count = 0
        steps = 0
        while worklist:
            node = worklist.pop(0)
            queued.discard(node)
            steps += 1
            if steps > self.max_steps:
                raise StepLimit(
                    "analysis did not converge in {} steps "
                    "(widen_after={!r})".format(self.max_steps, self.widen_after))
            state = in_state[node]
            step = self.transfer(node, state)
            if step.alarms:
                alarms.setdefault(node, set()).update(step.alarms)
            if step.assert_value is not None:
                value = step.assert_value
                if definitely_true(value):
                    assert_status[node] = "proven"
                elif definitely_false(value):
                    assert_status[node] = "fails"
                else:
                    assert_status[node] = "may-fail"
            counts[node] += 1
            for succ, candidate in step.succs.items():
                old = in_state[succ]
                if old is None:
                    new = candidate
                else:
                    merged = join_state(old, candidate)
                    if merged == old:
                        continue
                    if (succ in cfg.loop_heads and self.widen_after is not None
                            and counts[succ] >= self.widen_after):
                        new = widen_state(old, merged)
                        widen_count += 1
                    else:
                        new = merged
                in_state[succ] = new
                if succ not in queued:
                    worklist.append(succ)
                    queued.add(succ)
        return AnalysisResult(in_state, alarms, assert_status, widen_count, steps)


# ---------------------------------------------------------------------------
# random programs (shared by the demo and the tests)
# ---------------------------------------------------------------------------

ARITH = ("+", "-", "*", "/")
CMP = ("<", "<=", ">", ">=", "==", "!=")
BOOL = ("&&", "||")


def random_expr(rng, depth):
    if depth <= 0 or rng.random() < 0.35:
        if rng.random() < 0.5:
            return Num(rng.randint(-3, 3))
        return Var(rng.choice(VARS))
    op = rng.choice(ARITH + CMP + BOOL)
    left = random_expr(rng, depth - 1)
    right = random_expr(rng, depth - 1)
    if op == "/" and isinstance(right, Num) and right.value == 0:
        right = Num(1)
    return Bin(op, left, right)


def random_block(rng, depth):
    return [random_stmt(rng, depth) for _ in range(rng.randint(1, 2))]


def random_while(rng, depth):
    var = rng.choice(VARS)
    bound = rng.randint(0, 3)
    body = [Assign(var, Bin("+", Var(var), Num(rng.randint(1, 2))))]
    if depth > 1:
        body.extend(random_block(rng, depth - 1))
    return While(Bin("<", Var(var), Num(bound)), body)


def random_stmt(rng, depth):
    roll = rng.random()
    if depth <= 0 or roll < 0.40:
        return Assign(rng.choice(VARS), random_expr(rng, 2))
    if roll < 0.50:
        return Unknown(rng.choice(VARS))
    if roll < 0.62:
        return Assert(random_expr(rng, 2))
    if roll < 0.82:
        else_body = random_block(rng, depth - 1) if rng.random() < 0.5 else []
        return If(random_expr(rng, 1), random_block(rng, depth - 1), else_body)
    return random_while(rng, depth)


def random_program(rng, depth=3):
    return [random_stmt(rng, depth) for _ in range(rng.randint(2, 4))]


# ---------------------------------------------------------------------------
# soundness fuzz: the contract, measured
# ---------------------------------------------------------------------------


def soundness_fuzz(programs=60, runs=8, seed=20261221, concrete_budget=400):
    """Run random programs concretely and check every abstract obligation."""
    rng = random.Random(seed)
    checked = 0
    problems = []
    outcomes = {"exit": 0, "assert": 0, "div0": 0, "timeout": 0}
    for _ in range(programs):
        program = random_program(rng)
        machine = AbstractMachine(program)
        result = machine.run()
        for _ in range(runs):
            env = {name: rng.randint(-5, 5) for name in machine.vars}
            run = concrete_run(machine.cfg, env, max_steps=concrete_budget, rng=rng)
            outcomes[run.outcome] += 1
            for node, state in run.visited:
                checked += 1
                abstract = result.state_in[node]
                if abstract is None:
                    problems.append("visited an unreachable node: {!r}".format(node))
                    continue
                for name in machine.vars:
                    if not abstract[name].contains(state[name]):
                        problems.append(
                            "{} at {!r}: concrete {} not in abstract {}".format(
                                name, node, state[name], abstract[name]))
                        break
            if run.outcome == "assert" and result.assert_status.get(run.at) == "proven":
                problems.append("proven assert failed at {!r}".format(run.at))
            if run.outcome == "div0" and "div0" not in result.alarms.get(run.at, ()):
                problems.append("unflagged division by zero at {!r}".format(run.at))
        if len(problems) > 20:
            break
    return {"checked": checked, "problems": problems, "outcomes": outcomes}


# ---------------------------------------------------------------------------
# demo
# ---------------------------------------------------------------------------

SAMPLES = [
    ("abs-value", "unknown(x); if (x < 0) { x = -x; } assert(x >= 0);"),
    ("divide-guard",
     "unknown(x); if (x > 0) { y = 100 / x; } else { y = 0; } assert(y >= 0);"),
    ("countdown", "n = 10; while (n > 0) { n = n - 1; } assert(n == 0);"),
    ("unbounded", "x = 0; while (x >= 0) { x = x + 1; }"),
]


def demo():
    print("{:<16}{:>7}{:>8}   asserts (proven/may/fail)   div0 alarms".format(
        "program", "steps", "widens"))
    for name, text in SAMPLES:
        result = AbstractMachine(parse(text)).run()
        statuses = list(result.assert_status.values())
        counts = (statuses.count("proven"), statuses.count("may-fail"),
                  statuses.count("fails"))
        div0 = sum(1 for raised in result.alarms.values() if "div0" in raised)
        print("{:<16}{:>7}{:>8}   {}/{}/{}                       {}".format(
            name, result.steps, result.widen_count, *counts, div0))
    stats = soundness_fuzz()
    print()
    print("soundness fuzz: {} concrete states checked, {} problems; outcomes {}".format(
        stats["checked"], len(stats["problems"]), stats["outcomes"]))


if __name__ == "__main__":
    demo()
