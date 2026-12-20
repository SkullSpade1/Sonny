"""Tests for 044-simplex.

Three layers:
  * the checkers themselves -- valid hand-written certificates pass, and
    tampered ones fail;
  * the solver against brute-force basis enumeration on small LPs;
  * one "real" LP: maximum bipartite matching as a linear program, held
    against an augmenting-path implementation.
"""

import random
import unittest
from fractions import Fraction

from simplex import (INFEASIBLE, OPTIMAL, UNBOUNDED, brute_force,
                     check_farkas, check_optimal, check_ray, solve)


def max_matching(adj, n_right):
    """Augmenting-path maximum matching, independent of the LP."""
    match_r = [-1] * n_right

    def augment(u, seen):
        for v in adj[u]:
            if v in seen:
                continue
            seen.add(v)
            if match_r[v] == -1 or augment(match_r[v], seen):
                match_r[v] = u
                return True
        return False

    size = 0
    for u in range(len(adj)):
        if augment(u, set()):
            size += 1
    return size


class TestCheckers(unittest.TestCase):
    """The certificate checkers must accept real proofs and reject fakes."""

    def test_accepts_hand_optimal_certificate(self):
        # max x s.t. x <= 2, x >= 0: x = 2, y = 1, value 2, no solver involved.
        self.assertEqual(check_optimal([[1]], [2], [1], [2], [1], 2), [])

    def test_accepts_hand_farkas_certificate(self):
        # x <= -1, x >= 0 is infeasible; y = (1, 0) witnesses it.
        self.assertEqual(check_farkas([[1], [-1]], [-1, 0], [1, 0]), [])

    def test_accepts_hand_ray(self):
        # max x1 + x2 s.t. x1 - x2 <= 1: d = (1, 1) improves forever.
        self.assertEqual(check_ray([[1, -1]], [1, 1], [1, 1]), [])

    def test_rejects_tampered_optimal(self):
        cases = [
            # x violates a constraint
            ([[1]], [2], [1], [3], [1], 2),
            # x negative
            ([[-1]], [-2], [1], [-1], [1], -1),
            # y negative
            ([[1]], [2], [1], [2], [-1], 2),
            # y too small for dual feasibility
            ([[1]], [2], [1], [2], [Fraction(1, 2)], 2),
            # duality gap between c.x and b.y
            ([[1]], [2], [1], [2], [Fraction(1, 2)], 1),
            # reported value disagrees with c.x
            ([[1]], [2], [1], [2], [1], 3),
            # wrong dimensions
            ([[1]], [2], [1], [2, 0], [1], 2),
        ]
        for A, b, c, x, y, value in cases:
            with self.subTest(A=A, b=b, c=c, x=x, y=y, value=value):
                self.assertNotEqual(check_optimal(A, b, c, x, y, value), [])

    def test_rejects_tampered_farkas(self):
        A, b = [[1], [-1]], [-1, 0]
        for y in ([0], [-1], [1, -1], [0, 1]):
            with self.subTest(y=y):
                self.assertNotEqual(check_farkas(A, b, y), [])

    def test_rejects_tampered_ray(self):
        A, c = [[1, -1]], [1, 1]
        for d in ([0, 0], [-1, 0], [2, 1]):
            with self.subTest(d=d):
                self.assertNotEqual(check_ray(A, c, d), [])


