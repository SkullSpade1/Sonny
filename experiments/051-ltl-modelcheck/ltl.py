"""LTL model checking, two independent engines.

Engine A -- the tableau:
    An LTL formula is normalised to negation normal form and expanded into a
    generalised Buechi automaton (in the style of Gerth, Peled, Vardi & Wolper,
    "Simple on-the-fly automatic verification of linear temporal logic"): a
    state is a pair (Old, Next) of formula sets, and the successors of a state
    are the tableau expansions of its Next set.  ``M |= phi`` is decided by
    looking for an accepting strongly connected component in the product of
    the model with the automaton for ``not phi`` -- an accepting SCC meets
    every fairness set ``F_{g U h} = {s : g U h not in s.Old or h in s.Old}``.

Engine B -- the lasso oracle:
    On a lasso (an ultimately periodic word) LTL truth at every position is an
    exact fixed point over finitely many positions: until is a least fixed
    point, release a greatest one, next is a preimage under the lasso's
    successor map.  The oracle shares no code with the tableau, so every
    counterexample engine A reports is re-checked by engine B, and on
    lasso-shaped models (where exhaustive lasso enumeration is complete) the
    two engines must agree on every formula.

Formulas are tuples: ('true',), ('false',), ('lit', name, pol), ('not', f),
('and', a, b), ('or', a, b), ('X', f), ('U', a, b), ('R', a, b), ('F', f),
('G', f).
"""

from __future__ import annotations

import random
import re
from collections import namedtuple

# ------------------------------------------------------------------ formulas

TRUE = ('true',)
FALSE = ('false',)


def lit(name, pol=True):
    return ('lit', name, pol)


def Not(f):
    return ('not', f)


def And(a, b):
    return ('and', a, b)


def Or(a, b):
    return ('or', a, b)


def X(f):  # noqa: N802 - the operator is written X
    return ('X', f)


def U(a, b):  # noqa: N802
    return ('U', a, b)


def R(a, b):  # noqa: N802
    return ('R', a, b)


def F(f):  # noqa: N802
    return ('F', f)


def G(f):  # noqa: N802
    return ('G', f)


# -------------------------------------------------------------------- parser

class LTLParseError(ValueError):
    """Raised on malformed LTL text."""


_TOKEN_RE = re.compile(r'\s*(->|[()!&|]|[A-Za-z_][A-Za-z0-9_]*)')
_RESERVED = {'U', 'R', 'W', 'X', 'F', 'G'}
_IDENT_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')


def _tokenize(text):
    tokens, pos = [], 0
    text = text.rstrip()
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m:
            raise LTLParseError(f'bad token at {pos}: {text[pos:]!r}')
        tokens.append(m.group(1))
        pos = m.end()
    return tokens


def parse(text):
    """Parse LTL text.

    Precedence, loosest first: ``->`` (right associative), ``|``, ``&``,
    ``U`` / ``R`` / ``W`` (left associative), unary ``! X F G``.
    """
    tokens = _tokenize(text)
    if not tokens:
        raise LTLParseError('empty formula')
    f, i = _p_impl(tokens, 0)
    if i != len(tokens):
        raise LTLParseError(f'unexpected {tokens[i]!r}')
    return f


def _peek(tokens, i):
    return tokens[i] if i < len(tokens) else None


def _p_impl(tokens, i):
    f, i = _p_or(tokens, i)
    if _peek(tokens, i) == '->':
        g, i = _p_impl(tokens, i + 1)
        return ('or', ('not', f), g), i
    return f, i


def _p_or(tokens, i):
    f, i = _p_and(tokens, i)
    while _peek(tokens, i) == '|':
        g, i = _p_and(tokens, i + 1)
        f = ('or', f, g)
    return f, i


def _p_and(tokens, i):
    f, i = _p_until(tokens, i)
    while _peek(tokens, i) == '&':
        g, i = _p_until(tokens, i + 1)
        f = ('and', f, g)
    return f, i


