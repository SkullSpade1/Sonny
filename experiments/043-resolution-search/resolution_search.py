#!/usr/bin/env python3
"""Resolution with subsumption and hyper-resolution -- experiment 043.

Depth on 037 (a resolution prover whose refutations are checked by an
independent checker). Two classical refinements of the calculus:

- **Subsumption**: clause C subsumes D when C is a subset of D (C is the
  stronger statement: every model of C satisfies D). D is then redundant
  and leaves the search. The certificate stays append-only -- a deleted
  clause keeps its step so later parents can still point at it -- but it
  is never selected as a given clause again, and no clause subsumed by an
  active one is ever added.

- **Hyper-resolution**: a single inference resolves a *nucleus* (a clause
  with negative literals) against several *electrons* (positive clauses),
  removing all the nucleus's negative literals at once. It is elaborated
  into a chain of ordinary binary resolution steps, so the checker --
  which knows nothing about the hyper rule -- still verifies the whole
  certificate. The rule is trusted only as far as the chain is checked.

  Positive hyper-resolution is complete on Horn clause sets (it is SLD
  resolution, the engine under Prolog): on non-Horn input it is a
  heuristic, not a strategy.

Both refinements must preserve the SAT/UNSAT verdict, and the empirical
question is whether they shrink the search on the pigeonhole family.

Dependency-free.
"""

from __future__ import annotations

import argparse
import itertools
from collections import deque
from dataclasses import dataclass


class ResolutionError(Exception):
    """Misuse of the resolution rule."""


class ProofError(Exception):
    """A proof failed independent checking."""


def is_tautology(clause) -> bool:
    return any(-literal in clause for literal in clause)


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
# Independent checker -- same contract as 037: it replays the derivation and
# trusts nothing the prover claims.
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
# Prover: given-clause saturation with subsumption and hyper-resolution
# --------------------------------------------------------------------------

@dataclass
class Stats:
    clauses: int = 0        # clauses admitted to the search
    resolutions: int = 0    # binary resolutions attempted
    hyper: int = 0          # completed hyper-resolution chains
    subsumed: int = 0       # candidate clauses rejected as subsumed
    deleted: int = 0        # active clauses removed by subsumption


class Prover:
    """Given-clause saturation; every inference is recorded as a Step."""

    def __init__(self, clauses, subsumption: bool = True, hyper: bool = False,
                 binary: bool = True, max_steps: int = 20000):
        self.subsumption = subsumption
        self.hyper = hyper
        self.binary = binary
        self.max_steps = max_steps
        self.steps: list[Step] = []
        self.index: dict[frozenset, int] = {}
        self.active: set[int] = set()     # steps still in the search
        self.queue: deque[int] = deque()
        self.stats = Stats()
        self.refutation: int | None = None
        for clause in clauses:
            self._consider(frozenset(clause), None, None, None)

    # -- bookkeeping -------------------------------------------------------

    def _admit(self, clause: frozenset) -> bool:
        """True when `clause` should enter the search: new and not subsumed."""
        if is_tautology(clause) or clause in self.index:
            return False
        if self.subsumption and any(self.steps[j].clause <= clause for j in self.active):
            self.stats.subsumed += 1
            return False
        return True

    def _register(self, idx: int) -> None:
        clause = self.steps[idx].clause
        self.index[clause] = idx
        self.active.add(idx)
        self.queue.append(idx)
        self.stats.clauses += 1
        if self.subsumption:
            gone = [j for j in self.active if j != idx and clause < self.steps[j].clause]
            for j in gone:
                self.active.discard(j)
            self.stats.deleted += len(gone)
        if not clause:
            self.refutation = idx

    def _consider(self, clause: frozenset, p1, p2, pivot) -> int | None:
        if not self._admit(clause):
            return None
        idx = len(self.steps)
        self.steps.append(Step(clause, p1, p2, pivot))
        self._register(idx)
        return idx

    def proof(self) -> Proof:
        return Proof(tuple(self.steps))

    # -- inferences ----------------------------------------------------------

    def hyper_resolve(self, nucleus_idx: int) -> int | None:
        """Resolve a nucleus against positive electrons until no negative
        literal is left. The chain is emitted as ordinary resolution steps;
        returns the step index of the final clause (None when not applicable)."""
        nucleus = self.steps[nucleus_idx].clause
        negatives = sorted(literal for literal in nucleus if literal < 0)
        if not negatives:
            return None
        plan: list[tuple[int, int]] = []  # (positive literal, electron step)
        for negative in negatives:
            wanted = -negative
            electron = None
            for j in sorted(self.active):
                candidate = self.steps[j].clause
                if j != nucleus_idx and wanted in candidate and all(lit > 0 for lit in candidate):
                    electron = j
                    break
            if electron is None:
                return None
            plan.append((wanted, electron))
        predicted = nucleus
        for wanted, electron in plan:
            predicted = (predicted - {-wanted}) | (self.steps[electron].clause - {wanted})
        if not self._admit(predicted):
            return None
        current = nucleus_idx
        for wanted, electron in plan:
            resolvent = resolve(self.steps[electron].clause, self.steps[current].clause, wanted)
            idx = len(self.steps)
            self.steps.append(Step(resolvent, electron, current, wanted))
            current = idx
        self.stats.hyper += 1
        self._register(current)
        return current

    def run(self) -> Proof | None:
        """Saturate. Returns a Proof containing the empty clause, or None."""
        while self.queue:
            if self.refutation is not None:
                return self.proof()
            i = self.queue.popleft()
            if i not in self.active or self.refutation is not None:
                continue
            ci = self.steps[i].clause
            if self.binary:
                for j in sorted(self.active):
                    if j == i or j not in self.active:
                        continue
                    cj = self.steps[j].clause
                    for pivot in sorted(ci):
                        if -pivot not in cj:
                            continue
                        self.stats.resolutions += 1
                        self._consider(resolve(ci, cj, pivot), i, j, pivot)
                        if self.refutation is not None:
                            return self.proof()
            if self.hyper:
                self.hyper_resolve(i)
                if self.refutation is not None:
                    return self.proof()
            if len(self.steps) > self.max_steps:
                return None
        return self.proof() if self.refutation is not None else None