class TestSolver(unittest.TestCase):

    def test_simple_optimal(self):
        # max 3x + 2y  s.t.  x + y <= 4, x <= 2, y <= 3  ->  (2, 2), value 10
        A = [[1, 1], [1, 0], [0, 1]]
        b = [4, 2, 3]
        c = [3, 2]
        res = solve(A, b, c)
        self.assertEqual(res.status, OPTIMAL)
        self.assertEqual(res.value, 10)
        self.assertEqual(res.x, [2, 2])
        self.assertEqual(check_optimal(A, b, c, res.x, res.dual, res.value),
                         [])
        self.assertEqual(sum(b[i] * res.dual[i] for i in range(3)), 10)

    def test_infeasible(self):
        A, b, c = [[1], [-1]], [-1, 0], [1]     # x <= -1 and x >= 0
        res = solve(A, b, c)
        self.assertEqual(res.status, INFEASIBLE)
        self.assertEqual(check_farkas(A, b, res.farkas), [])
        self.assertEqual(brute_force(A, b, c), (INFEASIBLE, None))

    def test_unbounded(self):
        A, b, c = [[1, -1]], [1], [1, 1]        # max x1 + x2, x1 - x2 <= 1
        res = solve(A, b, c)
        self.assertEqual(res.status, UNBOUNDED)
        self.assertEqual(check_ray(A, c, res.ray), [])
        status, best = brute_force(A, b, c)
        self.assertEqual(status, UNBOUNDED)
        self.assertIsNotNone(best)

    def test_no_constraints(self):
        self.assertEqual(solve([], [], [1, -2]).status, UNBOUNDED)
        res = solve([], [], [-1, -2])
        self.assertEqual(res.status, OPTIMAL)
        self.assertEqual(res.value, 0)
        self.assertEqual(res.x, [0, 0])
        self.assertEqual(check_optimal([], [], [-1, -2], res.x, res.dual), [])

    def test_zero_row(self):
        # 0.x <= 1 constrains nothing; 0.x <= -1 is impossible.
        self.assertEqual(solve([[0]], [1], [1]).status, UNBOUNDED)
        res = solve([[0]], [-1], [1])
        self.assertEqual(res.status, INFEASIBLE)
        self.assertEqual(check_farkas([[0]], [-1], res.farkas), [])

    def test_negative_rhs(self):
        # -x <= -1 means x >= 1, so maximising -x has optimum -1 at x = 1.
        res = solve([[-1]], [-1], [-1])
        self.assertEqual(res.status, OPTIMAL)
        self.assertEqual(res.value, -1)
        self.assertEqual(res.x, [1])
        self.assertEqual(check_optimal([[-1]], [-1], [-1], res.x, res.dual,
                                       res.value), [])

    def test_degenerate_duplicate_constraints(self):
        # The same constraint three times: every basis is degenerate.
        A = [[1, 1]] * 3
        b = [1] * 3
        c = [1, 1]
        res = solve(A, b, c)
        self.assertEqual(res.status, OPTIMAL)
        self.assertEqual(res.value, 1)
        self.assertEqual(check_optimal(A, b, c, res.x, res.dual, res.value),
                         [])

    def test_beale_cycling_example(self):
        # Beale (1955): Dantzig's rule cycles here; Bland's rule must terminate.
        A = [[Fraction(1, 2), Fraction(-11, 2), Fraction(-5, 2), 9],
             [Fraction(1, 2), Fraction(-3, 2), Fraction(-1, 2), 1],
             [1, 0, 0, 0]]
        b = [0, 0, 1]
        c = [10, -57, -9, -24]
        res = solve(A, b, c)
        self.assertEqual(res.status, OPTIMAL)
        self.assertEqual(check_optimal(A, b, c, res.x, res.dual, res.value),
                         [])
        self.assertEqual(brute_force(A, b, c), (OPTIMAL, res.value))

    def test_klee_minty(self):
        # The classic exponential family for Dantzig's rule; Bland still
        # terminates, and the answer must match basis enumeration.
        for n in range(1, 5):
            A, b, c = [], [], [10 ** (n - 1 - j) for j in range(n)]
            for k in range(1, n + 1):
                row = [0] * n
                for j in range(1, k):
                    row[j - 1] = 2 * 10 ** (k - j)
                row[k - 1] = 1
                A.append(row)
                b.append(100 ** (k - 1))
            with self.subTest(n=n):
                res = solve(A, b, c)
                self.assertEqual(res.status, OPTIMAL)
                self.assertEqual(check_optimal(A, b, c, res.x, res.dual,
                                               res.value), [])
                self.assertEqual(brute_force(A, b, c), (OPTIMAL, res.value))

    def test_random_lps_certified(self):
        rng = random.Random(44)
        seen = set()
        for _ in range(200):
            m = rng.randint(0, 3)
            n = rng.randint(1, 3)
            A = [[rng.randint(-3, 3) for _ in range(n)] for _ in range(m)]
            b = [rng.randint(-3, 3) for _ in range(m)]
            c = [rng.randint(-2, 3) for _ in range(n)]
            with self.subTest(A=A, b=b, c=c):
                res = solve(A, b, c)
                seen.add(res.status)
                if res.status == OPTIMAL:
                    self.assertEqual(
                        check_optimal(A, b, c, res.x, res.dual, res.value), [])
                    _, best = brute_force(A, b, c)
                    self.assertEqual(best, res.value)
                elif res.status == INFEASIBLE:
                    self.assertEqual(check_farkas(A, b, res.farkas), [])
                    self.assertEqual(brute_force(A, b, c)[0], INFEASIBLE)
                else:
                    self.assertEqual(check_ray(A, c, res.ray), [])
                    _, best = brute_force(A, b, c)
                    self.assertIsNotNone(best)  # unbounded implies feasible
        # The random family should exercise every outcome at least once.
        self.assertEqual(seen, {OPTIMAL, INFEASIBLE, UNBOUNDED})

    def test_matching_lp_matches_augmenting_paths(self):
        # Maximum bipartite matching as an LP.  The constraint matrix is
        # totally unimodular, so the LP optimum equals the matching size --
        # an LP solving a combinatorial problem, checked by another algorithm.
        rng = random.Random(7)
        for _ in range(40):
            nl, nr = rng.randint(1, 4), rng.randint(1, 4)
            edges = [(u, v) for u in range(nl) for v in range(nr)
                     if rng.random() < 0.5]
            if not edges:
                continue
            adj = [[] for _ in range(nl)]
            for idx, (u, v) in enumerate(edges):
                adj[u].append(v)
            A = []
            for u in range(nl):
                A.append([1 if e[0] == u else 0 for e in edges])
            for v in range(nr):
                A.append([1 if e[1] == v else 0 for e in edges])
            b = [1] * len(A)
            c = [1] * len(edges)
            res = solve(A, b, c)
            self.assertEqual(res.status, OPTIMAL)
            self.assertEqual(check_optimal(A, b, c, res.x, res.dual,
                                           res.value), [])
            self.assertEqual(res.value, max_matching(adj, nr))

    def test_dimension_mismatch(self):
        with self.assertRaises(ValueError):
            solve([[1, 2]], [1], [1])
        with self.assertRaises(ValueError):
            solve([[1]], [1, 2], [1])


if __name__ == "__main__":
    unittest.main()
