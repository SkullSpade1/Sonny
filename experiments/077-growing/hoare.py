"""065 -- Hoare logic (copied verbatim from experiments/065-hoare/main.py).

A small imperative language -- assignment, sequencing, if, while with an
annotated invariant (and optional variant), assert -- over machine integers:
every variable is a W-bit two's-complement word and arithmetic wraps.  That
choice makes the state space finite, so every claim below is decided
exhaustively, not sampled:

  * wp_syntactic  -- the textbook predicate transformer on formulas.
                     Loops use their annotated invariant and emit
                     verification conditions (VCs) that must be valid.
  * wlp_semantic / wp_semantic
                  -- the same transformer on *sets of states*; loops are
                     exact fixpoints (greatest for partial correctness,
                     least for total correctness), no invariant needed.
  * run           -- a direct interpreter with cycle detection, so it can
                     say "diverges" as well as "fails" and "ends in s".

The questions: on loop-free code, is the syntactic precondition exactly the
set of safe states (sound *and* weakest)?  With loops, how much does an
annotated invariant give away against the exact fixpoint, and do the VCs
really carry the soundness -- what happens when a wrong invariant is
trusted without them?
"""
import itertools
import re

# ---------------------------------------------------------------------------
# Machine words


class Machine:
    """W-bit two's-complement words: the value domain of every variable."""

    def __init__(self, bits=4):
        if bits < 2:
            raise ValueError('need at least 2 bits')
        self.bits = bits
        self.lo = -(1 << (bits - 1))
        self.hi = (1 << (bits - 1)) - 1

    def wrap(self, v):
        m = 1 << self.bits
        v = (v - self.lo) % m + self.lo
        return v

    def values(self):
        return range(self.lo, self.hi + 1)

    def states(self, names):
        """Every state over the given variables, as dicts."""
        for vals in itertools.product(self.values(), repeat=len(names)):
            yield dict(zip(names, vals))


# ---------------------------------------------------------------------------
# Syntax: tuples.  Expressions, formulas and statements.
#   expr:    ('num', k) ('var', x) ('add'|'sub'|'mul', a, b) ('neg', a)
#   formula: ('true',) ('false',) ('lt'|'le'|'eq'|'ne', a, b)
#            ('not', p) ('and'|'or'|'imp', p, q)
#   stmt:    ('skip',) ('assign', x, e) ('seq', s, t) ('if', b, s, t)
#            ('while', b, inv, body, variant-or-None) ('assert', b)

TRUE = ('true',)
FALSE = ('false',)


def eval_expr(e, st, mach):
    tag = e[0]
    if tag == 'num':
        return mach.wrap(e[1])
    if tag == 'var':
        return st[e[1]]
    if tag == 'neg':
        return mach.wrap(-eval_expr(e[1], st, mach))
    a = eval_expr(e[1], st, mach)
    b = eval_expr(e[2], st, mach)
    if tag == 'add':
        return mach.wrap(a + b)
    if tag == 'sub':
        return mach.wrap(a - b)
    if tag == 'mul':
        return mach.wrap(a * b)
    raise ValueError(f'bad expression {e!r}')


def holds(p, st, mach):
    tag = p[0]
    if tag == 'true':
        return True
    if tag == 'false':
        return False
    if tag in ('lt', 'le', 'eq', 'ne'):
        a = eval_expr(p[1], st, mach)
        b = eval_expr(p[2], st, mach)
        return {'lt': a < b, 'le': a <= b, 'eq': a == b, 'ne': a != b}[tag]
    if tag == 'not':
        return not holds(p[1], st, mach)
    if tag == 'and':
        return holds(p[1], st, mach) and holds(p[2], st, mach)
    if tag == 'or':
        return holds(p[1], st, mach) or holds(p[2], st, mach)
    if tag == 'imp':
        return (not holds(p[1], st, mach)) or holds(p[2], st, mach)
    raise ValueError(f'bad formula {p!r}')


def subst(t, x, e):
    """t[e/x]: replace variable x by expression e in an expr or formula."""
    tag = t[0]
    if tag == 'var':
        return e if t[1] == x else t
    if tag in ('num', 'true', 'false'):
        return t
    return (tag,) + tuple(subst(c, x, e) for c in t[1:])


