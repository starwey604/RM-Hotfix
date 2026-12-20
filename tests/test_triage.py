"""Review priority, evidence and paid-request boundaries. No network required."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rm_hotfix import agent, review, triage
from rm_hotfix.evaluate_triage import score


class TriageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (agent.DATA / "books/RMUP.json").exists():
            from rm_hotfix.build import main

            main()
        cls.books, cls.blocks = agent.load_books()

    def setUp(self):
        qa = agent.read(agent.ROOT / "tests/fixtures/qa-v1.json")["qa"]
        self.record = dict(
            qa,
            question="终端能否通信？",
            answer="可以，但有限制。",
            question_files=[],
            answer_files=[],
            competition="超级对抗赛",
            source="规则手册",
        )
        self.lib = agent.RankedLibrary(self.books, [self.record])
        self.opts = self.lib.shortlist(self.record, "RMUC", limit=18)
        self.case = {
            "number": 760,
            "qa_sha256": agent.change_header(self.record, 3)["qa_sha256"],
            "units": [
                {
                    "start": 1,
                    "end": 2,
                    "kind": "clarification",
                    "accepted_primaries": [self.opts[0]["key"]],
                }
            ],
        }

    def response(self, rows):
        return {
            "model": agent.MODEL,
            "usage": {"total_tokens": 100},
            "choices": [
                {"finish_reason": "stop", "message": {"content": json.dumps(rows)}}
            ],
        }

    @staticmethod
    def row(primary=1, start=1, end=2, kind="clarification"):
        return {
            "focus": "终端能否通信？",
            "start": start,
            "end": end,
            "kind": kind,
            "primary_target": primary,
            "related_targets": [],
        }

    def report(self, *rows, links=False):
        with patch.object(
            agent, "complete", return_value=self.response({"units": rows})
        ):
            return agent.simple_qa(
                self.record,
                self.opts,
                self.lib,
                self.books,
                self.blocks,
                {"options": self.opts, "history": []},
                index_prompt=triage.LINK_PROMPT if links else None,
            )

    @patch.object(agent, "complete")
    def test_visual_sources_crops_and_checkpoint(self, complete):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("optional image dependency")
        from rm_hotfix import vision

        complete.side_effect = [
            self.response(
                {
                    "units": [self.row()],
                    "visual": "附图",
                    "regions": [
                        {"image": 2, "box": [50, 50, 500, 500]},
                        {"image": 1, "box": [0, 0, 1000, 1000]},
                    ],
                }
            ),
            self.response({"observations": "端子 1"}),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            row = self.record | {
                "question_files": [{"path": "/missing.mp4"}],
                "answer_files": [{"path": "/a.jpg"}],
            }
            f = d / vision.filename("/a.jpg")
            Image.new("RGB", (80, 50), "red").save(f)

            def run():
                return review.review_one(
                    row, self.lib, self.books, self.blocks, d, image_dir=d
                )

            packet = run()
            self.assertEqual(packet["priority"], "focus")
            self.assertEqual(packet["crop"]["observations"], "端子 1")
            self.assertEqual(packet["usage"]["total_tokens"], 200)
            self.assertEqual(packet["files"][1]["side"], "answer")
            self.assertNotIn("data:image", json.dumps(packet))
            content = complete.call_args_list[0].args[0]["messages"][1]["content"]
            self.assertIn("官方答复附件", content[-2]["text"])
            self.assertEqual(content[-1]["type"], "image_url")
            run()
            self.assertEqual(complete.call_count, 2)
            Image.new("RGB", (80, 50), "blue").save(f)
            with self.assertRaises(ValueError):
                run()
            f.write_bytes(b"invalid")
            self.assertIsNone(run()["change"])
            self.assertEqual(complete.call_count, 2)

    def test_same_evidence_different_segmentation(self):
        first = self.report(self.row(end=1), self.row(start=2))
        second = self.report(self.row(), links=True)
        self.assertFalse(triage.needs_vote(first, second))
        result = triage.prioritize(first, second)
        self.assertEqual(result["priority"], "quick")
        self.assertEqual(result["usage"]["total_tokens"], 200)
        self.assertEqual(score(self.case, first)["strict"], 0)
        self.assertEqual(score(self.case, first)["supported"], 1)
        self.assertEqual(score(self.case, result)["strict"], 1)
        self.assertEqual(result["change"]["status"], "draft")

    def test_overlap_duplicate_and_wrong_offsets(self):
        first = self.report(self.row())
        second = self.report(self.row(), self.row(2) | {"focus": "另一问"}, links=True)
        self.assertFalse(second.get("invalid"))
        self.assertEqual(score(self.case, second)["supported"], 0)
        self.assertEqual(triage.prioritize(first, second, first)["priority"], "focus")
        second["change"]["units"][0]["start"] = 1
        with self.assertRaises(ValueError):
            triage.coverage(second)

    def test_disagreement_cannot_silently_pass(self):
        first = self.report(self.row())
        second = self.report(self.row(2), links=True)
        with self.assertRaises(ValueError):
            triage.prioritize(first, second)
        third = self.report(self.row(3))
        self.assertEqual(triage.prioritize(first, second, third)["priority"], "focus")
        result = triage.prioritize(first, second, second)
        self.assertEqual(result["usage"]["total_tokens"], 300)
        self.assertEqual(result["strategy"], "links")
        second["change"]["qa"]["answer"] = "不同材料"
        with self.assertRaises(ValueError):
            triage.prioritize(first, second, third)

    def test_invalid_or_review_stays_visible(self):
        first = self.report(self.row())
        bad = self.report(self.row(500), links=True)
        self.assertTrue(bad["invalid"])
        self.assertEqual(triage.prioritize(first, bad)["priority"], "focus")
        review1 = self.report(self.row(None, kind="review"))
        self.assertEqual(triage.prioritize(review1, review1)["priority"], "focus")

    @patch.object(agent, "complete")
    def test_batch_checkpoint_and_untrusted_text(self, complete):
        options = triage.context_options(self.record, self.lib, self.opts)
        idx = [d["key"] for d in options].index(self.opts[0]["key"]) + 1
        complete.side_effect = [
            self.response({"units": [self.row()]}),
            self.response(
                {"focus": "未附拆分", "kind": "clarification", "primary_target": idx}
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)

            def run(r):
                return review.review_one(r, self.lib, self.books, self.blocks, path)

            item = run(self.record)
            self.assertEqual(run(self.record), item)
            self.assertEqual(complete.call_count, 2)
            self.assertNotIn(
                "proposal", complete.call_args.args[0]["messages"][1]["content"]
            )
            self.assertEqual(
                item["change"]["units"][0]["answer"], self.record["answer"]
            )
            with self.assertRaises(ValueError):
                run(self.record | {"answer": "已修改"})
            other = run(
                self.record | {"number": 2, "question_files": [{"name": "test"}]}
            )
            self.assertIsNone(other["change"])
            other["qa"]["question"] = (
                "![图](https://example.org)\n# 伪标题\n<img src=x>"
            )
            notes = path / "decisions.md"
            notes.write_text("保留人工意见")
            summary = review.write_queue(path, [item, other])
            report = (path / "review.md").read_text()
            self.assertEqual(notes.read_text(), "保留人工意见")
            self.assertLess(report.index("## #2 "), report.index("## #760 "))
            self.assertIn("本题没有草稿", report)
            self.assertIn("终端能否通信？", report)
            self.assertIn("可以，但有限制。", report)
            self.assertIn("主位置", report)
            self.assertIn("印刷第", report)
            self.assertNotIn("![图]", report)
            self.assertNotIn("\n# 伪标题", report)
            self.assertNotIn("<img", report)
            self.assertEqual(summary["items"][0]["number"], 2)
            self.assertEqual(summary["usage"]["total_tokens"], 200)
            self.assertEqual(complete.call_count, 2)

    @patch.object(agent, "complete")
    def test_explicit_answer_single_request(self, complete):
        record = self.record | {"answer": "请参考S22。"}
        options = self.lib.shortlist(record, "RMUC", limit=18)
        idx = [d["key"] for d in options].index("RMU:S22") + 1
        complete.return_value = self.response({"units": [self.row(idx, end=1)]})
        with tempfile.TemporaryDirectory() as tmp:
            item = review.review_one(
                record, self.lib, self.books, self.blocks, Path(tmp)
            )
            self.assertEqual(item["priority"], "quick")
            self.assertEqual(complete.call_count, 1)

    def test_uncorroborated_equipment_and_mixed_answers(self):
        first = self.report(self.row())
        first["units"][0]["unit"]["focus"] = "如何安装超级电容？"
        first["options"][0] = dict(
            first["options"][0], section="比赛", text="人员有序退场"
        )
        item = triage.prioritize(first, first)
        self.assertEqual(item["priority"], "focus")
        self.assertTrue(any("设备" in s for s in item["reasons"]))
        self.record["answer"] = "允许，但请补充说明。"
        first = self.report(self.row())
        self.assertEqual(triage.prioritize(first, first)["priority"], "focus")

    def test_alternatives_stay_out_of_draft(self):
        first = self.report(self.row() | {"related_targets": [2]})
        second = self.report(self.row(), links=True)
        result = review.packet(first, second)
        self.assertEqual(result["change"]["units"][0]["related_targets"], [])
        self.assertEqual(len(result["judgments"]["simple"][0]["targets"]), 2)
        self.assertEqual(len(first["change"]["units"][0]["related_targets"]), 1)

    @patch.object(agent, "complete")
    def test_third_call_is_blind_and_metered(self, complete):
        first = self.report(self.row())
        second = self.report(self.row(2), links=True)
        chosen = triage.vote_options(first, second)
        idx = [d["key"] for d in chosen].index(self.opts[0]["key"]) + 1
        complete.return_value = self.response({"units": [self.row(idx)]})
        third = triage.vote(
            self.record, first, second, self.lib, self.books, self.blocks
        )
        body = complete.call_args.args[0]
        message = json.loads(body["messages"][1]["content"])
        self.assertEqual(
            set(message), {"event", "source", "question", "answer", "candidates"}
        )
        self.assertEqual(body["reasoning_effort"], "high")
        self.assertEqual(
            review.packet(first, second, third)["usage"]["total_tokens"], 300
        )

    def test_quote_on_one_part_does_not_clear_the_others(self):
        first = self.report(self.row(end=1), self.row(primary=2, start=2))
        a = "这是一段直接引用第一个候选位置的说明"
        b = "另一段明确引用的完整原文出现在未选中的位置"
        first["change"]["qa"]["question"] = a + "。" + b
        first["options"][0]["text"] = a
        first["options"][2]["text"] = b
        item = triage.prioritize(first, first)
        self.assertEqual(item["priority"], "focus")
        self.assertTrue(any("未覆盖部分长引文" in reason for reason in item["reasons"]))