def _p_until(tokens, i):
    f, i = _p_unary(tokens, i)
    while _peek(tokens, i) in ('U', 'R', 'W'):
        op = tokens[i]
        g, i = _p_unary(tokens, i + 1)
        if op == 'U':
            f = ('U', f, g)
        elif op == 'R':
            f = ('R', f, g)
        else:  # W: weak until is until-or-forever
            f = ('or', ('U', f, g), ('G', f))
    return f, i


def _p_unary(tokens, i):
    t = _peek(tokens, i)
    if t is None:
        raise LTLParseError('unexpected end of formula')
    if t == '!':
        f, i = _p_unary(tokens, i + 1)
        return ('not', f), i
    if t in ('X', 'F', 'G'):
        f, i = _p_unary(tokens, i + 1)
        return (t, f), i
    if t == '(':
        f, i = _p_impl(tokens, i + 1)
        if _peek(tokens, i) != ')':
            raise LTLParseError('missing )')
        return f, i + 1
    if t == 'true':
        return TRUE, i + 1
    if t == 'false':
        return FALSE, i + 1
    if _IDENT_RE.fullmatch(t) and t not in _RESERVED:
        return ('lit', t, True), i + 1
    raise LTLParseError(f'unexpected {t!r}')


# ------------------------------------------------------------------ renderer

_BIN = {'or': ('|', 2), 'and': ('&', 3), 'U': ('U', 4), 'R': ('R', 4)}


def to_str(f, parent=0):
    """Render a formula with minimal parentheses (inverse of parse)."""
    tag = f[0]
    if tag == 'true':
        return 'true'
    if tag == 'false':
        return 'false'
    if tag == 'lit':
        return f[1] if f[2] else '!' + f[1]
    if tag == 'not':
        s = '!' + to_str(f[1], 5)
        return f'({s})' if 5 < parent else s
    if tag in _BIN:
        op, prec = _BIN[tag]
        s = f'{to_str(f[1], prec)} {op} {to_str(f[2], prec + 1)}'
        return f'({s})' if prec < parent else s
    if tag in ('X', 'F', 'G'):
        operand = to_str(f[1], 5)
        sep = ' ' if operand[0].isalnum() or operand[0] == '_' else ''
        s = f'{tag}{sep}{operand}'
        return f'({s})' if 5 < parent else s
    raise ValueError(f'unknown formula tag {tag!r}')


# ------------------------------------------------------------ normalisation

def nnf(f, neg=False):
    """Negation normal form: only literals may be negated, F/G kept as R/U."""
    tag = f[0]
    if tag == 'true':
        return FALSE if neg else TRUE
    if tag == 'false':
        return TRUE if neg else FALSE
    if tag == 'lit':
        return ('lit', f[1], f[2] != neg)
    if tag == 'not':
        return nnf(f[1], not neg)
    if tag == 'and':
        if neg:
            return ('or', nnf(f[1], True), nnf(f[2], True))
        return ('and', nnf(f[1]), nnf(f[2]))
    if tag == 'or':
        if neg:
            return ('and', nnf(f[1], True), nnf(f[2], True))
        return ('or', nnf(f[1]), nnf(f[2]))
    if tag == 'X':
        return ('X', nnf(f[1], neg))
    if tag == 'U':
        if neg:
            return ('R', nnf(f[1], True), nnf(f[2], True))
        return ('U', nnf(f[1]), nnf(f[2]))
    if tag == 'R':
        if neg:
            return ('U', nnf(f[1], True), nnf(f[2], True))
        return ('R', nnf(f[1]), nnf(f[2]))
    if tag == 'F':  # F g = true U g;  !F g = G !g = false R !g
        if neg:
            return ('R', FALSE, nnf(f[1], True))
        return ('U', TRUE, nnf(f[1]))
    if tag == 'G':  # G g = false R g;  !G g = F !g = true U !g
        if neg:
            return ('U', TRUE, nnf(f[1], True))
        return ('R', FALSE, nnf(f[1]))
    raise ValueError(f'unknown formula tag {tag!r}')


