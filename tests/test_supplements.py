"""Offline checks for reading notes, independent of the deployed data set."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rm_hotfix.supplements import (
    compile_notes,
    digest,
    packets,
    prepare,
    validate,
    write,
)


class SupplementTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.published = self.root / "published"
        self.cache = self.root / "work"
        self.books = {
            "RMUC": {
                "source": {"md5": "a" * 32},
                "rules": {},
                "pages": [{"blocks": [{"id": "p28.b5", "text": "原文"}]}],
            }
        }
        unit = {
            "id": "u1",
            "kind": "clarification",
            "focus": "何时起飞？",
            "answer": "开始比赛后即可起飞",
            "primary_target": {"book": "RMUC", "block": "p28.b5"},
            "related_targets": [],
        }
        self.index = {
            "changes": [
                {
                    "schema_version": 3,
                    "id": "qa-42",
                    "event": "RMUC",
                    "qa_sha256": "b" * 64,
                    "qa": {"number": 142, "question": "问题"},
                    "units": [
                        unit,
                        unit
                        | {"id": "u2", "kind": "under_review", "answer": "后续更新"},
                    ],
                }
            ]
        }
        self.key, self.packet = next(packets(self.books, self.index))
        self.path = self.published / (self.key + ".json")
        self.note = {
            "tone": "condition",
            "text": "比赛开始后即可起飞。",
            "refs": ["142.u1"],
        }
        self.draft = {
            "fingerprint": digest(self.packet),
            "notes": [self.note],
            "omitted": [{"ref": "142.u2", "reason": "仅预告"}],
        }

    def compile(self):
        return compile_notes(self.books, self.index, self.published)

    def test_only_reviewed_text_reaches_reader(self):
        write(self.cache / self.path.name, self.draft)
        self.assertEqual(self.compile(), {})
        write(self.path, self.draft)
        self.assertEqual(self.compile(), {self.key: [self.note]})
        self.assertNotIn("仅预告", json.dumps(self.compile(), ensure_ascii=False))

    def test_reject_stale_or_retired_sources(self):
        write(self.path, self.draft)
        self.books["RMUC"]["pages"][0]["blocks"][0]["text"] = "新原文"
        with self.assertRaisesRegex(ValueError, "重新审阅"):
            self.compile()
        self.index["changes"].clear()
        with self.assertRaisesRegex(ValueError, "没有可用来源"):
            self.compile()

    def test_reject_preview_as_rule_and_invalid_coverage(self):
        for patch_data in [
            {
                "notes": [self.note | {"refs": ["142.u2"]}],
                "omitted": [{"ref": "142.u1", "reason": "略"}],
            },
            {"notes": [self.note | {"refs": ["143.u1"]}]},
            {"notes": [self.note, self.note]},
            {"notes": []},
            {"notes": [self.note | {"tone": "penalty"}]},
            {"notes": [self.note | {"text": " "}]},
            {"omitted": []},
        ]:
            with self.subTest(data=patch_data), self.assertRaises(ValueError):
                validate(self.packet, self.draft | patch_data)

    @patch("rm_hotfix.supplements.generate")
    def test_incremental_private_generation(self, generate):
        def run(live=False, refresh=False):
            return prepare(self.packet, self.cache, self.published, live, refresh)[0]

        self.assertEqual(run(), "pending")
        generate.assert_not_called()
        generate.return_value = self.draft, {"total_tokens": 25}
        self.assertEqual(run(True), "generated")
        self.assertEqual(run(True), "cached")
        self.assertFalse(self.path.exists())
        write(self.path, self.draft)
        self.assertEqual(run(True), "current")
        generate.assert_called_once()
        generate.return_value = self.draft | {"notes": []}, {}
        with self.assertRaises(ValueError):
            run(True, True)
        self.assertTrue((self.cache / "invalid" / self.path.name).exists())
        self.assertEqual(self.compile(), {self.key: [self.note]})
