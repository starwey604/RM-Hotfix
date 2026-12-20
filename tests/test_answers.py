import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from rm_hotfix.answers import diagrams, doubts, image_entry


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
