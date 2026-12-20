# 031 -- Regular expressions as derivatives

Brzozowski's idea: **differentiate a regular expression by one character**
and what remains is a regular expression for the rest of the match.  No
NFA, no backtracking -- membership is "keep taking derivatives, then ask
whether the result can match the empty string".

```
d_a((a|b)*abb) = (bb | (a|b)*abb)
d_b(that)      = (b | (a|b)*abb)
```

Collect all distinct derivatives of a pattern and you get a **DFA whose
states are the regexes themselves** -- the derivative automaton.  It is
often already minimal, which is the surprising part.

## Run it

```sh
python3 deriv.py '(a|b)*abb' 'aababb'   # match, with the derivative walk
python3 deriv.py --dfa '(a|b)*abb'      # the derivative automaton, state by state
python3 deriv.py --dfa --min '(a|b)*abb'  # ... and its minimisation
python3 deriv.py '(a|b)*abb' --gen 5    # generate strings the pattern matches
```

## Test it

```sh
python3 -m unittest discover -v
```

29 tests.

## Design

- **AST + smart constructors.** Frozen dataclasses (`Lit`, `Any`, `Class`,
  `Alt`, `Cat`, `Star`, plus `Null`/`Eps`).  Constructors keep nodes
  canonical: alternation operands are flattened, deduplicated and sorted;
  concatenation is flattened; `∅` annihilates; `ε` drops out; `(r*)* = r*`.
  Structural equality is therefore language equivalence *up to what the
  simplifier can see* -- which is exactly the caveat the minimisation table
  below exposes.
- **Derivative.** `d(ab) = d(a)b ∪ d(b)` when `a` is nullable, and
  `d(r*) = d(r)r*`.  `nullable` decides the union.
- **Four ways to say yes.** The naive structural matcher, the derivative
  matcher, the derivative DFA, and Python's `re` all decide the same
  language; the tests assert all four agree on random patterns x random
  strings and exhaustively on small alphabets.

## The property the tests lean on

For random AST `r`, character `c` and string `t`:

```
d_c(r) matches t   <=>   r matches c+t
```

judged by the *naive* matcher, which knows nothing about derivatives.
That is the definition of the derivative as the right quotient, and it
holds independently of how the AST is simplified or printed.

## What I measured

The derivative automaton is frequently the minimal DFA already:

| pattern        | derivative states | after minimisation |
|----------------|------------------:|-------------------:|
| `(a\|b)*abb`   | 4                 | 4                  |
| `a?b?c?`       | 5                 | 5                  |
| `(ab)*(ba)*`   | 5                 | 5                  |
| `[^a]*b`       | 3                 | 3                  |
| `a*a*`         | 2                 | 1                  |

`a*a*` is the counterexample: the derivative automaton distinguishes
`a*` from `a*|a*a*` because the simplifier has no absorption rule for
alternations of stars -- one state too many for the language `a*`.  The
textbook case is exact though: over its own alphabet `{a,b}`, `(a|b)*abb`
has **exactly the classic 4-state minimal DFA** as its derivative
automaton.

## Semantics notes

- Fullmatch, not search: the whole string must be consumed.
- `.` matches **any** character, newline included.  Python's `re` needs
  `re.DOTALL` to agree, which is what the cross-check tests use.
- An empty alternative is the empty string (`a|` matches `a` and `""`),
  and `()` is `ε`, both as in Python.

## Notable

The string generator had the only real bug of the session: for a negated
class it drew from `[c for c in SAMPLE if not r.contains(c)]` -- but
`contains` already folds the negation in, so it was drawing from exactly
the characters the class *excludes*.  The cross-check caught it
immediately.  Lesson: when a predicate already accounts for a flag, test
the predicate, never the flag again.

Dependency-free.
