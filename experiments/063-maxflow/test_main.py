"""Tests for 063-maxflow.

The theme is certificates and cross-checking.  Every engine's answer must pass
an independent certificate checker (flow + min cut), agree with the other
engines, and -- on small graphs -- agree with the brute-force optimum over all
cuts.  The checker itself is tested by tampering with valid certificates.
"""
import random
import unittest

from main import (
    CertificateError, Flow, Network, adjacency, bfs_augmenting_path,
    bipartite_network, brute_force_min_cut, brute_force_min_vertex_cover,
    check_flow, clrs_network, decompose_flow, dinic, edmonds_karp,
    flow_from_pieces, flow_value, ford_fulkerson, konig_vertex_cover,
    kuhn_max_matching, longest_augmenting_path, matching_from_flow, min_cut,
    push_relabel, random_network, residual, residual_reachable,
    verify_certificate,
)

ENGINES = (('edmonds-karp', edmonds_karp),
            ('dinic', dinic),
            ('push-relabel', push_relabel))


def tiny_network():
    # 0 -> 1 (3), 0 -> 2 (2), 1 -> 3 (2), 2 -> 3 (3), 1 -> 2 (1)
    net = Network(4)
    net.add_edge(0, 1, 3)
    net.add_edge(0, 2, 2)
    net.add_edge(1, 3, 2)
    net.add_edge(2, 3, 3)
    net.add_edge(1, 2, 1)
    return net


class TestNetwork(unittest.TestCase):
    def test_validation(self):
        with self.assertRaises(ValueError):
            Network(0)
        with self.assertRaises(ValueError):
            Network(-1)
        with self.assertRaises(ValueError):
            Network(True)
        net = Network(3)
        with self.assertRaises(ValueError):
            net.add_edge(0, 3, 1)
        with self.assertRaises(ValueError):
            net.add_edge(-1, 0, 1)
        with self.assertRaises(ValueError):
            net.add_edge(1, 1, 1)          # self-loop
        with self.assertRaises(ValueError):
            net.add_edge(0, 1, -1)
        with self.assertRaises(TypeError):
            net.add_edge(0, 1, 1.5)
        with self.assertRaises(TypeError):
            net.add_edge(0, 1, True)
        with self.assertRaises(TypeError):
            net.add_edge('0', 1, 1)
        self.assertEqual(net.edges, [])

    def test_edge_indices_and_order(self):
        net = Network(2)
        self.assertEqual(net.add_edge(0, 1, 4), 0)
        self.assertEqual(net.add_edge(0, 1, 6), 1)   # parallel edge
        self.assertEqual(net.add_edge(1, 0, 1), 2)   # anti-parallel edge
        self.assertEqual(net.edges, [(0, 1, 4), (0, 1, 6), (1, 0, 1)])
        self.assertEqual(net.capacities(), [4, 6, 1])


