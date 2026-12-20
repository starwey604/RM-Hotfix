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
