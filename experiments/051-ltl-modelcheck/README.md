# 051 -- LTL model checking, two engines

Does a finite-state system satisfy a linear-time property?  Two independent
answers, cross-checked against each other.

- **Engine A, the tableau**: formulas are normalised to negation normal form
  and expanded into a generalised Büchi automaton (Gerth, Peled, Vardi &
  Wolper, *Simple on-the-fly automatic verification of linear temporal
  logic*).  A state is a pair `(Old, Next)` of formula sets; `M |= phi` is
  decided by looking for an accepting SCC in the product of the model with
  the automaton for `not phi` -- an SCC is accepting when it meets every
  fairness set `F_{g U h} = {s : g U h not in s.Old or h in s.Old}`.
  Counterexamples come out as `(prefix, cycle)` lassos of model states.
- **Engine B, the lasso oracle**: on an ultimately periodic word, LTL truth
  at every position is an exact fixed point over finitely many positions --
  until is a least fixed point, release a greatest one, next a preimage under
  the lasso's successor map.  It shares no code with the tableau.

```
model: 0 -> 1 -> 2 -> 0, with p true only in state 0

formula       verdict   GBA  prod  witness
G F p         holds       3     6
F G p         FAILS       2     5  (0 -> 1 -> 2)*
G (p -> X !p) holds       4     4
!p U G p      FAILS       7    14  0 -> 1 -> (2 -> 0 -> 1)*
F p & F !p    holds       4     1
G p           FAILS       3     8  0 -> 1 -> (2 -> 0 -> 1)*
```

Syntax: atoms `p` (any lowercase identifier), `! & | ->`, `X F G U R W`,
parentheses; `true`/`false` are literals.

## Run it

```sh
python3 ltl.py
```

## Test it

```sh
python3 -m unittest discover -v
```

## The contract the tests hold

- **Every counterexample is re-checked.**  The tableau's lasso witness must
  be a real path in the model and must falsify the formula under the
  independent oracle -- the automaton is what proposes, the fixed point is
  what disposes.
- **Two engines, one answer, on lasso-shaped models.**  Such models have a
  single run, so exhaustive lasso enumeration is complete: for 160 random
  models x formulas the product construction and the oracle must agree
  exactly.
- **Any lasso of any model, checked as its own Kripke structure**, must get
  the same verdict from the product construction as the oracle computes
  directly (50 random cases).
- On branching models brute force is one-sided -- a witness it finds is
  always real, but it may miss -- so only the real-witness direction is
  asserted.
- Parser/pretty-printer round-trip up to NNF; `nnf(f, neg)` equals
  `nnf(not f)`; release is the dual of until; F is the dual of G -- all on
  random formulas.
- On deterministic models exactly one of `f`, `!f` holds; on branching
  models at most one.

## Bugs worth remembering

- **The oracle's `G` used the release-shaped update** (`r & (phi | pre r)`)
  instead of `phi & pre r`: a greatest fixed point must be iterated from
  "everything" with the *right* equation, and the F/G duality test -- not
  the code's own claim -- is what caught it.
- **The witness cycle started at the last fairness visit, not at the target
  state reached from the prefix.**  The product walk is a closed walk from
  the target, so the cycle is `walk[:-1]`; anything shorter silently
  produces a lasso whose first transition doesn't exist.  The random
  witness test missed the first version; the strengthened one (two seeds,
  200 cases) was validated by re-breaking the code and watching it fail.
- **`to_str` merged unary operators into atom names** (`GXXtrue` tokenised
  as one identifier): a pretty-printer must be aware of what its own
  tokenizer would do, and the round-trip test is the only thing that
  notices.
- **"Exactly one of f, !f" is false on branching models** -- one run can
  satisfy f while another falsifies it.  The test assumption, not the
  checker, was wrong.

Dependency-free.