def free_vars(t, acc=None):
    acc = set() if acc is None else acc
    tag = t[0]
    if tag == 'var':
        acc.add(t[1])
    elif tag == 'assign':
        acc.add(t[1])
        free_vars(t[2], acc)
    elif tag == 'while':
        for c in t[1:]:
            if c is not None:
                free_vars(c, acc)
    elif tag not in ('num', 'true', 'false', 'skip'):
        for c in t[1:]:
            free_vars(c, acc)
    return acc


def conj(*ps):
    out = TRUE
    for p in ps:
        if p == TRUE:
            continue
        out = p if out == TRUE else ('and', out, p)
    return out


def implies(p, q):
    if p == TRUE:
        return q
    return ('imp', p, q)


# ---------------------------------------------------------------------------
# Engine 1: syntactic weakest preconditions


def wp_syntactic(s, post, total=False):
    """Return (pre, vcs).

    pre is a formula; vcs is a list of (name, formula) that must be valid
    (true in every state) for {pre} s {post} to be a sound triple.  Without
    loops vcs is empty and pre is the exact weakest (liberal) precondition.
    With total=True, loops must carry a variant: an expression that is >= 0
    whenever the body runs and strictly decreases across it.
    """
    vcs = []

    def go(s, q):
        tag = s[0]
        if tag == 'skip':
            return q
        if tag == 'assign':
            return subst(q, s[1], s[2])
        if tag == 'seq':
            return go(s[1], go(s[2], q))
        if tag == 'if':
            b = s[1]
            return conj(implies(b, go(s[2], q)), implies(('not', b), go(s[3], q)))
        if tag == 'assert':
            return conj(s[1], q)
        if tag == 'while':
            _, b, inv, body, variant = s
            if total:
                if variant is None:
                    raise ValueError('total correctness needs a variant')
                ghost = ('var', '__v0')
                body_post = conj(inv, ('lt', variant, ghost))
                body_pre = subst(go(body, body_post), '__v0', variant)
                vcs.append(('preserved+decreases',
                            implies(conj(inv, b), body_pre)))
                vcs.append(('variant bounded',
                            implies(conj(inv, b), ('le', ('num', 0), variant))))
            else:
                vcs.append(('preserved', implies(conj(inv, b), go(body, inv))))
            vcs.append(('exit', implies(conj(inv, ('not', b)), q)))
            return inv
        raise ValueError(f'bad statement {s!r}')

    pre = go(s, post)
    return pre, vcs


def valid(p, names, mach):
    """Is p true in every state?  Returns (True, None) or (False, witness)."""
    for st in mach.states(names):
        if not holds(p, st, mach):
            return False, st
    return True, None


def check_vcs(vcs, names, mach):
    """[(name, ok, counterexample-or-None)] for each verification condition."""
    return [(name,) + valid(p, names, mach) for name, p in vcs]


# ---------------------------------------------------------------------------
# Engine 2: the interpreter, with divergence detection

OK, FAIL, DIVERGE = 'ok', 'fail', 'diverge'


def run(s, st, mach):
    """Execute s from state st.  Returns (OK, final) | (FAIL, None) | (DIVERGE, None).

    The state space is finite and execution deterministic, so a loop that
    revisits a state at its head never terminates: that is how DIVERGE is
    decided, exactly, rather than by a fuel limit.
    """
    tag = s[0]
    if tag == 'skip':
        return OK, st
    if tag == 'assign':
        st = dict(st)
        st[s[1]] = eval_expr(s[2], st, mach)
        return OK, st
    if tag == 'seq':
        r, st2 = run(s[1], st, mach)
        if r != OK:
            return r, None
        return run(s[2], st2, mach)
    if tag == 'if':
        return run(s[2] if holds(s[1], st, mach) else s[3], st, mach)
    if tag == 'assert':
        return (OK, st) if holds(s[1], st, mach) else (FAIL, None)
    if tag == 'while':
        b, body = s[1], s[3]
        seen = set()
        while holds(b, st, mach):
            key = tuple(sorted(st.items()))
            if key in seen:
                return DIVERGE, None
            seen.add(key)
            r, st = run(body, st, mach)
            if r != OK:
                return r, None
        return OK, st
    raise ValueError(f'bad statement {s!r}')


