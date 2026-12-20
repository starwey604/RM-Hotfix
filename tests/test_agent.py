"""Offline tests only. Never read a real API key or call DeepSeek."""

import io
import json
import traceback
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request

from rm_hotfix import agent
from rm_hotfix.layout import allowed_books
from rm_hotfix.retrieval import Library


class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (agent.DATA / "books/RMUP.json").exists():
            from rm_hotfix.build import main

            main()
        cls.books, cls.blocks = agent.load_books()

    def setUp(self):
        fixture = agent.read(agent.ROOT / "tests/fixtures/qa-760.json")
        self.target = fixture["target"]
        self.record = dict(
            fixture["qa"],
            competition="超级对抗赛 University Championship",
            source="规则手册 Rules Manual",
            team="not-for-model",
            question_files=[],
            answer_files=[],
        )

    def test_payload_keeps_private_fields_out(self):
        body = agent.payload(self.record, [])
        data = json.loads(body["messages"][1]["content"])
        self.assertEqual(
            set(data), {"event", "source", "question", "answer", "candidates"}
        )
        self.assertNotIn("not-for-model", json.dumps(body))
        self.assertEqual(body["thinking"]["type"], "disabled")

    @patch.object(agent, "api_key", return_value="test-token")
    @patch.object(agent, "urlopen")
    def test_request_bytes_and_timeouts(self, open_url, _key):
        for thinking, timeout in [("enabled", 180), ("disabled", 60)]:
            body = {"thinking": {"type": thinking}, "question": "通信协议"}
            response = io.BytesIO(b'{"ok":true}')
            response.status = 200
            open_url.return_value = response
            self.assertEqual(agent.complete(body), {"ok": True})
            self.assertTrue(response.closed)
            (req,) = open_url.call_args.args
            self.assertIsInstance(req, Request)
            self.assertEqual(req.full_url, "https://api.deepseek.com/chat/completions")
            self.assertEqual(req.get_method(), "POST")
            self.assertEqual(req.data, json.dumps(body, ensure_ascii=False).encode())
            self.assertEqual(req.get_header("Content-type"), "application/json")
            self.assertEqual(req.get_header("Authorization"), "Bearer test-token")
            self.assertEqual(open_url.call_args.kwargs, {"timeout": timeout})
        self.assertEqual(open_url.call_count, 2)

    @patch.object(agent, "api_key", return_value="test-token")
    @patch.object(agent, "urlopen")
    def test_transport_errors_are_redacted_and_not_retried(self, open_url, _key):
        secret = "Authorization: Bearer test-token"
        stream = io.BytesIO(secret.encode())
        for error, expected in [
            (
                HTTPError("https://api.deepseek.com", 429, secret, {}, stream),
                "HTTP 429",
            ),
            (URLError(secret), "网络请求失败"),
        ]:
            open_url.reset_mock()
            open_url.side_effect = error
            with self.assertRaisesRegex(agent.APIError, expected) as caught:
                agent.complete({})
            open_url.assert_called_once()
            message = "".join(traceback.format_exception(caught.exception))
            self.assertNotIn("test-token", message)
            self.assertNotIn("Authorization", message)
        self.assertTrue(stream.closed)

    @patch.object(agent, "api_key", return_value="test-token")
    @patch("urllib.request.HTTPSHandler.https_open")
    def test_authenticated_request_never_follows_redirects(self, send, _key):
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code):
                response = io.BytesIO()
                response.code = code
                response.msg = "Redirect"
                response.info = lambda: {"location": "https://example.org/other"}
                send.reset_mock()
                send.side_effect = [response, AssertionError("redirect followed")]
                with self.assertRaisesRegex(agent.APIError, f"HTTP {code}"):
                    agent.complete({})
                send.assert_called_once()
                self.assertTrue(response.closed)

    @patch.object(agent, "api_key", return_value="test-token")
    @patch.object(agent, "urlopen")
    def test_non_200_status_is_an_api_error(self, open_url, _key):
        response = io.BytesIO(b"{}")
        response.status = 204
        open_url.return_value = response
        with self.assertRaisesRegex(agent.APIError, "HTTP 204"):
            agent.complete({})
        self.assertTrue(response.closed)
        self.assertEqual(open_url.call_args.kwargs, {"timeout": 60})

    def library(self):
        return Library(
            self.books,
            [
                dict(
                    self.record,
                    number=n,
                    question_files=[],
                    answer_files=[{"name": "private"}],
                )
                for n in [20, 760, 761]
            ],
        )

    def test_manual_access_and_qa_history(self):
        library = self.library()
        self.assertEqual(library.search({"RMUC", "RMU"}, "R31")[0]["key"], "RMUC:R31")
        self.assertEqual(library.search({"RMUC", "RMU"}, "R31", "RMUL"), [])
        self.assertEqual(library.section({"RMUC", "RMU"}, "RMUL:R31"), [])
        self.assertIn(
            "RMUC:p29.b10",
            [item["key"] for item in library.section({"RMUC"}, "RMUC:p29.b10")],
        )
        old, current, future = library.history(760, [20, 760, 761])
        self.assertTrue(old["has_attachments"])
        self.assertNotIn("team", old)
        self.assertNotIn("answer_files", old)
        self.assertIn("error", current)
        self.assertIn("error", future)

    @staticmethod
    def response(message, finish="stop"):
        return {
            "model": agent.MODEL,
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 10,
                "total_tokens": 110,
            },
            "choices": [{"message": message, "finish_reason": finish}],
        }

    def test_grouped_shortlist(self):
        library = self.library()
        self.assertEqual(library.anchor("RMU:p77.b7"), "RMU:S145")
        self.assertEqual(library.anchor("RMU:p28.b1"), "RMU:p28.b1")
        options = library.shortlist(
            self.record
            | {"question": "S145 电气隔离，任意两两短接，重装机器人需正常工作。"},
            "RMUL",
        )
        self.assertEqual(options[0]["key"], "RMU:S145")
        self.assertIn("RMU:p77.b7", options[0]["details"])
        self.assertFalse(any(d["key"].startswith("RMUC:") for d in options))
        self.assertIn("RMUC:p40.b1", library.docs)

    def test_answer_conflicts(self):
        library = self.library()
        self.assertTrue(
            library.conflicts(
                {"answer": "参照S37条例，不得设计或使用尖锐结构"}, "RMUC", ["RMU:S37"]
            )
        )
        self.assertFalse(
            library.conflicts(
                {"answer": "参照S34条例，不得设计或使用尖锐结构"}, "RMUC", ["RMU:S34"]
            )
        )
        self.assertTrue(library.conflicts({"answer": "参照R999"}, "RMUC", ["RMUC:R31"]))
        self.assertFalse(
            library.conflicts({"answer": "参照S68"}, "RMUC", ["RMU:p28.b1"])
        )

    def test_plan_evidence_coverage_and_invented_labels(self):
        record = {"question": "S22？", "answer": "第一句。\n第二句，第三句。"}
        self.assertEqual("".join(agent.fragments(record["answer"])), record["answer"])
        spec = {"focus": "S22 适用吗？", "start": 1, "end": 2}
        with self.assertRaisesRegex(ValueError, "覆盖"):
            agent.resolve(record, {"units": [spec]})
        with self.assertRaisesRegex(ValueError, "条号"):
            agent.resolve(
                record, {"units": [spec | {"end": 3, "focus": "R99 是否适用？"}]}
            )
        with self.assertRaisesRegex(ValueError, "越界"):
            agent.resolve(record, {"units": [spec | {"end": 4}]})
        units = agent.resolve(record, {"units": [spec, spec | {"start": 2, "end": 3}]})
        self.assertEqual(units[1]["answer"], "第二句，第三句。")

    @patch("rm_hotfix.embeddings.VectorIndex")
    def test_hybrid_filters_event_collapses_children_and_prioritizes_label(self, index):
        index.return_value.search.return_value = (
            {"RMUL:R31": 1.0, "RMU:p77.b7": 0.95, "RMU:S145": 0.91},
            22,
        )
        trace = {}
        library = agent.RankedLibrary(self.books, [], hybrid=True)
        docs = library.shortlist(
            self.record | {"question": "R31 是什么？", "answer": "请按规定执行。"},
            "RMUC",
            trace=trace,
        )
        self.assertEqual(trace["embedding_tokens"], 22)
        self.assertEqual(trace["vector"], ["RMU:S145"])
        self.assertEqual(docs[0]["key"], "RMUC:R31")
        self.assertIn("RMU:S145", [d["key"] for d in docs])
        self.assertFalse(any(d["key"].startswith("RMUL:") for d in docs))
        self.assertEqual(len({d["key"] for d in docs}), 12)

    def test_affinity_penalizes_conflicts_without_excluding_general_rules(self):
        from rm_hotfix.retrieval import affinity, facets, normalize

        query = facets(normalize("无人机装甲板检录"))
        self.assertGreater(affinity(query, facets("空中机器人装甲模块检录")), 0)
        self.assertEqual(affinity(query, facets("通用规定")), 0)
        for term in ["哨兵", "定位模块", "技术评审"]:
            self.assertLess(affinity(query, facets(term)), 0)

    @patch("rm_hotfix.embeddings.urlopen")
    def test_missing_or_corrupt_model_never_downloaded_implicitly(self, download):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from rm_hotfix.embeddings import model_files

        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, "校验失败"):
                model_files(root)
            (root / "model.onnx").write_bytes(b"incomplete")
            with self.assertRaisesRegex(ValueError, "校验失败"):
                model_files(root)
        download.assert_not_called()

    def test_unit_target_order_is_preserved(self):
        decision = {
            "kind": "clarification",
            "targets": ["RMUC:p29.b10", "RMUC:R31", "RMU:S22"],
            "evidence": self.record["answer"],
            "note": "解释通信条件",
        }
        entry = {
            "unit": {"focus": "通信", "answer": self.record["answer"]},
            "decision": decision,
        }
        draft = agent.unit_change(self.record, [entry], self.books, self.blocks)
        unit = draft["units"][0]
        self.assertEqual(unit["primary_target"]["block"], "p29.b10")
        self.assertEqual([t["block"] for t in unit["related_targets"]], ["R31", "S22"])

    @patch.object(agent, "complete")
    def test_simple_protocol_single_call_and_candidate_bounds(self, complete):
        library = self.library()
        for event in ("RMUL", "RMUC"):
            allowed = allowed_books(event)
            self.assertIn("RMUP", allowed)
            results = library.search(allowed, "KeyboardMouseControl", book="RMUP")
            self.assertIn("RMUP:p47.b17", [d["key"] for d in results])
        record = dict(
            self.record,
            question="KeyboardMouseControl 的频率限制是什么？",
            answer="最高 75Hz。",
        )
        options = [library.docs["RMUP:p47.b17"]]
        item = {
            "focus": "发布频率？",
            "start": 1,
            "end": 1,
            "kind": "clarification",
            "primary_target": 1,
            "related_targets": [],
        }

        def run(primary):
            complete.return_value = self.response(
                {"content": json.dumps({"units": [item | {"primary_target": primary}]})}
            )
            return agent.simple_qa(record, options, library, self.books, self.blocks)

        report = run(1)
        self.assertEqual(complete.call_count, 1)
        self.assertEqual(complete.call_args.args[0]["thinking"]["type"], "enabled")
        self.assertNotIn("tools", complete.call_args.args[0])
        unit = report["change"]["units"][0]
        self.assertEqual(unit["primary_target"]["book"], "RMUP")
        self.assertEqual(unit["evidence"], record["answer"])
        for index in (0, 2, True, "1"):
            failed = run(index)
            self.assertIn("invalid", failed)
            self.assertIsNone(failed["change"]["units"][0]["primary_target"])

    @patch.object(agent, "complete")
    def test_simple_draft_for_760_and_private_reasoning(self, complete):
        library = self.library()
        options = [library.docs["RMUC:p29.b10"], library.docs["RMUC:R31"]]
        unit = {
            "focus": "自定义终端之间能否使用交换机？",
            "start": 1,
            "end": len(agent.fragments(self.record["answer"])),
            "kind": "clarification",
            "primary_target": 1,
            "related_targets": [],
        }
        response = self.response(
            {"content": json.dumps({"units": [unit]}), "reasoning_content": "private"}
        )
        response["usage"]["completion_tokens_details"] = {"reasoning_tokens": 7}
        complete.return_value = response
        report = agent.simple_qa(self.record, options, library, self.books, self.blocks)
        body = complete.call_args.args[0]
        self.assertEqual(body["reasoning_effort"], "high")
        self.assertGreaterEqual(body["max_tokens"], 16384)
        self.assertNotIn("not-for-model", json.dumps(body))
        self.assertNotIn("private", json.dumps(report))
        self.assertEqual(report["usage"]["reasoning_tokens"], 7)
        draft = report["change"]
        self.assertEqual(draft["status"], "draft")
        self.assertEqual(draft["units"][0]["primary_target"], self.target)
        self.assertEqual(draft["units"][0]["evidence"], self.record["answer"])
