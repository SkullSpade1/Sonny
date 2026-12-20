#!/usr/bin/env python3
"""Ordered binary decision diagrams -- experiment 028.

A BDD is a canonical representation of a boolean function: a rooted DAG
of decision nodes ``(var, lo, hi)`` meaning "if var then hi else lo",
kept reduced (no node with lo == hi, no duplicate nodes) and ordered
(every variable appears at most once on any root-to-leaf path, in a fixed
order).

The two properties that make them worth implementing:

* **Canonicity** -- under a fixed variable order, two functions are equal
  exactly when their BDD roots are the same node id.  Equivalence
  checking is pointer equality.
* **Sharing** -- operations are memoised on (op, node, node), so
  ``apply`` of the same pair of subfunctions is computed once, and equal
  subfunctions are literally the same node.

Operations implemented: all 16 binary boolean ops (as truth-table
integers) via the classic ``apply``, negation, restriction (cofactor),
evaluation under an assignment, satisfiability counting (#SAT with free
variables accounted for), and a satisfying-assignment witness.

The tests cross-check every construction against two independent
engines: truth tables for small variable counts, and for counting, the
combinatorics of the two demo problems (n-queens solutions, pigeonhole
injections).

Dependency-free.
"""

from __future__ import annotations

import argparse
import random

FALSE, TRUE = 0, 1

# Binary ops as 4-bit truth tables: bit ((a << 1) | b) is op(a, b).
AND = 0b1000
OR = 0b1110
XOR = 0b0110
IMPLIES = 0b1011   # a -> b
EQUIV = 0b1001    # a <-> b


def truth(op: int, a: int, b: int) -> int:
    """Apply a 4-bit truth table to two boolean values."""
    return (op >> ((a << 1) | b)) & 1


COMMUTATIVE = frozenset(
    op for op in range(16) if all(truth(op, a, b) == truth(op, b, a)
                                for a in (0, 1) for b in (0, 1))
)


