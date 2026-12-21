#!/usr/bin/env python3
"""Linearizability checking -- experiment 055.

Two independent checkers for one definition:

- ``wing_gong`` (after Wing & Gong, 1993): depth-first search over
  abstract states.  At each step it may run any pending operation that no
  other pending operation must precede in real time, and it memoises dead
  ends on ``(state, pending)``.  Returns a witness linearisation when one
  exists.
- ``brute_force``: the definition, written out literally -- every
  permutation of the operations, filtered to those respecting real-time
  order, replayed against the sequential specification.

The contract the tests hold: the two agree on every history, and every
witness returned replays to exactly the observed results.

A history is a list of ``Op``s.  Real-time order is interval order:
``a`` precedes ``b`` iff ``a.end < b.start``.  The sequential
specification is a ``Spec``: an initial state and a ``step`` that maps
``(state, op)`` to ``(result, new_state)`` or ``None`` when the operation
is not allowed.

Specifications here: a register, a queue and a set.  Random histories are
generated from legal sequential executions with non-decreasing start
times -- so the execution order is always a legal linearisation -- and
then optionally corrupted by swapping two operations' results, which may
or may not destroy linearizability.

Dependency-free.
"""

from __future__ import annotations

import argparse
import itertools
import random
from typing import NamedTuple


# --------------------------------------------------------------------------
# History and specification model
# --------------------------------------------------------------------------

class Op(NamedTuple):
    """One completed operation: invoke at ``start``, respond at ``end``."""

    proc: int
    kind: str
    args: tuple
    result: object
    start: int
    end: int


def precedes(a: Op, b: Op) -> bool:
    """Real-time order: a responded before b was invoked."""
    return a.end < b.start


class Spec:
    """A sequential specification.  Subclasses define ``initial``/``step``."""

    name = "spec"

    def initial(self):
        raise NotImplementedError

    def step(self, state, op: Op):
        """Return ``(result, new_state)`` or ``None`` if ``op`` is illegal."""
        raise NotImplementedError

    def random_op(self, rng: random.Random, state) -> tuple[str, tuple]:
        """A random operation to try next from ``state``."""
        raise NotImplementedError


class Register(Spec):
    """Single integer register, initial value 0."""

    name = "register"

    def initial(self) -> int:
        return 0

    def step(self, state: int, op: Op):
        if op.kind == "write":
            return "ok", op.args[0]
        if op.kind == "read":
            return state, state
        return None

    def random_op(self, rng, state):
        if rng.random() < 0.5:
            return "write", (rng.randrange(3),)
        return "read", ()


class Queue(Spec):
    """FIFO queue; deq on empty returns ``"empty"``."""

    name = "queue"

    def initial(self) -> tuple:
        return ()

    def step(self, state: tuple, op: Op):
        if op.kind == "enq":
            return "ok", state + (op.args[0],)
        if op.kind == "deq":
            if not state:
                return "empty", state
            return state[0], state[1:]
        return None

    def random_op(self, rng, state):
        if rng.random() < 0.5 or not state:
            return "enq", (rng.randrange(3),)
        return "deq", ()


class Set(Spec):
    """Set of small integers; contains returns a bool."""

    name = "set"

    def initial(self) -> frozenset:
        return frozenset()

    def step(self, state: frozenset, op: Op):
        v = op.args[0]
        if op.kind == "add":
            return "ok", state | {v}
        if op.kind == "remove":
            return "ok", state - {v}
        if op.kind == "contains":
            return v in state, state
        return None

    def random_op(self, rng, state):
        kind = rng.choice(("add", "remove", "contains"))
        return kind, (rng.randrange(3),)


SPECS = (Register, Queue, Set)


# --------------------------------------------------------------------------
# The two checkers
# --------------------------------------------------------------------------

def _predecessor_masks(history: list[Op]) -> list[int]:
    """``preds[i]`` is the bitmask of operations that must run before ``i``."""
    n = len(history)
    preds = [0] * n
    for i in range(n):
        for j in range(n):
            if precedes(history[j], history[i]):
                preds[i] |= 1 << j
    return preds


def wing_gong(history: list[Op], spec: Spec, memo: bool = True):
    """Wing & Gong linearizability search.

    Returns a witness linearisation (list of history indices) or ``None``.
    With ``memo=False`` the dead-end cache is disabled -- same answer,
    more work -- which is what the tests use to check the cache.
    """
    n = len(history)
    preds = _predecessor_masks(history)
    failed: set = set()
    path: list[int] = []

    def dfs(state, pending: int) -> bool:
        if pending == 0:
            return True
        key = (state, pending)
        if memo and key in failed:
            return False
        # Only operations whose pending predecessors are all done may run.
        for i in range(n):
            bit = 1 << i
            if not pending & bit or preds[i] & pending:
                continue
            step = spec.step(state, history[i])
            if step is None:
                continue
            result, new_state = step
            if result != history[i].result:
                continue
            path.append(i)
            if dfs(new_state, pending & ~bit):
                return True
            path.pop()
        if memo:
            failed.add(key)
        return False

    if dfs(spec.initial(), (1 << n) - 1):
        return list(path)
    return None