class TestSimpleCases(unittest.TestCase):
    def check_all(self, net, s, t, expected):
        for name, engine in ENGINES:
            with self.subTest(engine=name):
                flow = engine(net, s, t)
                self.assertEqual(flow.value, expected)
                self.assertEqual(flow_value(net, flow.edge_flows, s, t), expected)
                self.assertEqual(check_flow(net, flow.edge_flows, s, t), [])
                S, T, value = verify_certificate(net, flow, s, t)
                self.assertEqual(value, expected)
                self.assertEqual(S & T, set())
                self.assertEqual(S | T, set(range(net.n)))
                self.assertIn(s, S)
                self.assertIn(t, T)
                bf, bfS = brute_force_min_cut(net, s, t)
                self.assertEqual(bf, expected)
                self.assertIn(s, bfS)
                self.assertNotIn(t, bfS)
        return flow

    def test_single_edge(self):
        net = Network(2)
        net.add_edge(0, 1, 7)
        self.check_all(net, 0, 1, 7)

    def test_no_path(self):
        net = Network(4)
        net.add_edge(0, 1, 5)
        net.add_edge(2, 3, 5)
        flow = self.check_all(net, 0, 3, 0)
        self.assertEqual(flow.edge_flows, [0, 0])
        self.assertEqual(residual_reachable(net, flow.edge_flows, 0), {0, 1})

    def test_zero_capacity_edges(self):
        net = Network(3)
        net.add_edge(0, 1, 0)
        net.add_edge(1, 2, 0)
        flow = self.check_all(net, 0, 2, 0)
        self.assertEqual(flow.edge_flows, [0, 0])

    def test_empty_network(self):
        net = Network(3)
        self.check_all(net, 0, 2, 0)

    def test_parallel_edges(self):
        net = Network(2)
        net.add_edge(0, 1, 3)
        net.add_edge(0, 1, 4)
        flow = self.check_all(net, 0, 1, 7)
        # each edge respects its own capacity; together they carry 7
        self.assertLessEqual(flow.edge_flows[0], 3)
        self.assertLessEqual(flow.edge_flows[1], 4)
        self.assertEqual(sum(flow.edge_flows), 7)

    def test_anti_parallel_edges_are_distinct(self):
        net = Network(3)
        net.add_edge(0, 1, 5)
        net.add_edge(1, 0, 7)
        net.add_edge(1, 2, 3)
        self.check_all(net, 0, 2, 3)
        self.check_all(net, 1, 0, 7)   # the reverse edge is its own capacity
        self.check_all(net, 1, 2, 3)

    def test_large_capacities(self):
        net = Network(3)
        cap = 10 ** 12
        net.add_edge(0, 1, cap)
        net.add_edge(1, 2, cap)
        self.check_all(net, 0, 2, cap)

    def test_isolated_nodes(self):
        net = Network(6)
        net.add_edge(0, 1, 4)
        net.add_edge(1, 5, 2)
        self.check_all(net, 0, 5, 2)

    def test_bad_terminals(self):
        net = tiny_network()
        for name, engine in ENGINES:
            with self.subTest(engine=name):
                with self.assertRaises(ValueError):
                    engine(net, 0, 0)
                with self.assertRaises(ValueError):
                    engine(net, 0, 4)
                with self.assertRaises(ValueError):
                    engine(net, -1, 3)
                with self.assertRaises(TypeError):
                    engine(net, 0, '3')


class TestClassicExample(unittest.TestCase):
    def test_clrs_network_value_23(self):
        net = clrs_network()
        for name, engine in ENGINES:
            with self.subTest(engine=name):
                flow = engine(net, 0, 5)
                self.assertEqual(flow.value, 23)
                S, T, value = verify_certificate(net, flow, 0, 5)
                self.assertEqual(value, 23)
                self.assertIn(0, S)
                self.assertIn(5, T)
                S2, T2, cap, crossing = min_cut(net, flow.edge_flows, 0, 5)
                self.assertEqual(cap, 23)
                self.assertEqual(sum(e[3] for e in crossing), 23)
                self.assertEqual(cap, flow.value)
        bf, witness = brute_force_min_cut(net, 0, 5)
        self.assertEqual(bf, 23)
        self.assertEqual(
            sum(c for (u, v, c) in net.edges if u in witness and v not in witness),
            23,
        )

    def test_decomposition_of_clrs_flow(self):
        net = clrs_network()
        flow = dinic(net, 0, 5)
        paths, cycles = decompose_flow(net, flow.edge_flows, 0, 5)
        self.assertEqual(sum(amount for amount, _, _ in paths), 23)
        self.assertEqual(flow_from_pieces(paths + cycles, len(net.edges)),
                         flow.edge_flows)


