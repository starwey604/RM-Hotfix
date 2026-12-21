"""Offline final-review, ledger, and retry checks. Never access GitHub."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rm_hotfix import agent, daily, delivery, final_review
from rm_hotfix.publish import DATA, ROOT, read


class FinalReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.books, cls.blocks = agent.load_books()
        cls.target = "RMUC:p29.b10"
        cls.source = dict(
            read(ROOT / "tests/fixtures/qa-760.json")["qa"],
            competition="超级对抗赛",
            question_files=[],
            answer_files=[],
            university="private-school",
            team="private-team",
            source="规则手册",
        )
        cls.library = Mock()
        cls.library.conflicts.return_value = []
        cls.data = {"candidates": [{"key": cls.target}], "attachments": []}
        cls.unit = {
            "start": 1,
            "end": len(agent.fragments(cls.source["answer"])),
            "focus": "自定义终端间可否使用交换机？",
            "targets": [cls.target],
            "kind": "clarification",
            "tone": "condition",
            "note": "自定义终端间可使用合规的交换机，与官方 RJ45 接口通信须满足通信协议。",
        }

    def decide(self, status="publish", row=None, units=None, data=None):
        if units is None:
            units = [self.unit] if status == "publish" else []
        decision = {
            "verdict": status,
            "title": "通信",
            "reason": "请核对适用条件。",
            "units": units,
        }
        return final_review.adjudicate(
            row or self.source,
            decision,
            data or self.data,
            self.library,
            self.books,
            self.blocks,
        )

    def test_grounded_verdict_only(self):
        result = self.decide()
        self.assertEqual(result["status"], "published")
        change = result["change"]
        self.assertEqual(change["units"][0]["answer"], self.source["answer"])
        self.assertEqual(change["units"][0]["status"], "published")
        self.assertNotIn("private-", json.dumps(change))
        for bad in [
            {"targets": ["RMUC:R1"]},
            {"start": 2},
            {"note": "a" * 131},
            {"kind": "review"},
            {"targets": []},
            {"focus": "咨询 test@example.org"},
        ]:
            with self.subTest(bad=bad):
                self.assertEqual(
                    self.decide(units=[self.unit | bad])["status"], "pending"
                )
        self.assertEqual(
            self.decide(data=self.data | {"attachments": [{"image": None}]})["status"],
            "pending",
        )
        self.assertEqual(
            self.decide(units=[self.unit | {"kind": "under_review"}])["notes"], {}
        )

    def test_publish_pending_privacy_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            for name in (
                "books",
                "changes",
                "coverage",
                "events",
                "supplements",
                "pending",
                "doubts",
                "effects",
                "conflicts",
                "diagrams",
            ):
                shutil.copytree(DATA / name, data / name)
            ledger = read(data / "coverage/2027.json")
            target = data / "supplements/2027/RMUC-p29.b10.json"
            previous = read(target)
            statuses = (
                "publish",
                "pending",
                "private",
                "doubtful",
                "skipped",
                "awaiting",
            )
            rows = [
                dict(self.source, id=str(900000000000 + n), number=900000 + n)
                for n in range(len(statuses))
            ]
            rows[2]["question"] = "不应出现 test@example.org"
            rows[3]["answer"] = ""
            results = [self.decide(s, r) for s, r in zip(statuses, rows, strict=True)]
            snapshot = {"fetched_at": "2027-01-02T00:00:00Z", "records": rows}
            files = delivery.apply_batch(data, snapshot, results)
            self.assertIn("data/events/2027/2027-qa-900000000000-rev1.json", files)
            self.assertEqual(
                read(data / "coverage/2027.json")["total"], ledger["total"] + len(rows)
            )
            self.assertNotIn(
                "test@example.org", (data / "pending/2027.json").read_text()
            )
            self.assertNotIn(
                "private-team", str([read(data.parent / f) for f in files])
            )
            self.assertIn(
                "900000.u1",
                [ref for note in read(target)["notes"] for ref in note["refs"]],
            )
            self.assertTrue(
                all(n["text"] in str(read(target)) for n in previous["notes"])
            )
            self.assertEqual(delivery.apply_batch(data, snapshot, results), [])
            with self.assertRaises(ValueError):
                delivery.apply_batch(data, snapshot, [self.decide("pending", rows[0])])

    def test_failure_does_not_advance_or_republish_old_edit(self):
        today = "2027-01-01"
        original = dict(self.source, id="12", number=12)
        new = self.source
        snapshot = {"records": [new, dict(original, answer="已编辑")]}
        prior = {
            "books": daily.BASE,
            "day": "2026-12-31",
            "seen": daily.fingerprints([original]),
        }
        state = Mock(generation=3)
        state.download_as_bytes.return_value = daily.encode(prior)
        bucket = Mock()
        bucket.get_blob.return_value = state
        with (
            patch.object(daily.fetch_qa, "fetch", return_value=snapshot),
            patch.object(daily.fetch_qa, "cache_images"),
            patch.object(daily, "draft", return_value={"items": []}),
            patch.object(daily, "finalize", return_value=[self.decide()]) as finalize,
            patch.object(
                delivery, "deliver", side_effect=RuntimeError("push rejected")
            ),
            self.assertRaisesRegex(RuntimeError, "push rejected"),
        ):
            daily.run(bucket, lambda _: b"dummy", Mock(), today)
        self.assertEqual(finalize.call_args.args[4], [new])
        state.upload_from_string.assert_not_called()

    def test_final_review_codex_process_has_no_git_or_deepseek_credentials(self):
        session = daily.encode(
            {
                "auth_mode": "chatgpt",
                "tokens": {"access_token": "a", "refresh_token": "r", "id_token": "i"},
            }
        )

        def invoke(args, *, cwd, env, input, **kwargs):
            self.assertEqual(set(env), {"PATH", "CODEX_HOME", "HOME"})
            self.assertEqual(args[args.index("--sandbox") + 1], "read-only")
            self.assertEqual(
                read(cwd / args[args.index("--output-schema") + 1]), final_review.SCHEMA
            )
            self.assertEqual(
                (cwd / args[args.index("--image") + 1]).read_bytes(), b"image"
            )
            self.assertNotIn(b"private-key", input)
            (cwd / "summary.txt").write_bytes(b"{}")
            return Mock(returncode=0, stderr=b"")

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                "os.environ",
                {"DEEPSEEK_API_KEY": "private-key", "GH_TOKEN": "private-key"},
            ),
            patch.object(daily.subprocess, "run", side_effect=invoke),
        ):
            self.assertEqual(
                daily.handoff(
                    {},
                    lambda: session,
                    Mock(),
                    Path(tmp),
                    final_review.PROMPT,
                    schema=final_review.SCHEMA,
                    images=[b"image"],
                ),
                b"{}",
            )
            self.assertEqual(list(Path(tmp).iterdir()), [])