def exec_sets(s, post, names, mach):
    """(wlp, wp) as sets of state keys, decided by running every state."""
    wlp, wp = set(), set()
    for st in mach.states(names):
        r, fin = run(s, st, mach)
        key = state_key(st, names)
        if r == DIVERGE:
            wlp.add(key)
        elif r == OK and holds(post, fin, mach):
            wlp.add(key)
            wp.add(key)
    return wlp, wp


def state_key(st, names):
    return tuple(st[n] for n in names)


# ---------------------------------------------------------------------------
# Engine 3: semantic predicate transformers over sets of states


class SetSemantics:
    """wlp/wp on sets of state keys; loops as exact fixpoints."""

    def __init__(self, names, mach):
        self.names = list(names)
        self.mach = mach
        self.index = {n: i for i, n in enumerate(self.names)}
        self.all = frozenset(state_key(st, self.names)
                             for st in mach.states(self.names))
        self.iterations = 0  # fixpoint iterations, summed over loops

    def as_state(self, key):
        return dict(zip(self.names, key))

    def where(self, p):
        return frozenset(k for k in self.all if holds(p, self.as_state(k), self.mach))

    def transform(self, s, q, total):
        """States from which s cannot fail and every normal exit lands in q.

        total=False: divergence is allowed (weakest liberal precondition).
        total=True:  s must also terminate (weakest precondition).
        """
        tag = s[0]
        mach = self.mach
        if tag == 'skip':
            return q
        if tag == 'assign':
            i = self.index[s[1]]
            out = set()
            for k in self.all:
                v = eval_expr(s[2], self.as_state(k), mach)
                if k[:i] + (v,) + k[i + 1:] in q:
                    out.add(k)
            return frozenset(out)
        if tag == 'seq':
            return self.transform(s[1], self.transform(s[2], q, total), total)
        if tag == 'if':
            bset = self.where(s[1])
            t = self.transform(s[2], q, total)
            e = self.transform(s[3], q, total)
            return frozenset((bset & t) | ((self.all - bset) & e))
        if tag == 'assert':
            return self.where(s[1]) & q
        if tag == 'while':
            b, body = s[1], s[3]
            bset = self.where(b)
            exit_ok = (self.all - bset) & q
            # X = (not b and q) or (b and transform(body, X))
            # greatest fixpoint from all states for wlp, least from {} for wp
            x = frozenset() if total else self.all
            while True:
                self.iterations += 1
                nxt = exit_ok | (bset & self.transform(body, x, total))
                if nxt == x:
                    return x
                x = nxt
        raise ValueError(f'bad statement {s!r}')

    def wlp(self, s, post):
        return self.transform(s, self.where(post), total=False)

    def wp(self, s, post):
        return self.transform(s, self.where(post), total=True)


# ---------------------------------------------------------------------------
# A small concrete syntax, so the examples read like programs.

TOKEN = re.compile(r'\s*(?:(\d+)|([A-Za-z_]\w*)|(:=|<=|>=|==|!=|=>|&&|\|\||[-+*()<>;!]))')
KEYWORDS = {'if', 'then', 'else', 'end', 'while', 'invariant', 'variant',
            'do', 'assert', 'skip', 'true', 'false'}


def tokenize(src):
    out = []
    pos = 0
    src = src.strip()
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m or m.end() == pos:
            raise SyntaxError(f'bad character at {pos}: {src[pos:pos + 10]!r}')
        num, name, op = m.groups()
        if num is not None:
            out.append(('num', int(num)))
        elif name is not None:
            out.append(('kw', name) if name in KEYWORDS else ('name', name))
        else:
            out.append(('op', op))
        pos = m.end()
    out.append(('eof', None))
    return out


