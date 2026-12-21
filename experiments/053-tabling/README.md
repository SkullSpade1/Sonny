# 053 -- Tabling

Prolog has a loop problem. Depth-first search with backtracking re-enters the same
subgoal forever on a left-recursive clause:

```prolog
path(X, Y) :- path(X, Z), edge(Z, Y).
```

Ask `path(a, Y)` and the first thing the engine does is ask `path(a, Z)` again --
same call, no progress. Tabling fixes this by **memoizing each subgoal's answers**:
the repeated call is not re-entered; it returns the answers found so far, and the
evaluation becomes a monotone fixpoint over a set of tables. The same mechanism
turns a left-recursive grammar into a general CFG parser.

## The engine

- Terms are `(functor, args)` two-tuples -- `('a', ())`, `('edge', (x, y))` -- and
  variables are `Var` objects with globally unique ids, so instantiating a clause
  is fresh by construction.
- A table is keyed by the **canonical variant** of its subgoal (variables renamed
  `$0, $1, ...` by first occurrence), so `p(X, Y)` and `p(A, B)` share one table.
- Answers are canonical too: a table never stores the same answer twice.
- Evaluation is chaotic iteration to the least fixpoint: each round re-solves every
  clause of every table against the current answers, creating tables on demand for
  body goals not seen before; the loop stops when `(tables, answers)` stops growing.

## Honest scope

Real [SLG resolution](https://en.wikipedia.org/wiki/SLG_resolution) suspends a consumer
when it reaches an evaluating subgoal and resumes it when answers arrive, and completes
tables by SCC. This implementation reaches **the same least fixpoint** for definite
programs, but by re-solving everything until nothing changes: no suspensions, no
subsumption, no indexing. It is a clear statement of the semantics, not a fast Prolog.

Negation is not implemented. Well-founded semantics (which handles `p :- not p`)
is where tabling really earns its keep, and it is a natural next experiment.

## What the tests hold it to

- **Agreement with the least Herbrand model**: for 40 random Datalog programs and
  random queries, every tabled answer is an instance of the query, and the set of
  its ground instances equals exactly the query's atoms in the naive bottom-up
  model. Non-empty answer sets are counted -- agreement on empty ones proves nothing.
- **`path/2` vs BFS** on random cyclic graphs: same reachable set, cycle included.
- **Termination**: left recursion with no base case (empty answer set), with a base
  case, and mutual recursion.
- **The contrast**: on the same program, untabled SLD resolution exhausts its step
  budget (`exhausted=True`) while the tabled engine returns the two answers.
- **Duplicates**: a diamond-shaped graph reaches `d` two ways, one answer.
- **Grammars**: a left-recursive expression grammar must accept exactly what an
  independent Earley recognizer accepts, over all words up to length 3 plus random
  longer ones; and the hand-written difference-list clauses must agree with the
  DCG-expanded form of the same grammar.

## Run

```sh
python3 tabling.py            # path/2 on a cyclic graph, tabled vs untabled
python3 tabling.py grammar    # the left-recursive grammar, both written forms
python3 -m unittest discover -v
```

Output of the demos:

```
query: path(a, Y)   over a -> b -> c -> a, c -> d
tabled answers: ['path(a, a)', 'path(a, b)', 'path(a, c)', 'path(a, d)']
untabled SLD  : 0 answers, 5001 steps, exhausted=True

word: [a, +, a, *, a]
hand-written   expr(word, []) -> accepted
DCG-style      expr(word, []) -> accepted
```

12 tests, stdlib only.
