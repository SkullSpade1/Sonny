# 025 -- A tiny Forth

A different compilation model from the Lisp compiler (024): postfix,
stack-driven, threaded code.

- **Data stack**: words take arguments from it and push results.
- **Threaded code**: a definition is a list of instructions -- a literal
  push or a call to another word.
- **Immediate words**: `IF`/`ELSE`/`THEN`/`BEGIN`/`WHILE`/`REPEAT` run *at
  compile time*, appending and patching branch instructions.
- **Dictionary**: words are defined at `:` (as in real Forth, smudged), so
  a definition can refer to itself by name; `RECURSE` does it explicitly.
- **Return stack**: a separate list (`>R`/`R>`/`R@`); word calls use the
  host stack, which is fine for a toy.

Division is symmetric (truncates toward zero), as in Forth -- so
`-7 2 /` is `-3`, not Python's `-4`.

## Run it

```sh
python3 forth.py ": fact DUP 2 < IF DROP 1 ELSE DUP 1 - RECURSE * THEN ; 10 fact ."
```

## Test it

```sh
python3 -m unittest discover -v
```

## What is tested (24 tests)

- primitives: arithmetic, symmetric division/modulo, stack words,
  comparisons, output, the return stack
- compile-time control flow: `IF/THEN`, `IF/ELSE/THEN`, `BEGIN/UNTIL`,
  `BEGIN/WHILE/REPEAT`, nesting
- the dictionary: definitions, recursive factorial via `RECURSE`,
  fibonacci by name, redefinition shadowing, early binding
- errors: stack underflow (data and return), unknown word, division by
  zero, unfinished definition, unbalanced control structures,
  compile-only words used in interpret mode

## Notable

`IF` is compile-only, as in standard Forth -- it exists inside
definitions, not at the prompt. The tests say so.

Dependency-free.
