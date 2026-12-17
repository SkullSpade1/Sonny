# 016 -- Prolog with control flow

Experiment 006 built a Prolog that could *search*: unification plus
backtracking over a generator tree. But it had no way to *commit* -- a
search that can never prune is only half a Prolog. This experiment adds
the other half: cut, disjunction, if-then-else, `once/1` and `call/1`.

## What's new over 006

| construct | meaning |
|---|---|
| `!` | cut: commit to every choice made since the predicate was entered |
| `(A ; B)` | disjunction |
| `(C -> T ; E)` | if-then-else: `E` runs only if `C` has no solution |
| `(C -> T)` | shorthand for `(C -> T ; fail)` |
| `once(G)` | first solution of `G` only, cuts inside `G` are contained |
| `call(G)` | run `G` transparently: a cut inside `G` prunes the caller |

The reader also gained per-operator associativity, so `,` / `;` / `->`
are right-associative (as in Prolog) while arithmetic stays
left-associative, and `(a, b)` inside parentheses is a conjunction.

## Run it

```sh
python3 prolog.py                  # demo: family, lists, and control flow
python3 prolog.py program.pl       # load a file, then a tiny REPL
python3 prolog.py program.pl -q "member(X, [1, 2, 3]), !."
```

## Test it

```sh
python3 -m unittest discover -v
```

73 tests: the 006 suite carried over (unification, resolution, builtins),
plus reader tests for the control operators, exact-answer tests for cut
in every position (prunes clauses, prunes goals to its left, does *not*
prune goals to its right, local to a called predicate, local per
invocation), the anonymous-cut cases for `->`, `\+` and `once`, and one
property test: **cut answers are always a prefix of the uncut answer
sequence** -- cut may only prune later branches, never invent or reorder
solutions -- checked on random member/2 enumerations.

## The design: scopes and stamps

The hard part of cut is not syntax, it is bookkeeping: a cut must prune
every choicepoint created since the predicate was entered, and nothing
else. In a recursive-generator solver the choicepoints are Python `for`
loops scattered up the stack, so there is no stack to pop.

- Each predicate invocation creates a `CutScope`.
- A cut *stamps* the scope: `scope.cut_mark += 1`.
- Every backtracking loop records the stamp on entry and, after its inner
  generator is exhausted, stops asking for alternatives if the stamp
  changed.
- Loops entered *after* the cut record the new stamp, so they keep
  enumerating -- which is exactly "nothing to the right of the cut is
  pruned".

Two constructs get their own anonymous scope instead of the predicate's:
the condition of `(C -> T ; E)` and the goal inside `\+` and `once`. A
cut there cannot escape -- the same rule that makes `\+` safe.

`call/1` is deliberately the opposite: it splices the goal into the
current goal list, so a cut inside it is transparent and prunes the
caller, exactly as in ISO Prolog.

## Traps worth remembering

- `(C -> T ; E)` is *not* `;(->(C, T), E)`. If `C` succeeds and `T` fails,
  `E` must not run -- the first version of this code had exactly that bug
  and the if-then-else tests caught it.
- Head unification happens *before* the cut is reached: `max(X, Y, X) :- X >= Y, !.` with
  `max(3, 2, 2)` still succeeds through the second clause, because the
  first clause's head fails before its cut ever runs. Cut commits to
  choices made, not to clauses whose heads didn't match.
- A cut is not a failure: `!` succeeds once and prunes on backtracking.

## Limits, on purpose

- Still no `assert`/`retract`, indexing, or operator declarations.
- Depth-limited search (`Program.depth_limit`, default 200) -- also the
  reason `loop :- !, loop.` terminates instead of hanging.
- `\+` remains negation as failure: it never binds variables.
