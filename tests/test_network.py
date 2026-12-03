import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from generate_registry import generate, indian_grouping  # noqa: E402
from network.clean import name_parts, normalise_name, parse_capital, parse_date  # noqa: E402
from network.graph import company_links, groups  # noqa: E402
from network.resolve import names_compatible, pairwise_scores, resolve  # noqa: E402


class CleaningTests(unittest.TestCase):
    def test_dates_in_all_filed_formats(self):
        for text in ["2001-12-14", "14/12/2001", "14-Dec-2001"]:
            self.assertEqual(parse_date(text), date(2001, 12, 14))
        self.assertIsNone(parse_date("  "))
        with self.assertRaises(ValueError):
            parse_date("Dec 14 2001")

    def test_capital_formats(self):
        self.assertEqual(parse_capital("1,00,000"), 100000)
        self.assertEqual(parse_capital("5477000.00"), 5477000)
        self.assertEqual(parse_capital("Rs 54.8 lakh"), 5480000)
        self.assertEqual(parse_capital("Rs 2 crore"), 20000000)

    def test_indian_grouping(self):
        self.assertEqual(indian_grouping(5477000), "54,77,000")
        self.assertEqual(indian_grouping(999), "999")

    def test_name_parts(self):
        self.assertEqual(name_parts("Mr. ARBEN K. LORVIN"), ("arben", ["k"], "lorvin"))
        self.assertEqual(name_parts("Lorvin, Arben Kel"), ("arben", ["kel"], "lorvin"))
        self.assertEqual(normalise_name("dr  arben k lorvin"), "Arben K Lorvin")


class MatchingTests(unittest.TestCase):
    def test_compatible_names(self):
        self.assertTrue(names_compatible("Arben Kel Lorvin", "A. K. LORVIN"))
        self.assertTrue(names_compatible("Arben Kel Lorvin", "Lorvin, Arben"))
        self.assertTrue(names_compatible("Arben Kel Lorvin", "Arben Kel Lorvan"))  # typo
        self.assertFalse(names_compatible("Arben Kel Lorvin", "Arben Kel Selmar"))
        self.assertFalse(names_compatible("Arben Kel Lorvin", "Torvin Kel Lorvin"))
        self.assertFalse(names_compatible("Arben Kel Lorvin", "Arben Mar Lorvin"))

    def test_resolve_links_missing_and_duplicate_ids(self):
        dob = date(1980, 1, 1)
        rows = [
            {"row_id": 1, "director_id": "D-1", "director_name": "Arben Kel Lorvin", "dob": dob},
            {"row_id": 2, "director_id": "", "director_name": "A. K. LORVIN", "dob": dob},
            {"row_id": 3, "director_id": "D-9", "director_name": "Lorvin, Arben", "dob": dob},
            {"row_id": 4, "director_id": "D-2", "director_name": "Selmar Ul Corvin", "dob": dob},
            {"row_id": 5, "director_id": "", "director_name": "Arben Kel Lorvin", "dob": date(1990, 1, 1)},
        ]
        people = resolve(rows)
        self.assertEqual(people[1], people[2])
        self.assertEqual(people[1], people[3])
        self.assertNotEqual(people[1], people[4])
        self.assertNotEqual(people[1], people[5])  # same name, different person

    def test_pairwise_scores(self):
        s = pairwise_scores({1: "a", 2: "a", 3: "b"}, {1: 1, 2: 1, 3: 1})
        self.assertEqual(s["precision"], 1.0)
        self.assertAlmostEqual(s["recall"], 1 / 3)


class GraphTests(unittest.TestCase):
    def test_links_and_groups(self):
        seats = [{"person_id": 1, "company_id": "A"}, {"person_id": 1, "company_id": "B"},
                 {"person_id": 2, "company_id": "B"}, {"person_id": 2, "company_id": "C"},
                 {"person_id": 3, "company_id": "D"}]
        self.assertEqual(company_links(seats), {("A", "B"): 1, ("B", "C"): 1})
        self.assertEqual([sorted(g) for g in groups(seats)], [["A", "B", "C"], ["D"]])


class EndToEndTests(unittest.TestCase):
    def test_resolution_quality_on_generated_registry(self):
        filings, truth = generate(800, seed=3)
        rows = [{"row_id": f["row_id"], "director_id": f["director_id"],
                 "director_name": f["director_name"], "dob": parse_date(f["date_of_birth"])}
                for f in filings]
        scores = pairwise_scores(resolve(rows), {t["row_id"]: t["true_person"] for t in truth})
        self.assertGreater(scores["precision"], 0.99)
        self.assertGreater(scores["recall"], 0.98)

    def test_command_line_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, out = os.path.join(tmp, "data"), os.path.join(tmp, "out")
            subprocess.run([sys.executable, "generate_registry.py", "--companies", "300", "--out", data],
                           cwd=ROOT, check=True, capture_output=True)
            result = subprocess.run([sys.executable, "run_pipeline.py", "--data", data, "--out", out],
                                    cwd=ROOT, check=True, capture_output=True, text=True)
            self.assertIn("ID + name/DOB matching", result.stdout)
            for name in ["people.csv", "company_links.csv", "investor_candidates.csv"]:
                self.assertTrue(os.path.exists(os.path.join(out, name)), name)


if __name__ == "__main__":
    unittest.main()