class BDD:
    """A reduced ordered BDD over a fixed list of variables."""

    def __init__(self, order: list[str]):
        if len(set(order)) != len(order):
            raise ValueError("variable order has duplicates")
        self.order = list(order)
        self.level = {name: i for i, name in enumerate(self.order)}
        # Nodes are (level, lo, hi); ids 0 and 1 are the terminals, whose
        # level is "beyond every variable" so min-level logic treats them
        # as sitting below all decision nodes.
        self.nodes: list[tuple[int, int, int]] = [(len(self.order), 0, 0)] * 2
        self.unique: dict[tuple[int, int, int], int] = {}
        self._apply_cache: dict[tuple[int, int, int], int] = {}
        self._restrict_cache: dict[tuple[int, int, int], int] = {}

    # -- construction ----------------------------------------------------

    def _mk(self, level: int, lo: int, hi: int) -> int:
        if lo == hi:
            return lo
        key = (level, lo, hi)
        node = self.unique.get(key)
        if node is None:
            node = len(self.nodes)
            self.nodes.append((level, lo, hi))
            self.unique[key] = node
        return node

    def var(self, name: str) -> int:
        return self._mk(self.level[name], FALSE, TRUE)

    @property
    def node_count(self) -> int:
        return len(self.nodes) - 2

    # -- operations ------------------------------------------------------

    def apply(self, op: int, u: int, v: int) -> int:
        """Combine two BDDs with a binary truth-table op."""
        if op in COMMUTATIVE and u > v:
            u, v = v, u
        key = (op, u, v)
        cached = self._apply_cache.get(key)
        if cached is not None:
            return cached

        if u <= 1 and v <= 1:
            result = truth(op, u, v)
        elif u == v:
            # op(a, a) is either constant, a, or not a -- decided by op's
            # behaviour on the two boolean values.
            at0, at1 = truth(op, 0, 0), truth(op, 1, 1)
            if (at0, at1) == (0, 0):
                result = FALSE
            elif (at0, at1) == (1, 1):
                result = TRUE
            elif (at0, at1) == (0, 1):
                result = u
            else:
                result = self.neg(u)
        else:
            top = min(self._level(u), self._level(v))
            u0, u1 = self._children(u, top)
            v0, v1 = self._children(v, top)
            lo = self.apply(op, u0, v0)
            hi = self.apply(op, u1, v1)
            result = self._mk(top, lo, hi)

        self._apply_cache[key] = result
        return result

    def _level(self, node: int) -> int:
        return self.nodes[node][0]

    def _children(self, node: int, top: int) -> tuple[int, int]:
        level, lo, hi = self.nodes[node]
        return (lo, hi) if level == top else (node, node)

    def neg(self, u: int) -> int:
        return self.apply(XOR, u, TRUE)

    def conj(self, u: int, v: int) -> int:
        return self.apply(AND, u, v)

    def disj(self, u: int, v: int) -> int:
        return self.apply(OR, u, v)

    def restrict(self, u: int, name: str, value: bool) -> int:
        """Cofactor: fix one variable to a value."""
        level = self.level[name]
        key = (u, level, int(value))
        cached = self._restrict_cache.get(key)
        if cached is not None:
            return cached
        if u <= 1:
            result = u
        else:
            node_level, lo, hi = self.nodes[u]
            if node_level == level:
                result = self.restrict(hi if value else lo, name, value)
            else:
                new_lo = self.restrict(lo, name, value)
                new_hi = self.restrict(hi, name, value)
                result = self._mk(node_level, new_lo, new_hi)
        self._restrict_cache[key] = result
        return result

    # -- queries ---------------------------------------------------------

    def evaluate(self, u: int, assignment: dict[str, bool]) -> bool:
        while u > 1:
            level, lo, hi = self.nodes[u]
            u = hi if assignment[self.order[level]] else lo
        return bool(u)

    def equivalent(self, u: int, v: int) -> bool:
        """Canonicity: equivalence is pointer equality."""
        return u == v

    def count_sat(self, u: int, n: int | None = None) -> int:
        """Number of satisfying assignments over the first n variables."""
        n = len(self.order) if n is None else n
        memo: dict[int, int] = {}

        def below(node: int) -> int:
            # models over the variables strictly below this node's level
            if node == FALSE:
                return 0
            if node == TRUE:
                return 1
            if node in memo:
                return memo[node]
            level, lo, hi = self.nodes[node]
            lo_level = self.nodes[lo][0] if lo > 1 else n
            hi_level = self.nodes[hi][0] if hi > 1 else n
            total = ((1 << (lo_level - level - 1)) * below(lo)
                     + (1 << (hi_level - level - 1)) * below(hi))
            memo[node] = total
            return total

        if u <= 1:
            return (1 << n) if u == TRUE else 0
        return (1 << self.nodes[u][0]) * below(u)

    def any_sat(self, u: int) -> dict[str, bool] | None:
        """A satisfying assignment (possibly partial), or None."""
        if u == FALSE:
            return None
        assignment: dict[str, bool] = {}
        while u > 1:
            level, lo, hi = self.nodes[u]
            if hi != FALSE:
                assignment[self.order[level]] = True
                u = hi
            else:
                assignment[self.order[level]] = False
                u = lo
        return assignment


# --------------------------------------------------------------------------
# Formulas: a tiny AST, compiled to BDDs and evaluated independently
# --------------------------------------------------------------------------

def compile_expr(bdd: BDD, expr: tuple) -> int:
    kind = expr[0]
    if kind == "var":
        return bdd.var(expr[1])
    if kind == "not":
        return bdd.neg(compile_expr(bdd, expr[1]))
    left = compile_expr(bdd, expr[1])
    right = compile_expr(bdd, expr[2])
    ops = {"and": AND, "or": OR, "xor": XOR, "imp": IMPLIES}
    return bdd.apply(ops[kind], left, right)


def eval_expr(expr: tuple, env: dict[str, bool]) -> bool:
    """Independent reference engine: evaluate the AST directly."""
    kind = expr[0]
    if kind == "var":
        return env[expr[1]]
    if kind == "not":
        return not eval_expr(expr[1], env)
    a = eval_expr(expr[1], env)
    b = eval_expr(expr[2], env)
    if kind == "and":
        return a and b
    if kind == "or":
        return a or b
    if kind == "xor":
        return a != b
    return (not a) or b


