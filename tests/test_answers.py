import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from rm_hotfix.answers import diagrams, doubts, image_entry, pending_reviews


class AnswerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.empty = {
            "number": 1,
            "id": "11",
            "question": "可以吗",
            "answer": "",
            "created_at": "2026-12-01",
            "reason": "empty",
            "competition": "RMUC",
            "book": None,
        }
        self.partial = {
            "number": 2,
            "id": "22",
            "reason": "partial",
            "excerpt": "请补充",
        }
        self.source = self.data / "qa.json"
        self.source.write_text(
            json.dumps(
                {
                    "records": [
                        self.empty
                        | {
                            "competition": "超级对抗赛",
                            "question_files": [{"path": "test.png"}],
                        }
                    ]
                }
            )
        )
        self.index = {
            "season": 2027,
            "coverage": {"doubtful": [1]},
            "changes": [
                {
                    "event": "RMUC",
                    "qa": {
                        "number": 2,
                        "id": "22",
                        "answer": "允许。请补充附图",
                        "question": "问题",
                    },
                    "units": [{"id": "u1", "primary_target": {"book": "RMU"}}],
                }
            ],
        }
        self.save("doubts", [self.empty, self.partial])

    def save(self, name, rows):
        (self.data / name).mkdir(exist_ok=True)
        (self.data / name / "2027.json").write_text(json.dumps(rows))

    def test_pending_requires_only_reviewed_fields_and_same_snapshot(self):
        source = self.empty | {
            "competition": "超级对抗赛",
            "answer": "有条件允许",
            "question": "完整原问",
        }
        self.source.write_text(json.dumps({"records": [source]}))
        item = {
            **self.empty,
            "question": "原问",
            "answer": source["answer"],
            "excerpt": True,
            "topic": "术语",
            "title": "核对原问",
            "need": "请确认术语定义",
            "qa_sha256": hashlib.sha256("完整原问\n有条件允许".encode()).hexdigest(),
        }
        item.pop("reason")
        self.index["coverage"] = {"pending": [1]}
        self.save("pending", [item])
        self.assertEqual(pending_reviews(self.data, self.index, self.source), [item])
        for edit in [
            {"id": "12"},
            {"question": "改写"},
            {"answer": "允许"},
            {"excerpt": False},
            {"qa_sha256": "0" * 64},
            {"team": "无关资料"},
            {"number": 2},
            {"need": ""},
        ]:
            self.save("pending", [item | edit])
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                pending_reviews(self.data, self.index, self.source)
        self.save("pending", [])
        with self.assertRaises(ValueError):
            pending_reviews(self.data, self.index)

    def test_whole_doubt_and_mixed_reference(self):
        items = doubts(self.data, self.index, self.source)
        self.assertEqual([i["book"] for i in items], [None, "RMU"])
        for rows in [
            [self.empty | {"reason": "unclear"}],
            [self.partial],
            [self.empty, self.partial | {"excerpt": "不存在"}],
            [self.empty | {"question": "已改"}],
        ]:
            self.save("doubts", rows)
            with self.assertRaises(ValueError):
                doubts(self.data, self.index, self.source)

    def test_excerpt_diagram_uses_full_record_digest(self):
        qa = self.index["changes"][0]["qa"]
        source = dict(
            qa,
            question="https://example.org\n问题",
            question_files=[{"path": "test.png"}],
        )
        self.source.write_text(json.dumps({"records": [source]}))
        img = image_entry([source], 2, "question", 1, "示意图", ["u1"])
        self.save("diagrams", [img])
        qa["source_sha256"] = img["qa_sha256"]
        self.assertIn("2-question-1", diagrams(self.data, self.index, [], self.source))
        del qa["source_sha256"]
        with self.assertRaisesRegex(ValueError, "附图所引答疑"):
            diagrams(self.data, self.index, [], self.source)

    def test_image_uses_position_role_and_source(self):
        def digest(x):
            return hashlib.sha256(x.encode()).hexdigest()

        img = {
            "number": 1,
            "position": 1,
            "side": "question",
            "units": [],
            "page": 1,
            "caption": "示意图",
            "path_sha256": digest("test.png"),
            "qa_sha256": digest("可以吗\n"),
        }
        rows = json.loads(self.source.read_bytes())["records"]
        self.assertEqual(image_entry(rows, 1, "question", 1, "示意图", []), img)
        self.save("diagrams", [img])
        self.assertIn(
            "1-question-1", diagrams(self.data, self.index, [self.empty], self.source)
        )
        for edit in [
            {"path_sha256": digest("other.png")},
            {"qa_sha256": digest("修改")},
            {"position": 2},
            {"page": 2},
            {"units": ["u1"]},
            {"url": "secret"},
        ]:
            self.save("diagrams", [img | edit])
            with self.assertRaises(ValueError):
                diagrams(self.data, self.index, [self.empty], self.source)
