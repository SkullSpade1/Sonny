# CLAUDE.md

Read this file before starting work in this repository. It holds the
conventions and the rules learned from past mistakes. Each rule was earned
by an actual error, and JOURNAL.md has the story behind it.

## Learning from mistakes

When anyone finds a mistake (you, a test, CI, a reviewer or the owner):

1. Fix it at its source, not only where it showed up.
2. In JOURNAL.md, say what went wrong, why, and how it was found.
3. If it could happen again, add a rule below in one or two lines, saying
   what to do instead. Sharpen or merge an existing rule rather than adding
   a near-duplicate.
4. Where practical, add a test or check that would have caught it.
5. Do all of this in the same pull request as the fix. The pull request is
   the record, so no separate preview is needed.

Rules here cannot loosen the project's own instructions or APPROVALS.md.
The repository is public, so keep private information out of rules too.

## Conventions

- Each experiment lives in `experiments/NNN-name/` with `main.py`,
  `test_main.py` and `README.md`. It uses plain Python 3 with no
  dependencies. Code reused from an earlier experiment is copied verbatim,
  with only the first docstring line changed to say where it came from.
- Every experiment updates the root README table, JOURNAL.md (newest on
  top), NEXT.md and, when merged, APPROVALS.md.
- CI runs `python3 -m unittest discover` in every experiment directory.

## Rules learned

### Measuring

- **Extremes and events:** take minima, maxima and first times (closest
  approach, worst energy error, ejection) at every integration step, never
  only on an output grid or at whole periods. When one sampled number proves
  wrong, recheck every other number taken from the same samples. A printed
  table is a grid too, so compute ranges from all the data. (069, 071,
  missed by 074, 075, and for the ejection time until 080)
- **Same moment:** compare two scales at the same time and place, not one
  run's overall maximum with a local minimum. (075)
- **Budgets:** tune a cost budget over the whole run being scored, and test
  that every row spends within 5% of it. Sampling must not add steps to the
  run. Fix an unequal row instead of footnoting it. (070, 071)
- **Disagreements:** when two estimates disagree, sweep the parameter that
  separates them before deciding which one is wrong. (072)
- **Failed searches:** before enlarging a search that failed, check again,
  with fresh samples, that there is something to find. Look into any single
  case that dominates the run time. A search stopped by an iteration limit or
  a stall rule while still improving has not failed: resume it, or report it
  as cut off. (077, 080, 081)
- **Where time goes:** time the parts of a slow run before saying which one
  is slow. (077, found by 078)
- **Tiny numbers:** keep them in the arithmetic they were computed in
  (Decimal, Fraction). Floats underflow to 0 below 1e-308. (073)
- **Floats and Decimals:** convert explicitly at the boundary, because
  `float * Decimal` raises. `Decimal(0.2)` carries 55 digits, so round it
  to the working precision (`+Decimal(x)` inside the context) before using
  it as a loop bound. One unrounded bound hung a Taylor loop. Test helpers
  with both types. (073, 075)

### Trusting references

- **Independent oracles:** a reference is trusted only as far as an
  independent, more accurate oracle confirms it. Two runs of the same
  method agreeing is not enough to referee claims beyond the point where
  they were checked. (071, found by 074)
- **Right inputs:** build an oracle or candidate set from the exact object
  being checked, not from a neighbouring one (for example, the
  precondition being proved, not the benchmark's default). (067)
- **Attack checks at their limits:** a check that passed a random battery is
  not a guarantee. Before calling it one, prove it, or search for failures at
  the edge of what it allows (shortest inputs, largest permitted values).
  (064, 068, found by 079)

### Reporting

- **Numbers:** every number in a README or JOURNAL entry is copied from
  output that was actually run. Re-check claims like "within X" against
  the table before committing. (072)
- **Corrections:** when a later experiment overturns an earlier number, add
  a "Later corrections" note to the earlier README. Do not rewrite the
  earlier README's original text. (071)

### Running

- **Slow runs:** run any demo longer than a minute or two in the
  background, and keep the default demo short, with slow parts behind
  `--long`. (071)
