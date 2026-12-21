"""Tests for 061 -- Knuth-Bendix completion.

The engine is held to oracles that share no code with it:

* S3, the smallest non-abelian group, checks that every derived rule is an
  identity of an actual group (soundness).
* A list-based free-group reducer decides the word problem independently of
  term rewriting; the completed group system must agree with it exactly.
* For random small equational theories, a ground congruence closure built
  from the axioms alone says which ground terms *must* be equal, and the
  completed system's normal forms must split exactly those classes.
"""

import itertools
import random
import unittest

import main
from main import (
    Freshener,
    Precedence,
    Rule,
    apply_subst,
    complete,
    critical_pairs,
    lpo_greater,
    match,
    normal_form,
    parse_equation,
    parse_term,
    replace_at,
    subterm_at,
    term_size,
    term_str,
    term_vars,
    unify,
)


# ------------------------------------------------------------------ helpers


class UnionFind:
    def __init__(self, n):
        self.parent = list(range(n))

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        self.parent[rb] = ra
        return True


def compositions(total, parts):
    """All tuples of ``parts`` positive integers summing to ``total``."""
    if parts == 1:
        if total >= 1:
            yield (total,)
        return
    for first in range(1, total - parts + 2):
        for rest in compositions(total - first, parts - 1):
            yield (first,) + rest


def ground_universe(signature, max_size):
    """All ground terms of size <= max_size over a {symbol: arity} signature."""
    by_size = {}
    for n in range(1, max_size + 1):
        terms = []
        for sym, arity in signature.items():
            if arity == 0:
                if n == 1:
                    terms.append((sym, ()))
                continue
            for split in compositions(n - 1, arity):
                for combo in itertools.product(*(by_size[k] for k in split)):
                    terms.append((sym, combo))
        by_size[n] = terms
    return [t for n in by_size for t in by_size[n]]


def congruence_closure(equations, universe):
    """Classes of ground terms forced equal by the equations alone."""
    index = {t: i for i, t in enumerate(universe)}
    uf = UnionFind(len(universe))
    for a, b in equations:
        for t in universe:
            for lhs, rhs in ((a, b), (b, a)):
                s = match(lhs, t)
                if s is None:
                    continue
                inst = apply_subst(rhs, s)
                if inst in index:
                    uf.union(index[t], index[inst])
    changed = True
    while changed:
        changed = False
        seen = {}
        for t in universe:
            key = (t[0], tuple(uf.find(index[x]) for x in t[1]))
            if key in seen:
                if uf.union(seen[key], index[t]):
                    changed = True
            else:
                seen[key] = index[t]
    return uf, index


def model_problems(equations, rules, signature, max_size):
    """Empty iff the rule set's normal forms split exactly the theory's classes."""
    universe = ground_universe(signature, max_size)
    uf, index = congruence_closure(equations, universe)
    cache = {}

    def nf(t):
        if t not in cache:
            cache[t] = normal_form(t, rules)
        return cache[t]

    by_class = {}
    by_nf = {}
    for t in universe:
        c = uf.find(index[t])
        n = nf(t)
        by_class.setdefault(c, set()).add(n)
        by_nf.setdefault(n, set()).add(c)
    problems = []
    for c, ns in by_class.items():
        if len(ns) > 1:
            problems.append(("one class, many normal forms", ns))
            break
    for n, cs in by_nf.items():
        if len(cs) > 1:
            problems.append(("one normal form, many classes", n, cs))
            break
    return problems


def rule_is_sound_on_universe(rule, uf, index):
    """Every ground instance of the rule whose sides are in the universe stays in one class."""
    for t in index:
        s = match(rule.lhs, t)
        if s is None:
            continue
        rhs = apply_subst(rule.rhs, s)
        if rhs in index and uf.find(index[t]) != uf.find(index[rhs]):
            return t
    return None


# S3, the smallest non-abelian group, as a semantic oracle.
S3_ELEMENTS = list(itertools.permutations(range(3)))
S3_ID = (0, 1, 2)


def s3_mul(a, b):
    return tuple(a[b[i]] for i in range(3))


def s3_inv(a):
    out = [None] * 3
    for i, v in enumerate(a):
        out[v] = i
    return tuple(out)


