#!/usr/bin/env python3
"""A resolution theorem prover with checked proofs -- experiment 037.

Complements 017 (DPLL SAT): resolution doesn't just say UNSAT, it *derives*
the empty clause from the input by resolving pairs of clauses on
complementary literals.

The interesting property is that the refutation is a **certificate**: the
prover emits every derivation step (clause, parent indices, pivot), and an
independent checker replays it:

- each parent index must precede the step,
- the pivot must be in one parent and its negation in the other,
- the derived clause must be *exactly* the resolvent,
- no tautologies, and the last clause must be the empty clause.

So a proof can be believed without believing the prover.

Search is a given-clause loop: pick the oldest unprocessed clause, resolve
it against everything known, keep new non-tautological clauses.

Dependency-free.
"""

from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass


class ResolutionError(Exception):
    """Misuse of the resolution rule."""


class ProofError(Exception):
    """A proof failed independent checking."""


def is_tautology(clause) -> bool:
    return any(-literal in clause for literal in clause)


# --------------------------------------------------------------------------
# Resolution
# --------------------------------------------------------------------------

def resolve(c1: frozenset, c2: frozenset, pivot: int) -> frozenset:
    """Resolve c1 and c2 on `pivot` (pivot in c1, -pivot in c2)."""
    if pivot not in c1 or -pivot not in c2:
        raise ResolutionError(f"pivot {pivot} not complementary in {set(c1)} / {set(c2)}")
    return (c1 - {pivot}) | (c2 - {-pivot})


@dataclass(frozen=True)
class Step:
    clause: frozenset
    parent1: int | None = None
    parent2: int | None = None
    pivot: int | None = None

    def is_axiom(self) -> bool:
        return self.parent1 is None


@dataclass(frozen=True)
class Proof:
    steps: tuple[Step, ...]


# --------------------------------------------------------------------------
# Prover (records the derivation)
# --------------------------------------------------------------------------

def prove(clauses, max_steps: int = 20000) -> Proof | None:
    """Refute `clauses` by resolution; None if saturated without a refutation."""
    known: list[Step] = []
    index: dict[frozenset, int] = {}
    for clause in clauses:
        clause = frozenset(clause)
        if is_tautology(clause):
            continue
        if clause not in index:
            index[clause] = len(known)
            known.append(Step(clause))
    if frozenset() in index:
        return Proof(tuple(known))
    queue = deque(index.values())
    steps = 0
    while queue and steps < max_steps:
        i = queue.popleft()
        ci = known[i].clause
        j = 0
        while j < len(known):
            if j == i:
                j += 1
                continue
            cj = known[j].clause
            for pivot in ci:
                if -pivot not in cj:
                    continue
                steps += 1
                resolvent = resolve(ci, cj, pivot)
                if is_tautology(resolvent) or resolvent in index:
                    continue
                index[resolvent] = len(known)
                known.append(Step(resolvent, i, j, pivot))
                if not resolvent:
                    return Proof(tuple(known))
                queue.append(len(known) - 1)
            j += 1
    return None


# --------------------------------------------------------------------------
# Independent checker
# --------------------------------------------------------------------------

def check(proof: Proof) -> bool:
    """Replay the proof from scratch; raise ProofError on the first bad step."""
    verified: list[frozenset] = []
    for i, step in enumerate(proof.steps):
        if step.is_axiom():
            if is_tautology(step.clause):
                raise ProofError(f"step {i}: axiom is a tautology")
            verified.append(step.clause)
            continue
        p1, p2, pivot = step.parent1, step.parent2, step.pivot
        if p1 is None or p2 is None or pivot is None:
            raise ProofError(f"step {i}: malformed derivation step")
        if p1 >= i or p2 >= i:
            raise ProofError(f"step {i}: parent does not precede it")
        c1, c2 = verified[p1], verified[p2]
        if pivot not in c1 or -pivot not in c2:
            raise ProofError(f"step {i}: pivot {pivot} is not complementary")
        expected = (c1 - {pivot}) | (c2 - {-pivot})
        if step.clause != expected:
            raise ProofError(f"step {i}: clause is not the resolvent of its parents")
        if is_tautology(step.clause):
            raise ProofError(f"step {i}: derived a tautology")
        verified.append(step.clause)
    if not verified or verified[-1] != frozenset():
        raise ProofError("proof does not end in the empty clause")
    return True


def prune(proof: Proof) -> Proof:
    """Keep only the steps the refutation actually depends on."""
    steps = proof.steps
    needed: set[int] = set()
    stack = [len(steps) - 1]
    while stack:
        i = stack.pop()
        if i in needed:
            continue
        needed.add(i)
        step = steps[i]
        if step.parent1 is not None and step.parent2 is not None:
            stack.extend([step.parent1, step.parent2])
    mapping = {old: new for new, old in enumerate(sorted(needed))}
    kept = []
    for old in sorted(needed):
        step = steps[old]
        if step.is_axiom():
            kept.append(Step(step.clause))
        else:
            p1, p2, pivot = step.parent1, step.parent2, step.pivot
            if p1 is None or p2 is None or pivot is None:
                raise ValueError("malformed derivation step")
            kept.append(Step(step.clause, mapping[p1], mapping[p2], pivot))
    return Proof(tuple(kept))


# --------------------------------------------------------------------------
# Reference: brute-force satisfiability, and DIMACS
# --------------------------------------------------------------------------

def satisfiable(clauses) -> bool:
    import itertools
    variables = sorted({abs(literal) for clause in clauses for literal in clause})
    for bits in itertools.product([False, True], repeat=len(variables)):
        assignment = dict(zip(variables, bits))
        if all(any(assignment[abs(lit)] == (lit > 0) for lit in clause) for clause in clauses):
            return True
    return False


def parse_dimacs(text: str) -> list[frozenset]:
    clauses = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "cp":
            continue
        literals = [int(token) for token in line.split()]
        clause = frozenset(lit for lit in literals if lit != 0)
        clauses.append(clause)  # an empty clause (line "0") means UNSAT: keep it
    return clauses


def pigeonhole(pigeons: int, holes: int) -> list[frozenset]:
    """Every pigeon in a hole, no two pigeons in the same hole -- unsatisfiable
    when pigeons > holes."""
    var = lambda p, h: p * holes + h + 1  # noqa: E731
    clauses = [frozenset(var(p, h) for h in range(holes)) for p in range(pigeons)]
    for h in range(holes):
        for p1 in range(pigeons):
            for p2 in range(p1 + 1, pigeons):
                clauses.append(frozenset({-var(p1, h), -var(p2, h)}))
    return clauses


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dimacs", nargs="?", help="DIMACS file (default: pigeonhole 3,2)")
    parser.add_argument("--proof", action="store_true", help="print the pruned proof")
    args = parser.parse_args(argv)
    if args.dimacs:
        clauses = parse_dimacs(open(args.dimacs, encoding="utf-8").read())
    else:
        clauses = pigeonhole(3, 2)
    proof = prove(clauses)
    if proof is None:
        print("SAT (no refutation found)")
        return
    small = prune(proof)
    check(small)
    print(f"UNSAT -- refutation with {len(small.steps)} steps (checked)")
    if args.proof:
        for i, step in enumerate(small.steps):
            if step.is_axiom():
                print(f"{i:>3}  axiom            {set(step.clause)}")
            else:
                print(f"{i:>3}  {set(step.clause)}  <- {step.parent1} + {step.parent2} on {step.pivot}")


if __name__ == "__main__":
    main()