def random_expr(rng: random.Random, variables: list[str], depth: int) -> tuple:
    if depth == 0 or rng.random() < 0.3:
        return ("var", rng.choice(variables))
    kind = rng.choice(["not", "and", "or", "xor", "imp"])
    if kind == "not":
        return ("not", random_expr(rng, variables, depth - 1))
    return (kind, random_expr(rng, variables, depth - 1),
            random_expr(rng, variables, depth - 1))


def all_assignments(variables: list[str]):
    for bits in range(1 << len(variables)):
        yield {name: bool((bits >> i) & 1) for i, name in enumerate(variables)}


# --------------------------------------------------------------------------
# Demo problems: counting is cross-checked by combinatorics
# --------------------------------------------------------------------------

def _at_most_one(bdd: BDD, nodes: list[int]) -> int:
    root = TRUE
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            root = bdd.conj(root, bdd.neg(bdd.conj(nodes[i], nodes[j])))
    return root


def queens_bdd(n: int) -> tuple[BDD, int]:
    """n-queens as a BDD: one queen per column, at most one per line."""
    bdd = BDD([f"q{c}_{r}" for c in range(n) for r in range(n)])
    q = {(c, r): bdd.var(f"q{c}_{r}") for c in range(n) for r in range(n)}

    root = TRUE
    for c in range(n):
        column = [q[c, r] for r in range(n)]
        at_least_one = FALSE
        for node in column:
            at_least_one = bdd.disj(at_least_one, node)
        root = bdd.conj(root, at_least_one)
        root = bdd.conj(root, _at_most_one(bdd, column))
    for r in range(n):
        root = bdd.conj(root, _at_most_one(bdd, [q[c, r] for c in range(n)]))
    for d in range(-(n - 1), n):          # diagonals, r - c == d
        cells = [q[c, r] for c in range(n) for r in range(n) if r - c == d]
        root = bdd.conj(root, _at_most_one(bdd, cells))
    for s in range(2 * n - 1):            # anti-diagonals, r + c == s
        cells = [q[c, r] for c in range(n) for r in range(n) if r + c == s]
        root = bdd.conj(root, _at_most_one(bdd, cells))
    return bdd, root


def php_bdd(pigeons: int, holes: int) -> tuple[BDD, int]:
    """Pigeonhole principle: every pigeon in a hole, no hole shared."""
    bdd = BDD([f"p{i}_{h}" for i in range(pigeons) for h in range(holes)])
    p = {(i, h): bdd.var(f"p{i}_{h}") for i in range(pigeons) for h in range(holes)}
    root = TRUE
    for i in range(pigeons):
        clause = FALSE
        for h in range(holes):
            clause = bdd.disj(clause, p[i, h])
        root = bdd.conj(root, clause)
        root = bdd.conj(root, _at_most_one(bdd, [p[i, h] for h in range(holes)]))
    for h in range(holes):
        root = bdd.conj(root, _at_most_one(bdd, [p[i, h] for i in range(pigeons)]))
    return bdd, root


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="ordered binary decision diagrams")
    sub = parser.add_subparsers(dest="command", required=True)
    queens = sub.add_parser("queens", help="count n-queens solutions")
    queens.add_argument("n", type=int)
    php = sub.add_parser("php", help="count pigeonhole assignments")
    php.add_argument("pigeons", type=int)
    php.add_argument("holes", type=int)
    args = parser.parse_args(argv)

    if args.command == "queens":
        bdd, root = queens_bdd(args.n)
        print(f"{args.n}-queens: {bdd.count_sat(root)} solutions; "
              f"BDD has {bdd.node_count} nodes")
    else:
        bdd, root = php_bdd(args.pigeons, args.holes)
        print(f"PHP({args.pigeons} pigeons, {args.holes} holes): "
              f"{bdd.count_sat(root)} assignments; BDD has {bdd.node_count} nodes")


if __name__ == "__main__":
    main()