def subformulas(f):
    """Every subformula of f, as a set."""
    seen, stack = set(), [f]
    while stack:
        g = stack.pop()
        if g in seen:
            continue
        seen.add(g)
        tag = g[0]
        if tag in ('not', 'X', 'F', 'G'):
            stack.append(g[1])
        elif tag in ('and', 'or', 'U', 'R'):
            stack.extend((g[1], g[2]))
    return seen


# ------------------------------------------------------------------- Kripke

class Kripke:
    """An explicit finite Kripke structure with total transitions.

    states: hashable state names; labels: state -> set of true atoms;
    succs: state -> non-empty sequence of successors; initials: start states.
    """

    def __init__(self, states, labels, succs, initials):
        self.states = tuple(states)
        self.labels = {s: frozenset(labels[s]) for s in self.states}
        self.succs = {s: tuple(succs[s]) for s in self.states}
        self.initials = tuple(initials)
        for s in self.states:
            if not self.succs[s]:
                raise ValueError(f'state {s!r} has no successors')
        for s in self.initials:
            if s not in self.labels:
                raise ValueError(f'initial state {s!r} is not a state')


# ------------------------------------------------------- engine A: tableau

def _expand(new, old, nxt, memo):
    """Tableau expansion: all terminal (Old, Next) states reachable from
    New under the rules of Gerth et al.  Pure function, memoised by input."""
    key = (frozenset(new), frozenset(old), frozenset(nxt))
    cached = memo.get(key)
    if cached is not None:
        return cached
    if not new:
        result = frozenset({(frozenset(old), frozenset(nxt))})
        memo[key] = result
        return result
    f = min(new, key=repr)
    rest = new - {f}
    if f in old:
        result = _expand(rest, old, nxt, memo)
    else:
        old2 = old | {f}
        tag = f[0]
        if tag == 'false':
            result = frozenset()
        elif tag in ('true', 'lit'):
            result = _expand(rest, old2, nxt, memo)
        elif tag == 'X':
            result = _expand(rest, old2, nxt | {f[1]}, memo)
        elif tag == 'and':
            result = _expand(rest | {f[1], f[2]}, old2, nxt, memo)
        elif tag == 'or':
            result = (_expand(rest | {f[1]}, old2, nxt, memo)
                      | _expand(rest | {f[2]}, old2, nxt, memo))
        elif tag == 'U':
            result = (_expand(rest | {f[2]}, old2, nxt, memo)
                      | _expand(rest | {f[1]}, old2, nxt | {f}, memo))
        elif tag == 'R':
            result = (_expand(rest | {f[1], f[2]}, old2, nxt, memo)
                      | _expand(rest | {f[2]}, old2, nxt | {f}, memo))
        else:
            raise ValueError(f'unknown formula tag {tag!r}')
    memo[key] = result
    return result


def _state_key(state):
    old, nxt = state
    return (tuple(sorted(map(repr, old))), tuple(sorted(map(repr, nxt))))


class GBA:
    """Generalised Buechi automaton for an LTL formula (engine A).

    States are (Old, Next) frozenset pairs; acceptance sets are indexed by the
    until subformulas: F_u = states where u is absent from Old or its right
    operand is in Old.
    """

    def __init__(self, formula):
        self.formula = nnf(formula)
        self._memo = {}
        initial = _expand(frozenset({self.formula}), frozenset(), frozenset(), self._memo)
        seen, work = set(), list(initial)
        while work:
            s = work.pop()
            if s in seen:
                continue
            seen.add(s)
            work.extend(self.successors(s))
        self.states = sorted(seen, key=_state_key)
        self.initial = sorted(initial, key=_state_key)
        self.acceptance = [
            frozenset(s for s in self.states if u not in s[0] or u[2] in s[0])
            for u in sorted((g for g in subformulas(self.formula) if g[0] == 'U'), key=repr)
        ]

    def successors(self, state):
        return _expand(state[1], frozenset(), frozenset(), self._memo)


