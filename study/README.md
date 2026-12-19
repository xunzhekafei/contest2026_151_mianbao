# 学习题单（固定题目 + 参考答案）

> 定位：和「模拟面试」并列的**知识复习**线，不参与面试评分与成长曲线。
> 页面：`/study`；数据：`study/packs/*.json`；生成脚本：`tools/generate_study_pack.py`。

## 当前题单

| pack_id | 题单 | 岗位 | 题数 | 答案来源 |
| --- | --- | --- | ---: | --- |
| `ai-app-verified` | AI 应用开发 · 岗位精选题 | AI 应用开发 | 657 | 含原基础 30 题；全部经复核 Agent 双评分检验 |
| `agent-verified` | 智能体开发 · 岗位精选题 | 智能体开发 | 299 | 同上 |
| `ml-verified` | 机器学习工程师 · 岗位精选题 | 机器学习工程师 | 419 | AI 起草双评分复核（HF 数据集无答案） |
| `data-scientist-verified` | 数据科学家 · 岗位精选题 | 数据科学家 | 385 | AI 起草双评分复核（HF 数据集无答案） |
| `data-analyst-verified` | 数据分析师 · 岗位精选题 | 数据分析师 | 416 | AI 起草双评分复核（HF 数据集无答案） |
| `frontend-verified` | 前端工程师 · 岗位精选题 | 前端工程师 | 477 | 同上 |
| `backend-verified` | 后端开发工程师 · 岗位精选题 | 后端开发工程师 | 460 | 同上 |
| `algorithm-verified` | 算法工程师 · 岗位精选题 | 算法工程师 | 245 | 同上 |

> 2026-12-19 起所有入库的开源答案都经过复核 Agent 双评分检验：先验现有 479 题（并发 10），
> 再验剩余 1202 题（并发 20 实测可用，无限流）；通过条件为两次评分均 ≥9，首轮未过重写一轮再评。
> 通过题入库（原始答案首轮通过保留 `origin=open-source`，重写通过标 `origin=ai-draft`、
> `review_method=dual-score-agent`），未通过/报错进入 `failed-review-queue.json/.md` 待统一复盘。
> 当前 8 个岗位题单见上表（AI 应用基础 30 题已并入 `ai-app-verified` 主题单）。
> - 开源答案由 `python tools/import_source_answers.py --auto --target 100` 直接抽取
>   （`origin=open-source`、`review_method=open-source-import`、`trusted`，不调用模型）；
> - 其余题由 `study-review-agent` 双评分复核（两次 ≥9 分通过），用
>   `python tools/merge_reviewed_to_packs.py <reviewed.json>` 合并；
> - 未通过的题不会进题单，汇总在 `study-review-agent/failed-review-queue.json/.md` 等待统一复评。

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

# 从题目来源仓库（MIT）抽取现成答案，给 5 个有源岗位补齐到每岗位 10 题
python tools/import_source_answers.py --dry-run
python tools/import_source_answers.py
```

## 学习进度存储

- 登录账号（绑定后的 `uid` cookie）：`cloud/data/study_progress/<user_id>.json`（原子写，不进版本库）
- 访客：浏览器 `localStorage`（key: `study.progress.v1:<pack_id>`）；登录后按 `updated_at` 与本机进度合并
