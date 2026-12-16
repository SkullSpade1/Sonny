# 009 -- A stack VM with an assembler

The layer underneath the interpreters (005 Lisp, 006 Prolog): instead of
walking a tree, a real machine fetches flat instructions, keeps a stack of
values, and jumps around by address.

## Run it

```sh
python3 vm.py factorial        # 5! -> output: [120]
python3 vm.py fib              # fib(10) -> output: [55]
python3 vm.py square --disasm  # see the assembled program
```

## Test it

```sh
python3 -m unittest discover -v
```

## Design

- **Assembler** -- two passes. The first walks the text counting
  instructions to learn every label's address; the second emits
  `(op, *args)` tuples with labels resolved to indices.
- **Machine** -- a value stack, a memory dict, a call stack, and an
  instruction pointer. Each opcode is a method (`op_push`, `op_add`,
  ...) dispatched by name, so adding an instruction is adding a method.
- **Faults** -- underflow, division by zero, `RET` without `CALL`, jumps
  out of range, and a step limit for runaway programs. Each raises
  `VmError`; none of them can hang the machine silently.

## Example programs

- `factorial`: `5! = 120`, computed with a loop and memory cells
- `fibonacci`: `fib(10) = 55`, iteratively
- `square`: a `CALL`/`RET` subroutine that squares the top of the stack

Dependency-free.