def brute_force(history: list[Op], spec: Spec):
    """The definition: every real-time-respecting permutation, replayed."""
    n = len(history)
    preds = _predecessor_masks(history)
    for perm in itertools.permutations(range(n)):
        seen = 0
        for i in perm:
            if preds[i] & ~seen:
                break  # a predecessor has not run yet: not a valid order
            seen |= 1 << i
        else:
            state = spec.initial()
            for i in perm:
                step = spec.step(state, history[i])
                if step is None or step[0] != history[i].result:
                    break
                state = step[1]
            else:
                return list(perm)
    return None


def replay(history: list[Op], spec: Spec, order: list[int]) -> bool:
    """Check a proposed linearisation: a real-time-respecting permutation
    whose results match the history exactly."""
    n = len(history)
    if sorted(order) != list(range(n)):
        return False
    pos = {i: k for k, i in enumerate(order)}
    for i in range(n):
        for j in range(n):
            if precedes(history[j], history[i]) and pos[j] > pos[i]:
                return False
    state = spec.initial()
    for i in order:
        step = spec.step(state, history[i])
        if step is None or step[0] != history[i].result:
            return False
        state = step[1]
    return True


# --------------------------------------------------------------------------
# Random histories
# --------------------------------------------------------------------------

def random_history(spec: Spec, rng: random.Random, n_ops: int) -> list[Op]:
    """A legal sequential execution with non-decreasing start times.

    Start times only move forward, so if op A precedes op B in the
    execution then ``B.end >= B.start >= A.start`` -- B never responds
    before A is invoked, and the execution order is a valid linearisation
    of the recorded history.
    """
    state = spec.initial()
    ops: list[Op] = []
    t = 0
    for _ in range(n_ops):
        kind, args = spec.random_op(rng, state)
        probe = Op(proc=0, kind=kind, args=args, result=None, start=0, end=0)
        step = spec.step(state, probe)
        assert step is not None
        result, state = step
        start = t + rng.choice((0, 0, 1, 1, 2))
        end = start + rng.choice((1, 1, 2, 3))
        ops.append(Op(rng.randrange(2), kind, args, result, start, end))
        t = start
    return ops


def corrupt(history: list[Op], rng: random.Random) -> list[Op]:
    """Perturb one operation: a different result, or different arguments.

    Swapping results only works where a kind's results can differ; for
    kinds whose result is always the same token (``enq``/``add``...) the
    argument is shifted instead, which can equally break linearizability
    (a later ``deq`` returning the value that was never enqueued).
    """
    out = list(history)
    i = rng.randrange(len(out))
    op = out[i]
    others = [
        o.result
        for j, o in enumerate(history)
        if j != i and o.kind == op.kind and o.result != op.result
    ]
    if others and rng.random() < 0.7:
        out[i] = op._replace(result=rng.choice(others))
    elif op.args:
        out[i] = op._replace(args=((op.args[0] + rng.choice((1, 2))) % 3,))
    else:
        out[i] = op._replace(result=rng.choice((0, 1, 2)))
    return out


# --------------------------------------------------------------------------
# Pretty printing
# --------------------------------------------------------------------------

def format_history(history: list[Op]) -> str:
    lines = []
    for i, op in enumerate(history):
        args = "(" + ", ".join(map(str, op.args)) + ")" if op.args else ""
        lines.append(
            f"  [{i}] p{op.proc} {op.kind}{args} -> {op.result!r}"
            f"  [{op.start}, {op.end}]"
        )
    return "\n".join(lines)


def format_order(history: list[Op], order: list[int]) -> str:
    parts = []
    for i in order:
        op = history[i]
        args = "(" + ", ".join(map(str, op.args)) + ")" if op.args else ""
        parts.append(f"{op.kind}{args}={op.result!r}")
    return " ; ".join(parts)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--rounds", type=int, default=40)
    args = parser.parse_args(argv)

    print("random histories per spec (n in 3..6): both checkers must agree")
    for k, spec_cls in enumerate(SPECS):
        spec = spec_cls()
        rng = random.Random(args.seed + k)
        yes = no = 0
        for _ in range(args.rounds):
            h = random_history(spec, rng, rng.randrange(3, 7))
            if rng.random() < 0.5:
                h = corrupt(h, rng)
            a = wing_gong(h, spec)
            b = brute_force(h, spec)
            assert (a is None) == (b is None), (spec.name, h, a, b)
            yes += a is not None
            no += a is None
        print(f"  {spec.name:<8} linearizable {yes:>3}   not {no:>3}   agree on all")

    print()
    print("the classic lost-update register history (Herlihy & Wing):")
    hw = [
        Op(0, "write", (1,), "ok", 0, 1),
        Op(1, "write", (2,), "ok", 0, 2),
        Op(0, "read", (), 2, 3, 4),
        Op(1, "read", (), 1, 3, 5),
    ]
    print(format_history(hw))
    print(f"  wing-gong:  {wing_gong(hw, Register())}")
    print(f"  brute-force: {brute_force(hw, Register())}")

    print()
    print("a linearizable history and its witness:")
    rng = random.Random(3)
    h = random_history(Register(), rng, 8)
    w = wing_gong(h, Register())
    print(format_history(h))
    print(f"  witness replays: {replay(h, Register(), w)}")
    print(f"  {format_order(h, w)}")


if __name__ == "__main__":
    main()
