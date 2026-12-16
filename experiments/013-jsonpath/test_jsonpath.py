"""Tests for the JSONPath query engine (experiment 013)."""

import unittest

from jsonpath import DEMO, PathError, evaluate, parse, query_one


DATA = {
    "store": {
        "book": [
            {"title": "A", "price": 8, "tags": ["x"]},
            {"title": "B", "price": 12},
            {"title": "C", "price": 5, "tags": ["x", "y"]},
        ],
        "bicycle": {"price": 19},
    },
    "items": [1, 2, 3, 4, 5],
}


class ParserTests(unittest.TestCase):
    def test_basic_path(self):
        self.assertEqual(parse("$.a.b"), [("key", "a"), ("key", "b")])

    def test_index_and_negative(self):
        self.assertEqual(parse("$[0]"), [("index", 0)])
        self.assertEqual(parse("$[-1]"), [("index", -1)])

    def test_quoted_member(self):
        self.assertEqual(parse("$['a b']"), [("key", "a b")])

    def test_wildcards(self):
        self.assertEqual(parse("$.*"), [("wildcard",)])
        self.assertEqual(parse("$[*]"), [("wildcard",)])

    def test_descent(self):
        self.assertEqual(parse("$..price"), [("descend", "price")])

    def test_slice(self):
        self.assertEqual(parse("$[1:3]"), [("slice", 1, 3)])
        self.assertEqual(parse("$[:2]"), [("slice", 0, 2)])
        self.assertEqual(parse("$[1:]"), [("slice", 1, None)])
        self.assertEqual(parse("$[:]"), [("slice", 0, None)])

    def test_index_then_slice_is_not_confused(self):
        # A ':' later in the query must not turn an earlier [0] into a slice.
        self.assertEqual(parse("$.a[0][1:2]"), [("key", "a"), ("index", 0), ("slice", 1, 2)])

    def test_filter_precedence(self):
        steps = parse("$.a[?(@.x == 1 || @.y == 2 && @.z == 3)]")
        kind, expr = steps[1]
        self.assertEqual(kind, "filter")
        self.assertEqual(expr[0], "or")  # && binds tighter than ||

    def test_errors(self):
        for bad in ["a.b", "$.", "$..", "$['a", "$[?(]", "$[x]", "$[", "$.a?", "$[1:2:3]", "$[1:x]"]:
            with self.assertRaises(PathError, msg=bad):
                parse(bad)


class TokenizerTests(unittest.TestCase):
    def test_float_literal_stays_one_token(self):
        steps = parse("$.a[?(@.x < 3.5)]")
        kind, expr = steps[1]
        self.assertEqual(kind, "filter")
        # cmp: (<, path, 3.5)
        self.assertEqual(expr[3], ("lit", 3.5))

    def test_numeric_key_still_a_key(self):
        self.assertEqual(parse("$.2fa"), [("key", "2fa")])