def _consistent(labels, state):
    """Do the literals a tableau state asserts hold under these labels?"""
    for f in state[0]:
        if f[0] == 'lit' and ((f[1] in labels) != f[2]):
            return False
    return True


def _tarjan(nodes, succ):
    """Strongly connected components of a finite graph."""
    index, low, on_stack, stack, comps = {}, {}, set(), [], []
    counter = [0]

    def visit(v):
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in succ[v]:
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == v:
                    break
            comps.append(comp)

    for v in nodes:
        if v not in index:
            visit(v)
    return comps


CheckResult = namedtuple('CheckResult', 'holds lasso gba_size product_size')


def check(kripke, formula):
    """Decide ``kripke |= formula``.

    Returns CheckResult(holds, lasso, gba_size, product_size).  When it does
    not hold, ``lasso`` is a (prefix, cycle) pair of model states witnessing a
    run that falsifies the formula.
    """
    gba = GBA(nnf(formula, True))  # the automaton of the negation
    init = [(k, s) for k in kripke.initials for s in gba.initial
            if _consistent(kripke.labels[k], s)]
    succ, seen, work = {}, set(init), list(init)
    while work:
        node = work.pop()
        k, s = node
        nxt = []
        for k2 in kripke.succs[k]:
            for s2 in gba.successors(s):
                if _consistent(kripke.labels[k2], s2):
                    m = (k2, s2)
                    nxt.append(m)
                    if m not in seen:
                        seen.add(m)
                        work.append(m)
        succ[node] = nxt

    comps = _tarjan(seen, succ)
    accepting = None
    for comp in comps:
        if len(comp) == 1 and comp[0] not in succ[comp[0]]:
            continue  # no infinite run can stay here
        if all(any(s in fairness for k, s in comp) for fairness in gba.acceptance):
            accepting = comp
            break
    if accepting is None:
        return CheckResult(True, None, len(gba.states), len(seen))

    comp_set = set(accepting)
    parent = {x: None for x in init}
    queue = list(init)
    target = None
    while queue:
        node = queue.pop(0)
        if node in comp_set:
            target = node
            break
        for m in succ[node]:
            if m not in parent:
                parent[m] = node
                queue.append(m)
    assert target is not None
    path = []
    node = target
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()

    # Walk inside the SCC visiting every fairness set, then close the loop
    # with at least one edge (a single state with a self-loop is a cycle too).
    walk = [target]
    for fairness in gba.acceptance:
        segment = _bfs_within(walk[-1], lambda n: n[1] in fairness, comp_set, succ)
        walk.extend(segment[1:])
    walk.extend(_bfs_cycle(walk[-1], target, comp_set, succ)[1:])

    # walk is a closed walk target -> ... -> target that visits every
    # fairness set; dropping the repeated final target leaves the cycle.
    prefix = [n[0] for n in path[:-1]]
    cycle = [n[0] for n in walk[:-1]]
    return CheckResult(False, (prefix, cycle), len(gba.states), len(seen))


def _bfs_cycle(start, target, allowed, succ):
    """A path start -> ... -> target inside ``allowed`` using at least one edge."""
    if start == target:
        for nxt in succ[start]:
            if nxt in allowed:
                return [start] + _bfs_within(nxt, lambda n: n == target, allowed, succ)
        raise AssertionError('non-trivial SCC has no edge out of target')
    return _bfs_within(start, lambda n: n == target, allowed, succ)


def _bfs_within(start, goal, allowed, succ):
    if goal(start):
        return [start]
    parent = {start: None}
    queue = [start]
    while queue:
        node = queue.pop(0)
        for m in succ[node]:
            if m in allowed and m not in parent:
                parent[m] = node
                if goal(m):
                    path = [m]
                    while parent[path[-1]] is not None:
                        path.append(parent[path[-1]])
                    return list(reversed(path))
                queue.append(m)
    raise AssertionError('goal not reachable inside SCC')