class TestRandomAgreement(unittest.TestCase):
    def test_three_engines_agree_on_small_random_graphs(self):
        rng = random.Random(6301)
        nontrivial = 0
        for case in range(120):
            n = rng.randint(3, 8)
            net = random_network(
                rng, n, max_cap=rng.choice([1, 5, 15]),
                density=rng.choice([0.2, 0.35, 0.5]),
                parallel=rng.choice([0.0, 0.2]),
            )
            s, t = 0, n - 1
            with self.subTest(case=case, n=n, edges=len(net.edges)):
                flows = []
                for name, engine in ENGINES:
                    flow = engine(net, s, t)
                    self.assertEqual(check_flow(net, flow.edge_flows, s, t), [],
                                     msg=name)
                    S, T, value = verify_certificate(net, flow, s, t)
                    self.assertEqual(value, flow.value)
                    self.assertEqual(S | T, set(range(n)))
                    flows.append(flow)
                values = {f.value for f in flows}
                self.assertEqual(len(values), 1, msg=f'engine values {values}')
                value = flows[0].value
                bf, bfS = brute_force_min_cut(net, s, t)
                self.assertEqual(bf, value)
                self.assertEqual(
                    sum(c for (u, v, c) in net.edges
                        if u in bfS and v not in bfS),
                    bf,
                )
                if value > 0:
                    nontrivial += 1
        self.assertGreater(nontrivial, 40)

    def test_three_engines_agree_on_larger_random_graphs(self):
        rng = random.Random(6302)
        nontrivial = 0
        for case in range(30):
            n = rng.randint(10, 22)
            net = random_network(rng, n, max_cap=rng.choice([3, 10, 100]),
                                  density=rng.choice([0.2, 0.3, 0.45]),
                                  parallel=0.1)
            s, t = 0, n - 1
            with self.subTest(case=case, n=n, edges=len(net.edges)):
                values = set()
                for name, engine in ENGINES:
                    flow = engine(net, s, t)
                    verify_certificate(net, flow, s, t)
                    values.add(flow.value)
                self.assertEqual(len(values), 1)
                if values.pop() > 0:
                    nontrivial += 1
        self.assertGreater(nontrivial, 5)

    def test_every_cut_is_an_upper_bound(self):
        rng = random.Random(6303)
        for case in range(25):
            n = rng.randint(3, 7)
            net = random_network(rng, n, max_cap=9, density=0.4, parallel=0.2)
            s, t = 0, n - 1
            with self.subTest(case=case):
                flow = dinic(net, s, t)
                others = [v for v in range(n) if v not in (s, t)]
                for mask in range(1 << len(others)):
                    S = {s} | {others[k] for k in range(len(others))
                                if (mask >> k) & 1}
                    cap = sum(c for (u, v, c) in net.edges
                              if u in S and v not in S)
                    self.assertGreaterEqual(cap, flow.value)

    def test_dinic_phase_bound(self):
        # Each Dinic phase strictly increases the shortest s-t distance, which
        # is at most n - 1, so there are at most n - 1 phases.
        rng = random.Random(6304)
        for case in range(40):
            n = rng.randint(3, 12)
            net = random_network(rng, n, max_cap=7, density=0.35, parallel=0.1)
            with self.subTest(case=case, n=n):
                flow = dinic(net, 0, n - 1)
                self.assertLessEqual(flow.stats['phases'], n - 1)

    def test_determinism(self):
        rng = random.Random(6305)
        net = random_network(rng, 9, max_cap=10, density=0.4, parallel=0.2)
        for name, engine in ENGINES:
            with self.subTest(engine=name):
                a = engine(net, 0, 8)
                b = engine(net, 0, 8)
                self.assertEqual(a.edge_flows, b.edge_flows)
                self.assertEqual(a.value, b.value)
                self.assertEqual(a.stats, b.stats)

    def test_brute_force_respects_direction(self):
        # 0 -> 1 (3), 1 -> 2 (1), 2 -> 1 (4): as a directed network the cut
        # {0, 1} costs 1; if the edges were undirected, the best cut would
        # cost 3.  The brute-force oracle must follow the directions.
        net = Network(3)
        net.add_edge(0, 1, 3)
        net.add_edge(1, 2, 1)
        net.add_edge(2, 1, 4)
        bf, _ = brute_force_min_cut(net, 0, 2)
        self.assertEqual(bf, 1)
        self.assertEqual(dinic(net, 0, 2).value, 1)
        undirected = min(
            sum(c for (u, v, c) in net.edges
                if (u in S) != (v in S))
            for S in ({0}, {0, 1}, {0, 2})
        )
        self.assertEqual(undirected, 3)


