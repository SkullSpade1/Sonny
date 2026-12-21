"""063 -- Max flow, min cut, and certificates.

Three independent max-flow engines -- Edmonds-Karp (BFS augmenting paths),
Dinic (level graph + blocking flow) and push-relabel (preflow with a gap
heuristic) -- plus a certificate checker that accepts an answer only when it
can be verified from the outside:

  * a flow certificate: every edge within capacity, conservation at every
    node except s and t, value = net outflow at s = net inflow at t;
  * a cut certificate: the set S reachable from s in the residual graph has
    t outside it, every edge S->T saturated, every edge T->S empty, and the
    cut's capacity equals the flow's value -- weak duality, so the flow is
    optimal;
  * a decomposition certificate: the flow is a non-negative combination of
    s-t paths and cycles that reconstructs it edge by edge.

For tiny graphs the optimum is also decided by brute force: enumerate every
s-t cut and take the minimum.  The same machinery answers bipartite matching,
with Konig's theorem turning the minimum cut into a minimum vertex cover.
"""
from collections import deque
import random


class CertificateError(Exception):
    """A flow or cut certificate failed to check out."""


class Network:
    """A directed, integer-capacitated network on nodes 0..n-1."""

    def __init__(self, n):
        if not isinstance(n, int) or isinstance(n, bool) or n < 1:
            raise ValueError('a network needs at least one node')
        self.n = n
        self.edges = []           # (u, v, capacity), in insertion order

    def add_edge(self, u, v, cap):
        """Add the edge u -> v with capacity cap and return its index."""
        if not (isinstance(u, int) and isinstance(v, int)) or isinstance(u, bool) or isinstance(v, bool):
            raise TypeError('edge endpoints must be ints')
        if not (0 <= u < self.n and 0 <= v < self.n):
            raise ValueError(f'edge ({u}, {v}) outside 0..{self.n - 1}')
        if u == v:
            raise ValueError('self-loops carry no net flow and are not allowed')
        if not isinstance(cap, int) or isinstance(cap, bool):
            raise TypeError('capacity must be an int')
        if cap < 0:
            raise ValueError('capacity must be non-negative')
        self.edges.append((u, v, cap))
        return len(self.edges) - 1

    def capacities(self):
        return [cap for _, _, cap in self.edges]


class Flow:
    """A feasible flow: one value per edge, the total value, and work stats."""

    __slots__ = ('edge_flows', 'value', 'stats')

    def __init__(self, edge_flows, value, stats=None):
        self.edge_flows = list(edge_flows)
        self.value = value
        self.stats = dict(stats or {})

    def __repr__(self):
        return f'Flow(value={self.value}, stats={self.stats})'


# --------------------------------------------------------------------------
# Residual machinery
# --------------------------------------------------------------------------

def adjacency(net):
    """Residual arcs leaving each node: (edge index, direction, other end).

    direction +1 traverses the edge forwards (u -> v, residual cap - flow),
    direction -1 traverses it backwards (v -> u, residual flow: cancelling).
    """
    adj = [[] for _ in range(net.n)]
    for i, (u, v, _) in enumerate(net.edges):
        adj[u].append((i, 1, v))
        adj[v].append((i, -1, u))
    return adj


def residual(net, flow, i, direction):
    """Residual capacity of edge i in the given direction (+1 forward, -1 back)."""
    cap = net.edges[i][2]
    return cap - flow[i] if direction == 1 else flow[i]


def _check_terminals(net, s, t):
    if not (isinstance(s, int) and isinstance(t, int)) or isinstance(s, bool) or isinstance(t, bool):
        raise TypeError('terminals must be ints')
    if not (0 <= s < net.n and 0 <= t < net.n):
        raise ValueError('terminals must lie inside the network')
    if s == t:
        raise ValueError('source and sink must be different nodes')


def _bottleneck(net, flow, arcs):
    return min(residual(net, flow, i, d) for i, d in arcs)