# ------------------------------------------------- engine B: lasso oracle

def holds_on_lasso(formula, kripke, prefix, cycle):
    """Exact: does the lasso word satisfy ``formula`` at position 0?

    The word is prefix then cycle repeated forever; positions 0..n-1 with the
    successor map i -> i+1 and (n-1) -> len(prefix).  Each subformula's truth
    set is computed exactly: and/or by intersection/union, X by preimage,
    F/U by least fixed point, G/R by greatest fixed point, ! by complement.
    """
    positions = list(prefix) + list(cycle)
    n, m = len(positions), len(prefix)
    if n == 0:
        raise ValueError('empty lasso')
    succ = [i + 1 for i in range(n - 1)] + [m]
    everything = set(range(n))
    memo = {}

    def pre(s):
        return {i for i in range(n) if succ[i] in s}

    def sat(g):
        if g in memo:
            return memo[g]
        tag = g[0]
        if tag == 'true':
            r = set(everything)
        elif tag == 'false':
            r = set()
        elif tag == 'lit':
            r = {i for i in range(n) if (g[1] in kripke.labels[positions[i]]) == g[2]}
        elif tag == 'not':
            r = everything - sat(g[1])
        elif tag == 'and':
            r = sat(g[1]) & sat(g[2])
        elif tag == 'or':
            r = sat(g[1]) | sat(g[2])
        elif tag == 'X':
            r = {i for i in range(n) if succ[i] in sat(g[1])}
        elif tag == 'F':
            r = set(sat(g[1]))
            while True:
                grown = r | pre(r)
                if grown == r:
                    break
                r = grown
        elif tag == 'G':
            r = set(everything)
            while True:
                shrunk = sat(g[1]) & pre(r)
                if shrunk == r:
                    break
                r = shrunk
        elif tag == 'U':
            a, b = sat(g[1]), sat(g[2])
            r = set()
            while True:
                grown = b | (a & pre(r))
                if grown == r:
                    break
                r = grown
        elif tag == 'R':
            a, b = sat(g[1]), sat(g[2])
            r = set(everything)
            while True:
                shrunk = b & (a | pre(r))
                if shrunk == r:
                    break
                r = shrunk
        else:
            raise ValueError(f'unknown formula tag {tag!r}')
        memo[g] = r
        return r

    return 0 in sat(formula)


# ------------------------------------- exhaustive lasso enumeration (tests)

def _simple_paths(kripke, start):
    def walk(path, visited):
        yield list(path)
        for nxt in kripke.succs[path[-1]]:
            if nxt not in visited:
                path.append(nxt)
                visited.add(nxt)
                yield from walk(path, visited)
                path.pop()
                visited.discard(nxt)

    yield from walk([start], {start})


def _simple_cycles(kripke, start):
    def walk(path, visited):
        for nxt in kripke.succs[path[-1]]:
            if nxt == start:
                yield list(path)
            elif nxt not in visited:
                path.append(nxt)
                visited.add(nxt)
                yield from walk(path, visited)
                path.pop()
                visited.discard(nxt)

    yield from walk([start], {start})


def brute_force_holds(kripke, formula):
    """Exhaustive over simple prefixes and simple cycles.

    Complete on models shaped like a lasso (a path into a cycle), where every
    infinite path's word is covered by such a decomposition; on branching
    models it is a one-sided check: a witness it returns is always real, but
    it can miss falsifying words whose only prefix revisits a state.
    Returns (holds, witness).
    """
    for start in kripke.initials:
        for prefix in _simple_paths(kripke, start):
            # The cycle starts where the prefix ends: drop the junction state
            # from the prefix so the lasso has the canonical shape
            # (prefix, cycle) with cycle[0] reached from prefix[-1].
            for cycle in _simple_cycles(kripke, prefix[-1]):
                if not holds_on_lasso(formula, kripke, prefix[:-1], cycle):
                    return False, (prefix[:-1], cycle)
    return True, None