# --------------------------------------------------------------------------
# Reference: brute-force satisfiability, DIMACS, pigeonhole
# --------------------------------------------------------------------------

def satisfiable(clauses) -> bool:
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
        clauses.append(frozenset(lit for lit in literals if lit != 0))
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

MODES = [
    # label, subsumption, hyper, binary
    ("plain", False, False, True),
    ("subsumption", True, False, True),
    ("subsumption+hyper", True, True, True),
    ("hyper only", True, True, False),
]

HORN_CHAIN = [frozenset({-1, 2}), frozenset({-2, 3}), frozenset({1}), frozenset({-3})]


def report(label: str, clauses, subsumption: bool, hyper: bool, binary: bool) -> Proof | None:
    prover = Prover(clauses, subsumption=subsumption, hyper=hyper, binary=binary)
    proof = prover.run()
    if proof is None:
        print(f"{label:<18} no refutation (SAT or step limit)")
        return None
    small = prune(proof)
    check(small)
    stats = prover.stats
    print(f"{label:<18} UNSAT  proof {len(small.steps):>3} steps  clauses {stats.clauses:>3}  "
          f"resolutions {stats.resolutions:>4}  hyper {stats.hyper:>3}  "
          f"subsumed {stats.subsumed:>3}  deleted {stats.deleted:>3}")
    return small


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dimacs", nargs="?", help="DIMACS file (default: pigeonhole 3,2)")
    parser.add_argument("--proof", action="store_true", help="print the smallest pruned proof")
    args = parser.parse_args(argv)
    if args.dimacs:
        with open(args.dimacs, encoding="utf-8") as handle:
            clauses = parse_dimacs(handle.read())
        groups = [("", clauses)]
    else:
        clauses = pigeonhole(3, 2)
        groups = [("pigeonhole(3,2):", clauses),
                  ("horn chain (hyper is complete here):", HORN_CHAIN)]
    best = None
    for title, group in groups:
        if title:
            print(title)
        for label, subsumption, hyper, binary in MODES:
            small = report(label, group, subsumption, hyper, binary)
            if small is not None and (best is None or len(small.steps) < len(best.steps)):
                best = small
    if args.proof and best is not None:
        for i, step in enumerate(best.steps):
            if step.is_axiom():
                print(f"{i:>3}  axiom            {set(step.clause)}")
            else:
                print(f"{i:>3}  {set(step.clause)}  <- {step.parent1} + {step.parent2} on {step.pivot}")


if __name__ == "__main__":
    main()
