"""Tests for the Myers diff (experiment 008)."""

import random
import unittest

from diff import (
    apply_script,
    edit_distance_dp,
    lcs_length,
    main,
    myers,
    unified_diff,
)


class LcsTests(unittest.TestCase):
    def test_known_values(self):
        self.assertEqual(lcs_length([1, 2, 3], [1, 3]), 2)
        self.assertEqual(lcs_length("abc", "abc"), 3)
        self.assertEqual(lcs_length("abc", "xyz"), 0)
        self.assertEqual(lcs_length([], [1, 2]), 0)

    def test_distance_identity(self):
        a, b = [1, 2, 3, 4], [2, 4, 5]
        self.assertEqual(edit_distance_dp(a, b), len(a) + len(b) - 2 * lcs_length(a, b))


class MyersTests(unittest.TestCase):
    def check(self, a, b):
        script = myers(a, b)
        self.assertEqual(apply_script(a, script), b, (a, b))
        edits = sum(1 for op, _ in script if op != "equal")
        self.assertEqual(edits, edit_distance_dp(a, b), (a, b))
        return script

    def test_empty_cases(self):
        self.assertEqual(myers([], []), [])
        self.assertEqual(myers([1, 2], []), [("delete", 1), ("delete", 2)])
        self.assertEqual(myers([], [1, 2]), [("insert", 1), ("insert", 2)])

    def test_identical(self):
        self.assertEqual(myers("abc", "abc"), [("equal", "a"), ("equal", "b"), ("equal", "c")])

    def test_simple_replace(self):
        script = myers("abc", "axc")
        self.assertEqual("".join(apply_script("abc", script)), "axc")
        edits = [op for op, _ in script if op != "equal"]
        self.assertEqual(edits, ["delete", "insert"])

    def test_classic_example(self):
        a = list("ABCABBA")
        b = list("CBABAC")
        script = self.check(a, b)
        # Known shortest edit distance for this pair is 5.
        self.assertEqual(sum(1 for op, _ in script if op != "equal"), 5)

    def test_randomized_against_dp(self):
        rng = random.Random(42)
        for _ in range(300):
            a = [rng.choice("abc") for _ in range(rng.randint(0, 7))]
            b = [rng.choice("abc") for _ in range(rng.randint(0, 7))]
            with self.subTest(a=a, b=b):
                self.check(a, b)


class UnifiedDiffTests(unittest.TestCase):
    def test_small_replacement(self):
        a = ["1", "2", "3", "4", "5"]
        b = ["1", "2", "X", "4", "5"]
        expected = "\n".join([
            "--- a",
            "+++ b",
            "@@ -1,5 +1,5 @@",
            " 1",
            " 2",
            "-3",
            "+X",
            " 4",
            " 5",
        ])
        self.assertEqual(unified_diff(a, b), expected)

    def test_identical_is_empty(self):
        self.assertEqual(unified_diff(["a", "b"], ["a", "b"]), "")

    def test_insertion_at_start(self):
        out = unified_diff(["b"], ["a", "b"])
        self.assertIn("+a", out)
        self.assertIn("@@ -1,1 +1,2 @@", out)

    def test_two_changes_make_two_hunks(self):
        a = [f"line {i}" for i in range(20)]
        b = list(a)
        b[1] = "changed early"
        b[18] = "changed late"
        out = unified_diff(a, b, context=3)
        self.assertEqual(sum(1 for line in out.splitlines() if line.startswith("@@")), 2)

    def test_nearby_changes_share_one_hunk(self):
        a = [f"line {i}" for i in range(20)]
        b = list(a)
        b[5] = "x"
        b[8] = "y"
        out = unified_diff(a, b, context=3)
        self.assertEqual(sum(1 for line in out.splitlines() if line.startswith("@@")), 1)

    def test_context_zero(self):
        out = unified_diff(["1", "2", "3"], ["1", "X", "3"], context=0)
        self.assertIn("@@ -2,1 +2,1 @@", out)
        self.assertNotIn(" 1", out)

    def test_hunk_header_lengths(self):
        a = ["a", "b", "c"]
        b = ["a", "b", "c", "d"]
        # With context, the hunk starts at line 1 and covers everything.
        self.assertIn("@@ -1,3 +1,4 @@", unified_diff(a, b))
        # Without context, an insertion has an empty old side: the header
        # names the line BEFORE the hunk, per the unified-diff convention.
        self.assertIn("@@ -3,0 +4,1 @@", unified_diff(a, b, context=0))


class CliTests(unittest.TestCase):
    def test_demo_reports_difference(self):
        self.assertEqual(main([]), 1)  # demo inputs differ

    def test_empty_diff_reports_zero(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            p1, p2 = os.path.join(d, "x.txt"), os.path.join(d, "y.txt")
            for p in (p1, p2):
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write("same\n")
            self.assertEqual(main([p1, p2]), 0)


if __name__ == "__main__":
    unittest.main()