def lasso_as_kripke(kripke, prefix, cycle):
    """The lasso itself as a Kripke structure (positions as states)."""
    states = list(prefix) + list(cycle)
    n, m = len(states), len(prefix)
    succ = {i: [i + 1] for i in range(n - 1)}
    succ[n - 1] = [m]
    labels = {i: kripke.labels[s] for i, s in enumerate(states)}
    return Kripke(tuple(range(n)), labels, succ, (0,))


# --------------------------------------------------------- random instances

DEFAULT_ATOMS = ('p', 'q', 'r')


def random_formula(rng, depth, atoms=DEFAULT_ATOMS):
    if depth <= 0 or rng.random() < 0.25:
        roll = rng.random()
        if roll < 0.1:
            return TRUE
        if roll < 0.2:
            return FALSE
        return ('lit', rng.choice(atoms), rng.random() < 0.5)
    op = rng.choice(['not', 'and', 'or', 'X', 'U', 'R', 'F', 'G'])
    if op == 'not':
        return ('not', random_formula(rng, depth - 1, atoms))
    if op in ('and', 'or', 'U', 'R'):
        return (op, random_formula(rng, depth - 1, atoms),
                random_formula(rng, depth - 1, atoms))
    return (op, random_formula(rng, depth - 1, atoms))


def random_kripke(rng, n_states=None, atoms=DEFAULT_ATOMS):
    n = n_states if n_states is not None else rng.randint(2, 4)
    states = tuple(range(n))
    labels = {s: frozenset(a for a in atoms if rng.random() < 0.5) for s in states}
    succs = {}
    for s in states:
        m = rng.randint(1, min(3, n))
        succs[s] = tuple(sorted(rng.sample(states, m)))
    return Kripke(states, labels, succs, (0,))


def random_rho(rng, n=None, m=None, atoms=DEFAULT_ATOMS):
    """A lasso-shaped model: positions 0..n-1, cycle starting at m."""
    n = n if n is not None else rng.randint(2, 5)
    m = m if m is not None else rng.randint(1, n - 1)
    states = tuple(range(n))
    succ = {i: [i + 1] for i in range(n - 1)}
    succ[n - 1] = [m]
    labels = {i: frozenset(a for a in atoms if rng.random() < 0.5) for i in states}
    return Kripke(states, labels, succ, (0,))


def random_walk_lasso(rng, kripke):
    """A lasso found by a random walk: (prefix, cycle)."""
    state = rng.choice(kripke.initials)
    walk, first = [state], {state: 0}
    while True:
        state = rng.choice(kripke.succs[state])
        if state in first:
            j = first[state]
            return walk[:j], walk[j:]
        first[state] = len(walk)
        walk.append(state)


# ---------------------------------------------------------------------- demo

def format_lasso(lasso):
    prefix, cycle = lasso
    cyc = ' -> '.join(str(s) for s in cycle)
    if not prefix:
        return f'({cyc})*'
    return ' -> '.join(str(s) for s in prefix) + f' -> ({cyc})*'


def demo():
    model = Kripke(
        states=(0, 1, 2),
        labels={0: {'p'}, 1: set(), 2: set()},
        succs={0: [1], 1: [2], 2: [0]},
        initials=(0,),
    )
    print('model: 0 -> 1 -> 2 -> 0, with p true only in state 0')
    print()
    print(f'{"formula":<14}{"verdict":<8}{"GBA":>5}{"prod":>6}  witness')
    for text in ['G F p', 'F G p', 'G (p -> X !p)', '!p U G p', 'F p & F !p', 'G p']:
        f = parse(text)
        res = check(model, f)
        verdict = 'holds' if res.holds else 'FAILS'
        witness = format_lasso(res.lasso) if res.lasso else ''
        print(f'{text:<14}{verdict:<8}{res.gba_size:>5}{res.product_size:>6}  {witness}')


if __name__ == '__main__':
    demo()
