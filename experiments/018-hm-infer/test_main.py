"""Tests for experiment 018: Hindley-Milner inference.

Style: small exact checks for the classic theorems, then property tests on
generated programs -- a term built from the typing rules must infer a type
compatible with the one it was built for, and a term that type-checks must
never get stuck at runtime (progress + preservation).
"""
import random
import unittest

from main import (
    Add,
    App,
    Bool,
    Eq,
    FuelExhausted,
    If,
    InferError,
    Int,
    Lam,
    Let,
    ParseError,
    Stuck,
    TFun,
    TInt,
    VInt,
    Var,
    evaluate,
    head_tag,
    infer,
    parse,
    runtime_tag,
    show,
)


def type_of(src: str) -> str:
    return show(infer(parse(src)))


class TestClassicTheorems(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(type_of("(lambda (x) x)"), "a -> a")

    def test_k_combinator(self):
        self.assertEqual(type_of("(lambda (x y) x)"), "a -> b -> a")

    def test_composition(self):
        self.assertEqual(
            type_of("(lambda (f g x) (g (f x)))"), "(a -> b) -> (b -> c) -> a -> c"
        )

    def test_arithmetic(self):
        self.assertEqual(type_of("(+ 1 2)"), "Int")

    def test_if_unifies_branches(self):
        self.assertEqual(type_of("(if true 1 2)"), "Int")

    def test_lambda_over_application(self):
        self.assertEqual(type_of("(lambda (f) (f 1))"), "(Int -> a) -> a")

    def test_let_polymorphism(self):
        # id used at Bool and at Int in the same expression
        self.assertEqual(
            type_of("(let ((id (lambda (x) x))) (if (id true) (id 1) 0))"), "Int"
        )

    def test_let_binding_used_at_two_types(self):
        self.assertEqual(
            type_of("(let ((id (lambda (x) x))) (+ (id 1) (if (id true) 2 3)))"),
            "Int",
        )

    def test_lambda_binding_is_monomorphic(self):
        # a lambda parameter is not generalized: f cannot be Bool -> ... and
        # Int -> ... at once
        with self.assertRaises(InferError):
            infer(parse("(lambda (f) (if (f true) (f 1) 0))"))

    def test_equality(self):
        self.assertEqual(type_of("(= 1 2)"), "Bool")
        self.assertEqual(type_of("(lambda (x) (= x x))"), "a -> Bool")

    def test_higher_order_let(self):
        # id applied to itself: each *use* of id is instantiated separately,
        # so id id is the identity again -- here at Int
        self.assertEqual(
            type_of("(let ((id (lambda (x) x))) ((id id) 1))"), "Int"
        )


class TestErrors(unittest.TestCase):
    def test_occurs_check(self):
        with self.assertRaisesRegex(InferError, "occurs check"):
            infer(parse("(lambda (x) (x x))"))

    def test_occurs_check_through_substitution(self):
        # a is bound to b first, then b must not be bound to something
        # containing a
        with self.assertRaisesRegex(InferError, "occurs check"):
            infer(parse("(lambda (f) (f f))"))

    def test_unbound_variable(self):
        with self.assertRaisesRegex(InferError, "unbound variable: y"):
            infer(parse("(lambda (x) y)"))

    def test_unify_int_bool(self):
        with self.assertRaisesRegex(InferError, "cannot unify"):
            infer(parse("(+ 1 true)"))

    def test_if_condition_must_be_bool(self):
        with self.assertRaisesRegex(InferError, "cannot unify"):
            infer(parse("(if 1 2 3)"))

    def test_branches_must_agree(self):
        with self.assertRaisesRegex(InferError, "cannot unify"):
            infer(parse("(if true 1 false)"))

    def test_applying_non_function(self):
        with self.assertRaisesRegex(InferError, "cannot unify"):
            infer(parse("(1 2)"))

    def test_parse_errors(self):
        for src in ["(", ")", "(lambda)", "(lambda (1) x)", "(let x 1)", "()"]:
            with self.subTest(src=src), self.assertRaises(ParseError):
                parse(src)


class TestEvaluator(unittest.TestCase):
    def test_values(self):
        self.assertEqual(evaluate(parse("(+ 1 2)")).value, 3)
        self.assertEqual(evaluate(parse("(if false 1 2)")).value, 2)
        self.assertTrue(evaluate(parse("(= 1 1)")).value)

    def test_closures(self):
        v = evaluate(
            parse("(let ((add (lambda (x) (lambda (y) (+ x y))))) ((add 2) 3))")
        )
        self.assertIsInstance(v, VInt)
        self.assertEqual(v.value, 5)

    def test_stuck_on_ill_typed(self):
        # these are rejected by the type checker; the evaluator must also
        # refuse rather than silently coerce
        with self.assertRaises(Stuck):
            evaluate(parse("(if 1 2 3)"))
        with self.assertRaises(Stuck):
            evaluate(parse("(+ 1 true)"))
        with self.assertRaises(Stuck):
            evaluate(parse("(1 2)"))

    def test_fuel(self):
        src = "((lambda (x) (x x)) (lambda (x) (x x)))"  # rejected by HM, loops at runtime
        with self.assertRaises(FuelExhausted):
            evaluate(parse(src), fuel=50)


# ---------------------------------------------------------------------------
# Random program generation, typed by construction
# ---------------------------------------------------------------------------


def gen_typed(rng: random.Random, shape, env: dict, depth: int):
    """A random expression whose inferred type unifies with `shape`.

    shape is "Int", "Bool", ("fn", arg_shape, res_shape) or ("var", key).
    env maps in-scope variable names to shapes.
    """
    if shape == "Int":
        if depth <= 0:
            return Int(rng.randint(-5, 5))
        pick = rng.randrange(3)
        if pick == 0:
            return Int(rng.randint(-5, 5))
        if pick == 1:
            return Add(
                gen_typed(rng, "Int", env, depth - 1),
                gen_typed(rng, "Int", env, depth - 1),
            )
        return If(
            gen_typed(rng, "Bool", env, depth - 1),
            gen_typed(rng, "Int", env, depth - 1),
            gen_typed(rng, "Int", env, depth - 1),
        )
    if shape == "Bool":
        if depth <= 0:
            return Bool(rng.random() < 0.5)
        pick = rng.randrange(3)
        if pick == 0:
            return Bool(rng.random() < 0.5)
        if pick == 1:
            return If(
                gen_typed(rng, "Bool", env, depth - 1),
                gen_typed(rng, "Bool", env, depth - 1),
                gen_typed(rng, "Bool", env, depth - 1),
            )
        base = rng.choice(["Int", "Bool"])
        return Eq(
            gen_typed(rng, base, env, depth - 1),
            gen_typed(rng, base, env, depth - 1),
        )
    if isinstance(shape, tuple) and shape[0] == "fn":
        name = f"x{len(env)}_{depth}"
        env2 = dict(env)
        env2[name] = shape[1]
        body = gen_typed(rng, shape[2], env2, max(depth - 1, 0))
        return Lam(name, body)
    # a type variable: a matching variable in scope, else a literal
    assert isinstance(shape, tuple) and shape[0] == "var"
    key = shape[1]
    if key in env:
        return Var(key)
    return Int(0)


def gen_any(rng: random.Random, depth: int):
    """A random term of random shape; often ill-typed, sometimes not."""
    if depth <= 0:
        return rng.choice([Int(rng.randint(-5, 5)), Bool(rng.random() < 0.5), Var("x")])
    kind = rng.randrange(7)
    if kind == 0:
        return Lam("x", gen_any(rng, depth - 1))
    if kind == 1:
        return App(gen_any(rng, depth - 1), gen_any(rng, depth - 1))
    if kind == 2:
        return Let("x", gen_any(rng, depth - 1), gen_any(rng, depth - 1))
    if kind == 3:
        return If(
            gen_any(rng, depth - 1), gen_any(rng, depth - 1), gen_any(rng, depth - 1)
        )
    if kind == 4:
        return Add(gen_any(rng, depth - 1), gen_any(rng, depth - 1))
    if kind == 5:
        return Eq(gen_any(rng, depth - 1), gen_any(rng, depth - 1))
    return Int(rng.randint(-5, 5))


class TestProperties(unittest.TestCase):
    def test_generated_programs_type_as_designed(self):
        # generate from the typing rules and check inference agrees:
        # Int- and Bool-shaped roots must infer exactly that head; a
        # function-shaped term must infer a function type.
        rng = random.Random(7)
        checked = 0
        for _ in range(120):
            ty = rng.choice(
                ["Int", "Bool", ("fn", "Int", "Int"), ("fn", "Bool", "Int")]
            )
            expr = gen_typed(rng, ty, {}, 3)
            try:
                inferred = infer(expr)
            except InferError as exc:  # pragma: no cover - a real bug
                self.fail(f"well-typed term rejected: {expr!r}: {exc}")
            if ty == "Int":
                self.assertIsInstance(inferred, TInt, f"{expr!r} -> {show(inferred)}")
            elif ty == "Bool":
                self.assertEqual(show(inferred), "Bool", f"{expr!r} -> {show(inferred)}")
            else:
                self.assertIsInstance(inferred, TFun, f"{expr!r} -> {show(inferred)}")
            checked += 1
        self.assertEqual(checked, 120)

    def test_any_term_infers_or_fails_cleanly(self):
        # inference must never crash with anything but InferError, and if it
        # succeeds the result is a well-formed type
        rng = random.Random(11)
        ok = failed = 0
        for _ in range(200):
            expr = gen_any(rng, 3)
            try:
                t = infer(expr)
            except InferError:
                failed += 1
                continue
            self.assertIn(head_tag(t), ("Int", "Bool", "Fun"))
            ok += 1
        self.assertGreater(ok, 20)
        self.assertGreater(failed, 20)

    def test_progress_and_preservation(self):
        # for a term that type-checks, evaluation either returns a value
        # whose runtime tag agrees with the inferred head type, or runs out
        # of fuel (non-termination is possible through let-polymorphism).
        # It must never get stuck.
        rng = random.Random(13)
        evaluated = 0
        for _ in range(300):
            expr = gen_any(rng, 3)
            try:
                t = infer(expr)
            except InferError:
                continue
            try:
                v = evaluate(expr, fuel=150)
            except FuelExhausted:
                continue
            except Stuck as exc:  # pragma: no cover - a real bug
                self.fail(f"well-typed term got stuck: {expr!r}: {exc}")
            self.assertEqual(
                runtime_tag(v), head_tag(t), f"{expr!r} : {show(t)}"
            )
            evaluated += 1
        self.assertGreater(evaluated, 10)

    def test_deterministic(self):
        src = "(lambda (f g) (f (g 1)))"
        self.assertEqual(show(infer(parse(src))), show(infer(parse(src))))


if __name__ == "__main__":
    unittest.main()