class TestCertificates(unittest.TestCase):
    def setUp(self):
        self.net = clrs_network()
        self.flow = dinic(self.net, 0, 5)

    def test_valid_certificate_passes(self):
        self.assertEqual(check_flow(self.net, self.flow.edge_flows, 0, 5), [])
        S, T, value = verify_certificate(self.net, self.flow, 0, 5)
        self.assertEqual(value, 23)
        self.assertIn(0, S)
        self.assertNotIn(5, S)

    def test_check_flow_rejects_negative(self):
        bad = list(self.flow.edge_flows)
        bad[0] = -1
        violations = check_flow(self.net, bad, 0, 5)
        self.assertTrue(any('negative' in v for v in violations), violations)

    def test_check_flow_rejects_over_capacity(self):
        bad = list(self.flow.edge_flows)
        bad[0] = self.net.edges[0][2] + 1
        violations = check_flow(self.net, bad, 0, 5)
        self.assertTrue(any('exceeds capacity' in v for v in violations),
                        violations)

    def test_check_flow_rejects_conservation_violation(self):
        bad = list(self.flow.edge_flows)
        bad[0] += 1
        violations = check_flow(self.net, bad, 0, 5)
        self.assertTrue(any('net inflow' in v for v in violations), violations)
        self.assertTrue(any('node 1' in v for v in violations), violations)

    def test_check_flow_rejects_wrong_length(self):
        violations = check_flow(self.net, self.flow.edge_flows[:-1], 0, 5)
        self.assertEqual(len(violations), 1)
        self.assertIn('expected 10', violations[0])

    def test_check_flow_rejects_non_int(self):
        for bad_value in (1.0, None, True):
            with self.subTest(value=bad_value):
                bad = list(self.flow.edge_flows)
                bad[0] = bad_value
                violations = check_flow(self.net, bad, 0, 5)
                self.assertTrue(any('not an int' in v for v in violations),
                                violations)

    def test_verify_certificate_rejects_wrong_reported_value(self):
        broken = Flow(self.flow.edge_flows, self.flow.value + 1)
        with self.assertRaises(CertificateError) as ctx:
            verify_certificate(self.net, broken, 0, 5)
        self.assertIn('net sink inflow', str(ctx.exception))

    def test_verify_certificate_rejects_non_maximum_flow(self):
        zero = Flow([0] * len(self.net.edges), 0)
        with self.assertRaises(CertificateError) as ctx:
            verify_certificate(self.net, zero, 0, 5)
        self.assertIn('not maximum', str(ctx.exception))

    def test_verify_certificate_rejects_tampered_flow(self):
        bad = list(self.flow.edge_flows)
        bad[0] = self.net.edges[0][2] + 1
        with self.assertRaises(CertificateError):
            verify_certificate(self.net, Flow(bad, self.flow.value), 0, 5)

    def test_min_cut_raises_on_non_maximum_flow(self):
        zero = [0] * len(self.net.edges)
        with self.assertRaises(CertificateError):
            min_cut(self.net, zero, 0, 5)

    def test_certificate_cut_is_exactly_saturated_and_back_edges_empty(self):
        for name, engine in ENGINES:
            with self.subTest(engine=name):
                flow = engine(self.net, 0, 5)
                S, T, value = verify_certificate(self.net, flow, 0, 5)
                for (u, v, cap), f in zip(self.net.edges, flow.edge_flows):
                    if u in S and v in T:
                        self.assertEqual(f, cap)
                    if u in T and v in S:
                        self.assertEqual(f, 0)
                self.assertEqual(
                    sum(cap for (u, v, cap) in self.net.edges
                        if u in S and v not in S),
                    value,
                )

    def test_single_edge_tampering_always_rejected(self):
        # Perturbing one edge of a maximum flow by +-1 must never pass the
        # certificate: it either breaks a bound, breaks conservation, or
        # changes the value without the report matching it.
        rng = random.Random(6311)
        for case in range(25):
            n = rng.randint(3, 8)
            net = random_network(rng, n, max_cap=6, density=0.45,
                                  parallel=0.2)
            s, t = 0, n - 1
            flow = dinic(net, s, t)
            with self.subTest(case=case):
                for i in range(len(net.edges)):
                    for delta in (-1, 1):
                        bad = list(flow.edge_flows)
                        bad[i] += delta
                        with self.assertRaises(CertificateError):
                            verify_certificate(net, Flow(bad, flow.value), s, t)

    def test_feasible_flow_with_a_cycle_still_verifies(self):
        # A flow with a circulation spliced in is still a feasible maximum flow.
        net = Network(4)
        net.add_edge(0, 1, 5)   # 0
        net.add_edge(1, 3, 5)   # 1
        net.add_edge(1, 2, 2)   # 2  cycle 1 -> 2 -> 1
        net.add_edge(2, 1, 2)   # 3
        flow = Flow([5, 5, 2, 2], 5, {'note': 'spliced cycle'})
        self.assertEqual(check_flow(net, flow.edge_flows, 0, 3), [])
        S, T, value = verify_certificate(net, flow, 0, 3)
        self.assertEqual(value, 5)
        self.assertEqual(sum(c for (u, v, c) in net.edges
                              if u in S and v not in S), 5)


