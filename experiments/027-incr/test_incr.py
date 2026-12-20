import random
import unittest

from incr import CycleError, Engine


UNARY = [
    lambda a: a + 1,
    lambda a: (a * 2) % 5,
    lambda a: -a,
    lambda a: a % 3,
]

BINARY = [
    lambda a, b: a + b,
    lambda a, b: (a * b) % 7,
    lambda a, b: max(a, b),
    lambda a, b: abs(a - b),
    lambda a, b: a - b,
]


def build_graph(rng, n_inputs=3, n_derived=8):
    """A random DAG: inputs, then derived nodes over earlier nodes."""
    inputs = {f"i{k}": rng.randrange(6) for k in range(n_inputs)}
    derived = {}
    order = list(inputs)
    for k in range(n_derived):
        name = f"d{k}"
        arity = rng.choice([1, 1, 2, 2])
        deps = [rng.choice(order) for _ in range(arity)]
        f = rng.choice(UNARY if arity == 1 else BINARY)
        derived[name] = (deps, f)
        order.append(name)
    return inputs, derived


def scratch(inputs, derived, name, memo):
    """Recompute a node from nothing -- the oracle."""
    if name in inputs:
        return inputs[name]
    if name not in memo:
        deps, f = derived[name]
        memo[name] = f(*[scratch(inputs, derived, d, memo) for d in deps])
    return memo[name]


def input_closure(inputs, derived, name):
    """Which inputs a node transitively depends on."""
    if name in inputs:
        return {name}
    out = set()
    for d in derived[name][0]:
        out |= input_closure(inputs, derived, d)
    return out


