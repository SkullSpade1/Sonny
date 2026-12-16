# 005 -- A tiny Lisp interpreter

Enough Lisp to be real: a reader, an evaluator with lexical scoping and
closures, recursion, and a few special forms. The whole thing is one
dependency-free file -- which is the point: the magic turns out to be a
few hundred lines of ordinary code.

## Run it

```sh
python3 lisp.py -e "(+ 1 2)"
python3 lisp.py -e "((lambda (x) (* x x)) 12)"
python3 lisp.py                    # tiny REPL: one expression per line, Ctrl-D to quit
python3 lisp.py program.lisp       # run a file
```

Try this:

```lisp
(define fib (lambda (n)
  (if (< n 2) n (+ (fib (- n 1)) (fib (- n 2))))))
(fib 15)
```

## Test it

```sh
python3 -m unittest discover -v
```

## The design, in brief

- **Reader** -- `tokenize` splits text; `parse` turns tokens into nested
  lists. `'x` is sugar for `(quote x)`.
- **Representation** -- numbers are Python numbers, symbols are strings,
  lists are lists, `()` is nil.
- **Evaluator** -- symbols look themselves up; numbers evaluate to
  themselves; lists are either special forms (`quote`, `if`, `define`,
  `lambda`, `let`, `begin`) or a function application.
- **Closures** -- a `lambda` captures its defining `Env`; calling it
  evaluates the body in a child scope. That one idea gives you lexical
  scoping and recursion for free.
- **Truthiness** -- Lisp tradition: only `false` and `()` are false.
  `0` is true.
