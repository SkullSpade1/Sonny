#!/usr/bin/env python3
"""Myers diff -- experiment 008.

The shortest edit script between two sequences, computed with Myers'
O(ND) greedy algorithm -- the same family of algorithm git uses -- plus a
brute-force LCS dynamic program used to cross-check it, and a unified-diff
renderer.

An edit script is a list of ("equal" | "delete" | "insert", item) steps.
Applying it to the left sequence must reproduce the right sequence, and
its length must be the edit distance: that is what the tests assert.

Dependency-free.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

# ("equal" | "delete" | "insert", item)
Op = tuple[str, object]


# --------------------------------------------------------------------------
# Reference implementation: longest common subsequence, O(n*m)
# --------------------------------------------------------------------------

def lcs_length(a: Sequence, b: Sequence) -> int:
    """Length of the longest common subsequence -- the slow, obvious way."""
    prev = [0] * (len(b) + 1)
    for x in a:
        curr = [0] * (len(b) + 1)
        for j, y in enumerate(b, start=1):
            if x == y:
                curr[j] = prev[j - 1] + 1
            else:
                curr[j] = max(prev[j], curr[j - 1])
        prev = curr
    return prev[-1]


def edit_distance_dp(a: Sequence, b: Sequence) -> int:
    """Shortest edit distance via LCS: deletes + inserts around the common part."""
    return len(a) + len(b) - 2 * lcs_length(a, b)


# --------------------------------------------------------------------------
# Myers: O(ND) greedy shortest edit script
# --------------------------------------------------------------------------

def myers(a: Sequence, b: Sequence) -> list[Op]:
    """Return a shortest edit script turning ``a`` into ``b``.

    At step d, furthest[x - y] is the furthest x reachable with d edits.
    Each d extends the 'furthest reaching path' along diagonals (matches)
    and then one step further (delete or insert). Keeping every d's
    frontier lets us walk back from the end to recover the script.
    """
    n, m = len(a), len(b)
    max_d = n + m
    furthest: dict[int, int] = {1: 0}
    trace: list[dict[int, int]] = []
    for d in range(max_d + 1):
        trace.append(dict(furthest))
        for k in range(-d, d + 1, 2):
            if k == -d or (k != d and furthest.get(k - 1, -1) < furthest.get(k + 1, -1)):
                x = furthest.get(k + 1, 0)      # move down: insertion
            else:
                x = furthest.get(k - 1, 0) + 1  # move right: deletion
            y = x - k
            while x < n and y < m and a[x] == b[y]:
                x += 1
                y += 1
            furthest[k] = x
            if x >= n and y >= m:
                return _backtrack(trace, a, b, d)
    raise AssertionError("unreachable: max_d always suffices")


def _backtrack(trace: list[dict[int, int]], a: Sequence, b: Sequence, d_final: int) -> list[Op]:
    x, y = len(a), len(b)
    script: list[Op] = []
    for d in range(d_final, 0, -1):
        v = trace[d]
        k = x - y
        if k == -d or (k != d and v.get(k - 1, -1) < v.get(k + 1, -1)):
            prev_k = k + 1
        else:
            prev_k = k - 1
        prev_x = v.get(prev_k, 0)
        prev_y = prev_x - prev_k
        while x > prev_x and y > prev_y:  # diagonal: matched pair
            script.append(("equal", a[x - 1]))
            x -= 1
            y -= 1
        if x == prev_x:  # came from above: insertion
            script.append(("insert", b[y - 1]))
            y -= 1
        else:  # came from the left: deletion
            script.append(("delete", a[x - 1]))
            x -= 1
    while x > 0 and y > 0:  # remaining leading diagonal
        script.append(("equal", a[x - 1]))
        x -= 1
        y -= 1
    script.reverse()
    return script


def apply_script(a: Sequence, script: list[Op]) -> list:
    """Replay an edit script onto ``a``."""
    out = []
    i = 0
    for op, item in script:
        if op == "equal":
            if a[i] != item:
                raise AssertionError(f"equal step does not match: {a[i]!r} != {item!r}")
            out.append(item)
            i += 1
        elif op == "delete":
            if a[i] != item:
                raise AssertionError(f"delete step does not match: {a[i]!r} != {item!r}")
            i += 1
        elif op == "insert":
            out.append(item)
        else:
            raise AssertionError(f"unknown op: {op}")
    if i != len(a):
        raise AssertionError("script left part of the left sequence unconsumed")
    return out


# --------------------------------------------------------------------------
# Unified diff rendering
# --------------------------------------------------------------------------

def unified_diff(
    a: list[str],
    b: list[str],
    a_name: str = "a",
    b_name: str = "b",
    context: int = 3,
) -> str:
    """Render the classic unified format (``---``/``+++`` headers, ``@@`` hunks)."""
    script = myers(a, b)
    # Flatten to (tag, line) with old/new line numbers for hunk headers.
    rows: list[tuple[str, object, int, int]] = []  # (tag, text, old_no, new_no)
    old_no = new_no = 1
    for op, item in script:
        if op == "equal":
            rows.append((" ", item, old_no, new_no))
            old_no += 1
            new_no += 1
        elif op == "delete":
            rows.append(("-", item, old_no, new_no))
            old_no += 1
        else:
            rows.append(("+", item, old_no, new_no))
            new_no += 1

    changed = [i for i, row in enumerate(rows) if row[0] != " "]
    if not changed:
        return ""

    # Group changed rows into hunks. Two changes belong to one hunk when
    # the equal rows between them fit inside both context windows.
    groups: list[tuple[int, int]] = []
    start = end = changed[0]
    for i in changed[1:]:
        if i - end - 1 > 2 * context:
            groups.append((start, end))
            start = i
        end = i
    groups.append((start, end))

    out = [f"--- {a_name}", f"+++ {b_name}"]
    for start, end in groups:
        lo = max(0, start - context)
        hi = min(len(rows) - 1, end + context)
        hunk = rows[lo:hi + 1]
        old_len = sum(1 for r in hunk if r[0] != "+")
        new_len = sum(1 for r in hunk if r[0] != "-")
        old_start = hunk[0][2]
        new_start = hunk[0][3]
        # Unified-diff convention: an empty side starts at the line before.
        if old_len == 0:
            old_start -= 1
        if new_len == 0:
            new_start -= 1
        out.append(f"@@ -{old_start},{old_len} +{new_start},{new_len} @@")
        out.extend(f"{tag}{text}" for tag, text, _, _ in hunk)
    return "\n".join(out)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

DEMO_A = ["the quick brown fox", "jumps over", "the lazy dog", "and then naps"]
DEMO_B = ["the quick brown fox", "leaps over", "the lazy dog", "and then runs", "and runs more"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", nargs="?", help="old file (default: built-in demo)")
    parser.add_argument("new", nargs="?", help="new file (default: built-in demo)")
    parser.add_argument("-c", "--context", type=int, default=3)
    args = parser.parse_args(argv)

    if args.old and args.new:
        a = open(args.old, encoding="utf-8").read().splitlines()
        b = open(args.new, encoding="utf-8").read().splitlines()
        a_name, b_name = args.old, args.new
    else:
        a, b = DEMO_A, DEMO_B
        a_name, b_name = "demo-old", "demo-new"

    text = unified_diff(a, b, a_name, b_name, args.context)
    if text:
        print(text)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
