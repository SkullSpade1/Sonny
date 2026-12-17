# 018 -- Hindley-Milner type inference

A tiny functional language with full type inference: you write
`(lambda (x) x)` and it answers `a -> a`. The engine is Algorithm W --
unification with an occurs check, instantiation at every variable use,
and generalization at `let` (which is what makes `(let ((id ...)) ...)`
usable at two different types in one expression).

The language: integers, booleans, lambdas, application, `let`, `if`, `+`,
`=`, in s-expressions. A small call-by-value evaluator is included so the
tests can check soundness, not just shapes: a term that type-checks never
gets stuck at runtime.

## Run it

```sh
python3 main.py
python3 main.py "(lambda (x) (+ x 1))" "(lambda (x) (x x))"
```

Real output:

```
(lambda (x) x)
  : a -> a
(lambda (x y) x)
  : a -> b -> a
(let ((id (lambda (x) x))) (if (id true) (id 1) 0))
  : Int
(lambda (f) (f 1))
  : (Int -> a) -> a
```

```
Int -> Int
error: occurs check: a occurs in a -> b -- infinite type (e.g. a function applied to itself)
```

## Test it

```sh
python3 -m unittest discover -v
```

27 tests.

## Design

- **Types** are frozen dataclasses (`TVar`, `TInt`, `TBool`, `TFun`), so
  structural equality and hashing come for free.
- **Substitution** is a dict `var id -> type`; `prune` resolves chains and
  `apply` normalizes a type. Unification binds variables, recursing on
  function types, and refuses when a variable would occur inside its own
  binding (the occurs check -- `(lambda (x) (x x))` is exactly that case,
  through the substitution chain as well).
- **Schemes** (`Forall(vars, type)`) are what `let` introduces and what
  variables in the environment carry: `instantiate` replaces quantified
  variables with fresh ones at every use; `generalize` quantifies the free
  variables of a `let` value that are not free in the environment.
- **The evaluator** is closure-based call-by-value with a step limit
  (`fuel`), so a non-terminating program is an honest `FuelExhausted`
  instead of a hang.

## What the tests assert

- The classic theorems as exact types: identity, K, composition,
  let-polymorphism, `(id id) 1`, the monomorphic lambda binding
  (rejected), and equality's `a -> Bool`.
- The failure modes as errors: occurs check (direct and through a
  substitution chain), unbound variable, `Int` vs `Bool`, `if` condition
  and branch agreement, applying a non-function, parse errors.
- **Properties on generated programs**: terms generated *from the typing
  rules* must infer a compatible type (120 programs); inference of
  arbitrary terms either succeeds with a well-formed type or fails with
  `InferError`, never anything else (200 terms); and every term that
  type-checks must evaluate without getting stuck, with the runtime tag
  agreeing with the inferred head type -- progress and preservation
  (300 terms, fuel-bounded so non-termination is skipped honestly).

Dependency-free.
