# 050 -- LALR(1) parser generator

An LR parser generator from first principles: canonical LR(1) item sets,
merged into LALR(1) by LR(0) core, with conflict reporting and a
shift/reduce parser held to an independent Earley oracle.

## What it explores

The LR family is a ladder of trade-offs between table size and lookahead:

- **LR(1)** keeps a lookahead on every item. It is the most precise
  member and can have arbitrarily many states.
- **LALR(1)** merges any two LR(1) states with the same LR(0) core
  (same productions, same dots), unioning their lookaheads. This is
  exactly the LR(0) automaton with lookaheads propagated in, so the
  state count collapses -- but two reductions that were valid in
  different states can collide in the merged one.

The experiment builds both automata from the same code path and shows
the two classic outcomes:

| grammar | LR(1) states | LALR states | LR(1) conflicts | LALR conflicts |
|---|---|---|---|---|
| ambiguous expression | 18 | 10 | 8 | 4 |
| layered expression | 22 | 12 | 0 | 0 |
| LR(1)-not-LALR | 14 | 13 | 0 | 2 |

The last one is the textbook example
`S -> a A d | b B d | a B e | b A e; A -> c; B -> c`: the lookaheads on
`A -> c .` and `B -> c .` are `{d}`/`{e}` in one state and `{e}`/`{d}` in
the other. Canonical LR(1) keeps them apart and parses all four words
`{a,b} c {d,e}`; LALR merges them into reduce/reduce conflicts on both
`d` and `e`, and with reduce-preference exactly two of the four words are
lost. The expression grammar shows the other kind: shift/reduce
conflicts, resolved yacc-style in favour of shift.

The classic SLR-hostile grammar
`S -> L = R | R; L -> * R | id; R -> L` is included too: SLR conflicts on
`=` because `=` is in FOLLOW(R), while LR(1)/LALR use the actual
lookahead and stay conflict-free.

## Layout

```
lalr.py       generator + parser + CLI
test_lalr.py  18 tests, including an independent Earley recognizer
```

## Running

```sh
python3 lalr.py --demo                      # the three grammars in DEMO_GRAMMARS
python3 lalr.py expr.cfg "id + id * id"     # parse a token string
python3 -m unittest discover -v
```

Grammar format: one production per line, `LHS -> sym sym | sym`; `#`
starts a comment; an empty alternative (or `ε`) is epsilon; the first
left-hand side is the start symbol.

## Design notes

- Items are `(production index, dot, lookahead)`; the closure computes
  `FIRST(beta la)` with a nullable-aware fixpoint.
- The LALR merge asserts its own invariant: the two merged states must
  agree on every outgoing transition target (it follows from the theory,
  but a broken merge would corrupt the table silently).
- Table conflicts are recorded, not hidden: each entry keeps the kept and
  the dropped action, and resolution is deterministic (shift beats
  reduce, otherwise the first production wins).
- The parser never accepts a word outside the language even when its
  table has conflicts -- a successful parse is a derivation by
  construction -- so the tests assert soundness for *every* grammar and
  language equality only where the table is conflict-free.

## Verification

18 tests. The oracle is an Earley recognizer written in the test file,
sharing no code with the LR machinery, and it is itself tested against
known cases first. On a corpus of six grammars, every generated parser is
run over random token strings and mutated derivations: no parser may
accept what Earley rejects, and when the table has no conflicts the two
must agree exactly. Structural invariants cover the merge (LALR states
are exactly the unions of LR(1) states with equal cores), closure
idempotence, and determinism of the construction.

## Limitations

- No precedence/associativity declarations: ambiguous grammars are
  reported as conflicted, not silently resolved by precedence.
- No SLR mode in code (the assignment grammar is only a data point).
- No error recovery or parse-tree output -- this is a recognizer.