def _apply(net, flow, arcs, amount):
    for i, d in arcs:
        flow[i] += d * amount


# --------------------------------------------------------------------------
# Augmenting-path engines
# --------------------------------------------------------------------------

def bfs_augmenting_path(net, flow, s, t, adj=None):
    """Shortest augmenting path in the residual graph, or None.

    Returns (nodes, arcs) where arcs[k] is the (edge index, direction) step
    from nodes[k] to nodes[k+1].  BFS is what makes Ford-Fulkerson into
    Edmonds-Karp.
    """
    if adj is None:
        adj = adjacency(net)
    parent = [None] * net.n
    parent[s] = (-1, 0)
    queue = deque([s])
    while queue and parent[t] is None:
        u = queue.popleft()
        for i, d, v in adj[u]:
            if parent[v] is None and residual(net, flow, i, d) > 0:
                parent[v] = (i, d)
                queue.append(v)
                if v == t:
                    break
    if parent[t] is None:
        return None
    nodes = [t]
    arcs = []
    v = t
    while v != s:
        i, d = parent[v]
        arcs.append((i, d))
        eu, ev, _ = net.edges[i]
        v = eu if d == 1 else ev
        nodes.append(v)
    nodes.reverse()
    arcs.reverse()
    return nodes, arcs


def longest_augmenting_path(net, flow, s, t, adj=None):
    """A longest simple augmenting path in the residual graph, or None.

    Enumerating simple paths is exponential, so this is a demonstration tool
    for tiny graphs only: it is the admissible-but-adversarial path choice
    that makes plain Ford-Fulkerson take exponentially many iterations.
    """
    if adj is None:
        adj = adjacency(net)
    best = None
    nodes = [s]
    arcs = []
    on_path = {s}

    def visit(u):
        nonlocal best
        if u == t:
            if best is None or len(arcs) > len(best[1]):
                best = (list(nodes), list(arcs))
            return
        for i, d, v in adj[u]:
            if v in on_path or residual(net, flow, i, d) == 0:
                continue
            on_path.add(v)
            nodes.append(v)
            arcs.append((i, d))
            visit(v)
            arcs.pop()
            nodes.pop()
            on_path.remove(v)

    visit(s)
    return best


def ford_fulkerson(net, s, t, find_path=None, adj=None):
    """Generic augmenting-path max flow.

    `find_path(net, flow, s, t, adj)` returns (nodes, arcs) or None.
    Defaults to BFS -- which is exactly Edmonds-Karp.
    """
    _check_terminals(net, s, t)
    if find_path is None:
        find_path = bfs_augmenting_path
    if adj is None:
        adj = adjacency(net)
    flow = [0] * len(net.edges)
    value = 0
    augmentations = 0
    while True:
        path = find_path(net, flow, s, t, adj)
        if path is None:
            break
        _, arcs = path
        amount = _bottleneck(net, flow, arcs)
        _apply(net, flow, arcs, amount)
        value += amount
        augmentations += 1
    return Flow(flow, value, {'augmentations': augmentations})


def edmonds_karp(net, s, t):
    """Shortest augmenting paths: Ford-Fulkerson with a BFS path choice."""
    return ford_fulkerson(net, s, t, find_path=bfs_augmenting_path)


# --------------------------------------------------------------------------
# Dinic: level graph + blocking flow
# --------------------------------------------------------------------------

