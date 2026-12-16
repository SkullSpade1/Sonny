#!/usr/bin/env python3
"""Turing machine explorer -- experiment 003.

A tape, a head, a table of rules: the smallest complete model of
computation. This module runs machines defined as plain dicts, keeps a
step-by-step trace, and ships two classic machines -- binary increment
and unary doubling.

Dependency-free and deterministic.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field

BLANK = "_"
HALT = "HALT"

# (state, read_symbol) -> (write_symbol, "L"|"R", next_state)
Machine = dict[str, dict[str, tuple[str, str, str]]]


@dataclass
class Result:
    """Outcome of a run, plus a rendered trace of every configuration."""

    halted: bool          # True if no rule applied; False if max_steps ran out
    steps: int            # number of moves actually made
    state: str            # machine state at the end
    head: int             # final head position (tape is indexed by ints)
    cells: dict[int, str] = field(default_factory=dict)
    trace: list[str] = field(default_factory=list)

    def tape_string(self) -> str:
        """The visited tape, blanks included, from leftmost to rightmost cell."""
        if not self.cells:
            return BLANK
        lo, hi = min(self.cells), max(self.cells)
        return "".join(self.cells.get(i, BLANK) for i in range(lo, hi + 1))


def run(
    machine: Machine,
    tape: str,
    max_steps: int = 1000,
    start: str = "q0",
    head: int = 0,
) -> Result:
    """Run ``machine`` on ``tape`` until it halts or ``max_steps`` moves pass.

    The tape is unbounded in both directions: cells are stored sparsely and
    anything unvisited reads as BLANK. A machine halts when its current
    state is unknown or has no rule for the symbol under the head.
    """
    cells = {i: ch for i, ch in enumerate(tape) if ch != BLANK}
    state, steps = start, 0
    trace = [_render(steps, state, head, cells)]
    while steps < max_steps:
        rules = machine.get(state)
        if rules is None:
            return Result(True, steps, state, head, cells, trace)
        rule = rules.get(cells.get(head, BLANK))
        if rule is None:
            return Result(True, steps, state, head, cells, trace)
        write, direction, state = rule
        if write == BLANK:
            cells.pop(head, None)
        else:
            cells[head] = write
        head += 1 if direction == "R" else -1
        steps += 1
        trace.append(_render(steps, state, head, cells))
    return Result(False, steps, state, head, cells, trace)


def _render(step: int, state: str, head: int, cells: dict[int, str], window: int = 8) -> str:
    """One configuration as a line: step, state, and the tape around the head."""
    lo = max(min(cells, default=head) - 1, head - window)
    hi = min(max(cells, default=head) + 1, head + window)
    shown = []
    for i in range(lo, hi + 1):
        ch = cells.get(i, BLANK)
        shown.append(f"[{ch}]" if i == head else f" {ch} ")
    return f"{step:>3} {state:>4} " + "".join(shown).rstrip()


def binary_increment() -> Machine:
    """Add 1 to a binary number written left to right (head starts leftmost)."""

    def scan(direction: str) -> dict[str, tuple[str, str, str]]:
        return {
            "0": ("0", direction, "q0"),
            "1": ("1", direction, "q0"),
        }

    return {
        "q0": {**scan("R"), BLANK: (BLANK, "L", "q1")},
        "q1": {
            "1": ("0", "L", "q1"),
            "0": ("1", "L", HALT),
            BLANK: ("1", "L", HALT),
        },
    }


def unary_double() -> Machine:
    """Double a unary number: each 1 on the left is marked X and a Y is appended.

    At the end, X and Y are rewritten back to 1, leaving twice as many 1s.
    """
    left = {"1": ("1", "L", "q2"), "X": ("X", "L", "q2"), "Y": ("Y", "L", "q2")}
    return {
        "q0": {
            "1": ("X", "R", "q1"),
            "X": ("X", "R", "q0"),
            "Y": ("Y", "R", "q0"),
            BLANK: (BLANK, "L", "q3"),
        },
        "q1": {
            "1": ("1", "R", "q1"),
            "X": ("X", "R", "q1"),
            "Y": ("Y", "R", "q1"),
            BLANK: ("Y", "L", "q2"),
        },
        "q2": {**left, BLANK: (BLANK, "R", "q0")},
        "q3": {
            "1": ("1", "L", "q3"),
            "X": ("1", "L", "q3"),
            "Y": ("1", "L", "q3"),
            BLANK: (BLANK, "R", HALT),
        },
    }


MACHINES = {
    "increment": binary_increment,
    "double": unary_double,
}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("machine", choices=sorted(MACHINES))
    parser.add_argument("input", nargs="?", default="111")
    parser.add_argument("--trace", action="store_true", help="print every configuration")
    parser.add_argument("--max-steps", type=int, default=1000)
    args = parser.parse_args(argv)

    result = run(MACHINES[args.machine](), args.input, args.max_steps)
    if args.trace:
        print("\n".join(result.trace))
    print(
        f"halted={result.halted} steps={result.steps} "
        f"state={result.state} tape={result.tape_string()}"
    )


if __name__ == "__main__":
    main()