class EngineTests(unittest.TestCase):
    def test_chain(self):
        eng = Engine()
        eng.input("x", 1)
        eng.derived("y", lambda get: get("x") * 10)
        eng.derived("z", lambda get: get("y") + 1)
        self.assertEqual(eng.get("z"), 11)
        self.assertEqual((eng.evals("y"), eng.evals("z")), (1, 1))
        eng.set("x", 2)
        self.assertEqual(eng.get("z"), 21)
        self.assertEqual((eng.evals("y"), eng.evals("z")), (2, 2))

    def test_early_cutoff(self):
        eng = Engine()
        eng.input("n", 1)
        eng.derived("parity", lambda get: get("n") % 2)
        eng.derived("heavy", lambda get: get("parity") * 100)
        self.assertEqual(eng.get("heavy"), 100)

        eng.set("n", 3)  # parity still 1
        self.assertEqual(eng.get("heavy"), 100)
        self.assertEqual(eng.evals("parity"), 2)
        self.assertEqual(eng.evals("heavy"), 1)  # cutoff

        eng.set("n", 4)  # parity 1 -> 0
        self.assertEqual(eng.get("heavy"), 0)
        self.assertEqual(eng.evals("heavy"), 2)

    def test_diamond_evaluates_once(self):
        eng = Engine()
        eng.input("a", 1)
        eng.derived("b", lambda get: get("a") + 1)
        eng.derived("c", lambda get: get("a") * 2)
        eng.derived("d", lambda get: get("b") + get("c"))
        self.assertEqual(eng.get("d"), 4)
        eng.set("a", 5)
        self.assertEqual(eng.get("d"), 16)
        # d sees two changed dependencies but runs once
        self.assertEqual((eng.evals("b"), eng.evals("c"), eng.evals("d")), (2, 2, 2))

    def test_unrelated_subgraph_untouched(self):
        eng = Engine()
        eng.input("x", 1)
        eng.input("y", 1)
        eng.derived("a", lambda get: get("x") + 1)
        eng.derived("b", lambda get: get("y") + 1)
        eng.get("a"), eng.get("b")
        eng.set("x", 9)
        eng.get("a"), eng.get("b")
        self.assertEqual(eng.evals("a"), 2)
        self.assertEqual(eng.evals("b"), 1)

    def test_dynamic_dependencies(self):
        eng = Engine()
        eng.input("flag", 0)
        eng.input("p", 10)
        eng.input("q", 20)
        eng.derived("r", lambda get: get("p") if get("flag") else get("q"))
        self.assertEqual(eng.get("r"), 20)
        self.assertEqual(eng.deps("r"), ("flag", "q"))

        eng.set("p", 11)  # not currently a dependency
        eng.get("r")
        self.assertEqual(eng.evals("r"), 1)

        eng.set("flag", 1)  # switch the branch
        self.assertEqual(eng.get("r"), 11)
        self.assertEqual(eng.deps("r"), ("flag", "p"))

        eng.set("q", 99)  # now stale dependency
        eng.get("r")
        self.assertEqual(eng.evals("r"), 2)

    def test_same_value_set_is_a_noop(self):
        eng = Engine()
        eng.input("x", 5)
        eng.derived("y", lambda get: get("x") * 2)
        eng.get("y")
        rev = eng.revision
        eng.set("x", 5)
        self.assertEqual(eng.revision, rev + 1)
        eng.get("y")
        self.assertEqual(eng.evals("y"), 1)

    def test_repeated_reads_are_free(self):
        eng = Engine()
        eng.input("x", 1)
        eng.derived("y", lambda get: get("x") + 1)
        for _ in range(5):
            eng.get("y")
        self.assertEqual(eng.evals("y"), 1)

    def test_deep_chain(self):
        eng = Engine()
        eng.input("n0", 0)
        for k in range(1, 101):
            prev = f"n{k - 1}"
            eng.derived(f"n{k}", lambda get, prev=prev: get(prev) + 1)
        self.assertEqual(eng.get("n100"), 100)
        eng.set("n0", 1000)
        self.assertEqual(eng.get("n100"), 1100)
        self.assertTrue(all(eng.evals(f"n{k}") == 2 for k in range(1, 101)))

    def test_cycle_is_detected(self):
        eng = Engine()
        eng.input("flag", 0)
        eng.derived("a", lambda get: get("b") if get("flag") else 1)
        eng.derived("b", lambda get: get("a") + 1)
        self.assertEqual(eng.get("a"), 1)
        eng.set("flag", 1)
        with self.assertRaises(CycleError):
            eng.get("a")
        # breaking the cycle recovers
        eng.set("flag", 0)
        self.assertEqual(eng.get("a"), 1)

    def test_forward_reference(self):
        eng = Engine()
        eng.derived("a", lambda get: get("b") * 2)
        eng.input("b", 4)
        self.assertEqual(eng.get("a"), 8)

    def test_api_errors(self):
        eng = Engine()
        eng.input("x", 1)
        with self.assertRaises(ValueError):
            eng.input("x", 2)
        eng.derived("y", lambda get: get("x"))
        with self.assertRaises(ValueError):
            eng.derived("y", lambda get: 0)
        with self.assertRaises(TypeError):
            eng.set("y", 0)

    def test_random_dag_matches_scratch(self):
        for seed in range(5):
            rng = random.Random(seed)
            inputs, derived = build_graph(rng)
            eng = Engine()
            for name, value in inputs.items():
                eng.input(name, value)
            for name, (deps, f) in derived.items():
                eng.derived(
                    name,
                    lambda get, deps=deps, f=f: f(*[get(d) for d in deps]),
                )

            names = list(inputs) + list(derived)
            for name in names:  # first evaluation, before any edit
                eng.get(name)
            for _ in range(60):
                edited = rng.choice(list(inputs))
                inputs[edited] = rng.randrange(6)
                eng.set(edited, inputs[edited])
                before = {n: eng.evals(n) for n in names}
                for name in names:
                    expected = scratch(inputs, derived, name, {})
                    self.assertEqual(eng.get(name), expected,
                                     f"seed={seed} node={name}")
                for name in names:
                    delta = eng.evals(name) - before[name]
                    self.assertLessEqual(delta, 1,
                                         f"seed={seed} node={name} ran twice")
                    if edited not in input_closure(inputs, derived, name):
                        self.assertEqual(delta, 0,
                                         f"seed={seed} node={name} ran "
                                         "outside the affected cone")


if __name__ == "__main__":
    unittest.main()
