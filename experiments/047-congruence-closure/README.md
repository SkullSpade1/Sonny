# 047 -- Congruence closure with checked explanations

Congruence closure decides equality over uninterpreted function symbols.
Given terms like `f(a, g(b))` and a set of equalities between them, it
computes the finest equivalence relation that contains the equalities and
is *congruent*: `f(x)` and `f(y)` are equal whenever `x` and `y` are.  It is
the theory solver an SMT engine runs beside a SAT solver -- the SAT solver
guesses which equalities hold, this one decides whether the guesses can
coexist, and when they cannot it says why.

This experiment is the "says why" part taken seriously: every merge in the
proof forest carries its justification, an explanation for `x = y` is read
off the path between them, and **the explanation is checked, not trusted**
-- a deliberately naive congruence closure, written independently of the
union-find, replays the derivation from the assumed literals alone.

## Run it

```sh
python3 congruence.py
```

```
== congruence closure ==
assert a = b
  classes: {a, b}  {c}  {f(a), f(b)}  {g(f(a)), g(f(b))}
  f(a) = f(b) entailed: True
  g(f(a)) = g(f(b)) entailed: True
  explanation of g(f(a)) = g(f(b)):
    literal    b = a
    congruent  f(b) = f(a)
    congruent  g(f(b)) = g(f(a))
    uses ['b = a']
    checker: True

assert g(f(a)) != g(f(b))
  conflict: g(f(a)) = g(f(b)) contradicted by ['b = a']
  checker: True

note: a = b gives f(a) = f(b), but f(a) = f(b) does not give a = b
  f(a) = f(b) asserted; a = b entailed: False
```

## Test it

```sh
python3 -m unittest discover -v
```

22 tests.

## Design

- **Terms are nested tuples.** `('f', a, b)` is an application; anything
  else is an atom.  `subterms()` enumerates a term bottom-up, so registering
  a term registers everything it is built from first.
- **The proof forest is the union-find.** Nodes are created per distinct
  term and never move.  Path compression is deliberately *not* used: it
  would rewire edges out from under their reasons.  Union by rank alone
  keeps trees shallow (a test asserts depth stays logarithmic).
- **A global signature map.** Every application is registered under
  `(symbol, class-of-arg-1, ...)`.  When two classes merge, every parent of
  the absorbed class is re-registered; if its new signature collides with a
  live one, the two terms are congruent and get merged.  The map must be
  global, not per class -- two congruent terms usually sit in *different*
  classes until the merge that discovers them (this was the first real bug:
  a per-class map missed exactly those).
- **Reasons are oriented child-side first.** A non-root node carries either
  the asserted literal that merged it or a congruence `(p, q)`; orientation
  lets an explanation walk from a term up to the LCA and out the other side.
- **Explanations are derivations.** `explain(x, y)` walks both paths,
  expands congruence reasons into the explanations of their argument pairs,
  and collects the literals used.  `check_derivation(goal, literals,
  assumed)` recomputes the congruence closure of the literals from scratch
  and checks the goal -- so an explanation is only as good as it checks.
- **Conflicts.** `merge()` and `assert_diseq()` return a `Conflict`
  `(diseq, literals, steps)` whenever an asserted disequality is violated;
  `check_conflict()` replays it the same way.

## Findings

- The first version kept signatures per class and silently missed
  congruences between terms in different classes -- the brute-force oracle
  caught it immediately (`a` vs `f(f(c))` in a random instance).
- The path walk is not obviously well-founded: the same pair can be
  revisited during the recursion (the explanation of an edge may need the
  explanation of a pair that lies on the edge's own path).  A guard drops
  repeats; over 300 random instances and 8,672 checked explanations it was
  hit 9,500 times and *no* checked explanation was ever unsound -- but that
  is an empirical result, not a proof.  The design does not depend on it:
  the checker is what stands between an explanation and belief.
- The reference closure is exponential in nothing but quadratic-ish in the
  term universe, and its fixed point over *every* pair of applications is
  slow but extremely hard to get subtly wrong -- which is exactly what an
  oracle should be.

## Limits

- No backtracking: classes only merge.  A real DPLL(T) loop would push and
  pop the closure (a trail of undone merges); here a conflict is reported
  and the caller decides.
- Explanations are valid derivations, not minimal ones -- there is no
  attempt to shrink them to a smallest unsat core.
