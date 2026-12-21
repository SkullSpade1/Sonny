# 061 -- Knuth-Bendix completion

Equations are knowledge; rewriting is computation. An equation like
`m(e, x) = x` says two terms mean the same thing, but it can be applied in both
directions -- it computes nothing by itself. **Knuth-Bendix completion** turns a
set of equations into a *convergent* rewrite system: every rule directed one way
by a well-founded order, and every overlap between rules joined. A convergent
system is a decision procedure -- two terms are equal in the theory exactly when
their normal forms are identical.

## The engine

- **Terms** are `(symbol, args)` pairs; variables are symbols starting with `?`.
- **Ordering**: the recursive path order (RPO) with a per-symbol status --
  multiset (the classic LPO) by default, lexicographic where configured.
  A rule `l -> r` is only accepted when `l > r`, which makes the rewrite
  relation terminating by construction.
- **Unification** with the occurs check gives the most general unifier of two
  rule left-hand sides.
- **Critical pairs**: every way two rules can rewrite the *same* term
  differently -- a non-variable subterm of one left side unified with the other
  left side. Each pair is an obligation: both reducts must eventually join.
- **The loop**: simplify the pending equations by the current rules, orient
  what the ordering can, interreduce the rule set, generate critical pairs,
  join what joins, and repeat. Convergence means the pending set is empty and
  every critical pair joins.

## Honest scope

- No associative-commutative completion: `m(x, y) = m(y, x)` cannot be oriented
  by any reduction order, and plain completion stops there. AC-completion is the
  standard (much larger) answer.
- Rewriting is leftmost-outermost and the join check is "compute both normal
  forms" -- no Knuth-Bendix joinability via narrowing.
- Completion may diverge. The engine runs under a step budget and reports
  `ok=False` with the equations it could not orient or join. Every rule it did
  derive is still a sound consequence of the axioms.
- Small terms, small rule sets; this is a clear implementation of the
  algorithm, not a fast one.

## What the tests hold it to

The tests compare against oracles that share no code with the engine:

- **S3, the smallest non-abelian group**, evaluates every derived rule over all
  assignments (6 elements -- 216 assignments for a 3-variable rule). Any rule
  that is not an identity of a real group is a bug, and this is what caught the
  swapped critical-pair reducts (self-overlaps are symmetric, so only the
  semantic check exposed it).
- **A free-group word reducer** (lists of generator/exponent pairs with
  cancellation) decides the word problem independently of term rewriting: the
  completed group system must name the same reduced word for every term, and
  two terms have equal normal forms exactly when their words reduce to the same
  thing.
- **Ground congruence closure** for random theories: from the axioms alone,
  union ground instances over a bounded term universe and close under
  congruence. The completed system's normal forms must split exactly those
  classes -- one class never has two normal forms (completeness), one normal
  form never covers two classes (soundness). The same check runs on rules from
  runs that *did not* converge, where only soundness is expected.
- **Order properties** on random terms: irreflexivity, antisymmetry,
  transitivity, the subterm property, and stability under substitution -- the
  last one is what the textbook lexicographic extension is needed for.
- **Unification vs brute force**: on small universes, `unify` reports None
  exactly when no ground assignment makes the terms equal, and every unifying
  assignment factors through the returned mgu.

## Run

```sh
python3 main.py groups        # group axioms -> the classic 10-rule system
python3 main.py nonconfluent  # two rules for one term; completion adds the third
python3 -m unittest discover -v
```

Output of the demos:

```
Group axioms, RPO with i > m > e and lexicographic status on m
  converged: True   rules: 10   steps: 3
  m(e, ?x) -> ?x
  m(?x, e) -> ?x
  m(i(?x), ?x) -> e
  m(?x, i(?x)) -> e
  m(m(?x, ?y), ?z) -> m(?x, m(?y, ?z))
  i(e) -> e
  m(i(?v60), m(?v60, ?v59)) -> ?v59
  m(?v64, m(i(?v64), ?v63)) -> ?v63
  i(i(?v251)) -> ?v251
  i(m(?v582, ?v581)) -> m(i(?v581), i(?v582))

Two rules rewrite the same term: completion must add the missing one
  converged: True   rules: 2   steps: 0
  f(a) -> b
  c -> b
```

The group result is the classic Knuth-Bendix example: the axioms of group
theory complete to a convergent system, i.e. the word problem of a group is
solvable by rewriting. The ordering matters: with `m` above `i` the same axioms
diverge (dozens of rules, and commutativity appears as an equation no order can
orient) -- completion is a semi-decision procedure, and success is a property of
the axiom set *and* the ordering together.

22 tests, stdlib only.
