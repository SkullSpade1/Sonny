# 063 -- Max flow, min cut, and certificates

Three independent max-flow engines on integer-capacitated directed graphs, and
a checker that accepts an answer only when the answer proves itself.

- **edmonds-karp** -- Ford-Fulkerson with BFS: always augment along a shortest
  path in the residual graph.
- **dinic** -- BFS levels, then a blocking flow by DFS with current-arc
  pointers, repeated until the sink leaves the level graph.
- **push-relabel** -- preflow-push (FIFO) with current-arc, relabel-to-lowest
  and an optional gap heuristic.
- plus **ford_fulkerson** with a pluggable path finder: BFS is Edmonds-Karp,
  and a longest-simple-path finder demonstrates the exponential worst case.

## Certificates, not trust

`verify_certificate(net, flow, s, t)` accepts a flow only if all of the
following check out, recomputed from the network alone:

1. **Flow certificate** -- one int per edge, `0 <= f <= capacity`, flow is
   conserved at every node except `s` and `t`, and the reported value equals
   the net inflow at `t` (= net outflow at `s`).
2. **Cut certificate** -- with `S` the nodes reachable from `s` in the
   residual graph and `T` its complement: `t` is not in `S`, every edge
   `S -> T` is saturated, every edge `T -> S` is empty, and the capacity of
   the cut equals the flow value. That last equality is weak duality plus a
   feasible flow -- an optimality proof, not a claim.
3. **Brute-force oracle** (small graphs) -- `brute_force_min_cut` enumerates
   every subset `S` with `s in S`, `t` not in `S` and takes the minimum:
   the independent ground truth the certificate is checked against.
4. **Decomposition** -- `decompose_flow` splits any feasible flow into
   weighted `s`-`t` paths and cycles; the pieces must reconstruct the flow
   edge by edge and the paths must sum to the value.

Bipartite matching is the same problem in disguise: `bipartite_network` builds
a unit-capacity flow network, `kuhn_max_matching` solves the matching
independently by augmenting paths, and Konig's theorem turns the minimum cut
into a minimum vertex cover (`konig_vertex_cover`), verified against brute
force on small graphs.

```
CLRS network: 6 nodes, 10 edges
engine           value  work
edmonds-karp        23  augmentations=3
dinic               23  phases=2 augmentations=3
push-relabel        23  pushes=12 relabels=10 gap_moves=3
certificate: |S|=4 |T|=2 cut capacity=23 = flow value=23; cut edges=3
  S=[0, 1, 2, 4] T=[3, 5]
brute-force min cut = 23 (witness S=[0, 1, 2, 4])

random battery (200 networks, 3..8 nodes, parallel edges allowed):
  200 networks checked, 121 with positive flow, 2346 edges
  augmentations: edmonds-karp=290 dinic=290; dinic BFS phases=202
  push-relabel: pushes=1105 relabels=713

bipartite matching (8 left, 8 right, 18 pairs):
  flow matching size = 6, pairs = [(0, 5), (1, 0), (2, 2), (3, 3), (4, 7), (5, 6)]
  kuhn matching size = 6
  konig cover: 6 vertices, covers every pair: True
  40 random 12x12 bipartite graphs: total matching 446; edmonds-karp BFS calls 446, dinic phases 89

Ford-Fulkerson path choice matters (4 nodes, 5 edges, C = 1024):
  edmonds-karp (shortest): 2048 in 2 augmentations
  ford-fulkerson (longest): 2048 in 2048 augmentations

gap heuristic (200 random networks, relabels summed):
  without gap: 3887 relabels; with gap: 1893 relabels (0 networks where gap was worse)
```

## Run it

```sh
python3 main.py
```

## Test it

```sh
python3 -m unittest discover -v
```

## The contract the tests hold

- **All engines agree, always.** On 120 random small graphs (3..8 nodes,
  zero capacities, parallel edges) and 30 larger ones (10..22 nodes), the
  three engines return the same value, and every returned flow passes
  `verify_certificate` -- bounds, conservation, value, residual cut,
  saturated forward cut edges, empty back edges, cut capacity = value.
- **The brute-force oracle agrees.** On every small graph, the minimum over
  all `2^(n-2)` cuts equals the engine value, and the reported witness cut's
  capacity is recomputed from scratch.
- **Every cut is an upper bound.** Enumerating all cuts on random graphs,
  each has capacity at least the flow value (weak duality as a test).
- **Dinic's phase bound.** `phases <= n - 1`, because each phase strictly
  increases the shortest s-t distance.
- **The checker rejects lies.** Negative flows, over-capacity flows,
  conservation violations, wrong lengths, non-ints, a wrong reported value,
  a non-maximum (still-augmentable) flow, and every single-edge +-1
  perturbation of a maximum flow -- each must raise `CertificateError`.
  `min_cut` refuses a non-maximum flow.
- **A flow with a spliced-in circulation still verifies**, and its
  decomposition finds the cycle.
- **Decomposition reconstructs.** On 40 random graphs x 3 engines, the
  paths sum to the flow value and paths + cycles rebuild every edge flow
  exactly (edge indices included, so parallel edges are unambiguous).
- **Bipartite matching three ways.** On 80 random bipartite graphs, the
  flow value equals the number of matched pairs, equals Kuhn's matching
  size, equals the Konig vertex-cover size from the minimum cut, equals
  brute-force minimum vertex cover; every cover covers every pair.
- **The worst case is real.** On the 4-node, 5-edge network with a capacity-1
  middle edge and `C = 64`, longest-path Ford-Fulkerson takes `2C = 128`
  augmentations while Edmonds-Karp takes 2 -- same value, same certificate.

## Findings

- **Dinic's win is BFS phases, not augmentations.** On 200 random small
  graphs and 40 random 12x12 bipartite graphs, Dinic finds exactly as many
  augmenting paths as Edmonds-Karp (290 and 446), but runs far fewer BFS
  passes (202 and 89) because one level graph serves the whole blocking
  flow. Counting augmentations alone makes the two look identical.
- **The gap heuristic is a large, free win on this family.** Over 200 random
  networks, gap-on relabels are 1893 vs 3887 with gap off (same values), and
  gap was never worse in any of the 200 networks.
- **Path choice can cost exponentially many iterations.** With C = 1024 the
  longest-path choice takes 2048 augmentations on a 4-node graph (one unit
  per augmentation, flipping the middle edge back and forth); BFS takes 2.
  Both flows verify with the same value 2048, so the difference is purely in
  how the answer is found.
- **Push-relabel's preflow is not a flow until it terminates.** The engine
  starts by saturating the source (excess can exceed conservation), so the
  certificate is only run on the final state -- and there, the flow must be
  conservation-clean, not just value-equal.

Dependency-free.