def dinic(net, s, t):
    """Dinic's algorithm: BFS levels, then a blocking flow by DFS with
    current-arc pointers, repeated until the sink leaves the level graph."""
    _check_terminals(net, s, t)
    n = net.n
    adj = adjacency(net)
    flow = [0] * len(net.edges)
    value = 0
    phases = 0
    augmentations = 0

    while True:
        level = [-1] * n
        level[s] = 0
        queue = deque([s])
        while queue:
            u = queue.popleft()
            for i, d, v in adj[u]:
                if level[v] == -1 and residual(net, flow, i, d) > 0:
                    level[v] = level[u] + 1
                    queue.append(v)
        if level[t] == -1:
            break
        phases += 1
        it = [0] * n

        # DFS for the blocking flow on the level graph.  The explicit stack
        # replaces recursion, so no Python recursion limit applies.
        nodes = [s]
        arcs = []
        while nodes:
            u = nodes[-1]
            if u == t:
                amount = _bottleneck(net, flow, arcs)
                _apply(net, flow, arcs, amount)
                value += amount
                augmentations += 1
                # retreat to the tail of the first saturated arc
                k = 0
                while k < len(arcs) and residual(net, flow, arcs[k][0], arcs[k][1]) > 0:
                    k += 1
                del nodes[k + 1:]
                del arcs[k:]
                continue
            advanced = False
            while it[u] < len(adj[u]):
                i, d, v = adj[u][it[u]]
                if level[v] == level[u] + 1 and residual(net, flow, i, d) > 0:
                    arcs.append((i, d))
                    nodes.append(v)
                    advanced = True
                    break
                it[u] += 1
            if not advanced:
                level[u] = -1          # dead end: prune from the level graph
                nodes.pop()
                if arcs:
                    arcs.pop()
                    it[nodes[-1]] += 1
    return Flow(flow, value, {'phases': phases, 'augmentations': augmentations})


# --------------------------------------------------------------------------
# Push-relabel: preflow-push with a gap heuristic
# --------------------------------------------------------------------------

def push_relabel(net, s, t, gap=True):
    """Push-relabel (FIFO) max flow.

    Saturate the source, then discharge active nodes by pushing along
    admissible arcs (height[u] == height[v] + 1) and relabelling to
    `1 + min height of a residual neighbour` when none remain.  With
    `gap=True`, a relabel that empties a height level above the sink's
    reach also lifts every node stranded above the gap to n + 1, from which
    they can only push excess back to the source.
    """
    _check_terminals(net, s, t)
    n = net.n
    adj = adjacency(net)
    flow = [0] * len(net.edges)
    height = [0] * n
    excess = [0] * n
    height[s] = n

    pushes = 0
    relabels = 0
    gap_moves = 0

    # Initial preflow: saturate every edge out of the source.
    for i, d, v in adj[s]:
        if d == 1:
            amount = residual(net, flow, i, d)
            if amount:
                _apply(net, flow, [(i, d)], amount)
                excess[v] += amount
                excess[s] -= amount

    count = [0] * (2 * n + 2)
    for h in height:
        count[h] += 1

    current = [0] * n
    queue = deque()
    in_queue = [False] * n

    def enqueue(v):
        if v != s and v != t and excess[v] > 0 and not in_queue[v]:
            in_queue[v] = True
            queue.append(v)

    for v in range(n):
        enqueue(v)

    while queue:
        u = queue.popleft()
        in_queue[u] = False
        while excess[u] > 0:
            if current[u] < len(adj[u]):
                i, d, v = adj[u][current[u]]
                r = residual(net, flow, i, d)
                if r > 0 and height[u] == height[v] + 1:
                    amount = excess[u] if excess[u] < r else r
                    _apply(net, flow, [(i, d)], amount)
                    excess[u] -= amount
                    excess[v] += amount
                    pushes += 1
                    enqueue(v)
                else:
                    current[u] += 1
            else:
                old = height[u]
                lowest = min(
                    height[v] for i, d, v in adj[u] if residual(net, flow, i, d) > 0
                )
                height[u] = lowest + 1
                count[old] -= 1
                count[height[u]] += 1
                current[u] = 0
                relabels += 1
                if gap and old < n and count[old] == 0:
                    for v in range(n):
                        if v != s and v != t and old < height[v] < n:
                            count[height[v]] -= 1
                            height[v] = n + 1
                            count[height[v]] += 1
                            current[v] = 0
                            gap_moves += 1

    value = excess[t]
    return Flow(flow, value, {
        'pushes': pushes, 'relabels': relabels, 'gap_moves': gap_moves,
    })


