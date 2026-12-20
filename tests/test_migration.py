"""Offline checks of version alignment, review gates and the pinned 2026 sample."""

import unittest
from collections import Counter
from copy import deepcopy

from jsonschema import Draft202012Validator

from rm_hotfix.compare import compare, fragments
from rm_hotfix.fetch_manuals import select
from rm_hotfix.fetch_qa import normalize
from rm_hotfix.history import prepare
from rm_hotfix.migrate import digest, drafts, plan, target, validate_report
from rm_hotfix.parse_books import load
from rm_hotfix.pdf_assets import ROOT
from rm_hotfix.versions import editions
from tests.test_fetch_manuals import attachment
from tests.test_fetch_qa import row


def book(letter, items, code="RMUC"):
    blocks = [
        {"id": key, "type": "rule", "rule": key, "text": text, "sha256": digest(text)}
        for key, text in items
    ]
    return {
        "code": code,
        "season": 2027,
        "sections": [],
        "source": {"md5": letter * 32},
        "pages": [{"pdf_page": 1, "blocks": blocks}],
    }


class TestMigration(unittest.TestCase):
    def setUp(self):
        old = book("a", [("R1", "禁止脱离比赛场地。")])
        self.old = {"RMUC": old}
        self.new = {
            "RMUC": book("b", [("R1", "不能触碰对方。"), ("R2", "禁止脱离比赛场地。")])
        }
        answer = "禁止离场。赛后例外。"
        self.change = {
            "schema_version": 3,
            "id": "qa-101",
            "status": "published",
            "event": "RMUC",
            "qa": {
                "id": "101",
                "number": 9,
                "created_at": "2026-01-01",
                "question": "何时？",
                "answer": answer,
            },
            "qa_sha256": digest("何时？\n" + answer),
            "units": [
                {
                    "id": "u1",
                    "status": "published",
                    "answer": answer,
                    "focus": "离场",
                    "start": 0,
                    "evidence": "禁止离场",
                    "kind": "clarification",
                    "primary_target": target(old, "R1"),
                    "related_targets": [],
                }
            ],
        }

    def test_same_number_does_not_win_over_text(self):
        report = plan(self.old, self.new, [self.change])
        r = report["units"][0]
        self.assertEqual(r["state"], "unresolved")
        self.assertEqual(r["new"][0]["block"], "R2")
        self.assertFalse(list(drafts(report, [self.change])))
        r.update(
            state="partial",
            coverage="new",
            remaining="赛后例外。",
            reviewed_on="2026-12-20",
        )
        reviewed = plan(self.old, self.new, [self.change], report)
        (draft,) = drafts(reviewed, [self.change])
        Draft202012Validator(load(ROOT / "schemas/change-v3.schema.json")).validate(
            draft
        )
        (u,) = draft["units"]
        self.assertEqual(
            (draft["status"], u["status"], u["start"], u["answer"]),
            ("draft", "draft", 5, "赛后例外。"),
        )
        self.assertEqual(u["primary_target"], target(self.new["RMUC"], "R2"))
        self.assertEqual(self.change["units"][0]["start"], 0)

    def test_ambiguous_and_missing_secondary(self):
        self.new["RMUC"] = book(
            "b", [("R1", "禁止脱离比赛场地。"), ("R2", "禁止脱离比赛场地。")]
        )
        self.assertEqual(plan(self.old, self.new, [self.change])["units"][0]["new"], [])
        self.old["RMU"] = self.new["RMU"] = book("c", [("S1", "电源")], "RMU")
        u = self.change["units"][0]
        u["related_targets"] = [u["primary_target"]]
        u["primary_target"] = target(self.old["RMU"], "S1")
        r = plan(self.old, self.new, [self.change])["units"][0]
        self.assertEqual((r["new"], r["state"]), ([], "unresolved"))

    def test_old_subject_and_quote_must_match(self):
        report = plan(self.old, self.new, [self.change])
        for update in [
            {"quote": "不存在"},
            {"answer": "其他原文"},
            {"state": "partial", "remaining": "虚构", "reviewed_on": "2026-12-20"},
            {"state": "supplemental"},
            {"focus": "过时的解释"},
            {"kind": "amendment"},
        ]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                stale = deepcopy(report)
                stale["units"][0].update(update)
                plan(self.old, self.new, [self.change], stale)
        report["units"] *= 2
        with self.assertRaisesRegex(ValueError, "重复"):
            validate_report(report, self.old, self.new)
        self.change["units"][0]["primary_target"]["target_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "正文"):
            plan(self.old, self.new, [self.change])

    def test_unchanged_and_withdrawn(self):
        unchanged = plan(self.old, self.old, [self.change])
        self.assertEqual(unchanged["units"][0]["state"], "supplemental")
        self.change["status"] = "withdrawn"
        self.assertEqual(plan(self.old, self.new, [self.change])["units"], [])

    def test_penalty_change_in_group_and_diff_roundtrip(self):
        a, b = self.old["RMUC"], self.new["RMUC"]
        for obj, key, text in [(a, "R1", "扣 3 分"), (b, "R2", "扣 5 分")]:
            obj["pages"].append(
                {
                    "pdf_page": 2,
                    "blocks": [
                        {"id": "p2.b1", "rule": key, "type": "penalty", "text": text}
                    ],
                }
            )
        r = compare(a, b)[0]
        self.assertEqual(r["state"], "edited")
        self.assertEqual(r["new"]["pages"], [1, 2])
        for runs, side in zip(
            fragments(r["old"]["text"], r["new"]["text"]), ["old", "new"], strict=True
        ):
            self.assertEqual("".join(v for v, _ in runs), r[side]["text"])
            self.assertTrue(any(mark for _, mark in runs))

    def test_historical_collection(self):
        files = [attachment("1.0.0"), attachment("1.1.0")]
        self.assertEqual(
            select(files, "RMUC", 2027, "rules", version_filter="V1.0.0")["version"],
            "V1.0.0",
        )
        with self.assertRaises(ValueError):
            select(files, "RMUC", 2027, "rules", version_filter="V1.2.0")
        raw = row(5)
        for item, field in zip(
            raw["answers"], [399539852, 399539856, 399539853], strict=True
        ):
            item["queId"] = field
        normalized = normalize(raw, 2026)
        self.assertEqual(
            (normalized["question"], normalized["answer"]), ("问题", "回复")
        )
        self.assertEqual(normalized["question_files"][0]["path"], "/a.png")
        self.assertEqual(normalize(raw)["answer"], "")

    def test_580_hypothetical_edition(self):
        # This is a synthetic update. Never write a new book, event or change to data/.
        change = load(ROOT / "data/changes/2027/qa-804149208.json")
        active = ROOT / "data/books/RMUC.json"
        if not active.exists():
            from rm_hotfix.build import main

            main()
        original = load(active)
        old = {"RMUC": original}
        candidate = deepcopy(original)
        candidate["source"]["md5"] = "e" * 32
        candidate["version"] = "V1.1.0"
        block = next(
            b for page in candidate["pages"] for b in page["blocks"] if b["id"] == "R31"
        )
        block["text"] += "（测试条文）自带设备限电脑，禁止拔除或自带耳机。"
        block["sha256"] = digest(block["text"])
        new = {"RMUC": candidate}
        report = plan(old, new, [change])
        self.assertEqual([r["state"] for r in report["units"]], ["unresolved"] * 5)
        for r, state in zip(
            report["units"],
            ["incorporated", "incorporated", "partial", "supplemental", "unresolved"],
            strict=True,
        ):
            r.update(
                state=state,
                reviewed_on="2026-12-20",
                reason="测试用假设判定，适用范围按单元核对",
            )
            if state in ("incorporated", "partial"):
                r["coverage"] = "new"
            if state == "partial":
                r["remaining"] = "不限制搭建服务器"
        checked = plan(old, new, [change], reviewed=report)
        (draft,) = drafts(checked, [change])
        self.assertEqual([u["id"] for u in draft["units"]], ["u3", "u4"])
        self.assertEqual(draft["units"][0]["answer"], "不限制搭建服务器")
        self.assertEqual(draft["qa"], change["qa"])
        self.assertEqual(len(change["units"]), 5)

    def test_pinned_sample(self):
        manifest = ROOT / "data/manuals/2026/history.json"
        try:
            old, new = editions(manifest)
        except (FileNotFoundError, ValueError):
            prepare(manifest, render=False)
            old, new = editions(manifest)
        report = load(ROOT / "data/migrations/2026/review.json")
        self.assertEqual(
            validate_report(report, old, new),
            {
                "incorporated": 6,
                "partial": 1,
                "supplemental": 4,
                "superseded": 1,
                "unresolved": 2,
            },
        )
        self.assertEqual(len({r["qa_id"] for r in report["units"]}), 12)
        self.assertEqual(
            sum(len(b["pages"]) for books in [old, new] for b in books.values()), 827
        )
        rows = [
            r
            for c in old
            for r in compare(old[c], new[c])
            if (r["old"] or r["new"])["kind"] == "rule"
        ]
        self.assertEqual(
            Counter(r["state"] for r in rows),
            {
                "edited": 27,
                "moved": 227,
                "same": 32,
                "inspect": 1,
                "old_only": 7,
                "new_only": 14,
            },
        )
        self.assertIsNone(
            next(r for r in rows if r["old"] and r["old"]["id"] == "S141")["new"]
        )