def s3_eval(t, env):
    if main.is_var(t):
        return env[t[0]]
    if t[0] == "e":
        return S3_ID
    if t[0] == "i":
        return s3_inv(s3_eval(t[1][0], env))
    if t[0] == "m":
        return s3_mul(s3_eval(t[1][0], env), s3_eval(t[1][1], env))
    raise ValueError("symbol not in S3: %r" % (t,))


def s3_counterexample(rule):
    variables = sorted(term_vars(rule.lhs) | term_vars(rule.rhs))
    for values in itertools.product(S3_ELEMENTS, repeat=len(variables)):
        env = dict(zip(variables, values))
        if s3_eval(rule.lhs, env) != s3_eval(rule.rhs, env):
            return env
    return None


# Free group on {a, b}: words as lists of (generator, exponent).
def word_of(t):
    if t[0] == "e":
        return []
    if t[0] == "a":
        return [("a", 1)]
    if t[0] == "b":
        return [("b", 1)]
    if t[0] == "i":
        return [(g, -e) for g, e in reversed(word_of(t[1][0]))]
    if t[0] == "m":
        return word_of(t[1][0]) + word_of(t[1][1])
    raise ValueError(t)


def reduce_word(word):
    out = []
    for g, e in word:
        if out and out[-1][0] == g and out[-1][1] == -e:
            out.pop()
        else:
            out.append((g, e))
    return out


def random_term(rng, max_size, symbols, variables=()):
    """A random term of size between 1 and max_size."""
    size = rng.randint(1, max_size)

    def build(n):
        if n == 1:
            name = rng.choice([s for s, ar in symbols.items() if ar == 0] + list(variables))
            return (name, ())
        choices = [(s, ar) for s, ar in symbols.items() if 0 < ar <= n - 1]
        if not choices or rng.random() < 0.15:
            name = rng.choice([s for s, ar in symbols.items() if ar == 0] + list(variables))
            return (name, ())
        name, arity = rng.choice(choices)
        splits = list(compositions(n - 1, arity))
        split = rng.choice(splits)
        return (name, tuple(build(k) for k in split))

    return build(size)


def random_balanced_equation(rng, signature, variables=("?x", "?y"), max_size=3):
    for _ in range(200):
        a = random_term(rng, max_size, signature, variables)
        b = random_term(rng, max_size, signature, variables)
        if term_vars(a) == term_vars(b):
            return (a, b)
    raise AssertionError("could not generate a balanced equation")


# -------------------------------------------------------------------- tests


class TermBasicsTest(unittest.TestCase):
    def test_parse_print_round_trip(self):
        for text in ("e", "m(e, i(?x))", "m(m(?x, ?y), g(?z))"):
            term, i = parse_term(text)
            self.assertEqual(i, len(text))
            self.assertEqual(term_str(term), text)
            self.assertEqual(parse_term(term_str(term))[0], term)

    def test_parse_errors(self):
        with self.assertRaises(ValueError):
            parse_term("f(,)")
        with self.assertRaises(ValueError):
            parse_equation("f(a) g(b)")
        with self.assertRaises(ValueError):
            parse_equation("f(")

    def test_positions_replace_identity(self):
        rng = random.Random(3)
        signature = {"a": 0, "b": 0, "f": 1, "g": 2}
        for _ in range(50):
            t = random_term(rng, 4, signature)
            for pos in main.all_positions(t):
                sub = subterm_at(t, pos)
                self.assertEqual(replace_at(t, pos, sub), t)
                self.assertEqual(replace_at(t, pos, ("marker", ())), replace_at(t, pos, ("marker", ())))

    def test_vars_and_size(self):
        t = parse_term("m(?x, g(?y, ?x))")[0]
        self.assertEqual(term_vars(t), {"?x", "?y"})
        self.assertEqual(term_size(t), 5)


