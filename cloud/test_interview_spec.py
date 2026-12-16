#!/usr/bin/env python3
"""面试评分口径里的无效作答分类（2026-12-16 从 myagent v4 搬来）—— 纯标准库单测。"""
import unittest

import interview_spec


class TestClassifyAnswer(unittest.TestCase):
    def test_正常回答计分(self):
        self.assertEqual(
            interview_spec.classify_answer("你在项目里负责什么？",
                                           "我负责检索模块，召回率提升到 92%。"),
            "score")

    def test_反问环节不计分(self):
        self.assertEqual(
            interview_spec.classify_answer("我的问题问完了，你有什么想问我的吗？",
                                           "团队规模有多大？"),
            "reverse")

    def test_空回答(self):
        for answer in ("", "   ", None, "..."):
            with self.subTest(answer=answer):
                self.assertEqual(
                    interview_spec.classify_answer("请介绍一下你自己。", answer),
                    "empty")

    def test_问候和语气词(self):
        for answer in ("你好", "您好！", "嗯嗯", "好的", "ok", "谢谢"):
            with self.subTest(answer=answer):
                self.assertEqual(
                    interview_spec.classify_answer("请介绍一下你自己。", answer),
                    "greeting")

    def test_主动跳过(self):
        for answer in ("跳过", "下一题", "pass", "不答了"):
            with self.subTest(answer=answer):
                self.assertEqual(
                    interview_spec.classify_answer("请介绍一下你自己。", answer),
                    "skip")

    def test_复制题目视为误触(self):
        q = "你在项目里负责哪一块，用了什么技术栈？"
        self.assertEqual(interview_spec.classify_answer(q, q), "copy")
        # 正常长回答里包含题目只言片语不算复制
        self.assertEqual(
            interview_spec.classify_answer(q, q + "我负责检索模块，用了 Faiss 和 Python 做召回评估，线上 QPS 大约两百。"),
            "score")

    def test_有效回答里出现问候词不算问候(self):
        self.assertEqual(
            interview_spec.classify_answer("请介绍一下你自己。", "你好，我叫李浩，做后端三年。"),
            "score")

    def test_原因表覆盖所有分类(self):
        for key in ("reverse", "copy", "greeting", "empty", "skip", "invalid"):
            self.assertIn(key, interview_spec.SKIP_REASONS)
            self.assertTrue(interview_spec.SKIP_REASONS[key])


if __name__ == "__main__":
    unittest.main(verbosity=2)