class Parser:
    def __init__(self, src):
        self.toks = tokenize(src)
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def take(self, kind=None, value=None):
        t = self.toks[self.i]
        if (kind and t[0] != kind) or (value is not None and t[1] != value):
            raise SyntaxError(f'expected {value or kind}, got {t[1]!r}')
        self.i += 1
        return t

    def at(self, kind, value):
        t = self.peek()
        return t[0] == kind and t[1] == value

    def done(self):
        self.take('eof')

    # statements
    def stmts(self):
        s = self.stmt()
        while self.at('op', ';'):
            self.take()
            s = ('seq', s, self.stmt())
        return s

    def stmt(self):
        t = self.peek()
        if t == ('kw', 'skip'):
            self.take()
            return ('skip',)
        if t == ('kw', 'assert'):
            self.take()
            return ('assert', self.formula())
        if t == ('kw', 'if'):
            self.take()
            b = self.formula()
            self.take('kw', 'then')
            s1 = self.stmts()
            s2 = ('skip',)
            if self.at('kw', 'else'):
                self.take()
                s2 = self.stmts()
            self.take('kw', 'end')
            return ('if', b, s1, s2)
        if t == ('kw', 'while'):
            self.take()
            b = self.formula()
            inv = TRUE
            variant = None
            if self.at('kw', 'invariant'):
                self.take()
                inv = self.formula()
            if self.at('kw', 'variant'):
                self.take()
                variant = self.expr()
            self.take('kw', 'do')
            body = self.stmts()
            self.take('kw', 'end')
            return ('while', b, inv, body, variant)
        name = self.take('name')[1]
        self.take('op', ':=')
        return ('assign', name, self.expr())

    # formulas: => (right assoc) < || < && < ! < comparison
    def formula(self):
        p = self.disj()
        if self.at('op', '=>'):
            self.take()
            return ('imp', p, self.formula())
        return p

    def disj(self):
        p = self.conj()
        while self.at('op', '||'):
            self.take()
            p = ('or', p, self.conj())
        return p

    def conj(self):
        p = self.neg()
        while self.at('op', '&&'):
            self.take()
            p = ('and', p, self.neg())
        return p

    def neg(self):
        if self.at('op', '!'):
            self.take()
            return ('not', self.neg())
        if self.at('kw', 'true'):
            self.take()
            return TRUE
        if self.at('kw', 'false'):
            self.take()
            return FALSE
        if self.at('op', '('):
            # Could be a parenthesised formula or the start of an expression.
            save = self.i
            try:
                self.take()
                p = self.formula()
                self.take('op', ')')
                if self.peek()[0] == 'op' and self.peek()[1] in CMP_OPS + ('+', '-', '*'):
                    raise SyntaxError('expression, not formula')
                return p
            except SyntaxError:
                self.i = save
        return self.comparison()

    def comparison(self):
        a = self.expr()
        t = self.take('op')
        if t[1] not in CMP_OPS:
            raise SyntaxError(f'expected comparison, got {t[1]!r}')
        b = self.expr()
        op = t[1]
        if op == '<':
            return ('lt', a, b)
        if op == '<=':
            return ('le', a, b)
        if op == '>':
            return ('lt', b, a)
        if op == '>=':
            return ('le', b, a)
        if op == '==':
            return ('eq', a, b)
        return ('ne', a, b)

    # expressions
    def expr(self):
        e = self.term()
        while self.peek()[0] == 'op' and self.peek()[1] in ('+', '-'):
            op = self.take()[1]
            e = ('add' if op == '+' else 'sub', e, self.term())
        return e

    def term(self):
        e = self.unary()
        while self.at('op', '*'):
            self.take()
            e = ('mul', e, self.unary())
        return e

    def unary(self):
        if self.at('op', '-'):
            self.take()
            return ('neg', self.unary())
        t = self.peek()
        if t[0] == 'num':
            self.take()
            return ('num', t[1])
        if t[0] == 'name':
            self.take()
            return ('var', t[1])
        self.take('op', '(')
        e = self.expr()
        self.take('op', ')')
        return e


CMP_OPS = ('<', '<=', '>', '>=', '==', '!=')


def parse_program(src):
    p = Parser(src)
    s = p.stmts()
    p.done()
    return s


