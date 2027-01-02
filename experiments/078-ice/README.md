# 078 -- Growing guesses against ICE-style learning

077 enumerates every relation that fits some sampled runs, prunes them with
Houdini, and adds one monomial when the proof fails. ICE-style learning
([Garg, Löding, Madhusudan and Neider, CAV 2014](https://doi.org/10.1007/978-3-319-08867-9_5))
proposes one invariant at a time and learns from why it was rejected. Does
letting counterexamples drive the search beat enumerating first?

**With the same sampled runs the two prove exactly the same triples**: 231 of
231 valid ones proved and 75 of 75 invalid ones refuted, none wrongly by
065's exact referee. ICE tries 1.0 million candidates to 077's 2.8 million,
and takes half the time. **Without sampled runs, as ICE is usually
described, it is much worse**: it gives up on 35 invalid triples and tries
102.6 million.

## How it works

The *teacher* checks a proposed invariant and returns one random
counterexample: a **positive** (an entry state it leaves out), a **negative**
(an exit it allows that breaks the postcondition), or an **implication** (a
state inside it whose successor is outside).

The *learner* sees only these examples, never the program. It proposes a
conjunction of atoms from 077's grammar that fits all of them:

1. Pick a state that must be excluded: a negative, or the start of an
   implication whose end is outside.
2. Look for an atom that is false there and true at every positive, first
   among those already looked at, then by enumerating new ones, **stopping at
   the first that works**.
3. If no atom can exclude an implication's start, every conjunction of this
   size contains it, so it and its successors count as positive for now.
4. If no atom can exclude a negative, no conjunction of this size exists.
   Only then allow one more monomial, up to five.

A state that is both positive and negative lies on a real run that breaks the
postcondition, so the triple is refuted.

**ICE** gets 8 sampled runs at the start and 8 more before each growth, as
077 does. **Plain ICE** gets none.

## All eight benchmarks

*Tried* counts the bounds, orderings and relations looked at. *Checks* are
Houdini calls for 077 and invariants shown to the teacher for ICE. A Houdini
call checks a whole pool over several rounds, so the two are not the same
unit. *Wrong* counts proofs of invalid triples and refutations of valid ones.

```
                       valid proved refuted gave up wrong     tried checks seconds
  mult 077                50     50      40       0     0     57720     75    0.52
  mult ICE                50     50      40       0     0     29592    417    0.51
  mult plain ICE          50     50      12      28     0  98782431   1257   44.13
  countdown 077           14     14       7       0     0       504     14    0.00
  countdown ICE           14     14       7       0     0       630     80    0.00
  countdown plain ICE     14     14       7       0     0       702    158    0.00
  lockstep 077            21     21       0       0     0      1386     21    0.03
  lockstep ICE            21     21       0       0     0      1008     77    0.02
  lockstep plain ICE      21     21       0       0     0      1008     84    0.02
  divide 077              90     90       0       0     0   1907256    209    2.30
  divide ICE              90     90       0       0     0    773319    580    0.88
  divide plain ICE        90     90       0       0     0   1855299   2031    2.20
  triangle 077            14     14       7       0     0     27708     20    0.03
  triangle ICE            14     14       7       0     0      5895    108    0.02
  triangle plain ICE      14     14       7       0     0     27954    202    0.04
  squares 077             14     14       7       0     0      3516     17    0.02
  squares ICE             14     14       7       0     0      2268     86    0.02
  squares plain ICE       14     14       0       7     0   1759080    204    0.82
  twice 077               14     14       7       0     0      8700     23    0.03
  twice ICE               14     14       7       0     0      1656    118    0.02
  twice plain ICE         14     14       7       0     0      2556    208    0.03
  sumdown 077             14     14       7       0     0    766716     33    0.21
  sumdown ICE             14     14       7       0     0    184542    106    0.10
  sumdown plain ICE       14     14       7       0     0    184542    234    0.10
  total 077              231    231      75       0     0   2773506    412    3.13
  total ICE              231    231      75       0     0    998910   1572    1.58
  total plain ICE        231    231      40      35     0 102613572   4378   47.33
```

Three other sampling seeds give the same verdicts, with 2.77 million tried for
077 and 1.00 to 1.06 million for ICE.

## What was found

1. **Stopping early saves the work, and how much is partly luck.** Before
   growing, ICE has to exhaust every smaller size, just as 077 does. It can
   save only at the last size, by meeting a good atom early. On
   `sumdown {n >= 0}` it tries all 57414 candidates below size five, then
   3366 of the 193536 at size five. That is a lucky enumeration order: with
   the monomials shuffled 20 times, the count at size five has a median of
   71638 and runs from 11094 to 192966. Over all eight benchmarks, five
   shuffles give totals from 0.59 to 1.94 million, always below 077's 2.77
   million. `countdown` goes slightly the other way, because ICE has to offer
   every bound while 077 reads its bounds off the samples.
2. **The counterexamples choose which atom to stop at, not where to look.**
   NEXT.md hoped they would steer the search. In this learner they decide
   when an atom is good enough, but the atoms still arrive in a fixed order.
3. **Sampled runs matter more than the choice of method.** Plain ICE still
   proves every valid triple, but gives up on 35 of the 75 invalid ones. Once
   no conjunction excludes the bad exit it has nothing to propose, so the
   teacher never gets to show that a real run reaches that exit, and it grows
   to size five for nothing. 077 found the same trap.
4. **Most of a failed search in 077 was building masks.** For the invalid
   `mult {m >= 0 && n <= 0}`, 077 without fresh runs gave up after 181 s in a
   rerun here, and 173 s of that went on evaluating each fitting relation in
   all 4096 states. Plain ICE gives up on the same triple in 1.9 s, after
   looking at every relation, because it builds a mask only for atoms it
   uses. 077's README blamed enumeration, and now has a correction.

## Limits

Same 3-bit machine, benchmarks and grammar as 077. This is one conjunctive
learner written for this comparison, not the published ICE tools, which
can also learn disjunctions. A solver or a decision-tree learner could use
the counterexamples to skip relations altogether, and was not tried. The
times compare two Python programs, and part of the gap is implementation
(finding 4). Only `sumdown` needs more than three monomials.

`hoare.py`, `houdini.py`, `templates.py` and `growing.py` are verbatim copies
of 065's, 066's, 067's and 077's `main.py`, apart from the first docstring
line.

## What is checked

- Every counterexample is real, and the teacher accepts only a proof.
- Atoms agree with their formulas evaluated by 065, and an exhausted
  enumeration counts exactly 077's grammar size.
- Every hypothesis fits every example seen so far.
- On three benchmark families, ICE proves a triple at exactly the smallest
  size, up to two, at which Houdini succeeds on the whole grammar.
- Every verdict over all eight families agrees with the referee.

```sh
python3 main.py                      # 077 and ICE, about 50 seconds
python3 main.py --long               # with plain ICE, about 95 seconds
python3 -m unittest discover -v      # 10 tests, about 4 seconds
```

Dependency-free (stdlib only).
