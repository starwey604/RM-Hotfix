"""Synthetic release and amendment cases. No production changes or generated assets."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from rm_hotfix.effects import review
from rm_hotfix.statistics import statistics
from rm_hotfix.updates import project


class StatisticsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        (self.data / "effects").mkdir()
        (self.data / "events/2027").mkdir(parents=True)
        target = {"book": "RMU", "md5": "a" * 32, "block": "S1"}
        self.blocks = {
            ("RMU", "a" * 32, "S1"): {
                "id": "S1",
                "text": "上限为 20 kg",
                "section": "s1",
            }
        }
        self.books = {
            "RMU": {
                "source": {"md5": "a" * 32},
                "sections": [{"id": "s1", "title": "1 示例", "parent": None}],
                "pages": [{"printed_page": 1, "blocks": list(self.blocks.values())}],
                "rules": {"S1": {}},
            }
        }
        unit = {
            "kind": "amendment",
            "id": "u1",
            "focus": "上限？",
            "answer": "上限为 20 kg，现已生效。",
            "targets": [target],
        }
        self.question = {
            "id": "2027-qa-1-rev1",
            "source": "qa-1",
            "season": 2027,
            "type": "qa.published",
            "published_at": "2026-12-20T16:30:00Z",
            "snapshot": {
                "number": 1,
                "competition": "RMUC",
                "created_on": "2026-12-20",
                "units": [unit, dict(unit, id="u2", kind="clarification")],
            },
        }
        self.manual = {
            "id": "2027-manual-RMU-rev2",
            "source": "manual-RMU",
            "season": 2027,
            "type": "manual.released",
            "published_at": "2026-12-21T00:00:00Z",
            "snapshot": {"book": "RMU", "md5": "a" * 32, "version": "V1.1.0"},
        }
        self.events = [self.question, self.manual]
        self.effect = {
            "effect_id": "2027-effect-001",
            "title": "重量上限调整",
            "competitions": ["RMUC"],
            "primary": target.copy(),
            "before": "上限为 18 kg",
            "after": "上限为 20 kg",
            "effective_on": "2026-12-20",
            "reviewed_on": "2026-12-22",
            "basis": "当日生效",
            "sources": [
                {"source": "2027-qa-1-rev1#u1", "quote": "现已生效"},
                {
                    "source": "2027-manual-RMU-rev2",
                    "block": "S1",
                    "quote": "上限为 20 kg",
                },
            ],
        }
        self.ledger = {
            "schema_version": 1,
            "season": 2027,
            "effects": [self.effect],
            "excluded": [],
        }

    def compile(self):
        (self.data / "effects/2027.json").write_text(json.dumps(self.ledger))
        items = []
        pages = {
            (code, block["id"]): page["printed_page"]
            for code, book in self.books.items()
            for page in book["pages"]
            for block in page["blocks"]
        }
        for e in self.events:
            (self.data / "events/2027" / (e["id"] + ".json")).write_text(json.dumps(e))
            items.append(project(e, None, self.books, pages) | {"current": True})
        return statistics(
            self.data,
            self.books,
            {"season": 2027, "items": items, "tracking_since": "2026-12-20T16:30:00Z"},
        )

    def check(self):
        return review(self.ledger, 2027, self.events, self.blocks)

    def test_many_sources_one_effect_and_one_question(self):
        result = self.compile()
        self.assertEqual(result, self.compile())
        self.assertEqual(result["tracking_since"], "2026-12-21")
        overall = result["views"]["all"]
        self.assertEqual(overall["totals"], {"question": 1, "manual": 1, "effect": 1})
        self.assertEqual(result["views"]["RMUL"]["totals"], {"manual": 1})
        self.assertEqual(result["views"]["RMU"]["totals"], overall["totals"])
        self.assertEqual(overall["rankings"]["question"][0]["ids"], ["qa-1"])
        self.assertEqual(overall["rankings"]["effect"][0]["ids"], ["2027-effect-001"])
        self.assertEqual(
            [w["day"] for w in overall["weeks"]], ["2026-12-14", "2026-12-21"]
        )
        self.assertEqual(len(result["rows"]["2027-effect-001"]["sources"]), 2)

    def test_two_independent_changes_and_undated(self):
        self.ledger["effects"].append(
            dict(
                self.effect,
                effect_id="2027-effect-002",
                title="取消限制",
                after=None,
                effective_on=None,
            )
        )
        view = self.compile()["views"]["all"]
        self.assertEqual(view["totals"]["effect"], 2)
        self.assertEqual(len(view["rankings"]["effect"][0]["ids"]), 2)
        self.assertNotIn("2027-effect-002", str(view["weeks"]))

    def test_unreviewed_and_excluded(self):
        self.ledger["effects"] = []
        self.assertEqual(len(self.check()[1]), 2)
        self.ledger["excluded"] = [{"source": self.manual["id"], "reason": "排版"}]
        self.assertEqual(self.check()[1], ["2027-qa-1-rev1#u1"])
        self.ledger["effects"] = [self.effect]
        with self.assertRaisesRegex(ValueError, "冲突"):
            self.check()

    def test_duplicate_id_and_same_change(self):
        for extra in [
            deepcopy(self.effect),
            dict(self.effect, effect_id="2027-effect-other", after="上限为20 kg"),
        ]:
            self.ledger["effects"] = [self.effect, extra]
            with self.assertRaisesRegex(ValueError, "重复"):
                self.check()

    def test_invalid_or_unconfirmed_evidence(self):
        for fields in [
            {"sources": [{"source": "2027-qa-1-rev1#u2", "quote": "现已生效"}]},
            {"sources": [{"source": "2027-qa-1-rev1#u1", "quote": "杜撰"}]},
            {"sources": [{"source": "2027-qa-1-rev1#u9", "quote": "现已生效"}]},
            {
                "sources": [
                    {"source": self.manual["id"], "block": "S1", "quote": "不存在"}
                ]
            },
            {"primary": dict(self.effect["primary"], md5="f" * 32)},
            {"after": self.effect["before"]},
            {"effective_on": "2026-12-23"},
            {"effective_on": "2026-02-30"},
            {"competitions": ["RMUL"], "sources": self.effect["sources"][:1]},
        ]:
            self.ledger["effects"] = [self.effect | fields]
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.check()
        self.ledger["effects"] = [dict(self.effect, sources=self.effect["sources"][:1])]
        self.question["snapshot"]["units"][0]["kind"] = "under_review"
        with self.assertRaisesRegex(ValueError, "正式修订"):
            self.check()

    def test_edit_is_not_a_second_question_or_a_second_effect(self):
        self.question["type"] = "qa.updated"
        result = self.compile()["views"]["all"]
        self.assertEqual(
            result["totals"], {"effect": 1, "manual": 1, "question": 1, "edit": 1}
        )
        self.assertIn(self.question["id"], result["weeks"][1]["ids"])
        self.assertEqual(len(result["rankings"]["question"][0]["ids"]), 1)

    def test_one_chapter_multiple_rules_distinct_question(self):
        target = dict(self.effect["primary"], block="S2")
        self.books["RMU"]["pages"][0]["blocks"].append(
            {"id": "S2", "text": "测试", "section": "s1"}
        )
        self.books["RMU"]["rules"]["S2"] = {}
        self.question["snapshot"]["units"][1]["targets"] = [target]
        view = self.compile()["views"]["all"]
        self.assertEqual(len(view["rankings"]["question"]), 2)
        self.assertEqual(view["rankings"]["chapters"][0]["ids"], ["qa-1"])

    def test_version_independent_and_supplemental_ranking(self):
        self.ledger["effects"] = []
        self.events = [self.question]
        self.books["RMU"]["rules"] = {}
        view = self.compile()["views"]["all"]
        self.assertNotIn("question", view["rankings"])
        self.assertEqual(view["rankings"]["question_other"][0]["name"], "1 示例")
        self.assertEqual(view["rankings"]["chapters"][0]["ids"], ["qa-1"])