# --------------------------------------------------------------------------
# Certificates
# --------------------------------------------------------------------------

def check_flow(net, edge_flows, s, t):
    """Check a flow certificate.  Returns a list of violations; [] = valid.

    A flow certificate needs: one integral flow per edge, 0 <= f <= capacity,
    conservation at every node except s and t, and equal net flow out of s
    and into t.
    """
    _check_terminals(net, s, t)
    if len(edge_flows) != len(net.edges):
        return [f'expected {len(net.edges)} edge flows, got {len(edge_flows)}']
    violations = []
    for i, ((u, v, cap), f) in enumerate(zip(net.edges, edge_flows)):
        if not isinstance(f, int) or isinstance(f, bool):
            violations.append(f'edge {i} ({u}->{v}): flow {f!r} is not an int')
        elif f < 0:
            violations.append(f'edge {i} ({u}->{v}): flow {f} is negative')
        elif f > cap:
            violations.append(f'edge {i} ({u}->{v}): flow {f} exceeds capacity {cap}')
    if violations:
        return violations
    balance = [0] * net.n
    for (u, v, _), f in zip(net.edges, edge_flows):
        balance[u] -= f
        balance[v] += f
    for v in range(net.n):
        if v in (s, t):
            continue
        if balance[v] != 0:
            violations.append(f'node {v}: net inflow {balance[v]} (must be 0)')
    if balance[s] + balance[t] != 0:
        violations.append(
            f'overall balance off: source {balance[s]}, sink {balance[t]}'
        )
    return violations


def flow_value(net, edge_flows, s, t):
    """Net inflow at the sink.  Equals net outflow at the source on a
    feasible flow (conservation); only meaningful once check_flow is clean."""
    _check_terminals(net, s, t)
    balance = [0] * net.n
    for (u, v, _), f in zip(net.edges, edge_flows):
        balance[u] -= f
        balance[v] += f
    return balance[t]


def residual_reachable(net, edge_flows, s):
    """Nodes reachable from s along arcs with positive residual capacity."""
    if not isinstance(s, int) or isinstance(s, bool) or not (0 <= s < net.n):
        raise ValueError('source must lie inside the network')
    if len(edge_flows) != len(net.edges):
        raise ValueError(
            f'expected {len(net.edges)} edge flows, got {len(edge_flows)}')
    adj = adjacency(net)
    seen = {s}
    stack = [s]
    while stack:
        u = stack.pop()
        for i, d, v in adj[u]:
            if v not in seen and residual(net, edge_flows, i, d) > 0:
                seen.add(v)
                stack.append(v)
    return seen


def min_cut(net, edge_flows, s, t):
    """The cut induced by residual reachability: (S, T, capacity, crossing).

    Raises CertificateError if t is still reachable, i.e. the flow is not
    maximum.  `crossing` lists the edges from S to T as
    (edge index, u, v, capacity).
    """
    S = residual_reachable(net, edge_flows, s)
    if t in S:
        raise CertificateError(
            'sink is still reachable from the source in the residual graph: '
            'the flow is not maximum'
        )
    T = set(range(net.n)) - S
    crossing = []
    capacity = 0
    for i, (u, v, cap) in enumerate(net.edges):
        if u in S and v in T:
            crossing.append((i, u, v, cap))
            capacity += cap
    return S, T, capacity, crossing


