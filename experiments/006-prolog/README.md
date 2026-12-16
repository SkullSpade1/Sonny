# 006 -- A tiny Prolog

Unification and backtracking, the other half of the interpreter story.
Experiment 005 evaluated expressions; this one *searches*: a query is a
list of goals, clauses are tried in order, and the solver yields every
substitution that satisfies the goals. The whole engine is one
dependency-free file.

## Run it

```sh
python3 prolog.py                  # built-in demo: family tree + list append
python3 prolog.py program.pl       # load a file, then a tiny REPL
python3 prolog.py program.pl -q "ancestor(alice, Who)."
```

REPL quick start:

```prolog
> parent(alice, bob).
ok
> parent(bob, carol).
ok
> ancestor(X, Y) :- parent(X, Y).
ok
> ancestor(X, Y) :- parent(X, Z), ancestor(Z, Y).
ok
> ?- ancestor(alice, Who).
Who = bob
Who = carol
```

## Test it

```sh
python3 -m unittest discover -v
```

## The design, in brief

- **Terms** -- `Atom` (a constant like `alice` or `[]`), `Var` (a logic
  variable; same name with a different serial is a different variable),
  `Struct` (functor + arguments, so `parent(alice, bob)` is just data).
  Lists are ordinary compounds: `[H|T]` is `'.'(H, T)` ending in `[]`.
  Numbers are plain Python ints/floats.
- **Reader** -- a tokenizer plus recursive descent with an infix-operator
  table (`is` and comparisons bind loosest, then `+ -`, then `* / //`).
  One variable environment per clause, so `X` means the same variable in
  a rule's head and body; `_` is fresh every time.
- **Unification** -- the core operation: walk both terms, bind variables,
  recurse into compounds. Optional occurs check for `X = f(X)`.
- **Solver** -- SLD resolution as a recursive generator. For a goal, take
  each matching clause, rename its variables apart (fresh copy per use),
  unify the goal with the head, then solve body followed by the rest. The
  `for` loop *is* the backtracking; `yield from` carries solutions up.
- **Builtins** -- `true`, `fail`, `=` (`unify`), `\=` (not unifiable),
  `is` and comparisons (arithmetic), and `\+` (negation as failure).

## Limits, on purpose

- No cut (`!`), no `assert`/`retract`, no clause indexing -- clauses are
  tried in source order.
- Search is depth-limited (`Program.depth_limit`, default 200) so a
  cyclic rule like `loop :- loop.` terminates instead of hanging.
- `\+` is negation as failure: it succeeds when the inner goal has no
  proof, and never binds variables from the inner attempt.