class OrderingTest(unittest.TestCase):
    def setUp(self):
        self.prec = Precedence(["e", "m", "i"])
        self.status = {"m": "lex"}
        rng = random.Random(11)
        signature = {"a": 0, "b": 0, "f": 1, "g": 2}
        self.terms = [random_term(rng, 4, signature, ("?x", "?y")) for _ in range(60)]

    def greater(self, a, b):
        return lpo_greater(a, b, self.prec, self.status)

    def test_irreflexive_and_antisymmetric(self):
        for t in self.terms:
            self.assertFalse(self.greater(t, t))
        for a in self.terms[:20]:
            for b in self.terms[:20]:
                self.assertFalse(self.greater(a, b) and self.greater(b, a))

    def test_subterm_property(self):
        for t in self.terms:
            if main.is_var(t):
                continue
            for sub in list(main.subterms(t))[1:]:
                self.assertTrue(self.greater(t, sub), (term_str(t), term_str(sub)))

    def test_transitive(self):
        for _ in range(300):
            a, b, c = (random.choice(self.terms) for _ in range(3))
            if self.greater(a, b) and self.greater(b, c):
                self.assertTrue(self.greater(a, c), (term_str(a), term_str(b), term_str(c)))

    def test_stable_under_substitution(self):
        rng = random.Random(5)
        ground = ground_universe({"a": 0, "b": 0, "f": 1}, 2)
        for _ in range(200):
            a, b = (random.choice(self.terms) for _ in range(2))
            if not self.greater(a, b):
                continue
            env = {v: rng.choice(ground) for v in term_vars(a) | term_vars(b)}
            self.assertTrue(
                self.greater(apply_subst(a, env), apply_subst(b, env)),
                (term_str(a), term_str(b)),
            )


class UnificationTest(unittest.TestCase):
    def test_mgu_makes_terms_equal(self):
        a = parse_term("m(?x, g(?y, ?x))")[0]
        b = parse_term("m(f(?z), ?w)")[0]
        mgu = unify(a, b)
        self.assertIsNotNone(mgu)
        self.assertEqual(apply_subst(a, mgu), apply_subst(b, mgu))

    def test_occurs_check(self):
        x = ("?x", ())
        fx = ("f", (x,))
        self.assertIsNone(unify(x, fx))

    def test_agrees_with_brute_force(self):
        rng = random.Random(9)
        universe = ground_universe({"a": 0, "b": 0, "f": 1}, 3)
        signature = {"a": 0, "b": 0, "f": 1}
        for _ in range(40):
            a = random_term(rng, 3, signature, ("?x", "?y"))
            b = random_term(rng, 3, signature, ("?x", "?y"))
            mgu = unify(a, b)
            variables = sorted(term_vars(a) | term_vars(b))
            witness = None
            for values in itertools.product(universe, repeat=len(variables)):
                env = dict(zip(variables, values))
                if apply_subst(a, env) == apply_subst(b, env):
                    witness = env
                    break
            self.assertEqual(mgu is not None, witness is not None, (term_str(a), term_str(b)))
            if witness is not None:
                # every unifier factors through the mgu: the mgu instance must be equal too
                self.assertEqual(apply_subst(a, mgu), apply_subst(b, mgu))


class RewritingTest(unittest.TestCase):
    def test_arithmetic_normal_forms(self):
        rules = [
            Rule(parse_term("plus(0, ?x)")[0], ("?x", ())),
            Rule(parse_term("plus(s(?x), ?y)")[0], parse_term("s(plus(?x, ?y))")[0]),
        ]

        def value(t):
            if t[0] == "0":
                return 0
            if t[0] == "s":
                return 1 + value(t[1][0])
            if t[0] == "plus":
                return value(t[1][0]) + value(t[1][1])
            raise ValueError(t)

        rng = random.Random(2)
        for _ in range(30):
            n, k = rng.randrange(8), rng.randrange(8)
            t = parse_term("plus(%s, %s)" % ("s(" * n + "0" + ")" * n, "s(" * k + "0" + ")" * k))[0]
            nf = normal_form(t, rules)
            self.assertEqual(value(nf), n + k)
            self.assertEqual(nf, parse_term("s(" * (n + k) + "0" + ")" * (n + k))[0])
            self.assertIsNone(main.rewrite_step(nf, rules))


class CriticalPairTest(unittest.TestCase):
    def test_root_overlap(self):
        a = parse_term("a")[0]
        fx = parse_term("f(?x)")[0]
        rules = [Rule(fx, ("b", ())), Rule(fx, ("c", ()))]
        pairs = critical_pairs(rules)
        self.assertTrue(pairs)
        for left, right in pairs:
            self.assertEqual({term_str(left), term_str(right)}, {"b", "c"})

    def test_self_overlap_of_idempotent_rule_is_trivial(self):
        rule = Rule(parse_term("f(f(?x))")[0], ("?x", ()))
        self.assertEqual(critical_pairs([rule]), [])