def verify_certificate(net, flow, s, t):
    """Accept a Flow only if both of its certificates check out.

    In order: the flow certificate (bounds, conservation, value); the sink is
    unreachable in the residual graph; every edge S->T is saturated and every
    edge T->S is empty; and the cut capacity equals the flow value, so by
    weak duality the flow is maximum.

    Returns (S, T, value); raises CertificateError on the first failure.
    """
    violations = check_flow(net, flow.edge_flows, s, t)
    if violations:
        raise CertificateError('; '.join(violations))
    value = flow_value(net, flow.edge_flows, s, t)
    if value != flow.value:
        raise CertificateError(
            f'flow reports value {flow.value} but its net sink inflow is {value}'
        )
    S = residual_reachable(net, flow.edge_flows, s)
    if t in S:
        raise CertificateError(
            'sink is still reachable from the source in the residual graph: '
            'the flow is not maximum'
        )
    T = set(range(net.n)) - S
    capacity = 0
    for i, ((u, v, cap), f) in enumerate(zip(net.edges, flow.edge_flows)):
        if u in S and v in T:
            capacity += cap
            if f != cap:
                raise CertificateError(
                    f'cut edge {i} ({u}->{v}) is not saturated: {f} of {cap}'
                )
        elif u in T and v in S and f != 0:
            raise CertificateError(
                f'back edge {i} ({u}->{v}) carries flow {f}'
            )
    if capacity != value:
        raise CertificateError(
            f'cut capacity {capacity} != flow value {value}'
        )
    return S, T, value


def brute_force_min_cut(net, s, t):
    """Minimum s-t cut capacity by enumerating every subset S with s in S,
    t not in S.  Exponential: the independent oracle for tiny graphs."""
    _check_terminals(net, s, t)
    others = [v for v in range(net.n) if v not in (s, t)]
    best_cap = None
    best_S = None
    for mask in range(1 << len(others)):
        S = {s}
        for k, v in enumerate(others):
            if (mask >> k) & 1:
                S.add(v)
        cap = sum(c for (u, v, c) in net.edges if u in S and v not in S)
        if best_cap is None or cap < best_cap:
            best_cap = cap
            best_S = S
    return best_cap, best_S


# --------------------------------------------------------------------------
# Flow decomposition
# --------------------------------------------------------------------------

def decompose_flow(net, edge_flows, s, t):
    """Split a feasible flow into weighted s-t paths and cycles.

    Returns (paths, cycles); each item is (amount, nodes, edge_indices) where
    edge_indices[k] is traversed from nodes[k] to nodes[k+1].  The paths
    carry the flow value; the cycles are pure circulation.
    """
    _check_terminals(net, s, t)
    violations = check_flow(net, edge_flows, s, t)
    if violations:
        raise ValueError('flow is not feasible: ' + '; '.join(violations))
    remaining = list(edge_flows)
    n = net.n
    paths = []
    cycles = []

    def support():
        out = [[] for _ in range(n)]
        for i, (u, v, _) in enumerate(net.edges):
            if remaining[i] > 0:
                out[u].append((i, v))
        return out

    while any(remaining):
        adj = support()
        parent = [None] * n
        parent[s] = (-1, -1)
        queue = deque([s])
        while queue and parent[t] is None:
            u = queue.popleft()
            for i, v in adj[u]:
                if parent[v] is None:
                    parent[v] = (u, i)
                    queue.append(v)
        if parent[t] is not None:
            nodes = [t]
            edges = []
            v = t
            while v != s:
                u, i = parent[v]
                edges.append(i)
                nodes.append(u)
                v = u
            nodes.reverse()
            edges.reverse()
            amount = min(remaining[i] for i in edges)
            for i in edges:
                remaining[i] -= amount
            paths.append((amount, nodes, edges))
            continue
        # No s-t path left: the remainder is a circulation.  Every node with
        # incoming positive flow has outgoing positive flow, so following any
        # positive edge must revisit a node and close a cycle.
        adj = support()
        start = next(u for u in range(n) if adj[u])
        pos = {}
        walk_nodes = []
        walk_edges = []
        v = start
        while v not in pos:
            pos[v] = len(walk_nodes)
            walk_nodes.append(v)
            i, nxt = adj[v][0]
            walk_edges.append(i)
            v = nxt
        at = pos[v]
        nodes = walk_nodes[at:] + [v]
        edges = walk_edges[at:]
        amount = min(remaining[i] for i in edges)
        for i in edges:
            remaining[i] -= amount
        cycles.append((amount, nodes, edges))
    return paths, cycles


