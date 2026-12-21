# 065 -- Hoare logic: weakest preconditions, three ways

A small imperative language -- `x := e`, `;`, `if ... then ... else ... end`,
`while b invariant I [variant v] do ... end`, `assert b`, `skip` -- over
**machine integers**: every variable is a W-bit two's-complement word and
arithmetic wraps. That one choice makes the state space finite, so every
claim here is decided by exhausting it, not by sampling or by trusting a
solver.

Three engines answer the same question: *from which states is this program
safe?* (Safe means no assert fails, and if it ends, the postcondition holds.)

- **wp_syntactic** -- the textbook predicate transformer on formulas:
  `wp(x := e, Q) = Q[e/x]`, `wp(assert b, Q) = b && Q`, and so on. A loop
  contributes its annotated invariant and emits verification conditions
  (VCs): the invariant is preserved by the body, and implies the
  postcondition on exit. With `total=True` a loop also needs a variant
  that is `>= 0` while the loop runs and strictly decreases each iteration.
- **SetSemantics** -- the same transformer on *sets of states*. A loop is an
  exact fixpoint: the greatest one for partial correctness (`wlp`), the
  least one for total correctness (`wp`). No invariant needed.
- **run** -- an interpreter. Execution is deterministic and the state space
  finite, so a loop that revisits a state at its head provably never ends:
  divergence is *decided*, not guessed with a fuel limit.

## What is checked

- **Loop-free code: sound and weakest.** On 150 random programs (tests) and
  300 (demo) over 3-bit `x, y`, the set where the syntactic wp holds equals
  the semantic wlp and equals the set of states that execute safely. Equality
  is both halves at once: every state inside is safe (sound), and every state
  outside has a concrete failing run (weakest).
- **Loops: fixpoints against execution.** On random programs with loops, the
  greatest fixpoint equals execution's "safe or diverges" set, the least
  fixpoint equals "terminates safely", and their difference is exactly the
  diverging states.
- **Invariants are sound when their VCs are valid.** In 400 random loops
  with random candidate invariants, 102 had all VCs valid (75 of them with a
  non-trivial invariant). Every one of those had its syntactic precondition
  inside the exact wlp, and 62 were strictly inside: the invariant was right
  but weaker than it could have been.
- **The VCs carry the soundness.** A wrong invariant, used without its VCs,
  makes wp claim safe states that end in a wrong answer. Each claimed state is
  re-run to show the failure.
- Parser precedence, substitution, wrap-around, nested-loop divergence, and
  a variant that increases (caught by the decrease VC).

22 tests, about 9 seconds.

## What was found

```
machine: 4-bit words, values -8..7, arithmetic wraps

swap: x := x + y; y := x - y; x := x - y
  post: x == b && y == a
  wp:   ((((x + y) - ((x + y) - y)) == b) && (((x + y) - y) == a))
  256/65536 states satisfy wp; exact wlp has 256; syntactic subset of exact: True
  {x == a && y == b} prog {x == b && y == a}: proved

abs: if x < 0 then y := -x else y := x end
  post: y >= 0
  wp:   (((x < 0) => (0 <= -x)) && (!(x < 0) => (0 <= x)))
  240/256 states satisfy wp; exact wlp has 240; syntactic subset of exact: True
  states where abs fails its postcondition: [{'x': -8, 'y': -8}, {'x': -8, 'y': -7}, {'x': -8, 'y': -6}]... (16 total; x = -8 has no positive negation)

mult: r := 0; i := 0; while i < n invariant r == i * m && 0 <= i && i <= n variant n - i do r := r + m; i := i + 1 end
  post: r == n * m
  wp:   (((0 == (0 * m)) && (0 <= 0)) && (0 <= n))
  VC preserved: valid
  VC exit: valid
  32768/65536 states satisfy wp; exact wlp has 37888; syntactic subset of exact: True
  the invariant gives away 5120 states the exact fixpoint keeps (e.g. n < 0 with n * m == 0)
  total correctness VCs: preserved+decreases=valid, variant bounded=valid, exit=valid
  exact wp (must terminate): 37888 states; syntactic total pre 32768 states, subset: True

a wrong invariant, trusted without its VCs:
  VC preserved: FAILS at {'i': 0, 'm': -8, 'n': 1, 'r': 0}
  VC exit: FAILS at {'i': 0, 'm': -8, 'n': -7, 'r': 0}
  wp claims 65536 safe states; 46336 of them actually end with r != n * m
  e.g. from {'i': -8, 'm': -8, 'n': -7, 'r': -8}: ok, final {'i': 0, 'm': -8, 'n': -7, 'r': 0}

a loop that can diverge: while x != 0 do x := x - 2 end, post x == 0
  exact wlp: 16/16 states (odd x loops forever, which partial correctness allows)
  exact wp:  8/16 states (only even x terminates)

300 random loop-free programs over 3-bit x, y: syntactic wp == semantic wlp == execution on 300/300
300 random programs with loops: fixpoint wlp/wp == execution on 300/300
```

1. **Overflow shows up as an exact precondition, not a footnote.** `abs`'s wp
   excludes exactly the 16 states with `x = -8`: on a 4-bit machine there is
   no `+8`, so `-x` is still negative. The weakest precondition *is* the bug
   report. The swap without a temporary (`x := x + y; y := x - y; x := x - y`) is proved
   correct *including* overflow, because it only needs addition mod 2^W.
2. **A correct invariant still gives states away.** For multiplication by
   repeated addition, the natural invariant `r == i*m && 0 <= i <= n` needs
   `n >= 0` (32768 of 65536 states). The exact fixpoint also accepts 5120
   states with `n < 0` and `n*m == 0 (mod 16)`: the loop never runs, `r` stays
   0, and the product wraps to 0 anyway. Every lost state has that shape
   (checked in the tests). The invariant wasn't wrong, just written with
   ordinary integers in mind.
3. **Skipping the VCs breaks soundness badly.** Stepping `i` by 2 with the
   same invariant makes both VCs fail, and the resulting "precondition" is
   `true`. It claims all 65536 states are safe, and 46336 of them end with
   `r != n*m`.
4. **Partial and total correctness differ by exactly the diverging states.**
   For `while x != 0 do x := x - 2 end` every state is partially correct, and
   only the even ones terminate. On 4 bits, `-8` is even, wraps round, and
   reaches 0.

## Limits

The machine-word semantics is the trick that makes everything decidable. It
is also the limit: these are proofs about 3- and 4-bit words, not about
mathematical integers or 64-bit machines. The formulas are not simplified,
so wp terms grow with the program. There are no arrays, procedures or
quantifiers.

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```
