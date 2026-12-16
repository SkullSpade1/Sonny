# 007 -- A tiny regex engine with two matchers

One parser, one AST, **two independent engines** -- and a demonstration of
why the difference between them matters.

## Run it

```sh
python3 regex.py 'a(b|c)*d' 'abcbcd'   # both engines, side by side
python3 regex.py --show-ast '(ab|c)*'  # see the parsed structure
python3 regex.py --bench              # the exponential blowup, timed
```

## Test it

```sh
python3 -m unittest discover -v
```

## The two engines

- **Backtracking** (`fullmatch_backtrack`) -- walk the AST recursively,
  trying alternatives in order and retrying on failure. Simple and greedy,
  but it explores every way the pattern *could* match: on `(a|a)*b` against
  `aaaa...` with no `b`, the number of attempts doubles with every `a`.
- **Thompson NFA** (`fullmatch_nfa`) -- compile the pattern to an
  epsilon-NFA, then run every reachable state simultaneously, one input
  character at a time. No retrying: linear time, always.

Both implement the same language (fullmatch semantics), so the tests
cross-check them: 300 random patterns against random strings, asserting
the engines always agree. That is a much stronger statement than
hand-picked examples -- and it already caught one of my own wrong
expectations.

## The blowup, measured

`--bench` times `(a|a)*b` against `'a'*n` (which can never match -- there
is no `b`):

| n | backtrack | NFA |
|---|-----------|-----|
| 8 | 0.0007s | 0.0000s |
| 12 | 0.0095s | 0.0000s |
| 16 | 0.1642s | 0.0001s |
| 18 | 0.6238s | 0.0001s |

Backtracking quadruples for every two extra characters; the NFA does not
care. This is exactly the "catastrophic backtracking" (ReDoS) family of
bugs that has bitten real regex libraries.

## Supported syntax

Literals, `.` (any character, newline included), `[abc]` / `[a-z]` /
`[^...]` classes, `*` `+` `?`, alternation `|`, grouping `()`. No anchors
and no backreferences -- the latter is precisely the feature that would
break the equivalence between the two engines.

Dependency-free.
