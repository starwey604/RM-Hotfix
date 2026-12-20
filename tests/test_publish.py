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
            "schema_version": 1,
            "status": "published",
            "kind": "clarification",
            "event": "RMUC",
            "qa": {
                "id": "808089643",
                "number": 1,
                "created_at": "2026-12-01",
                "question": "Q",
                "answer": "A",
            },
            "qa_sha256": hashlib.sha256(b"Q\nA").hexdigest(),
            "targets": [
                {
                    "book": "RMUC",
                    "block": "R31",
                    "base_pdf_md5": BASE["RMUC"],
                    "target_sha256": hashlib.sha256(b"original").hexdigest(),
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

    def test_missing_block(self):
        self.change["targets"][0]["block"] = "R999"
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

    def v2(self):
        self.change["schema_version"] = 2
        unit = {
            "id": "u1",
            "kind": self.change.pop("kind"),
            "focus": "测试",
            "answer": "A",
            "start": 0,
            "evidence": "A",
            "status": "published",
            "targets": self.change.pop("targets"),
        }
        review = unit | {
            "id": "u2",
            "kind": "review",
            "targets": [],
            "evidence": "",
            "status": "draft",
        }
        self.change["units"] = [unit, review]
        return unit, review

    def test_units_filter_before_export(self):
        unit, review = self.v2()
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
        unit, _ = self.v2()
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
        unit["targets"][0]["block"] = "R99"
        with self.assertRaisesRegex(ValueError, "目标缺失"):
            self.compile()
        unit["status"] = "withdrawn"
        self.assertEqual(self.compile()["changes"], [])

    def v3(self):
        unit, review = self.v2()
        self.change["schema_version"] = 3
        for item in (unit, review):
            targets = item.pop("targets")
            item.update(
                primary_target=targets[0] if targets else None, related_targets=[]
            )
        return unit, review

    def test_v3_primary_required_for_publication(self):
        unit, review = self.v3()
        index = self.compile()
        self.assertEqual(index["schema_version"], 3)
        self.assertEqual(index["changes"][0]["units"], [unit])
        review["primary_target"] = unit["primary_target"]
        with self.assertRaises(ValueError):
            self.compile()
        review["primary_target"] = None
        unit["primary_target"] = None
        with self.assertRaises(ValueError):
            self.compile()

    def test_v3_related_targets_validated(self):
        unit, review = self.v3()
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
