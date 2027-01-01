"""Tests for 076 -- the matrix against brute force, the analysis against runs."""

import itertools
import random
import unittest
from unittest import mock

import absint
import main
from absint import (
    AbstractMachine, StepLimit, ceval, parse, random_program, subset,
)
from main import (
    BENCH, ZERO, Dbm, DbmMachine, LinearMachine, as_difference,
    compare_random, linear, soundness_fuzz, verdict,
)

NAMES = ("x", "y")
BOX = [dict(zip(NAMES, p)) for p in itertools.product(range(-4, 5), repeat=2)]


def best(points, names=NAMES):
    """The tightest matrix holding every point, by enumeration."""
    rows = [[0] + [p[n] for n in names] for p in points]
    size = range(len(names) + 1)
    return Dbm(names, [[max(r[i] - r[j] for r in rows) for j in size] for i in size])


def random_constraints(rng):
    """Constraints on x and y that always keep both inside [-4, 4]."""
    facts = [(v, ZERO, 4) for v in NAMES] + [(ZERO, v, 4) for v in NAMES]
    for _ in range(rng.randint(0, 4)):
        facts.append((*rng.sample([ZERO, *NAMES], 2), rng.randint(-5, 5)))
    return facts


def build(facts):
    """Both routes to a closed matrix: one meet at a time, and raw + close."""
    step = Dbm(NAMES)
    raw = Dbm(NAMES)
    for a, b, c in facts:
        if step is not None:
            step = step.meet(a, b, c)
        i, j = raw.index[a], raw.index[b]
        raw.m[i][j] = main.tighter(raw.m[i][j], c)
    return step, raw.close()


def random_states(seed, count):
    rng = random.Random(seed)
    out = []
    while len(out) < count:
        state, _ = build(random_constraints(rng))
        if state is not None:
            out.append(state)
    return out


def points_in(state):
    return [p for p in BOX if state.contains(p)]


class MatrixTests(unittest.TestCase):
    def test_meet_and_close_are_exact(self):
        rng = random.Random(1)
        empty = 0
        for _ in range(400):
            facts = random_constraints(rng)
            step, closed = build(facts)
            points = [p for p in BOX
                      if all(p.get(a, 0) - p.get(b, 0) <= c for a, b, c in facts)]
            self.assertEqual(step, closed)
            if not points:
                empty += 1
                self.assertIsNone(closed)
            else:
                self.assertEqual(closed, best(points))
        self.assertGreater(empty, 20)
        self.assertLess(empty, 380)

    def test_join_is_the_least_upper_bound(self):
        states = random_states(2, 40)
        for a, b in itertools.product(states, repeat=2):
            joined = a.join(b)
            self.assertEqual(joined, best(points_in(a) + points_in(b)))
            self.assertEqual(joined, joined.close())

    def test_forget_is_projection(self):
        for state in random_states(3, 60):
            out = state.forget("x")
            self.assertEqual(out, out.close())
            self.assertEqual(out["y"], state["y"])
            self.assertEqual(out["x"], main.Iv(None, None))

    def test_subset_matches_points(self):
        states = random_states(4, 40)
        for a, b in itertools.product(states, repeat=2):
            self.assertEqual(a.subset(b), all(b.contains(p) for p in points_in(a)))

    def test_widen_is_above_and_finite(self):
        rng = random.Random(5)
        for _ in range(100):
            states = random_states(rng.random(), 15)
            current = states[0]
            changes = 0
            for state in states[1:]:
                new = current.widen(current.close().join(state))
                self.assertTrue(state.subset(new) and current.subset(new))
                changes += new != current
                current = new
            self.assertLessEqual(changes, 6)  # one per off-diagonal entry


class LinearTests(unittest.TestCase):
    def form(self, text):
        return linear(parse("x = {};".format(text))[0].expr)

    def test_forms(self):
        self.assertEqual(self.form("2 * (x - y) + y - 3"), ({"x": 2, "y": -1}, -3))
        self.assertEqual(self.form("x - x"), ({}, 0))
        for text in ("x * y", "x / 2", "x < y", "0 * (1 / x)"):
            self.assertIsNone(self.form(text))

    def test_as_difference(self):
        cases = {"x - y + 1": ("x", "y"), "x": ("x", ZERO), "-x": (ZERO, "x"),
                 "3": (ZERO, ZERO), "x + y": None, "2 * x": None, "x - y - z": None}
        for text, pair in cases.items():
            self.assertEqual(as_difference(self.form(text)), pair)


