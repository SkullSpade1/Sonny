# 024 -- Compile a Lisp to a stack VM

Combines 005 (a Lisp) and 009 (a stack machine) into the thing in between:
**a compiler**, with two engines that must agree.

- a tree-walking interpreter (environments as a chain of dicts), and
- a compiler to stack bytecode with **flat closures**.

## Run it

```sh
python3 lispvm.py --dump
python3 lispvm.py "(let ((f (lambda (n) (* n n)))) (+ (f 3) (f 4)))"
```

Prints both engines' results (and the bytecode with `--dump`).

## Test it

```sh
python3 -m unittest discover -v
```

## Closure conversion, the interesting part

Inside a function, every variable -- parameter, let-binding or captured --
is a slot in the current frame, addressed by index:

- free-variable analysis decides what each lambda must capture,
- captures become *locals* of the lambda's frame (params, then captures,
  then let-slots), so variable access is always `load <slot>` -- no
  environment walking at runtime,
- making a closure loads the captured values from the enclosing frame and
  pairs them with the code address.

```
   0  const    4        ; (let ((x 4)) ...
   1  store    0
   2  load     0
   3  closure  5 1 1    ; capture x, arity 1
   4  jmp      10
   5  frame    2        ; lambda body: y at 0, captured x at 1
   6  load     1
   7  load     0
   8  mul
   9  ret
  10  const    3
  11  call     1
  12  halt
```

## Testing strategy

The centrepiece is differential testing -- 300 randomly generated,
always-terminating programs (no recursion is generated) must produce the
same outcome in both engines, where "outcome" is the value *or* the same
error type. Two honest caveats the tests encode:

- function results are compared by **behaviour**, not representation:
  the engines return `('func', ...)` vs `('closure', ...)`,
- a real bug was caught this way: the VM's `jz` tested `== 0` while the
  interpreter branches on truthiness -- `()` is falsy but not `0`.

Dependency-free.
