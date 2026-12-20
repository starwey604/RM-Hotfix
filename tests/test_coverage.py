import json
import tempfile
import unittest
from pathlib import Path

from rm_hotfix.coverage import coverage


class CoverageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        (self.data / "coverage").mkdir()
        self.index = {"season": 2027, "changes": [{"qa": {"number": 2}}]}
        self.record = {
            "fetched_at": "2026-12-19T18:00:00+00:00",
            "total": 4,
            "pending": [4],
            "skipped": [6],
            "unreviewed": [8],
            "partial": [2],
        }

    def project(self, **fields):
        (self.data / "coverage/2027.json").write_text(json.dumps(self.record | fields))
        return coverage(self.data, self.index)

    def test_counts_records_instead_of_last_number_and_includes_partial_once(self):
        result = self.project()
        self.assertEqual(result["total"], 4)
        self.assertEqual(result["last"], 8)
        self.assertEqual(result["published"], 1)
        self.assertEqual(result["day"], "2026-12-20")

    def test_duplicate_missing_and_misclassified_numbers(self):
        for invalid in (
            {"partial": [4]},
            {"skipped": [2]},
            {"skipped": [4]},
            {"unreviewed": [8, 8]},
            {"total": 5},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.project(**invalid)

    def test_snapshot_requires_same_numbers_even_if_counts_match(self):
        expected = self.project()
        path = self.data / "latest.json"

        def snapshot(numbers):
            path.write_text(
                json.dumps({"total": 4, "records": [{"number": n} for n in numbers]})
            )
            return coverage(self.data, self.index, path)

        self.assertEqual(snapshot([8, 6, 4, 2]), expected)
        with self.assertRaises(ValueError):
            snapshot([8, 5, 4, 2])
