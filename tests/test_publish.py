import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from rm_hotfix.layout import BASE
from rm_hotfix.publish import compile_data


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.path = self.data / "changes/2027/qa-808089643.json"
        self.path.parent.mkdir(parents=True)
        self.change = {
            "id": self.path.stem,
            "status": "published",
            "event": "RMUC",
            "qa": {
                "id": "808089643",
                "number": 1,
                "created_at": "2026-12-01",
                "question": "Q",
                "answer": "A",
            },
            "qa_sha256": hashlib.sha256(b"Q\nA").hexdigest(),
            "units": [
                {
                    "id": "u1",
                    "status": "published",
                    "kind": "clarification",
                    "focus": "测试",
                    "answer": "A",
                    "start": 0,
                    "evidence": "A",
                    "primary_target": {
                        "book": "RMUC",
                        "block": "R31",
                        "base_pdf_md5": BASE["RMUC"],
                        "target_sha256": hashlib.sha256(b"original").hexdigest(),
                    },
                    "related_targets": [],
                }
            ],
        }
        (self.data / "books").mkdir()
        # Keep this test independent of generated books and frontend files.
        for code, digest in BASE.items():
            book = {"code": code, "id": code, "source": {"md5": digest}, "pages": []}
            if code == "RMUC":
                book["pages"] = [{"blocks": [{"id": "R31", "text": "original"}]}]
            (self.data / "books" / f"{code}.json").write_text(json.dumps(book))

    def compile(self):
        self.path.write_text(json.dumps(self.change))
        return compile_data(self.data)[1]

    def test_published_change_and_source_check(self):
        index = self.compile()
        self.assertEqual(index["changes"], [self.change])
        snapshot = self.data / "latest.json"
        snapshot.write_text(json.dumps({"records": []}))
        with self.assertRaisesRegex(ValueError, "公示快照"):
            compile_data(self.data, snapshot)

    def test_withdrawn_target_can_be_retired(self):
        self.change["status"] = "withdrawn"
        self.assertEqual(self.compile()["changes"], [])

    def test_reviewed_excerpt_keeps_source_and_public_text_distinct(self):
        snapshot = self.data / "latest.json"
        qa = self.change["qa"]
        source = dict(qa, competition="超级对抗赛", question="https://example.org\nQ")
        snapshot.write_text(json.dumps({"records": [source]}))
        self.compile()
        with self.assertRaisesRegex(ValueError, "公示快照"):
            compile_data(self.data, snapshot)

        def original_hash():
            return hashlib.sha256((source["question"] + "\nA").encode()).hexdigest()

        qa["source_sha256"] = original_hash()
        self.compile()
        exported = compile_data(self.data, snapshot)[1]["changes"][0]["qa"]
        self.assertEqual(exported, qa)
        self.assertNotIn("example.org", json.dumps(exported))
        source["question"] = "https://example.org/edited\nQ"
        snapshot.write_text(json.dumps({"records": [source]}))
        with self.assertRaisesRegex(ValueError, "提问摘录"):
            compile_data(self.data, snapshot)

        for question in (
            "https://example.org\nQ!",
            "前提\nQ",
            "https://example.org\n前提Q",
        ):
            source["question"] = question
            snapshot.write_text(json.dumps({"records": [source]}))
            qa["source_sha256"] = original_hash()
            self.compile()
            with self.assertRaisesRegex(ValueError, "提问摘录"):
                compile_data(self.data, snapshot)

    def test_missing_block(self):
        self.change["units"][0]["primary_target"]["block"] = "R999"
        with self.assertRaisesRegex(ValueError, "目标缺失"):
            self.compile()

    def test_reject_mixed_competitions(self):
        self.change["status"] = "published"
        self.change["event"] = "RMUL"
        with self.assertRaisesRegex(ValueError, "赛项与手册"):
            self.compile()

    def test_reject_edited_evidence(self):
        self.change["qa"]["answer"] += "edited"
        with self.assertRaisesRegex(ValueError, "摘要"):
            self.compile()

    def test_reject_private_fields(self):
        self.change["qa"]["email"] = "not-for-publication"
        with self.assertRaisesRegex(ValueError, "Additional properties"):
            self.compile()

    def with_review(self):
        unit = self.change["units"][0]
        review = unit | {
            "id": "u2",
            "kind": "review",
            "evidence": "",
            "status": "draft",
            "primary_target": None,
            "related_targets": [],
        }
        self.change["units"].append(review)
        return unit, review

    def test_units_filter_before_export(self):
        unit, review = self.with_review()
        self.assertEqual(self.compile()["changes"][0]["units"], [unit])
        review["status"] = "published"
        with self.assertRaises(ValueError):
            self.compile()
        review["status"] = "draft"
        unit["status"] = "draft"
        self.assertEqual(self.compile()["changes"], [])
        unit["status"] = "published"
        self.change["status"] = "draft"
        self.assertEqual(self.compile()["changes"], [])

    def test_units_reject_invalid_location_and_duplicates(self):
        unit, _ = self.with_review()
        for field, value in (
            ("start", 1),
            ("evidence", "B"),
            ("answer", "Z"),
            ("id", "u2"),
        ):
            old = unit[field]
            unit[field] = value
            with self.assertRaises(ValueError):
                self.compile()
            unit[field] = old
        unit["primary_target"]["block"] = "R99"
        with self.assertRaisesRegex(ValueError, "目标缺失"):
            self.compile()
        unit["status"] = "withdrawn"
        self.assertEqual(self.compile()["changes"], [])

    def test_primary_required_for_publication(self):
        unit, review = self.with_review()
        index = self.compile()
        self.assertEqual(index["changes"][0]["units"], [unit])
        review["primary_target"] = unit["primary_target"]
        with self.assertRaises(ValueError):
            self.compile()
        review["primary_target"] = None
        unit["primary_target"] = None
        with self.assertRaises(ValueError):
            self.compile()

    def test_related_targets_validated(self):
        unit, review = self.with_review()
        primary = unit["primary_target"]
        for other, error in [
            (primary, "重复"),
            (primary | {"block": "R99"}, "目标缺失"),
            (primary | {"book": "RMUL"}, "赛项"),
        ]:
            unit["related_targets"] = [other]
            with self.assertRaisesRegex(ValueError, error):
                self.compile()
        unit["related_targets"] = []
        review["related_targets"] = [primary]
        with self.assertRaises(ValueError):
            self.compile()