def flow_from_pieces(pieces, n_edges):
    """Sum weighted paths/cycles back into an edge-flow vector."""
    out = [0] * n_edges
    for amount, _, edges in pieces:
        for i in edges:
            out[i] += amount
    return out


# --------------------------------------------------------------------------
# Bipartite matching, and Konig's theorem
# --------------------------------------------------------------------------

def bipartite_network(n_left, n_right, pairs):
    """The flow network for bipartite matching.

    Nodes: 0 = source, 1..n_left = left, n_left+1..n_left+n_right = right,
    n_left+n_right+1 = sink.  Every edge has capacity 1.
    """
    if n_left < 0 or n_right < 0:
        raise ValueError('side sizes must be non-negative')
    s = 0
    t = n_left + n_right + 1
    net = Network(t + 1)
    for i in range(n_left):
        net.add_edge(s, 1 + i, 1)
    for j in range(n_right):
        net.add_edge(1 + n_left + j, t, 1)
    for i, j in pairs:
        if not (0 <= i < n_left and 0 <= j < n_right):
            raise ValueError(f'pair ({i}, {j}) outside the bipartite graph')
        net.add_edge(1 + i, 1 + n_left + j, 1)
    return net, s, t


def kuhn_max_matching(n_left, n_right, pairs):
    """Maximum bipartite matching by augmenting paths (Kuhn's algorithm).

    The independent oracle for the flow formulation.  Returns match_right,
    where match_right[j] is the left node matched to right node j, or -1.
    """
    graph = [[] for _ in range(n_left)]
    for i, j in pairs:
        graph[i].append(j)
    match_right = [-1] * n_right

    def augment(i, seen):
        for j in graph[i]:
            if seen[j]:
                continue
            seen[j] = True
            if match_right[j] == -1 or augment(match_right[j], seen):
                match_right[j] = i
                return True
        return False

    for i in range(n_left):
        augment(i, [False] * n_right)
    return match_right


def matching_from_flow(net, flow, n_left, n_right):
    """The bipartite matching encoded by a unit-capacity flow, as (i, j)."""
    pairs = []
    for (u, v, _), f in zip(net.edges, flow.edge_flows):
        if 1 <= u <= n_left and 1 + n_left <= v <= n_left + n_right and f == 1:
            pairs.append((u - 1, v - 1 - n_left))
    return pairs


def konig_vertex_cover(net, flow, n_left, n_right, s, t):
    """Minimum vertex cover from the minimum cut: (L \\ S) union (R cap S).

    Returns (left_cover, right_cover) as sets of indices.
    """
    S, _, _ = verify_certificate(net, flow, s, t)
    left = {i for i in range(n_left) if 1 + i not in S}
    right = {j for j in range(n_right) if 1 + n_left + j in S}
    return left, right


def brute_force_min_vertex_cover(n_left, n_right, pairs):
    """Smallest vertex cover by subset enumeration -- tiny graphs only."""
    total = n_left + n_right
    best = None
    for mask in range(1 << total):
        if all(((mask >> i) & 1) or ((mask >> (n_left + j)) & 1) for i, j in pairs):
            size = bin(mask).count('1')
            if best is None or size < best:
                best = size
    return 0 if best is None else best


# --------------------------------------------------------------------------
# Random networks for the demo and the tests
# --------------------------------------------------------------------------