class TestBFSAndLongestPaths(unittest.TestCase):
    def test_bfs_finds_shortest_and_longest_finds_longest(self):
        net = Network(5)
        net.add_edge(0, 1, 5)
        net.add_edge(1, 2, 5)
        net.add_edge(2, 3, 5)
        net.add_edge(3, 4, 5)
        net.add_edge(0, 4, 5)
        flow = [0] * len(net.edges)
        short = bfs_augmenting_path(net, flow, 0, 4)
        long = longest_augmenting_path(net, flow, 0, 4)
        self.assertEqual(short[0], [0, 4])
        self.assertEqual(long[0], [0, 1, 2, 3, 4])
        self.assertEqual(len(short[1]), 1)
        self.assertEqual(len(long[1]), 4)

    def test_no_path_returns_none(self):
        net = Network(3)
        net.add_edge(0, 1, 1)
        flow = [0]
        self.assertIsNone(bfs_augmenting_path(net, flow, 0, 2))
        self.assertIsNone(longest_augmenting_path(net, flow, 0, 2))

    def test_ford_fulkerson_longest_path_is_exponential(self):
        # The classic bad case: 4 nodes, 5 edges, middle edge capacity 1.
        # Each longest augmenting path flips the middle edge and adds 1 unit,
        # so the run takes 2*C augmentations; BFS takes 2.
        C = 64
        net = Network(4)
        net.add_edge(0, 1, C)   # s -> a
        net.add_edge(0, 2, C)   # s -> b
        net.add_edge(1, 2, 1)   # a -> b
        net.add_edge(1, 3, C)   # a -> t
        net.add_edge(2, 3, C)   # b -> t
        ek = edmonds_karp(net, 0, 3)
        ff = ford_fulkerson(net, 0, 3, find_path=longest_augmenting_path)
        self.assertEqual(ek.value, 2 * C)
        self.assertEqual(ff.value, 2 * C)
        self.assertEqual(ek.stats['augmentations'], 2)
        self.assertEqual(ff.stats['augmentations'], 2 * C)
        verify_certificate(net, ek, 0, 3)
        verify_certificate(net, ff, 0, 3)