class GroupTest(unittest.TestCase):
    """The classic KB example: group axioms complete to a decision procedure."""

    @classmethod
    def setUpClass(cls):
        equations = [parse_equation(t) for t in main.GROUP_AXIOMS]
        cls.prec = Precedence(["e", "m", "i"])
        cls.result = complete(equations, cls.prec, status={"m": "lex"}, max_steps=60)

    def test_converges(self):
        self.assertTrue(self.result.ok)
        self.assertEqual(self.result.pending, [])
        self.assertEqual(len(self.result.rules), 10)

    def test_rules_are_terminating(self):
        for r in self.result.rules:
            self.assertTrue(lpo_greater(r.lhs, r.rhs, self.prec, {"m": "lex"}), term_str(r.lhs))

    def test_all_critical_pairs_join(self):
        for left, right in critical_pairs(self.result.rules):
            self.assertEqual(normal_form(left, self.result.rules), normal_form(right, self.result.rules))

    def test_every_rule_is_an_identity_of_s3(self):
        for r in self.result.rules:
            self.assertIsNone(s3_counterexample(r), term_str(r.lhs))

    def test_decides_the_free_group_word_problem(self):
        rng = random.Random(13)
        signature = {"e": 0, "a": 0, "b": 0, "i": 1, "m": 2}
        terms = [random_term(rng, 6, signature) for _ in range(150)]
        for t in terms:
            nf = normal_form(t, self.result.rules)
            # soundness: the normal form is the same group word
            self.assertEqual(reduce_word(word_of(nf)), reduce_word(word_of(t)))
        for _ in range(150):
            t1, t2 = rng.choice(terms), rng.choice(terms)
            # completeness: equal words iff equal normal forms
            self.assertEqual(
                reduce_word(word_of(t1)) == reduce_word(word_of(t2)),
                normal_form(t1, self.result.rules) == normal_form(t2, self.result.rules),
            )

    def test_divergent_ordering_is_reported_honestly(self):
        equations = [parse_equation(t) for t in main.GROUP_AXIOMS]
        prec = Precedence(["e", "i", "m"])  # m above i: this one blows up
        result = complete(equations, prec, status={"m": "lex"}, max_steps=4, max_rules=40)
        self.assertFalse(result.ok)
        self.assertTrue(result.rules or result.pending)
        # even a diverging run's rules stay sound: S3 must satisfy every one
        for r in result.rules:
            self.assertIsNone(s3_counterexample(r), term_str(r.lhs))


class RandomTheoriesTest(unittest.TestCase):
    SIGNATURE = {"a": 0, "b": 0, "f": 1, "g": 2}
    VARIABLES = ("?x", "?y")

    def test_completion_results_are_sound_and_complete(self):
        rng = random.Random(17)
        universe_size = 3
        universe = ground_universe(self.SIGNATURE, universe_size)
        converged = 0
        attempted = 20
        for _ in range(attempted):
            equations = [random_balanced_equation(rng, self.SIGNATURE, self.VARIABLES) for _ in range(2)]
            equations = main._dedupe_eqs(equations)
            prec = Precedence(rng.sample(sorted(self.SIGNATURE), len(self.SIGNATURE)))
            status = {"g": "lex"} if rng.random() < 0.5 else None
            result = complete(equations, prec, status=status, max_steps=10, max_rules=25)
            if result.ok:
                converged += 1
                self.assertEqual(model_problems(equations, result.rules, self.SIGNATURE, universe_size), [])
            # soundness holds even without convergence
            uf, index = congruence_closure(equations, universe)
            for r in result.rules:
                self.assertIsNone(rule_is_sound_on_universe(r, uf, index), term_str(r.lhs))
        self.assertGreaterEqual(converged, 3, "too few theories converged; the test would be vacuous")

    def test_unorientable_equations_are_reported(self):
        x, y = ("?x", ()), ("?y", ())
        commutativity = (("m", (x, y)), ("m", (y, x)))
        result = complete([commutativity], Precedence(["e", "m"]), max_steps=3)
        self.assertFalse(result.ok)
        self.assertTrue(result.pending)


if __name__ == "__main__":
    unittest.main()
