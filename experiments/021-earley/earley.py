#!/usr/bin/env python3
"""An Earley parser -- experiment 021.

The general context-free parser: it recognises any CFG -- left-recursive,
ambiguous, nullable -- with no grammar transformation, by keeping a chart of
*dotted items* ``(A -> alpha . beta, origin)`` at every input position and
running three moves to a fixpoint:

- **predict**: ``A -> alpha . B beta`` adds ``B -> . gamma`` for every
  production of B,
- **scan**: ``A -> alpha . a beta`` consumes terminal ``a`` and moves the
  item (dot advanced) into the next chart,
- **complete**: ``A -> alpha .`` (a finished rule from position ``origin``)
  advances every item in ``chart[origin]`` that was waiting for A.

A string is in the language iff the augmented start item ``S' -> S .`` with
origin 0 ends up in the final chart.

A grammar is ``dict[str, list[tuple[str, ...]]]``; keys are nonterminals,
everything else is a terminal. Tokens are whitespace-separated.

Dependency-free.
"""

from __future__ import annotations

import argparse


class ParseError(Exception):
    """A malformed grammar (e.g. unknown start symbol)."""


START = "S'"


def earley_recognize(grammar: dict[str, list[tuple[str, ...]]], start: str, tokens: list[str]) -> bool:
    """True iff ``tokens`` derives from ``start`` in ``grammar``."""
    if start not in grammar:
        raise ParseError(f"start symbol {start!r} is not defined")
    n = len(tokens)
    # chart[i] holds items (lhs, production, dot, origin) valid after i tokens.
    chart: list[set[tuple]] = [set() for _ in range(n + 1)]
    chart[0].add((START, (start,), 0, 0))

    for i in range(n + 1):
        # Fixpoint: completing against items added later in this same chart
        # (nullable rules complete at their own origin) must still work.
        changed = True
        while changed:
            changed = False
            for item in list(chart[i]):
                lhs, prod, dot, origin = item
                if dot < len(prod) and prod[dot] in grammar:
                    # Predict every production of the awaited nonterminal.
                    for alt in grammar[prod[dot]]:
                        new = (prod[dot], alt, 0, i)
                        if new not in chart[i]:
                            chart[i].add(new)
                            changed = True
                elif dot < len(prod):
                    # Scan: a terminal.
                    if i < n and tokens[i] == prod[dot]:
                        chart[i + 1].add((lhs, prod, dot + 1, origin))
                else:
                    # Complete: advance every item waiting for lhs at origin.
                    for (l2, p2, d2, o2) in list(chart[origin]):
                        if d2 < len(p2) and p2[d2] == lhs:
                            new = (l2, p2, d2 + 1, o2)
                            if new not in chart[i]:
                                chart[i].add(new)
                                changed = True

    return any(item == (START, (start,), 1, 0) for item in chart[n])


def span_recognize(grammar: dict[str, list[tuple[str, ...]]], start: str, tokens: list[str]) -> bool:
    """Reference recogniser: fixpoint over (nonterminal, i, j) spans.

    Deliberately a different algorithm from Earley -- a monotone closure:
    a span is derivable if some production's symbols can each derive
    consecutive sub-spans. Handles left recursion and epsilon by iterating
    to a fixpoint. Slow (O(n^3 * grammarsize * iterations)) but obviously
    correct, which is what a reference should be.
    """
    n = len(tokens)
    spans: set[tuple[str, int, int]] = set()
    changed = True
    while changed:
        changed = False
        for lhs, prods in grammar.items():
            for prod in prods:
                for i in range(n + 1):
                    ends = {i}
                    for sym in prod:
                        nxt: set[int] = set()
                        for e in ends:
                            if sym in grammar:
                                nxt |= {j for j in range(e, n + 1) if (sym, e, j) in spans}
                            elif e < n and tokens[e] == sym:
                                nxt.add(e + 1)
                        ends = nxt
                        if not ends:
                            break
                    for j in ends:
                        if (lhs, i, j) not in spans:
                            spans.add((lhs, i, j))
                            changed = True
    return (start, 0, n) in spans


GRAMMARS: dict[str, dict[str, list[tuple[str, ...]]]] = {
    # Balanced parentheses: S -> ( S ) S | nothing.
    "parens": {"S": [("(", "S", ")", "S"), ()]},
    # Classic left-recursive arithmetic.
    "arith": {
        "E": [("E", "+", "T"), ("T",)],
        "T": [("T", "*", "F"), ("F",)],
        "F": [("(", "E", ")"), ("n",)],
    },
    # Ambiguous on purpose: E -> E + E | n.
    "ambig": {"E": [("E", "+", "E"), ("n",)]},
}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("grammar", choices=sorted(GRAMMARS))
    parser.add_argument("text", help="input string (tokens separated by spaces)")
    args = parser.parse_args(argv)
    grammar = GRAMMARS[args.grammar]
    tokens = args.text.split()
    accepted = earley_recognize(grammar, next(iter(grammar)), tokens)
    print(f"{args.grammar}: {'accepted' if accepted else 'rejected'} -- {tokens}")


if __name__ == "__main__":
    main()