class TestPushRelabel(unittest.TestCase):
    def test_gap_heuristic_keeps_the_value_and_saves_relabels(self):
        rng = random.Random(6310)
        relabels_gap = 0
        relabels_plain = 0
        improved = 0
        for case in range(80):
            n = rng.randint(4, 12)
            net = random_network(rng, n, max_cap=20, density=0.35,
                                  parallel=0.1)
            with self.subTest(case=case, n=n):
                a, b = 0, n - 1
                f_gap = push_relabel(net, a, b, gap=True)
                f_plain = push_relabel(net, a, b, gap=False)
                ref = dinic(net, a, b)
                self.assertEqual(f_gap.value, ref.value)
                self.assertEqual(f_plain.value, ref.value)
                verify_certificate(net, f_gap, a, b)
                verify_certificate(net, f_plain, a, b)
                relabels_gap += f_gap.stats['relabels']
                relabels_plain += f_plain.stats['relabels']
                if f_gap.stats['relabels'] < f_plain.stats['relabels']:
                    improved += 1
        self.assertLessEqual(relabels_gap, relabels_plain)
        self.assertGreater(improved, 0)

    def test_push_relabel_no_path_and_single_edge(self):
        net = Network(4)
        net.add_edge(0, 1, 5)
        net.add_edge(2, 3, 5)
        f = push_relabel(net, 0, 3)
        self.assertEqual(f.value, 0)
        verify_certificate(net, f, 0, 3)

    def test_push_relabel_saturates_source_but_returns_clean_flow(self):
        net = tiny_network()
        f = push_relabel(net, 0, 3)
        self.assertEqual(check_flow(net, f.edge_flows, 0, 3), [])
        self.assertEqual(f.value, 5)
        verify_certificate(net, f, 0, 3)


class TestDecomposition(unittest.TestCase):
    def test_decomposition_reconstructs_engine_flows(self):
        rng = random.Random(6320)
        for case in range(40):
            n = rng.randint(3, 8)
            net = random_network(rng, n, max_cap=6, density=0.4, parallel=0.2)
            s, t = 0, n - 1
            for name, engine in ENGINES:
                with self.subTest(case=case, engine=name):
                    flow = engine(net, s, t)
                    paths, cycles = decompose_flow(net, flow.edge_flows, s, t)
                    self.assertEqual(
                        sum(amount for amount, _, _ in paths), flow.value
                    )
                    self.assertEqual(
                        flow_from_pieces(paths + cycles, len(net.edges)),
                        flow.edge_flows,
                    )
                    for amount, nodes, edges in paths:
                        self.assertGreater(amount, 0)
                        self.assertEqual(nodes[0], s)
                        self.assertEqual(nodes[-1], t)
                        self.assertEqual(len(nodes), len(edges) + 1)
                    for amount, nodes, edges in cycles:
                        self.assertGreater(amount, 0)
                        self.assertEqual(nodes[0], nodes[-1])
                        self.assertEqual(len(nodes), len(edges) + 1)

    def test_decomposition_of_spliced_cycle(self):
        net = Network(4)
        net.add_edge(0, 1, 5)
        net.add_edge(1, 3, 5)
        net.add_edge(1, 2, 2)
        net.add_edge(2, 1, 2)
        flow = [5, 5, 2, 2]
        paths, cycles = decompose_flow(net, flow, 0, 3)
        self.assertEqual(sum(amount for amount, _, _ in paths), 5)
        self.assertEqual(len(cycles), 1)
        self.assertEqual(cycles[0][0], 2)
        self.assertEqual(set(cycles[0][2]), {2, 3})
        self.assertEqual(flow_from_pieces(paths + cycles, len(net.edges)),
                         flow)

    def test_decomposition_rejects_infeasible_flow(self):
        net = tiny_network()
        # 1 unit into node 1 and nothing out: node 1 is not balanced
        bad = [1, 0, 0, 0, 0]
        with self.assertRaises(ValueError):
            decompose_flow(net, bad, 0, 3)