class TransferTests(unittest.TestCase):
    def test_assignment_is_exact_on_differences_and_sound_elsewhere(self):
        exact = ("x", "x + 2", "y", "y - 1", "3")
        sound = ("-x", "x + y", "x - y", "2 * y", "x * y", "x < y", "x / 2")
        machine = DbmMachine(parse("x = y;"))
        for state in random_states(6, 60):
            for text in exact + sound:
                [stmt] = parse("x = {};".format(text))
                out = machine.assign("x", stmt.expr, state, set())
                after = [{"x": ceval(stmt.expr, p), "y": p["y"]}
                         for p in points_in(state)]
                for p in after:
                    self.assertTrue(out.contains(p), (state, text, p, out))
                self.assertEqual(out, out.close())
                if text in exact:
                    self.assertEqual(out, best(after))

    def test_guards_are_exact_on_differences_and_sound_elsewhere(self):
        exact = ("x < y", "x <= y", "x > y", "x >= y", "x == y", "x < 2",
                 "1 >= y", "x - y > 1", "x + 1 == y")
        sound = ("x != y", "x + y < 2", "2 * x < y", "x * y > 1", "x < 1 && y > x")
        machine = DbmMachine(parse("x = y;"))
        for state in random_states(7, 60):
            for text, truth in itertools.product(exact + sound, (True, False)):
                [stmt] = parse("assert({});".format(text))
                out = machine.refine(stmt.cond, state, truth)
                kept = [p for p in points_in(state)
                        if bool(ceval(stmt.cond, p)) is truth]
                for p in kept:
                    self.assertTrue(out is not None and out.contains(p))
                if text in exact and not (text in ("x == y", "x + 1 == y") and not truth):
                    self.assertEqual(out, best(kept) if kept else None)


class AnalysisTests(unittest.TestCase):
    def test_random_programs_stay_inside(self):
        for programs, seed in ((60, 20261221), (50, 11), (400, 76)):
            stats = soundness_fuzz(programs=programs, seed=seed)
            self.assertEqual(stats["problems"], [])
            self.assertGreater(stats["relational"], 100)
            # the same programs and states that 060 checks
            old = absint.soundness_fuzz(programs=programs, seed=seed)
            self.assertEqual(stats["checked"], old["checked"])
            self.assertEqual(stats["outcomes"], old["outcomes"])

    def test_fuzz_catches_a_broken_domain(self):
        # every guard off by one
        def strict(self, left, right, k, state, real=LinearMachine.assume):
            return real(self, left, right, k - 1, state)
        with mock.patch.object(LinearMachine, "assume", strict):
            self.assertNotEqual(soundness_fuzz(programs=60)["problems"], [])

        # an assignment that leaves the old relations in place
        with mock.patch.object(DbmMachine, "assign",
                               lambda self, name, expr, state, alarms: state):
            self.assertNotEqual(soundness_fuzz(programs=60)["problems"], [])

    def test_bench_verdicts(self):
        relational = ("copy", "offset", "guard", "transitive", "max", "sort",
                      "lockstep", "count-to-n")
        for name, text in BENCH:
            with self.subTest(name):
                got = tuple(verdict(cls, text) for _, cls in main.MACHINES)
                if name in relational:
                    self.assertEqual(got, ("may-fail", "may-fail", "proven"))
                elif name == "divide-gap":
                    self.assertEqual(got, ("div0 alarm", "div0 alarm", "no alarm"))
                elif name == "cancel":
                    self.assertEqual(got, ("may-fail", "proven", "proven"))
                else:
                    self.assertEqual(got, ("may-fail",) * 3)

    def test_result_is_a_fixpoint(self):
        rng = random.Random(3)
        for _ in range(100):
            machine = DbmMachine(random_program(rng))
            result = machine.run()
            for node, state in result.state_in.items():
                if state is None:
                    continue
                self.assertEqual(state, state.close())
                for succ, out in machine.transfer(node, state).succs.items():
                    self.assertTrue(out.subset(result.state_in[succ]))

    def test_widening_is_needed(self):
        program = parse("x = 0; while (x >= 0) { x = x + 1; }")
        self.assertGreater(DbmMachine(program).run().widen_count, 0)
        with self.assertRaises(StepLimit):
            DbmMachine(program, widen_after=None, max_steps=200).run()

    def test_without_widening_never_looser_than_intervals(self):
        """Any precision lost to 060 comes from widening, not the domain."""
        rng = random.Random(76)
        compared = 0
        for _ in range(3000):
            program = random_program(rng)
            try:
                old = AbstractMachine(program, widen_after=None, max_steps=300).run()
                new = DbmMachine(program, widen_after=None, max_steps=300).run()
            except StepLimit:
                continue
            compared += 1
            for node, state in new.state_in.items():
                if state is not None:
                    self.assertIsNotNone(old.state_in[node])
                    for v, iv in old.state_in[node].items():
                        self.assertTrue(subset(state[v], iv))
        self.assertGreater(compared, 2500)

    def test_no_random_assert_is_lost(self):
        stats = compare_random(programs=500)
        self.assertEqual(stats["lost"], 0)
        self.assertGreater(stats["gained"], 0)


if __name__ == "__main__":
    unittest.main()
