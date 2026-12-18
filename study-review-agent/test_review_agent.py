#!/usr/bin/env python3
"""study-review-agent 离线单测：用假模型客户端，不联网、不花钱。"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_agent  # noqa: E402


class FakeCompletions:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        reply = self.replies.pop(0) if self.replies else ""
        msg = type("Msg", (), {"content": reply})()
        choice = type("Choice", (), {"message": msg})()
        return type("Resp", (), {"choices": [choice]})()


class FakeChat:
    def __init__(self, replies):
        self.completions = FakeCompletions(replies)

    @property
    def calls(self):
        return self.completions.calls


class FakeClient2:
    def __init__(self, replies):
        self.chat = FakeChat(replies)


def score(score, reason=""):
    return json.dumps({"score": score, "reason": reason}, ensure_ascii=False)


def answer_json(answer="新版回答", points=None):
    return json.dumps({
        "answer": answer,
        "key_points": points or ["要点一", "要点二", "要点三"],
        "pitfalls": ["误区一"],
        "follow_ups": ["追问一"],
    }, ensure_ascii=False)


class TestParseScore(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(review_agent.parse_score_output({"score": 9, "reason": "不错"}),
                         (9, "不错", ""))

    def test_low_without_reason_is_invalid(self):
        score_v, reason, err = review_agent.parse_score_output({"score": 7, "reason": " "})
        self.assertIsNone(score_v)
        self.assertIn("理由", err)

    def test_bad_types(self):
        for raw in ({"score": True, "reason": "x"}, {"score": "优秀", "reason": "x"}, {}):
            with self.subTest(raw=raw):
                s, _, _ = review_agent.parse_score_output(raw)
                self.assertIsNone(s)


class TestReviewItem(unittest.TestCase):
    def item(self, **extra):
        base = {"id": "q-1", "role": "AI 应用开发", "question": "什么是 RAG？",
                "answer": "RAG 是检索增强生成。", "origin": "ai-draft"}
        base.update(extra)
        return base

    def fake(self, replies):
        return mock.patch.object(review_agent, "_client", return_value=FakeClient2(replies))

    def test_both_9_passes_first_round(self):
        fake_client = FakeClient2([score(9, "覆盖要点"), score(10, "很好")])
        with mock.patch.object(review_agent, "_client", return_value=fake_client):
            out = review_agent.review_item(self.item())
        self.assertEqual(out["review_status"], "passed")
        self.assertTrue(out["reviewed"])
        self.assertEqual(out["review"]["final_scores"], [9, 10])
        self.assertEqual(len(out["review"]["rounds"]), 1)
        self.assertEqual(fake_client.chat.calls, 2)

    def test_fail_then_revise_then_pass(self):
        replies = [
            score(7, "漏了知识截止和无需微调"), score(8, "没说可溯源"),
            answer_json("改进后的答案", ["检索", "生成", "可溯源"]),
            score(9, "完整"), score(9, "准确"),
        ]
        fake_client = FakeClient2(replies)
        with mock.patch.object(review_agent, "_client", return_value=fake_client):
            out = review_agent.review_item(self.item(), max_rounds=2)
        self.assertEqual(out["review_status"], "passed")
        self.assertEqual(out["answer"], "改进后的答案")
        self.assertEqual(len(out["review"]["rounds"]), 2)
        self.assertEqual(out["review"]["rounds"][0]["scores"][0]["score"], 7)
        self.assertEqual(out["review"]["rounds"][1]["scores"][0]["score"], 9)
        self.assertEqual(fake_client.chat.calls, 5)

    def test_max_rounds_one_fails_and_keeps_reasons(self):
        with self.fake([score(6, "关键机制没讲"), score(7, "缺少例子")]):
            out = review_agent.review_item(self.item(), max_rounds=1)
        self.assertEqual(out["review_status"], "failed")
        self.assertFalse(out["reviewed"])
        self.assertIn("关键机制没讲", out["review"]["final_reasons"])
        self.assertTrue(out["review"]["error"])

    def test_low_score_without_reason_retries_then_passes(self):
        replies = [
            json.dumps({"score": 7, "reason": ""}),
            score(9, "格式修正后通过"),
            score(9, "准确"),
        ]
        fake_client = FakeClient2(replies)
        with mock.patch.object(review_agent, "_client", return_value=fake_client):
            out = review_agent.review_item(self.item())
        self.assertEqual(out["review_status"], "passed")
        self.assertEqual(fake_client.chat.calls, 3)

    def test_trusted_skips_model_calls(self):
        calls = []
        def boom():
            calls.append(1)
            raise AssertionError("trusted shouldn't call model")
        with mock.patch.object(review_agent, "_client", side_effect=boom):
            out = review_agent.review_item(self.item(
                origin="open-source", trusted=True, answer="开源答案"))
        self.assertEqual(out["review_status"], "trusted-open-source")
        self.assertTrue(out["reviewed"])
        self.assertEqual(calls, [])

    def test_empty_answer_writes_first(self):
        replies = [answer_json("生成的答案"), score(9, "完整"), score(9, "准确")]
        fake_client = FakeClient2(replies)
        with mock.patch.object(review_agent, "_client", return_value=fake_client):
            out = review_agent.review_item(self.item(answer=""))
        self.assertEqual(out["review_status"], "passed")
        self.assertEqual(out["answer"], "生成的答案")
        self.assertEqual(fake_client.chat.calls, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
