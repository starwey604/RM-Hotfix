import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rm_hotfix import fetch_qa as qa


def row(number, signature="one"):
    return {
        "applyBaseInfo": {"applyTime": "2026-12-01", "lastUpdateTime": "2026-12-01"},
        "applyId": str(number),
        "applyNum": number,
        "answers": [
            {"queId": 479990955, "values": [{"value": "问题"}]},
            {"queId": 479990959, "values": [{"value": "回复"}]},
            {
                "queId": 479990956,
                "values": [
                    {
                        "value": f"https://qingflow.com/a.png?signature={signature}",
                        "otherInfo": "图",
                    }
                ],
            },
        ],
    }


class TestQA(unittest.TestCase):
    def test_signature_and_blank_answer(self):
        self.assertEqual(qa.normalize(row(1)), qa.normalize(row(1, "new")))
        blank = row(1)
        blank["answers"][1]["values"] = []
        self.assertEqual(qa.normalize(blank)["answer"], "")

    def test_snapshot_schema(self):
        from jsonschema import Draft202012Validator

        schema = Path(__file__).resolve().parents[1] / "schemas/qa-v1.schema.json"
        validator = Draft202012Validator(json.loads(schema.read_bytes()))
        snapshot = {
            "title": "示例",
            "url": qa.SOURCE,
            "total": 1,
            "fetched_at": "2026-12-01T00:00:00+00:00",
            "records": [qa.normalize(row(1))],
        }
        validator.validate(snapshot)
        snapshot["records"][0]["question_files"][0]["path"] += "?signature=test"
        self.assertFalse(validator.is_valid(snapshot))

    def test_bad_pages(self):
        fields = [0, qa.PINNED, *qa.TEXT_FIELDS.values(), *qa.ATTACHMENTS.values()]
        config = {"queBaseInfos": [{"queId": k, "beingVisible": True} for k in fields]}
        for total, rows in [(0, []), (2, [row(1)]), (2, [row(1), row(1)])]:
            responses = [
                {"wsId": 1, "qfVersion": "test"},
                config,
                {"pageNum": 1, "total": total, "list": rows},
            ]
            with (
                self.subTest(total=total, rows=len(rows)),
                patch.object(qa, "request", side_effect=responses),
                self.assertRaises(ValueError),
            ):
                qa.fetch()

    def test_archive_when_answer_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            snapshot = {
                "url": qa.SOURCE,
                "title": "测试",
                "total": 1,
                "records": [qa.normalize(row(1))],
                "fetched_at": "2026-12-01T00:00:00+00:00",
            }
            qa.save(snapshot, directory)
            snapshot["fetched_at"] = "2026-12-02T00:00:00+00:00"
            qa.save(snapshot, directory)
            self.assertFalse((directory / "history").exists())
            snapshot["records"][0]["answer"] = "新回复"
            qa.save(snapshot, directory)
            (old,) = (directory / "history").glob("*.json")
            self.assertEqual(
                json.loads(old.read_bytes())["records"][0]["answer"], "回复"
            )
            self.assertEqual(
                json.loads((directory / "latest.json").read_bytes()), snapshot
            )


if __name__ == "__main__":
    unittest.main()
