#!/usr/bin/env python3
"""学习题单数据 + study_store 纯函数测试（标准库，不联网、不依赖 Flask）。"""
import os
import shutil
import tempfile
import unittest

import study_store


class TestStudyPackData(unittest.TestCase):
    def test_pack_loads_and_is_complete(self):
        packs = study_store.list_packs()
        self.assertTrue(any(p["pack_id"] == "ai-app-basic-30" for p in packs))
        pack = study_store.get_pack("ai-app-basic-30")
        self.assertIsNotNone(pack)
        self.assertEqual(len(pack["questions"]), 30)
        ids = set()
        for q in pack["questions"]:
            with self.subTest(qid=q.get("id")):
                self.assertTrue(q.get("id"))
                self.assertNotIn(q["id"], ids)
                ids.add(q["id"])
                self.assertTrue(q.get("question"))
                self.assertTrue(q.get("answer"))
                self.assertGreaterEqual(len(q.get("key_points") or []), 2)
                self.assertIn(q.get("origin"), ("ai-draft", "open-source", "manual"))
                self.assertTrue(q.get("reviewed"))

    def test_bad_pack_ids_return_none(self):
        for bad in ("", None, "../users", "a/b", "nope", "../../etc/passwd"):
            with self.subTest(pack_id=bad):
                self.assertIsNone(study_store.get_pack(bad))


class TestStudyProgressStore(unittest.TestCase):
    def setUp(self):
        self._orig = study_store.DATA_DIR
        self.tmp = tempfile.mkdtemp(prefix="study_store_test_")
        study_store.DATA_DIR = os.path.join(self.tmp, "progress")

    def tearDown(self):
        study_store.DATA_DIR = self._orig
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_roundtrip_and_sanitize(self):
        items = {
            "ai-app-001": {"status": "fuzzy", "updated_at": 100.0,
                           "next_review": 200.0, "review_count": 2},
            "ai-app-002": {"status": "not-a-status"},
            "ghost": {"status": "known"},
        }
        self.assertTrue(study_store.save_progress("user-1", "ai-app-basic-30",
                                                  items, "ai-app-001"))
        got = study_store.load_progress("user-1", "ai-app-basic-30")
        self.assertEqual(got["last_id"], "ai-app-001")
        self.assertEqual(list(got["items"].keys()), ["ai-app-001"])
        self.assertEqual(got["items"]["ai-app-001"]["status"], "fuzzy")

    def test_missing_or_bad_user_returns_empty(self):
        self.assertEqual(study_store.load_progress("user-x", "ai-app-basic-30"),
                         {"items": {}, "last_id": ""})
        self.assertFalse(study_store.save_progress("../bad", "ai-app-basic-30", {}, ""))
        self.assertFalse(study_store.save_progress("user-x", "nope", {}, ""))

    def test_corrupt_file_is_tolerated(self):
        os.makedirs(study_store.DATA_DIR, exist_ok=True)
        with open(os.path.join(study_store.DATA_DIR, "user-9.json"), "w", encoding="utf-8") as fh:
            fh.write("{not json")
        self.assertEqual(study_store.load_progress("user-9", "ai-app-basic-30"),
                         {"items": {}, "last_id": ""})
        self.assertTrue(study_store.save_progress("user-9", "ai-app-basic-30",
                                                  {"ai-app-001": {"status": "known"}}, ""))
        self.assertEqual(study_store.load_progress("user-9", "ai-app-basic-30")
                         ["items"]["ai-app-001"]["status"], "known")


if __name__ == "__main__":
    unittest.main(verbosity=2)
