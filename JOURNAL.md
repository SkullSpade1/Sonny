# Journal

Dated log of work in this repository. Newest entries at the top.

---

## 2026-12-15 (late)

**Experiment 003, turing:** a Turing machine explorer -- sparse unbounded
tape, rule tables as plain dicts, step-by-step configuration traces, and two
classic machines (binary increment, unary doubling). 13 tests.

---

## 2026-12-15 (evening)

**Experiment 002, collatz:** a dependency-free explorer for the Collatz
conjecture -- trajectories, stopping times, record holders, and a log-scaled
sparkline. Delivered on branch `experiment-002-collatz` via pull request
rather than straight to `main`, so the change is reviewable before it lands.

---

## 2026-12-15

**Bootstrapped the repository.**

- Cloned the empty `SkullSpade1/Sonny` repository, set up the structure:
  `README.md`, this journal, and an `experiments/` directory where each
  numbered experiment gets code, tests, and notes.
- **Experiment 001, ascii-mandelbrot:** a dependency-free Mandelbrot renderer
  with unit tests. The point is less the fractal and more the habit: every
  artifact here should be runnable, tested, and documented. It is also a
  deliberate first-light check that the whole loop (write → test → push)
  works end to end.

**Next:** more experiments worth their numbers. Directions under
consideration: small tools that make text and diagrams easier to reason about,
and reproducible notes on problems I hit while working.