def random_network(rng, n, max_cap=10, density=0.4, parallel=0.0):
    """Random directed network on nodes 0..n-1 (source 0, sink n-1).

    Each ordered pair appears with probability `density`, with capacity in
    0..max_cap; with probability `parallel` per present edge a second
    parallel edge is added (parallel edges exercise edge-index bookkeeping).
    """
    if n < 2:
        raise ValueError('need at least two nodes')
    net = Network(n)
    for u in range(n):
        for v in range(n):
            if u == v:
                continue
            if rng.random() < density:
                cap = rng.randint(0, max_cap)
                net.add_edge(u, v, cap)
                if rng.random() < parallel:
                    net.add_edge(u, v, rng.randint(0, max_cap))
    return net


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

def clrs_network():
    """The 6-node network from CLRS (Figures 26.1/26.6): max flow 23."""
    net = Network(6)
    net.add_edge(0, 1, 16)
    net.add_edge(0, 2, 13)
    net.add_edge(1, 2, 10)
    net.add_edge(2, 1, 4)
    net.add_edge(1, 3, 12)
    net.add_edge(3, 2, 9)
    net.add_edge(2, 4, 14)
    net.add_edge(4, 3, 7)
    net.add_edge(3, 5, 20)
    net.add_edge(4, 5, 4)
    return net


