# 020 -- A tiny compiler: one language, two engines

The bridge between the interpreters (005, 006) and the machine (009):
lower a tree to instructions, then prove the lowering correct.

- **Engine 1** -- an AST interpreter (walk the tree).
- **Engine 2** -- a compiler that emits stack bytecode, plus a small VM.

The compiler is *correct* when both engines agree on everything they are
given. So the tests generate **300 random programs** and require identical
output from both -- and then hold the **constant-folding optimizer** to the
same standard: it must not change what any of 100 random programs prints.

## Run it

```sh
python3 compiler.py            # the demo: sum 1..10, both engines, with bytecode
python3 compiler.py --dump     # add the disassembly
python3 compiler.py --optimize # fold constants first
python3 compiler.py prog.sl    # run a file
```

## Test it

```sh
python3 -m unittest discover -v
```

## The language

```
total = 0; i = 10;
while (i > 0) { total = total + i; i = i - 1; }
print total;                      # 55
```

Assignment, `if`/`else`, `while`, `print`; expressions with arithmetic,
comparisons, `&&`/`||`/`!`; C-style truthiness and truncating division
(`-7 / 2 == -3`, `7 % -2 == 1`) -- implemented once and shared by both
engines so the semantics cannot drift.

## Compiled shape

```
   2  push   10        ; i = 10
   3  store  i
   4  load   i         ; top of the loop
   5  push   0
   6  gt
   7  jz     17        ; exit when i > 0 is false
   ...
  16  jmp    4         ; back to the top
  17  load   total
  18  print
  19  halt
```

`&&` and `||` compile with branches, so they short-circuit: the test
`0 && (1 % 0)` prints `0` in both engines instead of dividing by zero.

## Dependency-free