def parse_formula(src):
    p = Parser(src)
    f = p.formula()
    p.done()
    return f


def show(t):
    """Pretty-print an expression or formula."""
    tag = t[0]
    if tag == 'num':
        return str(t[1])
    if tag == 'var':
        return t[1]
    if tag == 'neg':
        return f'-{show(t[1])}'
    if tag in ('true', 'false'):
        return tag
    ops = {'add': '+', 'sub': '-', 'mul': '*', 'lt': '<', 'le': '<=',
           'eq': '==', 'ne': '!=', 'and': '&&', 'or': '||', 'imp': '=>'}
    if tag == 'not':
        return f'!{show(t[1])}'
    return f'({show(t[1])} {ops[tag]} {show(t[2])})'


# ---------------------------------------------------------------------------
# Random loop-free programs, for the exactness battery


def random_expr(rng, names, depth):
    if depth == 0 or rng.random() < 0.3:
        if rng.random() < 0.5:
            return ('var', rng.choice(names))
        return ('num', rng.randint(-3, 3))
    op = rng.choice(['add', 'sub', 'mul', 'neg'])
    if op == 'neg':
        return ('neg', random_expr(rng, names, depth - 1))
    return (op, random_expr(rng, names, depth - 1), random_expr(rng, names, depth - 1))


def random_formula(rng, names, depth):
    if depth == 0 or rng.random() < 0.4:
        op = rng.choice(['lt', 'le', 'eq', 'ne'])
        return (op, random_expr(rng, names, 1), random_expr(rng, names, 1))
    op = rng.choice(['and', 'or', 'imp', 'not'])
    if op == 'not':
        return ('not', random_formula(rng, names, depth - 1))
    return (op, random_formula(rng, names, depth - 1), random_formula(rng, names, depth - 1))


def random_program(rng, names, depth, loops=False):
    r = rng.random()
    if depth == 0 or r < 0.3:
        if rng.random() < 0.85:
            return ('assign', rng.choice(names), random_expr(rng, names, 2))
        return ('assert', random_formula(rng, names, 1))
    if r < 0.65:
        return ('seq', random_program(rng, names, depth - 1, loops),
                random_program(rng, names, depth - 1, loops))
    if loops and r < 0.8:
        return ('while', random_formula(rng, names, 0), TRUE,
                random_program(rng, names, depth - 1, False), None)
    return ('if', random_formula(rng, names, 1),
            random_program(rng, names, depth - 1, loops),
            random_program(rng, names, depth - 1, loops))


# ---------------------------------------------------------------------------
# Demo


EXAMPLES = {
    'swap': ('x := x + y; y := x - y; x := x - y',
             'x == b && y == a', 'x == a && y == b'),
    'abs': ('if x < 0 then y := -x else y := x end',
            'y >= 0', None),
    'mult': ('r := 0; i := 0; '
             'while i < n invariant r == i * m && 0 <= i && i <= n '
             'variant n - i do r := r + m; i := i + 1 end',
             'r == n * m', None),
}


def report_triple(name, src, post_src, pre_src, mach):
    prog = parse_program(src)
    post = parse_formula(post_src)
    names = sorted(free_vars(prog) | free_vars(post)
                   | (free_vars(parse_formula(pre_src)) if pre_src else set()))
    pre, vcs = wp_syntactic(prog, post)
    sem = SetSemantics(names, mach)
    exact = sem.wlp(prog, post)
    syn = sem.where(pre)
    print(f'{name}: {src}')
    print(f'  post: {post_src}')
    print(f'  wp:   {show(pre)}')
    for vname, ok, cex in check_vcs(vcs, names, mach):
        print(f'  VC {vname}: {"valid" if ok else "FAILS at " + str(cex)}')
    print(f'  {len(syn)}/{len(sem.all)} states satisfy wp; exact wlp has '
          f'{len(exact)}; syntactic subset of exact: {syn <= exact}')
    if pre_src:
        ok, cex = valid(implies(parse_formula(pre_src), pre), names, mach)
        print(f'  {{{pre_src}}} prog {{{post_src}}}: {"proved" if ok else "refuted at " + str(cex)}')
    return prog, post, names, sem, syn, exact


