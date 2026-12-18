# study-review-agent · 固定题目答案复核 Agent

> 2026-12-18 新建。和学习页的「固定题目 + 参考答案」配套：每道题的答案由这个 Agent
> 做双评审质量闸门，保证进入题单的答案质量。

## 它做什么

每道题按这个循环跑：

1. 如果题目还没有 `answer`，先让模型生成一版（`answer / key_points / pitfalls / follow_ups`）
2. 对当前答案调用模型 **两次独立评分**（0~10 整数，两次温度不同）
   - 任何一次低于 9 分，评分必须给出**具体理由**（缺了什么 / 哪里错了），否则该次评分视为无效并重试
3. **两次都 ≥ 9 分** → 通过（`reviewed: true`）
4. 否则把两条理由交给模型**重新作答一次**，再对重答结果跑两轮评分
5. 达到 `--max-rounds`（默认 2 轮 = 初稿 + 重答一次）仍未通过 → `failed`，保留
   每轮分数/理由供人工处理

### 直接采用开源答案

开源题库里已经带答案的题可以直接搬过来，不跑模型复核：

- 输入 item 里 `trusted: true` 或 `origin: "open-source"` 且有非空 `answer`
- Agent 会标 `review_status: "trusted-open-source"`、`reviewed: true`，**不消耗模型调用**
- 如果仍然想复核它们：加 `--review-trusted`

## 目录

```
study-review-agent/
├── review_agent.py        # 复核 Agent（输入 / 输出 JSON）
├── queue_questions.py     # 按岗位+数量从 question_bank 取题，生成 inbox 批次
├── inbox/                 # 待处理批次（*.json）
├── outbox/                # 复核结果（*.reviewed.json）
└── test_review_agent.py   # 纯离线单测（假模型）
```

## 快速开始

从仓库根目录运行（用 cloud/.venv 里的 openai）：

```bash
# 1) 看题库里有哪些岗位、各多少题
python study-review-agent/queue_questions.py --list-roles

# 2) 按岗位 + 数量生成一批待复核题目（默认跳过 study/packs 里已有的题）
python study-review-agent/queue_questions.py --role "智能体开发" --count 20 \
    --out study-review-agent/inbox/agent-dev-20.json

# 或：全部岗位各取 N 道（例如 8 个岗位 × 2 题）
python study-review-agent/queue_questions.py --all-roles --per-role 2 \
    --out study-review-agent/inbox/all-roles-2each.json

# 3) 跑复核（默认并发 4、最多 2 轮；结果写到 outbox/）
#    例：首次试跑 8 个岗位 × 2 题 = 16 题，并发 4
#    MIMO_API_KEY=... cloud/.venv/Scripts/python.exe study-review-agent/review_agent.py \
#      --input study-review-agent/inbox/all-roles-2each.json \
#      --output study-review-agent/outbox/all-roles-2each.reviewed.json \
#      --concurrency 4 --max-rounds 2
MIMO_API_KEY="$(cat ~/.mimo_key)" cloud/.venv/Scripts/python.exe \
    study-review-agent/review_agent.py \
    --input study-review-agent/inbox/agent-dev-20.json \
    --output study-review-agent/outbox/agent-dev-20.reviewed.json \
    --concurrency 4 --max-rounds 2
```

`--input` 也可以传目录（按文件名顺序处理目录下所有 `*.json`，输出到 `--output` 目录）。
`--limit N` 可用于先试跑前几题。

### 开源答案导入

`queue_questions.py --answers-json answers.json` 可以把已经拿到的开源答案合并进批次：
`answers.json` 支持 `{题干: 答案}` 或
`[{"question": "...", "answer": "...", "source": "...", "license": "...", "key_points": [...]}]`。
匹配上的题自动设 `origin=open-source`、`trusted=true`，复核 Agent 会直接采用。
⚠️ 只搬运 MIT / Apache-2.0 / CC0 等许可明确的答案，并保留 `source` / `license`。

## 输入 / 输出格式

输入（`inbox/*.json`）：

```json
{
  "batch_id": "agent-dev-20",
  "items": [
    {
      "id": "q-xxxxxxxxxx",
      "role": "智能体开发",
      "category": "AI Agent 面试题",
      "difficulty": "",
      "question": "……",
      "answer": "",
      "source": "question_bank:zh_questions.json",
      "license": "MIT"
    }
  ]
}
```

输出（`outbox/*.reviewed.json`）：

```json
{
  "agent": "study-answer-review-agent",
  "threshold": 9,
  "max_rounds": 2,
  "summary": {"total": 20, "passed": 17, "failed": 3, "trusted": 0},
  "items": [
    {
      "id": "q-xxxxxxxxxx",
      "answer": "最终答案",
      "key_points": ["……"],
      "pitfalls": ["……"],
      "follow_ups": ["……"],
      "reviewed": true,
      "review_status": "passed",
      "reviewed_at": "2026-12-18",
      "review": {
        "passed": true,
        "final_scores": [9, 10],
        "rounds": [
          {"round": 1, "answer": "...", "scores": [
            {"score": 9, "reason": "..."}, {"score": 10, "reason": "..."}
          ], "passed": true}
        ],
        "error": ""
      }
    }
  ]
}
```

`failed` 的题 `reviewed: false`，`review.rounds` 里保留每轮两个分数与低分理由，直接看
`final_reasons` 就知道要补什么。

## 并发建议（重要）

- 脚本没有硬编码并发上限，`--concurrency N` 即 **同时处理 N 道题**；每道题内的两次
  评分是顺序调用（所以同时在途的模型请求最多 ≈ N 个）。
- 单次评分调用通常几秒（MIMO flash 实测约 3~8 秒），一道题一轮 2 次评分 ≈ 6~16 秒；
  失败重答会多 1 次写作 + 2 次评分。
- MIMO API 没有公开的 RPM/TPM 数值限制，脚本遇到失败会退避重试，但并发太高容易撞限流。
  **建议：默认 4 并发；稳定后最多 6，不建议超过 8。**
- 首批建议先放 **10~20 题** 试跑（观察失败率/耗时/是否 429），再决定下一批数量。

## 离线单测

```bash
python study-review-agent/test_review_agent.py
```

使用假模型客户端验证：双 9 分通过、失败后重答通过、9 分以下缺理由判无效、
`trusted` 跳过、达到最大轮数失败等。不联网、不花钱。
