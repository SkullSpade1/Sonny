"""Tests for the spreadsheet engine (experiment 026).

The engine's promise is incremental correctness -- after an edit, only the
affected cells change, and they change to exactly what a full evaluation
would produce. The random-edit test checks the second half of that promise
against a from-scratch sheet; the targeted tests check the first half and
the error handling.
"""

import random
import unittest

from sheet import ParseError, Sheet, column_index, column_name, expand_range


class BasicTests(unittest.TestCase):
    def test_literal(self):
        sheet = Sheet()
        sheet.set_cell("A1", "42")
        self.assertEqual(sheet.get("A1"), 42)

    def test_reference_to_literal(self):
        sheet = Sheet()
        sheet.set_cell("A1", "2")
        sheet.set_cell("B1", "=A1+1")
        self.assertEqual(sheet.get("B1"), 3)

    def test_chain(self):
        sheet = Sheet()
        sheet.set_cell("A1", "1")
        sheet.set_cell("B1", "=A1+1")
        sheet.set_cell("C1", "=B1*2")
        self.assertEqual(sheet.get("C1"), 4)

    def test_precedence(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=1+2*3")
        sheet.set_cell("A2", "=(1+2)*3")
        self.assertEqual(sheet.get("A1"), 7)
        self.assertEqual(sheet.get("A2"), 9)

    def test_division_is_float(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=1/4")
        self.assertEqual(sheet.get("A1"), 0.25)

    def test_empty_cell_is_zero(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=B1+1")
        self.assertEqual(sheet.get("A1"), 1)

    def test_lowercase_names_normalized(self):
        sheet = Sheet()
        sheet.set_cell("a1", "5")
        self.assertEqual(sheet.get("A1"), 5)

    def test_column_names_roundtrip(self):
        for index, name in [(0, "A"), (25, "Z"), (26, "AA"), (27, "AB"), (701, "ZZ")]:
            self.assertEqual(column_name(index), name)
            self.assertEqual(column_index(name), index)


class RangeTests(unittest.TestCase):
    def test_expand(self):
        # Row-major, as spreadsheets read ranges: row 1 first.
        self.assertEqual(expand_range("A1", "B2"), ["A1", "B1", "A2", "B2"])
        self.assertEqual(expand_range("B2", "A1"), expand_range("A1", "B2"))

    def test_sum_range(self):
        sheet = Sheet()
        for cell, value in [("A1", "1"), ("A2", "2"), ("B1", "3"), ("B2", "4")]:
            sheet.set_cell(cell, value)
        sheet.set_cell("C1", "=SUM(A1:B2)")
        self.assertEqual(sheet.get("C1"), 10)

    def test_sum_list(self):
        sheet = Sheet()
        sheet.set_cell("A1", "2")
        sheet.set_cell("B1", "3")
        sheet.set_cell("C1", "=SUM(A1, B1, 5)")
        self.assertEqual(sheet.get("C1"), 10)


class ErrorTests(unittest.TestCase):
    def test_parse_error(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=")
        self.assertEqual(sheet.get("A1"), "#PARSE!")

    def test_division_by_zero(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=1/0")
        self.assertEqual(sheet.get("A1"), "#DIV/0!")

    def test_errors_propagate(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=1/0")
        sheet.set_cell("B1", "=A1+1")
        self.assertEqual(sheet.get("B1"), "#DIV/0!")

    def test_self_cycle(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=A1+1")
        self.assertEqual(sheet.get("A1"), "#CYCLE!")

    def test_mutual_cycle(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=B1+1")
        sheet.set_cell("B1", "=A1+1")
        self.assertEqual(sheet.get("A1"), "#CYCLE!")
        self.assertEqual(sheet.get("B1"), "#CYCLE!")

    def test_downstream_of_cycle_is_cycle(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=B1+1")
        sheet.set_cell("B1", "=A1+1")
        sheet.set_cell("C1", "=A1+1")
        self.assertEqual(sheet.get("C1"), "#CYCLE!")

    def test_breaking_a_cycle_restores_values(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=B1+1")
        sheet.set_cell("B1", "=A1+1")
        sheet.set_cell("A1", "5")
        self.assertEqual(sheet.get("A1"), 5)
        self.assertEqual(sheet.get("B1"), 6)

    def test_bad_cell_name(self):
        with self.assertRaises(ParseError):
            Sheet().set_cell("1A", "5")


class IncrementalTests(unittest.TestCase):
    def test_edit_updates_transitive_dependents(self):
        sheet = Sheet()
        sheet.set_cell("A1", "1")
        sheet.set_cell("B1", "=A1+1")
        sheet.set_cell("C1", "=B1+1")
        sheet.set_cell("A1", "10")
        self.assertEqual((sheet.get("B1"), sheet.get("C1")), (11, 12))

    def test_editing_unrelated_cell_changes_nothing(self):
        sheet = Sheet()
        sheet.set_cell("A1", "1")
        sheet.set_cell("B1", "=A1+1")
        before = sheet.snapshot()
        sheet.set_cell("Z9", "99")
        after = sheet.snapshot()
        self.assertEqual({k: v for k, v in after.items() if k != "Z9"},
                         {k: v for k, v in before.items()})

    def test_deletion_makes_dependents_see_zero(self):
        sheet = Sheet()
        sheet.set_cell("A1", "5")
        sheet.set_cell("B1", "=A1+1")
        sheet.set_cell("A1", "")
        self.assertEqual(sheet.get("B1"), 1)

    def test_deep_chain(self):
        sheet = Sheet()
        sheet.set_cell("A1", "0")
        for row in range(2, 52):
            sheet.set_cell(f"A{row}", f"=A{row - 1}+1")
        self.assertEqual(sheet.get("A51"), 50)
        sheet.set_cell("A1", "100")
        self.assertEqual(sheet.get("A51"), 150)

    def test_incremental_equals_full_after_random_edits(self):
        cells = [f"{c}{r}" for c in "ABC" for r in (1, 2, 3)]
        for seed in range(5):
            rng = random.Random(seed)
            sheet = Sheet()
            formulas = {}
            for step in range(150):
                cell = rng.choice(cells)
                roll = rng.random()
                if roll < 0.15:
                    formula = ""
                elif roll < 0.45:
                    formula = str(rng.randint(0, 9))
                else:
                    a, b = rng.choice(cells), rng.choice(cells)
                    op = rng.choice(["+", "-", "*", "/"])
                    formula = f"={a}{op}{b}"
                    if rng.random() < 0.2:
                        formula = f"=SUM({a}:{b})"
                    elif rng.random() < 0.1:
                        formula = "="  # parse error
                sheet.set_cell(cell, formula)
                formulas[cell] = formula
                if step % 10 == 0:
                    fresh = Sheet()
                    for c, f in formulas.items():
                        fresh.set_cell(c, f)
                    fresh.evaluate_all()
                    self.assertEqual(sheet.snapshot(), fresh.snapshot(),
                                     f"seed {seed} diverged at step {step}")


if __name__ == "__main__":
    unittest.main()