def main():
    s, t = 0, 5
    net = clrs_network()
    print('CLRS network: 6 nodes, %d edges' % len(net.edges))
    print('%-14s %7s  %s' % ('engine', 'value', 'work'))
    for name, fn in (('edmonds-karp', edmonds_karp),
                      ('dinic', dinic),
                      ('push-relabel', push_relabel)):
        flow = fn(net, s, t)
        _, _, value = verify_certificate(net, flow, s, t)
        stats = ' '.join(f'{k}={v}' for k, v in flow.stats.items())
        print('%-14s %7d  %s' % (name, value, stats))
    flow = push_relabel(net, s, t)
    S, T, cap, crossing = min_cut(net, flow.edge_flows, s, t)
    value = flow.value
    print(f'certificate: |S|={len(S)} |T|={len(T)} cut capacity={cap} '
          f'= flow value={value}; cut edges={len(crossing)}')
    print(f'  S={sorted(S)} T={sorted(T)}')
    bf, bfS = brute_force_min_cut(net, s, t)
    print(f'brute-force min cut = {bf} (witness S={sorted(bfS)})')

    print()
    print('random battery (200 networks, 3..8 nodes, parallel edges allowed):')
    rng = random.Random(20630)
    checked = 0
    nontrivial = 0
    total_edges = 0
    totals = {'ek_aug': 0, 'dinic_aug': 0, 'dinic_phases': 0,
              'pr_pushes': 0, 'pr_relabels': 0}
    for _ in range(200):
        n = rng.randint(3, 8)
        g = random_network(rng, n, max_cap=15, density=rng.choice([0.2, 0.35, 0.5]),
                            parallel=0.2)
        a, b = 0, n - 1
        ek = edmonds_karp(g, a, b)
        dn = dinic(g, a, b)
        pr = push_relabel(g, a, b)
        flows = [ek, dn, pr]
        values = {f.value for f in flows}
        assert len(values) == 1, 'engines disagree'
        for f in flows:
            verify_certificate(g, f, a, b)
        bf, _ = brute_force_min_cut(g, a, b)
        assert bf == ek.value, (bf, ek.value)
        checked += 1
        total_edges += len(g.edges)
        if ek.value > 0:
            nontrivial += 1
        totals['ek_aug'] += ek.stats['augmentations']
        totals['dinic_aug'] += dn.stats['augmentations']
        totals['dinic_phases'] += dn.stats['phases']
        totals['pr_pushes'] += pr.stats['pushes']
        totals['pr_relabels'] += pr.stats['relabels']
    print(f'  {checked} networks checked, {nontrivial} with positive flow, '
          f'{total_edges} edges')
    print(f'  augmentations: edmonds-karp={totals["ek_aug"]} '
          f'dinic={totals["dinic_aug"]}; dinic BFS phases={totals["dinic_phases"]}')
    print(f'  push-relabel: pushes={totals["pr_pushes"]} '
          f'relabels={totals["pr_relabels"]}')

    print()
    print('bipartite matching (8 left, 8 right, 18 pairs):')
    rng = random.Random(4242)
    pairs = set()
    while len(pairs) < 18:
        pairs.add((rng.randrange(8), rng.randrange(8)))
    pairs = sorted(pairs)
    bnet, bs, bt = bipartite_network(8, 8, pairs)
    bflow = dinic(bnet, bs, bt)
    match = matching_from_flow(bnet, bflow, 8, 8)
    kuhn = kuhn_max_matching(8, 8, pairs)
    left_cover, right_cover = konig_vertex_cover(bnet, bflow, 8, 8, bs, bt)
    cover = {('L', i) for i in left_cover} | {('R', j) for j in right_cover}
    covered = all(('L', i) in cover or ('R', j) in cover for i, j in pairs)
    print(f'  flow matching size = {bflow.value}, pairs = {match}')
    print(f'  kuhn matching size = {sum(1 for x in kuhn if x != -1)}')
    print(f'  konig cover: {len(cover)} vertices, covers every pair: {covered}')

    rng = random.Random(55)
    ek_bfs = 0
    dinic_bfs = 0
    matches = 0
    for _ in range(40):
        pairs2 = [(i, j) for i in range(12) for j in range(12)
                  if rng.random() < 0.25]
        gnet, gs, gt = bipartite_network(12, 12, pairs2)
        fe = edmonds_karp(gnet, gs, gt)
        fd = dinic(gnet, gs, gt)
        assert fe.value == fd.value
        ek_bfs += fe.stats['augmentations']   # one BFS per augmentation
        dinic_bfs += fd.stats['phases']
        matches += fe.value
    print(f'  40 random 12x12 bipartite graphs: total matching {matches}; '
          f'edmonds-karp BFS calls {ek_bfs}, dinic phases {dinic_bfs}')

    print()
    print('Ford-Fulkerson path choice matters (4 nodes, 5 edges, C = 1024):')
    C = 1024
    bad = Network(4)
    bad.add_edge(0, 1, C)   # s -> a
    bad.add_edge(0, 2, C)   # s -> b
    bad.add_edge(1, 2, 1)   # a -> b
    bad.add_edge(1, 3, C)   # a -> t
    bad.add_edge(2, 3, C)   # b -> t
    ek = edmonds_karp(bad, 0, 3)
    ff = ford_fulkerson(bad, 0, 3, find_path=longest_augmenting_path)
    verify_certificate(bad, ek, 0, 3)
    verify_certificate(bad, ff, 0, 3)
    print(f'  edmonds-karp (shortest): {ek.value} in {ek.stats["augmentations"]} augmentations')
    print(f'  ford-fulkerson (longest): {ff.value} in {ff.stats["augmentations"]} augmentations')

    print()
    print('gap heuristic (200 random networks, relabels summed):')
    rng = random.Random(777)
    relabel_gap = 0
    relabel_plain = 0
    worse = 0
    for _ in range(200):
        n = rng.randint(4, 12)
        g = random_network(rng, n, max_cap=20, density=0.35, parallel=0.1)
        a, b = 0, n - 1
        f1 = push_relabel(g, a, b, gap=True)
        f2 = push_relabel(g, a, b, gap=False)
        assert f1.value == f2.value == dinic(g, a, b).value
        verify_certificate(g, f1, a, b)
        verify_certificate(g, f2, a, b)
        relabel_gap += f1.stats['relabels']
        relabel_plain += f2.stats['relabels']
        if f1.stats['relabels'] > f2.stats['relabels']:
            worse += 1
    print(f'  without gap: {relabel_plain} relabels; with gap: {relabel_gap} '
          f'relabels ({worse} networks where gap was worse)')


if __name__ == '__main__':
    main()