class EvaluatorTests(unittest.TestCase):
    def test_member_chain(self):
        self.assertEqual(evaluate(DATA, "$.store.bicycle.price"), [19])

    def test_index(self):
        self.assertEqual(evaluate(DATA, "$.store.book[0].title"), ["A"])
        self.assertEqual(evaluate(DATA, "$.store.book[-1].title"), ["C"])

    def test_out_of_range(self):
        self.assertEqual(evaluate(DATA, "$.store.book[99]"), [])

    def test_wildcard(self):
        self.assertEqual(evaluate(DATA, "$.items[*]"), [1, 2, 3, 4, 5])
        self.assertEqual(evaluate(DATA, "$.store.*"), [DATA["store"]["book"], DATA["store"]["bicycle"]])

    def test_slice(self):
        self.assertEqual(evaluate(DATA, "$.items[1:4]"), [2, 3, 4])
        self.assertEqual(evaluate(DATA, "$.items[:2]"), [1, 2])
        self.assertEqual(evaluate(DATA, "$.items[3:]"), [4, 5])
        self.assertEqual(evaluate(DATA, "$.items[:]"), [1, 2, 3, 4, 5])

    def test_root_query(self):
        self.assertEqual(evaluate(DATA, "$"), [DATA])

    def test_quoted_key_with_dot(self):
        data = {"a.b": 1, "a": {"b": 2}}
        self.assertEqual(evaluate(data, "$['a.b']"), [1])
        self.assertEqual(evaluate(data, "$.a.b"), [2])

    def test_index_then_slice(self):
        self.assertEqual(evaluate(DATA, "$.store.book[0].tags[:1]"), ["x"])

    def test_filter_compares_values_not_truthiness(self):
        # A truthiness bug would make '== 2' match every non-empty item.
        self.assertEqual(evaluate(DATA, "$.items[?(@ == 2)]"), [2])
        self.assertEqual(evaluate(DATA, "$.items[?(@ != 2)]"), [1, 3, 4, 5])
        self.assertEqual(evaluate(DATA, "$.items[?(@ >= 0)]"), [1, 2, 3, 4, 5])

    def test_recursive_descent(self):
        self.assertEqual(evaluate(DATA, "$..price"), [8, 12, 5, 19])
        self.assertEqual(evaluate(DEMO, "$..price"), [8, 12, 5, 19])

    def test_descent_then_index(self):
        self.assertEqual(evaluate(DATA, "$..book[1].title"), ["B"])

    def test_filter_numeric(self):
        self.assertEqual(evaluate(DATA, "$.store.book[?(@.price < 10)].title"), ["A", "C"])

    def test_filter_comparison_operators(self):
        self.assertEqual(evaluate(DATA, "$.store.book[?(@.price >= 12)].title"), ["B"])
        self.assertEqual(evaluate(DATA, "$.store.book[?(@.title == 'A')].price"), [8])

    def test_filter_existence(self):
        # tags exists only on A and C.
        self.assertEqual(evaluate(DATA, "$.store.book[?(@.tags)].title"), ["A", "C"])

    def test_filter_negation(self):
        self.assertEqual(evaluate(DATA, "$.store.book[?(!@.tags)].title"), ["B"])

    def test_filter_and_or(self):
        self.assertEqual(evaluate(DATA, "$.store.book[?(@.price < 10 && @.tags)].title"), ["A", "C"])
        self.assertEqual(evaluate(DATA, "$.store.book[?(@.price < 6 || @.price > 10)].title"), ["B", "C"])

    def test_missing_key_never_crashes(self):
        self.assertEqual(evaluate(DATA, "$.store.book[?(@.nonexistent == 1)]"), [])

    def test_incomparable_types_are_skipped(self):
        self.assertEqual(evaluate(DATA, "$.items[?(@ > 3)]"), [4, 5])
        self.assertEqual(evaluate(DATA, "$.store[?(@ > 3)]"), [])  # dicts: no match, no error

    def test_query_one(self):
        self.assertEqual(query_one(DATA, "$.items[0]"), 1)
        self.assertIsNone(query_one(DATA, "$.items[99]"))
        self.assertEqual(query_one(DATA, "$.items[99]", default="x"), "x")


class CompositionTests(unittest.TestCase):
    def test_index_after_filter_is_per_node(self):
        # The filter yields book dicts; [0] then applies to each dict (not to the
        # result list), and an index selector on an object matches nothing.
        self.assertEqual(evaluate(DATA, "$..book[?(@.price < 10)][0].title"), [])
        self.assertEqual(evaluate(DATA, "$..book[?(@.price < 10)].title"), ["A", "C"])

    def test_descend_then_index(self):
        # Every 'tags' list found by descent, then its first element.
        self.assertEqual(evaluate(DATA, "$..tags[0]"), ["x", "x"])

    def test_filter_then_member(self):
        self.assertEqual(evaluate(DATA, "$.store.book[?(@.price < 10)].price"), [8, 5])

    def test_preparsed_steps(self):
        self.assertEqual(evaluate(DATA, parse("$.items[0]")), [1])


if __name__ == "__main__":
    unittest.main()
