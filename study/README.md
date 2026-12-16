# 学习题单（固定题目 + 参考答案）

> 定位：和「模拟面试」并列的**知识复习**线，不参与面试评分与成长曲线。
> 页面：`/study`；数据：`study/packs/*.json`；生成脚本：`tools/generate_study_pack.py`。

## 当前题单

| pack_id | 题单 | 岗位 | 题数 | 来源 |
| --- | --- | --- | ---: | --- |
| `ai-app-basic-30` | AI 应用开发 · 基础 30 题 | AI 应用开发 | 30 | 题干来自 `question_bank/data/zh_questions.json`（MIT）；参考答案由 MIMO 起草，2026-12-17 开发侧初审 |

## 数据结构

```json
{
  "pack_id": "ai-app-basic-30",
  "title": "AI 应用开发 · 基础 30 题",
  "role": "AI 应用开发",
  "description": "……",
  "version": 1,
  "created_at": "2026-12-17",
  "questions": [
    {
      "id": "ai-app-001",
      "role": "AI 应用开发",
      "category": "RAG 系统面试题",
      "difficulty": "基础",
      "question": "……",
      "answer": "150~300 字参考回答",
      "key_points": ["……"],
      "pitfalls": ["……"],
      "follow_ups": ["……"],
      "source": "question_bank:zh_questions.json",
      "license": "MIT",
      "origin": "ai-draft",
      "reviewed": true,
      "reviewed_at": "2026-12-17"
    }
  ]
}
```

## 答案来源规则

1. **开源答案优先**（后续补充）：从 MIT / Apache-2.0 / CC0 等许可明确的开源题库搬运答案时，保留 `source` / `license`，把 `origin` 设为 `open-source`，并先在来源表登记；许可不明或仅限个人使用的资料（例如视频转写笔记）不搬运答案正文。
2. **AI 起草 + 人工审校**：没有开源答案的题由 `tools/generate_study_pack.py` 起草 `answer / key_points / pitfalls / follow_ups`，标 `origin: ai-draft`、`reviewed: false`；审校后再改 `reviewed: true` 并写 `reviewed_at`。
3. 题目本身保留在题库中的来源字段；答案应压成适合口述复习的短答案 + 要点，不要整段复制长篇文档。

## 重新生成/补充答案

```bash
# 只补 answer 为空（或 --force 全部重写）的题目，结果写回原 JSON
MIMO_API_KEY="$(cat ~/.mimo_key)" cloud/.venv/Scripts/python.exe tools/generate_study_pack.py study/packs/ai-app-basic-30.json
```

## 学习进度存储

- 登录账号（绑定后的 `uid` cookie）：`cloud/data/study_progress/<user_id>.json`（原子写，不进版本库）
- 访客：浏览器 `localStorage`（key: `study.progress.v1:<pack_id>`）；登录后按 `updated_at` 与本机进度合并