class TestBipartite(unittest.TestCase):
    def random_bipartite(self, rng, max_side=6):
        nl = rng.randint(1, max_side)
        nr = rng.randint(1, max_side)
        p = rng.choice([0.2, 0.4, 0.6])
        pairs = [(i, j) for i in range(nl) for j in range(nr)
                 if rng.random() < p]
        return nl, nr, pairs

    def test_bipartite_random_matching_and_konig(self):
        rng = random.Random(6330)
        nontrivial = 0
        for case in range(80):
            nl, nr, pairs = self.random_bipartite(rng)
            with self.subTest(case=case, nl=nl, nr=nr, pairs=pairs):
                net, s, t = bipartite_network(nl, nr, pairs)
                flow = dinic(net, s, t)
                verify_certificate(net, flow, s, t)
                match = matching_from_flow(net, flow, nl, nr)
                self.assertEqual(len(match), flow.value)
                # the matching is valid: no shared endpoints, every pair exists
                left_used = [i for i, _ in match]
                right_used = [j for _, j in match]
                self.assertEqual(len(set(left_used)), len(left_used))
                self.assertEqual(len(set(right_used)), len(right_used))
                for pair in match:
                    self.assertIn(pair, pairs)
                # Kuhn's algorithm is an independent matching oracle
                kuhn = kuhn_max_matching(nl, nr, pairs)
                self.assertEqual(sum(1 for x in kuhn if x != -1), flow.value)
                # Konig: the min cut gives a minimum vertex cover
                left_cover, right_cover = konig_vertex_cover(net, flow, nl, nr,
                                                              s, t)
                self.assertEqual(len(left_cover) + len(right_cover),
                                 flow.value)
                for i, j in pairs:
                    self.assertTrue(i in left_cover or j in right_cover)
                bf = brute_force_min_vertex_cover(nl, nr, pairs)
                self.assertEqual(bf, flow.value)
                if flow.value > 0:
                    nontrivial += 1
        self.assertGreater(nontrivial, 30)

    def test_bipartite_no_edges(self):
        net, s, t = bipartite_network(3, 4, [])
        flow = dinic(net, s, t)
        self.assertEqual(flow.value, 0)
        verify_certificate(net, flow, s, t)
        left_cover, right_cover = konig_vertex_cover(net, flow, 3, 4, s, t)
        self.assertEqual((left_cover, right_cover), (set(), set()))

    def test_bipartite_complete(self):
        pairs = [(i, j) for i in range(4) for j in range(4)]
        net, s, t = bipartite_network(4, 4, pairs)
        for name, engine in ENGINES:
            with self.subTest(engine=name):
                flow = engine(net, s, t)
                self.assertEqual(flow.value, 4)
                verify_certificate(net, flow, s, t)
                left_cover, right_cover = konig_vertex_cover(net, flow, 4, 4,
                                                              s, t)
                self.assertEqual(len(left_cover) + len(right_cover), 4)

    def test_bipartite_zero_sides(self):
        net, s, t = bipartite_network(0, 3, [])
        flow = dinic(net, s, t)
        self.assertEqual(flow.value, 0)
        verify_certificate(net, flow, s, t)
        net, s, t = bipartite_network(3, 0, [])
        flow = dinic(net, s, t)
        self.assertEqual(flow.value, 0)
        verify_certificate(net, flow, s, t)

    def test_bipartite_invalid_pair(self):
        with self.assertRaises(ValueError):
            bipartite_network(2, 2, [(2, 0)])
        with self.assertRaises(ValueError):
            bipartite_network(2, 2, [(0, -1)])


class TestResidualHelpers(unittest.TestCase):
    def test_adjacency_and_residual(self):
        net = Network(2)
        net.add_edge(0, 1, 4)
        net.add_edge(0, 1, 6)
        adj = adjacency(net)
        self.assertEqual(adj[0], [(0, 1, 1), (1, 1, 1)])
        self.assertEqual(adj[1], [(0, -1, 0), (1, -1, 0)])
        flow = [3, 1]
        self.assertEqual(residual(net, flow, 0, 1), 1)
        self.assertEqual(residual(net, flow, 0, -1), 3)
        self.assertEqual(residual(net, flow, 1, 1), 5)
        self.assertEqual(residual(net, flow, 1, -1), 1)
        self.assertEqual(residual_reachable(net, flow, 0), {0, 1})

    def test_residual_reachable_respects_saturation(self):
        net = Network(2)
        net.add_edge(0, 1, 4)
        flow = [4]
        self.assertEqual(residual_reachable(net, flow, 0), {0})
        # sending flow backwards is possible, but we ask what s reaches
        self.assertEqual(residual_reachable(net, flow, 1), {0, 1})


if __name__ == '__main__':
    unittest.main()
