# 036 -- Antimirov partial derivatives

Two ways to turn a regular expression into an automaton from the same idea
-- differentiate the regex by a character and keep what remains:

- **Brzozowski** (031): the derivative of a regex is *one* regex.
  Collecting the distinct derivatives gives a **DFA** whose states are
  regexes.
- **Antimirov**: the *partial* derivative is a *set* of regexes -- a
  linear form. Collecting those gives an **NFA** whose states are regexes,
  with **no determinisation at all**.

That difference is the point:

```
pattern '(a|b)*a(a|b)^8':   DFA 514 states,   NFA 10 states
```

The classical family where the DFA needs `2^(n+1)` states and the
Antimirov NFA stays linear in `n`.

## Run it

```sh
python3 antimirov.py '(a|b)*abb' 'aababb'
python3 antimirov.py --counts '(a|b)*a(a|b)(a|b)(a|b)'
```

Prints Python `re`'s verdict next to both automata, plus state counts.

## Test it

```sh
python3 -m unittest discover -v
```

## What is tested

- Both automata agree with **Python's own `re`** on every string up to
  length 4 over `{a,b}` for 40 random patterns (>1000 checks), and with
  each other on strings up to length 5.
- The exponential gap family: DFA >= 2^8 states, NFA <= 28, and
  NFA*10 < DFA.
- Smart-constructor identities, `nullable`, parser round-trip against
  `re`, and empty-language edge cases.

## Lessons from the failures

- **The cat rule keeps the suffix, not the prefix.**
  `d_c(w1...wn) = union over i with w1..w(i-1) nullable of
  d_c(wi) . w(i+1)..wn`. My first version prepended the prefix; the NFA
  then accepted `aba` for `(a+)(a?|[ab])`. Python `re` disagreed, and it
  was right.
- **Exact derivative sets are representation, language is the contract.**
  `d_b(a*b)` is canonically `{eps}`, but a test asserting an exact set is
  asserting a normal form, not a meaning -- assert acceptance instead.
- **Syntactic derivatives can diverge** for some patterns (Brzozowski's
  finiteness is up to a stronger equivalence than these smart
  constructors), so both automata have a state cap and the random tests
  skip and count capped patterns instead of hanging.

Dependency-free.
