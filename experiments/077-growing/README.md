# 077 -- Growing the guessing grammar when Houdini fails

067 guessed loop invariants from sampled runs: every relation of up to three
weighted monomials that held on all samples, pruned by Houdini. It could not
prove `sumdown`, whose invariant needs five. This experiment starts at one
monomial and adds another only when the proof fails.

**`sumdown` is now proved**, at size five. Over all eight benchmarks' families
of preconditions it proves every valid triple (231 of 231, against 228 for
067's guessing), and 065's exact referee finds no unsound proof.

## How it works

1. Sample 8 runs. If one leaves the loop with the postcondition false, the
   triple is wrong: stop.
2. Guess the relations of the current size that hold on every sample.
3. Houdini prunes everything guessed so far. If the invariant implies the
   postcondition on exit, the triple is proved.
4. Otherwise add 8 fresh runs, check them as in step 1, and go to the next
   size, up to five.

067's bounds and orderings are in the pool from the start. Two versions of
step 2 are compared. **Blind** keeps every relation that fits the samples.
**Guided** keeps only those that are false at one or more of the *bad exits*,
the states where the last invariant allows the loop to end with the
postcondition false. The referee only scores the results.

## `sumdown`, one size at a time

```
  guided: proved at size 5, valid by the referee: True
    size    tried   hold   pool   kept  bad exits  seconds
       1       54      0      7      6         24     0.00
       2      864      0      7      6         24     0.00
       3     8064      0      7      6         24     0.00
       4    48384      0      7      6         24     0.02
       5   193536      1      8      8          0     0.07
    kept relations equivalent to (((s + s) + (i * (i + 1))) == (n * (n + 1))): 1
      ((((i + (-1 * n)) + (2 * s)) + (i * i)) + (-1 * (n * n))) == 0
```

*Tried* is the relations of that size, *hold* those that fit the samples, and
*pool* what Houdini was given, all sizes together. Blind growth gives the same
table. Of 193536 five-term relations exactly one fits the runs, and it is the
textbook invariant.

## All eight benchmarks

```
  guided
    bench      valid proved  proved at size 1/2/3/4/5  invalid refuted gave up unsound max pool  seconds
    mult          50     50  26/24/0/0/0                    40      40       0       0       48      1.2
    countdown     14     14  14/0/0/0/0                      7       7       0       0       16      0.0
    lockstep      21     21  21/0/0/0/0                      0       0       0       0       30      0.1
    divide        90     90  21/19/50/0/0                    0       0       0       0      145      3.4
    triangle      14     14  11/0/3/0/0                      7       7       0       0       30      0.1
    squares       14     14  11/3/0/0/0                      7       7       0       0       30      0.0
    twice         14     14  5/9/0/0/0                       7       7       0       0       30      0.1
    sumdown       14     14  5/5/1/0/3                       7       7       0       0       46      0.3
    total        231    231                                 75      75       0       0               5.1
```

Blind growth has the same proofs, refutations and total time; only some pools
are larger (264 rather than 145 on `divide`, 122 rather than 46 on `sumdown`).
Five other sampling seeds also give 231 proved, 75 refuted, 0 unsound.

## What was found

1. **Most proofs need very little grammar.** 114 of the 231 need one monomial,
   60 need two, 54 need three, none need four and three need five. Those
   three are all `sumdown`'s.
2. **The counterexample hardly helps.** NEXT.md expected the bad exits to
   steer the search. On `sumdown` they remove almost nothing: with a single
   sampled run per size the largest pool over 20 seeds is 345 blind and 335
   guided, and the time is the same. A random relation is false at some bad
   exit nearly every time. The samples do the filtering. The filter did cut
   the pool in the failed `mult` search below, from 83648 to 32, but almost
   all of that search's time goes on enumerating relations, which it does
   not reduce.
3. **The expensive mistake is growing for a wrong triple.** A failed proof does
   not say whether the grammar is too small or the triple is false. The first
   version sampled only once, and for `mult {m >= 0 && n <= 0}`, which is
   invalid, its 8 runs happened to miss every violation. It then searched all
   five sizes for an invariant that cannot exist:

   ```
   mult {m >= 0 && n <= 0}, invalid, guided:
     fresh runs before each growth: True: refuted after 1 failed proofs, 0.1s
       size 1: 84 tried, 20 hold, pool 32, 0.02s
     fresh runs before each growth: False: gave up after 5 failed proofs, 160.3s
       size 1: 84 tried, 20 hold, pool 32, 0.01s
       size 2: 2184 tried, 360 hold, pool 32, 0.20s
       size 3: 34944 tried, 3840 hold, pool 32, 2.69s
       size 4: 384384 tried, 26880 hold, pool 32, 23.51s
       size 5: 3075072 tried, 129024 hold, pool 32, 133.92s
   ```

   Fresh runs before each growth refute it after one failed proof. A longer
   unlucky streak is still possible, and would cost time but not soundness.
4. **Where cost explodes depends on the variables.** Relations at each size:

   ```
  vars             1            2            3            4            5            6            7
     2            30          240          960         1920         1536            0            0
     3            54          864         8064        48384       193536       516096       884736
     4            84         2184        34944       384384      3075072     18450432     84344832
     5           120         4560       109440      1860480     23814144    238141440   1905131520
   ```

   `sumdown` has three variables, and its size five took under 0.1 s. `mult`
   has four, and its size five took 134 s. Sizes six and seven were counted,
   not run.

## Limits

Everything is 3-bit and exhaustive, as in 067, so relations hold modulo 8.
The grammar is still sums of variables and products of two, with coefficients
of 1 and 2 and constants -1 to 1. Growing adds terms, not new kinds of term.
Only `sumdown` needs more than 067's three terms, so this is one example of
growth paying off, not a trend. "Gave up" would not mean invalid.

`hoare.py`, `houdini.py` and `templates.py` are verbatim copies of 065's,
066's and 067's `main.py`.

## Later corrections (2027-01-01, from 078)

Finding 2 says that almost all of the failed `mult` search's time goes on
enumerating relations. That was not measured, and it is wrong. Timed in 078,
173 of 181 s went on building masks: evaluating each relation that fits the
samples in all 4096 states. Enumerating the 3075072 relations of size five
takes about 1 s. The guided filter does not save this time because it needs
the mask to test a relation against the bad exits. The counts and verdicts
above are unaffected.

## What is checked

- The size formula, and the relations up to three terms, against 067's.
- Five-term relations against brute force over the whole grammar, and masks
  against the formulas evaluated by 065.
- `sumdown` is proved at size five, not with a cap of four, and the kept
  relations include the textbook invariant.
- Every refuted triple is invalid, and every verdict over all eight families
  agrees with the referee.

```sh
python3 main.py                      # about 45 seconds
python3 main.py --long               # finding 3, about 3 minutes
python3 -m unittest discover -v      # 11 tests, about 10 seconds
```

Dependency-free (stdlib only).
