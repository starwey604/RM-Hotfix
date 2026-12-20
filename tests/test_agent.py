"""Offline tests only. Never read a real API key or call DeepSeek."""

import io
import json
import traceback
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request

from jsonschema import ValidationError

from rm_hotfix import agent


class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (agent.DATA / "books/RMUP.json").exists():
            from rm_hotfix.build import main

            main()
        cls.books, cls.blocks = agent.load_books()

    def setUp(self):
        self.expected = agent.read(agent.ROOT / "tests/fixtures/qa-v1.json")
        self.record = dict(
            self.expected["qa"],
            competition="超级对抗赛 University Championship",
            source="规则手册 Rules Manual",
            team="not-for-model",
        )
        self.options = agent.candidates(self.record, self.books)
        self.decision = {
            "kind": "clarification",
            "targets": ["RMUC:p29.b10"],
            "evidence": self.record["answer"],
            "note": "解释通信条件",
        }

    def change(self, **updates):
        return agent.make_change(
            self.record, self.options, self.decision | updates, self.books, self.blocks
        )

    def test_match_760(self):
        self.assertEqual(self.options[0]["key"], "RMUC:p29.b10")
        body = agent.payload(self.record, self.options)
        data = json.loads(body["messages"][1]["content"])
        self.assertEqual(
            set(data), {"event", "source", "question", "answer", "candidates"}
        )
        self.assertEqual(self.change(), self.expected)

    def test_event_filter(self):
        record = dict(self.record, competition="高校联盟赛", question="R31 是什么？")
        options = agent.candidates(record, self.books)
        self.assertEqual(options[0]["key"], "RMUL:R31")
        self.assertFalse(any(c["key"].startswith("RMUC:") for c in options))

    def test_reject_unknown_targets_fabricated_quotes_and_extra_fields(self):
        with self.assertRaises(ValueError):
            self.change(targets=["RMUL:R31"])
        with self.assertRaises(ValueError):
            self.change(evidence="明确允许交换机")
        with self.assertRaises(ValidationError):
            self.change(status="published")
        with self.assertRaises(ValueError):
            self.change(kind="review")
        self.assertIsNone(self.change(kind="review", targets=[], evidence=""))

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
    def test_response_checks(self, open_url, _key):
        for stop, content in [
            ("length", "{}"),
            ("stop", "  "),
            ("stop", "invalid json"),
        ]:
            with self.subTest(stop=stop, content=content):
                choice = {"finish_reason": stop, "message": {"content": content}}
                response = io.BytesIO(json.dumps({"choices": [choice]}).encode())
                response.status = 200
                open_url.return_value = response
                with self.assertRaises(ValueError):
                    agent.request({})
        self.assertEqual(open_url.call_count, 3)
        response = io.BytesIO(b"{}")
        response.status = 204
        open_url.return_value = response
        with self.assertRaisesRegex(agent.APIError, "HTTP 204"):
            agent.complete({})
        self.assertTrue(response.closed)
        self.assertEqual(open_url.call_args.kwargs, {"timeout": 60})

    def library(self):
        return agent.Library(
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
    def call(name, **args):
        return {
            "id": name,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)},
        }

    def test_tool_arguments_have_no_side_effects(self):
        sess = agent.Session(self.library(), "RMUC", 760, [])
        for call in [
            self.call("read_section", key="../../../.env"),
            self.call("exec"),
            self.call("get_qa", numbers=[1] * 10),
            self.call("search_rules", query="R31", other=True),
        ]:
            response = json.loads(sess.execute(call)["content"])
            self.assertTrue(not response or "error" in response[0])
        self.assertFalse(sess.visible)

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

    @patch.object(agent, "complete")
    def test_parallel_calls_and_metering(self, complete):
        calls = [
            self.call(
                "search_rules", query="自定义终端 有线连接", book="RMUC", page=28
            ),
            self.call("get_qa", numbers=[20]),
        ]

        def simulate(body):
            self.assertEqual(body["model"], "deepseek-flash")
            if len(body["messages"]) == 2:
                self.assertEqual(body["tool_choice"], "required")
                return self.response({"tool_calls": calls}, "tool_calls")
            self.assertEqual(body["tool_choice"], "auto")
            self.assertEqual(
                [msg["tool_call_id"] for msg in body["messages"][-2:]],
                ["search_rules", "get_qa"],
            )
            return self.response({"content": json.dumps(self.decision)})

        complete.side_effect = simulate
        result = agent.analyze(self.record, [], self.library(), self.books, self.blocks)
        self.assertEqual(result["change"], self.expected)
        self.assertEqual(result["usage"]["total_tokens"], 220)
        self.assertEqual(len(result["tools"]), 2)

    @patch.object(agent, "complete")
    def test_correction_and_invalid_reference(self, complete):
        bad = self.response(
            {"content": json.dumps(self.decision | {"evidence": "来自其他答疑"})}
        )
        complete.side_effect = [bad, bad]
        with self.assertRaisesRegex(ValueError, "证据"):
            agent.analyze(
                self.record,
                self.options,
                self.library(),
                self.books,
                self.blocks,
                "control",
            )
        self.assertEqual(complete.call_count, 2)

    @patch.object(agent, "complete")
    def test_last_round_disables_tools(self, complete):
        tools = self.response(
            {"tool_calls": [self.call("read_section", key="RMUC:p29.b10")]},
            "tool_calls",
        )
        complete.side_effect = [tools] * 5 + [
            self.response({"content": json.dumps(self.decision)})
        ]
        result = agent.analyze(self.record, [], self.library(), self.books, self.blocks)
        self.assertNotIn("tools", complete.call_args.args[0])
        self.assertEqual(len(result["rounds"]), 6)

    def test_blind_judge_packet_keeps_only_evidence(self):
        first = {
            "decision": {"note": "private upstream conclusion"},
            "tools": [{"tool": "get_qa", "results": [20, 20]}],
            "visible": ["RMUC:p29.b10"],
        }
        docs, history = agent.evidence_packet(self.library(), self.record, first)
        self.assertEqual([d["key"] for d in docs], first["visible"])
        self.assertEqual([d["number"] for d in history], [20])
        self.assertNotIn("private upstream", json.dumps([docs, history]))

    @patch.object(agent, "complete")
    def test_audit_has_proposal_but_judge_does_not(self, complete):
        complete.return_value = self.response({"content": json.dumps(self.decision)})
        for mode in ("audit", "judge"):
            agent.analyze(
                self.record,
                self.options,
                self.library(),
                self.books,
                self.blocks,
                mode,
                self.decision if mode == "audit" else [],
            )
            body = complete.call_args.args[0]
            data = json.loads(body["messages"][1]["content"])
            self.assertEqual("proposal" in data, mode == "audit")
            self.assertEqual("tools" in body, mode == "audit")

    @patch.object(agent, "complete")
    def test_route_reuses_direct(self, complete):
        complete.return_value = self.response({"content": json.dumps(self.decision)})
        result = agent.routed(self.record, self.library(), self.books, self.blocks)
        self.assertEqual(result["route_reasons"], [])
        self.assertEqual(complete.call_count, 1)
        self.assertEqual(result["usage"]["total_tokens"], 110)
        self.assertEqual(result["change"], self.expected)

    @patch.object(agent, "complete")
    def test_route_uses_history_without_sharing_conclusions(self, complete):
        direct = {
            "kind": "review",
            "targets": [],
            "evidence": "",
            "note": "private direct",
        }
        research = self.decision | {"note": "private research"}
        complete.side_effect = [
            self.response({"content": json.dumps(direct)}),
            self.response(
                {"tool_calls": [self.call("get_qa", numbers=[20])]}, "tool_calls"
            ),
            self.response({"content": json.dumps(research)}),
            self.response({"content": json.dumps(self.decision)}),
        ]
        result = agent.routed(
            self.record | {"source": "之前的规则答疑问题"},
            self.library(),
            self.books,
            self.blocks,
        )
        self.assertEqual(result["route_reasons"], ["初判待复核"])
        self.assertEqual(
            [s["mode"] for s in result["stages"]], ["judge", "tools", "judge"]
        )
        self.assertEqual(result["usage"]["total_tokens"], 440)
        self.assertEqual(result["decision"], self.decision)
        body = complete.call_args.args[0]
        self.assertNotIn("private", json.dumps(body))
        self.assertEqual(
            json.loads(body["messages"][1]["content"])["history"][0]["number"], 20
        )

    @patch.object(agent, "complete")
    def test_route_meters_rejected_direct_answer(self, complete):
        complete.return_value = self.response(
            {"content": json.dumps(self.decision | {"targets": ["RMU:unknown"]})}
        )
        report = {}
        with self.assertRaisesRegex(ValueError, "候选以外"):
            agent.routed(
                self.record,
                self.library(),
                self.books,
                self.blocks,
                report,
            )
        self.assertEqual(report["usage"]["total_tokens"], 220)
        self.assertNotIn("change", report)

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

    @patch.object(agent, "complete")
    def test_route_conflict_blocks_publication_without_extra_requests(self, complete):
        record = self.record | {"answer": "参照S37条例，不得设计或使用尖锐结构"}
        decision = self.decision | {
            "targets": ["RMU:S37"],
            "evidence": record["answer"],
        }
        complete.return_value = self.response({"content": json.dumps(decision)})
        result = agent.routed(record, self.library(), self.books, self.blocks)
        self.assertEqual(result["decision"]["kind"], "review")
        self.assertIsNone(result["change"])
        self.assertTrue(result["conflicts"])
        self.assertEqual(complete.call_count, 1)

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

    def test_merge_preserves_uncertainty_and_rejects_overflow(self):
        d = self.decision
        self.assertEqual(agent.merge([d, d])["targets"], d["targets"])
        self.assertEqual(
            agent.merge([d, d | {"kind": "under_review"}])["kind"], "under_review"
        )
        self.assertEqual(
            agent.merge([d, d | {"kind": "review", "targets": []}])["kind"], "review"
        )
        self.assertEqual(
            agent.merge([d | {"targets": [f"RMU:S{i}"]} for i in range(4)])["kind"],
            "review",
        )

    @patch.object(agent, "complete")
    def test_split_plan_retries_then_preserves_whole_qa(self, complete):
        bad = self.response({"content": '{"units":[]}'})
        complete.side_effect = [
            bad,
            bad,
            self.response({"content": json.dumps(self.decision)}),
        ]
        result = agent.split_qa(self.record, self.library(), self.books, self.blocks)
        self.assertIn("fallback", result["split"])
        self.assertEqual(result["usage"]["total_tokens"], 330)
        self.assertEqual(result["change"], self.expected)

    @patch.object(agent, "complete")
    def test_unit_modes_meter_and_only_emit_original_qa(self, complete):
        spec = {
            "focus": "自定义终端之间有线连接通信 RJ45 交换机是否允许？",
            "start": 1,
            "end": 1,
        }
        plan = {
            "units": [
                spec,
                spec
                | {
                    "start": 2,
                    "end": 3,
                    "focus": "自定义终端有线连接 RJ45 通信协议要求？",
                },
            ]
        }

        def respond(body):
            self.assertNotIn("tools", body)
            self.assertNotIn("not-for-model", json.dumps(body))
            data = json.loads(body["messages"][1]["content"])
            if isinstance(data["answer"], dict):
                return self.response({"content": json.dumps(plan)})
            if "original_question" in data:
                self.assertEqual(data["original_question"], self.record["question"])
                self.assertIn(data["answer"], self.record["answer"])
            else:
                self.assertEqual(len(data["units"]), 2)
            d = self.decision | {"evidence": data["answer"]}
            return self.response({"content": json.dumps(d)})

        complete.side_effect = respond
        for strategy, requests in (("split", 3), ("synthesis", 4), ("joint", 2)):
            with self.subTest(strategy=strategy):
                result = agent.split_qa(
                    self.record,
                    self.library(),
                    self.books,
                    self.blocks,
                    strategy=strategy,
                )
                self.assertEqual(result["change"], self.expected)
                self.assertEqual(result["usage"]["total_tokens"], 110 * requests)
                if strategy != "joint":
                    self.assertTrue(all(u["change"] is None for u in result["units"]))

    @patch.object(agent, "complete")
    def test_evidence_limit_still_runs_blind_judge(self, complete):
        review = {"kind": "review", "note": "待查", "evidence": "", "targets": []}
        call = self.response(
            {"tool_calls": [self.call("read_section", key="RMUC:p29.b10")]},
            "tool_calls",
        )
        complete.side_effect = [
            self.response({"content": json.dumps(review)}),
            *([call] * 5),
            self.response({"content": json.dumps(self.decision)}),
        ]
        result = agent.routed(self.record, self.library(), self.books, self.blocks)
        self.assertTrue(result["stages"][1]["evidence_only"])
        self.assertEqual(result["usage"]["total_tokens"], 770)
        self.assertEqual(result["change"], self.expected)

    @patch.object(agent, "complete")
    def test_unit_draft_retains_good_sibling_on_invalid_output(self, complete):
        spec = {"focus": "自定义终端有线连接协议？", "start": 1, "end": 1}
        plan = {"units": [spec, spec | {"start": 2, "end": 3}]}
        d = self.decision | {"evidence": "没有要求"}
        bad = d | {"targets": ["RMU:unknown"]}
        complete.side_effect = [
            self.response({"content": json.dumps(x)}) for x in (plan, d, bad, bad)
        ]
        log = agent.split_qa(
            self.record, self.library(), self.books, self.blocks, strategy="units"
        )
        draft = log["change"]
        self.assertEqual(log["usage"]["total_tokens"], 440)
        self.assertEqual(draft["status"], "draft")
        first, second = draft["units"]
        self.assertEqual(first["primary_target"], self.expected["targets"][0])
        self.assertEqual(first["related_targets"], [])
        self.assertEqual(second["kind"], "review")
        self.assertIsNone(second["primary_target"])
        self.assertEqual(second["related_targets"], [])
        self.assertEqual(first["answer"] + second["answer"], draft["qa"]["answer"])

    @patch.object(agent, "complete")
    def test_unit_review_just_one_batch(self, complete):
        plan = {"units": [{"focus": "通信", "start": 1, "end": 3}]}
        review = {"kind": "review", "targets": [], "evidence": "", "note": "待核对"}
        complete.side_effect = [
            self.response({"content": json.dumps(plan)}),
            self.response({"content": json.dumps(review)}),
            self.response(
                {"tool_calls": [self.call("read_section", key="RMUC:p29.b10")]},
                "tool_calls",
            ),
            self.response({"content": json.dumps(self.decision)}),
        ]
        log = agent.split_qa(
            self.record, self.library(), self.books, self.blocks, strategy="units"
        )
        self.assertEqual(log["usage"]["total_tokens"], 440)
        self.assertEqual(log["change"]["units"][0]["kind"], "clarification")
        self.assertEqual(log["change"]["units"][0]["status"], "draft")
        self.assertEqual(
            [bool(call.args[0].get("tools")) for call in complete.call_args_list],
            [False, False, True, False],
        )

    @patch.object(agent, "complete")
    def test_unit_replay_accounts_for_serialized_split_once(self, complete):
        spec = {"focus": "自定义终端有线连接协议？", "start": 1, "end": 3}
        shared = {
            "number": self.record["number"],
            "plan": agent.resolve(self.record, {"units": [spec]}),
            "split": {"usage": {"total_tokens": 41}},
        }
        complete.return_value = self.response({"content": json.dumps(self.decision)})
        result = agent.split_qa(
            self.record,
            self.library(),
            self.books,
            self.blocks,
            strategy="units",
            shared_split=shared,
        )
        self.assertEqual(result["usage"]["total_tokens"], 151)
        self.assertEqual(shared["split"]["usage"], {"total_tokens": 41})
        self.assertEqual(complete.call_count, 1)

    def test_dedup_preserves_distinct_conclusions_and_offsets(self):
        spec = {"focus": "问题一", "start": 1, "end": 1, "answer": "可以。"}
        other = spec | {"focus": "问题二"}
        repeated = spec | {"start": 2, "end": 2}
        self.assertEqual(
            agent.deduplicate(
                self.record, [spec, spec | {"focus": "问题一？"}, other, repeated]
            ),
            [spec, other, repeated],
        )
        for answer in ("未理解问题", "问题1~4：装甲板相关要求详见677号问题的回答；"):
            units = agent.deduplicate(
                self.record, [u | {"answer": answer} for u in (spec, other)]
            )
            self.assertEqual(len(units), 1)
            self.assertEqual(units[0]["answer"], answer)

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

    def verified_unit(self, responses):
        spec = {"focus": "自定义终端有线连接协议？", "start": 1, "end": 3}
        shared = {
            "number": 760,
            "plan": agent.resolve(self.record, {"units": [spec]}),
            "split": {"usage": {"total_tokens": 16}},
        }
        with patch.object(agent, "complete", side_effect=responses) as complete:
            report = agent.split_qa(
                self.record,
                self.library(),
                self.books,
                self.blocks,
                strategy="units",
                shared_split=shared,
                verify=True,
            )
        return report, [call.args[0] for call in complete.call_args_list]

    def test_verified_location_replaced_and_effect_separated(self):
        record = self.record | {"question": "自定义终端有线连接协议？"}
        keys = [doc["key"] for doc in self.library().shortlist(record, "RMUC")]
        correct = "RMUC:p29.b10"
        other = next(k for k in keys if k != correct)
        screen = {
            "checks": ["支持：初选" if k == other else "排除：其他" for k in keys],
            "state": "located",
            "targets": [other],
            "note": "初选理由",
        }
        verify = {"state": "located", "targets": [correct], "note": "更直接的条文"}
        classify = {"kind": "clarification", "note": "解释现有要求"}
        report, calls = self.verified_unit(
            [
                self.response({"content": json.dumps(d)})
                for d in (screen, verify, classify)
            ]
        )
        data = [json.loads(c["messages"][1]["content"]) for c in calls]
        self.assertEqual(data[1]["proposal"], [other])
        self.assertNotIn("初选理由", str(data[1]))
        self.assertNotIn("proposal", data[2])
        self.assertEqual([x["key"] for x in data[2]["candidates"]], [correct])
        self.assertTrue(all("tools" not in c for c in calls))
        self.assertEqual(report["usage"]["total_tokens"], 346)
        unit = report["change"]["units"][0]
        self.assertEqual(unit["primary_target"], self.expected["targets"][0])
        self.assertEqual(unit["evidence"], self.record["answer"])
        self.assertEqual(unit["kind"], "clarification")

    def test_verifier_tools_only_for_review_and_no_effect_for_skip(self):
        screen = {
            "checks": ["排除：不适用"] * 12,
            "state": "review",
            "targets": [],
            "note": "缺少材料",
        }
        skip = {"state": "skip", "targets": [], "note": "范围外"}
        report, calls = self.verified_unit(
            [
                self.response({"content": json.dumps(screen)}),
                self.response(
                    {"tool_calls": [self.call("get_qa", numbers=[20])]}, "tool_calls"
                ),
                self.response({"content": json.dumps(skip)}),
            ]
        )
        self.assertEqual([bool(c.get("tools")) for c in calls], [False, True, False])
        self.assertEqual(
            json.loads(calls[-1]["messages"][1]["content"])["history"][0]["number"], 20
        )
        self.assertEqual(report["change"]["units"][0]["kind"], "skip")
        self.assertEqual(report["usage"]["total_tokens"], 346)

    def test_incomplete_or_inconsistent_checks_fall_back_to_review(self):
        invalid = {
            "checks": ["排除：阶段不同"],
            "state": "located",
            "targets": ["RMUC:p29.b10"],
            "note": "错误",
        }
        with self.assertRaisesRegex(ValueError, "必须支持"):
            agent.agent_verify.validate("screen", invalid, invalid["targets"])
        with self.assertRaisesRegex(ValueError, "顶层"):
            agent.agent_verify.validate(
                "verify",
                {k: v for k, v in invalid.items() if k != "checks"},
                ["RMUC:R31"],
            )
        report, calls = self.verified_unit(
            [self.response({"content": json.dumps(invalid)})] * 2
        )
        self.assertEqual(len(calls), 2)
        self.assertTrue(report["units"][0]["invalid"])
        self.assertEqual(report["change"]["units"][0]["kind"], "review")
        self.assertEqual(report["usage"]["total_tokens"], 236)

    def test_verifier_api_failure_is_not_a_review(self):
        with self.assertRaises(agent.APIError):
            self.verified_unit(
                [self.response({"content": "{}"}), agent.APIError("HTTP error")]
            )

    @patch.object(agent, "complete")
    def test_thinking_for_split_and_decision_excludes_private_output(self, complete):
        plan = {"units": [{"focus": "通信", "start": 1, "end": 3}]}
        responses = []
        for data in [plan, self.decision]:
            response = self.response(
                {"content": json.dumps(data), "reasoning_content": "private-trace"}
            )
            response["usage"]["completion_tokens_details"] = {"reasoning_tokens": 7}
            responses.append(response)
        complete.side_effect = responses
        report = agent.split_qa(
            self.record,
            self.library(),
            self.books,
            self.blocks,
            strategy="units",
            thinking=True,
        )
        self.assertEqual(report["usage"]["reasoning_tokens"], 14)
        self.assertEqual(report["usage"]["total_tokens"], 220)
        self.assertNotIn("private-trace", json.dumps(report))
        for call in complete.call_args_list:
            body = call.args[0]
            self.assertEqual(body["thinking"], {"type": "enabled"})
            self.assertEqual(body["reasoning_effort"], "high")
            self.assertGreaterEqual(body["max_tokens"], 16384)
        self.assertEqual(agent.payload(self.record, [])["thinking"]["type"], "disabled")

    def test_unit_target_order_is_preserved(self):
        decision = self.decision | {"targets": ["RMUC:p29.b10", "RMUC:R31", "RMU:S22"]}
        entry = {
            "unit": {"focus": "通信", "answer": self.record["answer"]},
            "decision": decision,
        }
        draft = agent.unit_change(self.record, [entry], self.books, self.blocks)
        self.assertEqual(draft["schema_version"], 3)
        unit = draft["units"][0]
        self.assertEqual(unit["primary_target"]["block"], "p29.b10")
        self.assertEqual([t["block"] for t in unit["related_targets"]], ["R31", "S22"])

    @patch.object(agent, "complete")
    def test_simple_protocol_single_call_and_candidate_bounds(self, complete):
        library = self.library()
        for event in ("RMUL", "RMUC"):
            session = agent.Session(library, event, 700, [])
            self.assertIn("RMUP", session.allowed)
            results = library.search(
                session.allowed, "KeyboardMouseControl", book="RMUP"
            )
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
