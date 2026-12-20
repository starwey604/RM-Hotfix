"""Offline scoring checks for the simple-mode regression set."""

import unittest

from rm_hotfix.evaluate import by_span, match, score_case


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.gold = {
            "start": 1,
            "end": 2,
            "kind": "clarification",
            "accepted_primaries": ["RMU:A", "RMU:B"],
        }
        self.pred = {
            "kind": "clarification",
            "primary_target": {"book": "RMU", "block": "B"},
            "related_targets": [],
            "answer": "可以，但有限制。",
        }
        self.case = {"number": 3, "qa_sha256": "test", "units": [self.gold]}
        self.report = {
            "number": 3,
            "strategy": "simple",
            "usage": {"total_tokens": 100},
            "units": [{"unit": {"start": 1, "end": 2}}],
            "change": {
                "qa_sha256": "test",
                "qa": {"number": 3, "answer": self.pred["answer"]},
                "units": [self.pred],
            },
        }

    def test_equivalent_primary_counts_only_once(self):
        counts = score_case(self.case, self.report)
        self.assertEqual(counts["original"], 0)
        self.assertEqual(counts["accepted"], 1)
        self.assertEqual(counts["accepted_whole"], 1)
        self.assertEqual(counts["total_tokens"], 100)
        self.assertFalse(match(self.gold, self.pred | {"kind": "under_review"}))

    def test_related_cannot_replace_primary(self):
        self.pred["related_targets"].append(self.pred["primary_target"])
        self.pred["primary_target"] = {"book": "RMU", "block": "C"}
        self.assertFalse(match(self.gold, self.pred))

    def test_unlinked_cases_still_require_kind(self):
        gold = {"kind": "skip", "accepted_primaries": []}
        self.assertTrue(match(gold, {"kind": "skip", "primary_target": None}))
        self.assertFalse(match(gold, {"kind": "review", "primary_target": None}))
        self.assertFalse(match(gold, self.pred | {"kind": "skip"}))

    def test_split_cannot_match_one_reference_twice(self):
        self.report["units"] = [{"unit": {"start": i, "end": i}} for i in (1, 2)]
        self.report["change"]["units"] = [
            self.pred | {"answer": s} for s in ("可以，", "但有限制。")
        ]
        counts = score_case(self.case, self.report)
        self.assertEqual(counts["predicted"], 2)
        self.assertEqual(counts["accepted"], 0)
        with self.assertRaises(ValueError):
            by_span([self.gold, self.gold], 2)

    def test_stale_or_invalid_results(self):
        with self.assertRaises(ValueError):
            score_case(self.case | {"qa_sha256": "other"}, self.report)
        counts = score_case(self.case, self.report | {"invalid": "invalid response"})
        self.assertEqual(counts["accepted"], 0)