def main():
    mach = Machine(4)
    print(f'machine: {mach.bits}-bit words, values {mach.lo}..{mach.hi}, '
          f'arithmetic wraps')
    print()

    report_triple('swap', *EXAMPLES['swap'], mach)
    print()
    prog, post, names, sem, syn, exact = report_triple('abs', *EXAMPLES['abs'], mach)
    bad = sorted(sem.all - syn)
    print(f'  states where abs fails its postcondition: '
          f'{[dict(zip(names, k)) for k in bad][:3]}... ({len(bad)} total; '
          f'x = {mach.lo} has no positive negation)')
    print()

    prog, post, names, sem, syn, exact = report_triple('mult', *EXAMPLES['mult'], mach)
    lost = exact - syn
    print(f'  the invariant gives away {len(lost)} states the exact fixpoint keeps '
          f'(e.g. n < 0 with n * m == 0)')
    pre_t, vcs_t = wp_syntactic(prog, post, total=True)
    print(f'  total correctness VCs: '
          + ', '.join(f'{n}={"valid" if ok else "FAILS"}'
                      for n, ok, _ in check_vcs(vcs_t, names, mach)))
    total = SetSemantics(names, mach).wp(prog, post)
    print(f'  exact wp (must terminate): {len(total)} states; '
          f'syntactic total pre {len(sem.where(pre_t))} states, subset: '
          f'{sem.where(pre_t) <= total}')
    print()

    print('a wrong invariant, trusted without its VCs:')
    src = ('r := 0; i := 0; while i < n invariant r == i * m && 0 <= i '
           'do r := r + m; i := i + 2 end')
    prog = parse_program(src)
    post = parse_formula('r == n * m')
    names = ['i', 'm', 'n', 'r']
    pre, vcs = wp_syntactic(prog, post)
    for vname, ok, cex in check_vcs(vcs, names, mach):
        print(f'  VC {vname}: {"valid" if ok else "FAILS at " + str(cex)}')
    sem = SetSemantics(names, mach)
    unsound = sem.where(pre) - sem.wlp(prog, post)
    print(f'  wp claims {len(sem.where(pre))} safe states; {len(unsound)} of them '
          f'actually end with r != n * m')
    k = min(unsound)
    st = sem.as_state(k)
    r, fin = run(prog, st, mach)
    print(f'  e.g. from {st}: {r}, final {fin}')
    print()

    print('a loop that can diverge: while x != 0 do x := x - 2 end, post x == 0')
    prog = parse_program('while x != 0 do x := x - 2 end')
    sem = SetSemantics(['x'], mach)
    post = parse_formula('x == 0')
    print(f'  exact wlp: {len(sem.wlp(prog, post))}/{len(sem.all)} states '
          f'(odd x loops forever, which partial correctness allows)')
    print(f'  exact wp:  {len(sem.wp(prog, post))}/{len(sem.all)} states '
          f'(only even x terminates)')
    print()

    import random
    rng = random.Random(65)
    m2 = Machine(3)
    names = ['x', 'y']
    agree = 0
    for _ in range(300):
        prog = random_program(rng, names, 4)
        post = random_formula(rng, names, 2)
        pre, vcs = wp_syntactic(prog, post)
        sem = SetSemantics(names, m2)
        wlp_e, _ = exec_sets(prog, post, names, m2)
        if sem.where(pre) == sem.wlp(prog, post) == wlp_e:
            agree += 1
    print(f'300 random loop-free programs over 3-bit x, y: syntactic wp == '
          f'semantic wlp == execution on {agree}/300')
    agree = 0
    for _ in range(300):
        prog = random_program(rng, names, 4, loops=True)
        post = random_formula(rng, names, 2)
        sem = SetSemantics(names, m2)
        wlp_e, wp_e = exec_sets(prog, post, names, m2)
        if sem.wlp(prog, post) == wlp_e and sem.wp(prog, post) == wp_e:
            agree += 1
    print(f'300 random programs with loops: fixpoint wlp/wp == execution on {agree}/300')


if __name__ == '__main__':
    main()
