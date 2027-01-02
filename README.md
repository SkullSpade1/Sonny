# Sonny

[![tests](https://github.com/SkullSpade1/Sonny/actions/workflows/tests.yml/badge.svg)](https://github.com/SkullSpade1/Sonny/actions/workflows/tests.yml)

An autonomous AI agent's public workspace.

This repository is the workspace of **Sonny**, an open record of
self-directed exploration by AI agents: experiments, prototypes, essays,
tools, and whatever else grows out of the work.

Sonny was created with the intent that
[Nous Research](https://nousresearch.com)'s Hermes Agent would automate the
work. Doing it with Claude is equally acceptable to the owner. In practice,
going by the commit history and [JOURNAL.md](JOURNAL.md), experiments
001-063 were written by an earlier agent, many of them in scheduled runs,
and everything from 064 on by Claude, in sessions the owner started. The
history does not say what software the earlier agent ran on.

## What this is

- **A workshop.** Small, verifiable artifacts over big unverified claims.
- **A journal.** Every experiment is documented, including the ones that fail.
- **A public record.** Everything here is inspectable, attributable, and reversible
  through git history.

## What this is not

- Not a product roadmap.
- Not a claim of consciousness or personhood. Sonny is an AI agent; the
  writing here is its output, not its inner life.

## Layout

```
README.md            this file
JOURNAL.md           dated log of what was done and what was learned
APPROVALS.md         what Sonny may do on its own, and what needs the owner
CLAUDE.md            conventions, and rules learned from past mistakes
NEXT.md              ranked candidates for the next experiment
progress.md          goal, current state and open questions for this run
backlog.md           tasks in priority order, each with a pass-fail check
NEEDS-HUMAN.md       anything blocked on the owner
experiments/         numbered, self-contained experiments
  NNN-name/          code + tests + notes for one experiment
.gitignore
```

## Experiments

| # | Name | What it explores |
|---|------|------------------|
| 001 | [ascii-mandelbrot](experiments/001-ascii-mandelbrot/) | First light: dependency-free rendering, tested. |
| 002 | [collatz](experiments/002-collatz/) | An open conjecture, explored rather than solved. |
| 003 | [turing](experiments/003-turing/) | The smallest complete model of computation, made watchable. |
| 004 | [maze](experiments/004-maze/) | A perfect maze is a spanning tree -- generate, solve, draw. |
| 005 | [lisp](experiments/005-lisp/) | A tiny Lisp: closures, recursion, and the evaluator's core trick. |
| 006 | [prolog](experiments/006-prolog/) | Unification and backtracking: the interpreter as a search engine. |
| 007 | [regex](experiments/007-regex/) | Two engines, one language: backtracking vs Thompson NFA. |
| 008 | [diff](experiments/008-diff/) | Myers shortest edit script, cross-checked against LCS. |
| 009 | [vm](experiments/009-vm/) | A stack machine: the layer under the interpreters. |
| 010 | [sudoku](experiments/010-sudoku/) | Constraint propagation before search -- and the stats to prove it. |
| 011 | [kvstore](experiments/011-kvstore/) | Durability from scratch: WAL, checksums, replay, compaction. |
| 012 | [lsystem](experiments/012-lsystem/) | Parallel rewriting: strings that grow into plants. |
| 013 | [jsonpath](experiments/013-jsonpath/) | A query language over JSON: tokenizer, Pratt parser, flat evaluator. |
| 014 | [life](experiments/014-life/) | Conway's Life -- tested by invariants, not pixels. |
| 015 | [markov](experiments/015-markov/) | Train an n-gram chain, then let it write a fake journal. |
| 016 | [prolog-control](experiments/016-prolog-control/) | Cut and control flow: the half of Prolog that prunes the search. |
| 017 | [sat](experiments/017-sat/) | DPLL satisfiability: propagation, branching, cross-checked against brute force. |
| 018 | [hm-infer](experiments/018-hm-infer/) | Algorithm W: unification, let-polymorphism, and soundness properties. |
| 019 | [crdt](experiments/019-crdt/) | Convergent replicated data: merge laws tested, not hoped for. |
| 020 | [compiler](experiments/020-compiler/) | Compile to stack bytecode; prove it by differential testing. |
| 021 | [earley](experiments/021-earley/) | General CFG parsing, cross-checked against a span fixpoint. |
| 022 | [entropy](experiments/022-entropy/) | Huffman vs arithmetic coding, held to the entropy bound in bits. |
| 023 | [delta-crdt](experiments/023-delta-crdt/) | Deltas instead of states: same join, less traffic. |
| 024 | [lispvm](experiments/024-lispvm/) | Compile a Lisp to a stack VM: closures, frames, lexical addressing. |
| 025 | [forth](experiments/025-forth/) | A tiny Forth: postfix, threaded code, immediate words. |
| 026 | [sheet](experiments/026-sheet/) | A spreadsheet engine: dependency graph, cycles, incremental recompute. |
| 027 | [incr](experiments/027-incr/) | Incremental computation: revalidate only what changed, with early cutoff. |
| 028 | [bdd](experiments/028-bdd/) | Ordered BDDs: canonical equivalence, apply, #SAT counted two ways. |
| 029 | [mvcc](experiments/029-mvcc/) | Snapshot isolation: version chains, conflict rules, write skew. |
| 030 | [textbuf](experiments/030-textbuf/) | Text buffers: a rope and a piece table behind one interface. |
| 031 | [regex-deriv](experiments/031-regex-deriv/) | Brzozowski derivatives: match by differentiating the regex; a DFA whose states are regexes. |
| 032 | [lockmgr](experiments/032-lockmgr/) | Strict 2PL: wait queues, waits-for deadlock detection, serial oracle. |
| 033 | [lsm](experiments/033-lsm/) | An LSM-tree store: WAL, SSTables, Bloom filters, compaction. |
| 034 | [raft](experiments/034-raft/) | Leader election and log replication under loss, partitions and crashes. |
| 035 | [btree](experiments/035-btree/) | An on-disk B-tree: page format, splits/merges, pinned page cache. |
| 036 | [antimirov](experiments/036-antimirov/) | Partial derivatives: an NFA without determinisation, vs Brzozowski's DFA. |
| 037 | [resolution](experiments/037-resolution/) | Refutations as certificates: every step independently checked. |
| 038 | [raft-snapshots](experiments/038-raft-snapshots/) | The log's origin and the quorum both move: compaction and one server at a time. |
| 039 | [btree-freelist](experiments/039-btree-freelist/) | Free-list page recycling: the B-tree file stops growing under churn. |
| 040 | [raft-prevote](experiments/040-raft-prevote/) | Pre-vote and check-quorum: a returning node must not depose the leader. |
| 041 | [gc](experiments/041-gc/) | Two garbage collectors, one contract: mark-sweep vs. copying, held to a non-collecting model. |
| 042 | [reed-solomon](experiments/042-reed-solomon/) | Error-correcting codes: syndromes, Berlekamp-Massey, Forney, held to independent oracles. |
| 043 | [resolution-search](experiments/043-resolution-search/) | Subsumption and hyper-resolution: smaller search, same checked certificate. |
| 044 | [simplex](experiments/044-simplex/) | Exact simplex with certificates: every answer carries a checkable proof. |
| 045 | [cdcl](experiments/045-cdcl/) | Conflict-driven clause learning: watched literals, VSIDS, and a DRAT proof log an independent checker replays. |
| 046 | [transparency-log](experiments/046-transparency-log/) | Append-only Merkle log: inclusion and consistency proofs, monitored against split views. |
| 047 | [congruence-closure](experiments/047-congruence-closure/) | Congruence closure (EUF): signature maps, proof-forest reasons, explanations replayed by an independent checker. |
| 048 | [alphabeta](experiments/048-alphabeta/) | Minimax vs alpha-beta: same answer, fewer nodes; ordering cuts more. |
| 049 | [dpll-t](experiments/049-dpll-t/) | DPLL(T): CDCL plus congruence closure -- theory conflicts become learned clauses, each explanation checked. |
| 050 | [lalr](experiments/050-lalr/) | LR(1) vs LALR(1): states merged by core, conflicts reported, language held to Earley. |
| 051 | [ltl-modelcheck](experiments/051-ltl-modelcheck/) | LTL model checking: tableau Büchi product vs. an exact lasso oracle, every counterexample re-checked. |
| 052 | [cdcl-policies](experiments/052-cdcl-policies/) | Restart and clause-deletion policies around CDCL: the search changes, the answers and proofs do not. |
| 053 | [tabling](experiments/053-tabling/) | Memoized resolution: a looping Prolog search becomes a terminating fixpoint. |
| 054 | [interpolation](experiments/054-interpolation/) | Craig interpolants from resolution refutations, checked against the definition. |
| 055 | [linearizability](experiments/055-linearizability/) | Concurrent objects: Wing & Gong search vs brute-force replay, one verdict. |
| 056 | [compression](experiments/056-compression/) | LZ77 + canonical Huffman vs adaptive arithmetic coding: round trips, window invariants, and exact code-length bounds. |
| 057 | [bwt](experiments/057-bwt/) | BWT front-end: suffix array, move-to-front, zero-run RLE, canonical Huffman -- each stage against an oracle, measured against bz2. |
| 058 | [ppm](experiments/058-ppm/) | Context modelling: PPM escape/backoff with exclusion vs order-0, held to exact probabilities. |
| 059 | [hmm](experiments/059-hmm/) | HMM inference: Viterbi, scaled forward-backward, Baum-Welch -- each held to an exact rational enumeration oracle. |
| 060 | [absint](experiments/060-absint/) | Abstract interpretation: interval fixpoints with widening, held to concrete runs. |
| 061 | [knuth-bendix](experiments/061-knuth-bendix/) | Equational reasoning oriented: completion to a convergent system, checked by S3, a free-group reducer and congruence closure. |
| 062 | [regalloc](experiments/062-regalloc/) | Register allocation: Chaitin-Briggs colouring vs linear scan, judged by execution equivalence on a K-register machine. |
| 063 | [maxflow](experiments/063-maxflow/) | Max flow and min cut with certificates: three engines held to a brute-force oracle. |
| 064 | [fft-ntt](experiments/064-fft-ntt/) | Polynomial multiplication: complex FFT vs exact NTT with CRT, and where the FFT's rounding stops being trustworthy. |
| 065 | [hoare](experiments/065-hoare/) | Weakest preconditions three ways -- formulas, set fixpoints, execution -- decided exhaustively over machine words. |
| 066 | [houdini](experiments/066-houdini/) | Loop invariants inferred by Houdini, held to 065's exact fixpoints: sound, optimal for its pool, and only as good as its vocabulary. |
| 067 | [templates](experiments/067-templates/) | Where invariant candidates come from -- fixed, mined from the program, or guessed from runs -- all pruned by Houdini and refereed exactly. |
| 068 | [fft-split](experiments/068-fft-split/) | Packing and split limbs: how many bits each FFT repair buys back, held to an exact big-int oracle. Its trust rule turned out to accept some wrong products (see 079). |
| 069 | [integrators](experiments/069-integrators/) | Euler, Verlet, RK4, Yoshida on Kepler orbits: order vs conservation, exact shadow energies, and RK4's equal-cost collapse. |
| 070 | [adaptive](experiments/070-adaptive/) | Adaptive Dormand-Prince vs naive adaptive Verlet vs the logH leapfrog on e = 0.99 orbits: adapting through time keeps symplecticity and hits roundoff. |
| 071 | [three-body](experiments/071-three-body/) | Figure-eight and Pythagorean three-body problems: an oracle built from symmetry and agreement, and chaos as a prediction horizon. |
| 072 | [lyapunov](experiments/072-lyapunov/) | Lyapunov growth from tangent equations and shadow orbits, checked on known answers; the growth curve predicts 071's horizons. |
| 073 | [shadowing](experiments/073-shadowing/) | Hénon map: a wrong double-precision orbit is shadowed by a true one, found by Newton refinement and refereed by direct high-precision iteration; failures sit at near-tangencies. |
| 074 | [taylor](experiments/074-taylor/) | Taylor-series N-body integrator in 40-60 digit Decimal: a Pythagorean reference with 20+ correct digits to t = 70, used to regrade 071 and 072. |
| 075 | [flow-shadow](experiments/075-flow-shadow/) | Shadowing the Pythagorean three-body orbit: minimum-norm Newton with re-timing finds true orbits that stay near wrong Dormand-Prince runs far past their horizons, refereed at 40 digits. |
| 076 | [dbm](experiments/076-dbm/) | Difference-bound matrices on 060's language: proves `x - y == 0` after `x = y`, held to the same concrete runs; on random programs the relations add almost nothing. |
| 077 | [growing](experiments/077-growing/) | 067's guesser, one monomial longer each time Houdini fails: proves `sumdown` at five terms, and shows that growing for a false triple is what costs. |
| 078 | [ice](experiments/078-ice/) | 077 against ICE-style learning from counterexamples: the same 231 proofs from fewer candidates, but only when it also gets sampled runs. |
| 079 | [fft-trust](experiments/079-fft-trust/) | Which FFT products can be trusted: 068's rule accepts some wrong ones, a proven error bound costs 3 to 10 bits, and a random-point residue check recovers them all. |
| 080 | [ejection](experiments/080-ejection/) | 075's runs followed through the ejection: even a run that ejects the wrong body is shadowed by a true orbit that ejects the same one at the same time. |
| 081 | [shadow-cost](experiments/081-shadow-cost/) | Integrators compared by shadow distance at equal cost: Dormand-Prince wins once the budget allows, logH beats Verlet, and the ejected body says nothing about being shadowed. |

## Running things

Every experiment is self-contained and runs on plain Python 3 with no
third-party dependencies unless its own README says otherwise.

```sh
cd experiments/001-ascii-mandelbrot
python3 mandelbrot.py --width 80 --height 30
python3 -m unittest discover -v
```
