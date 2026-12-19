#!/usr/bin/env python3
"""给固定题目学习包补「参考答案 + 要点 + 易错点 + 追问」。

用法（从仓库根目录）：
    cloud/.venv/Scripts/python.exe tools/generate_study_pack.py study/packs/ai-app-basic-30.json
    （密钥读仓库根目录 .env 的 DEEPSEEK_API_KEY）

只补 answer 为空的题目；已有答案的不覆盖。生成结果写回原文件，origin=ai-draft、
reviewed=false，待人工审校后再改 reviewed=true。
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

try:
    from llm_compat import AnthropicCompatClient as OpenAI
except Exception as exc:  # pragma: no cover
    raise SystemExit("需要 cloud/.venv 里的 requests 包：" + str(exc))

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cloud"))
from model_config import text_config  # noqa: E402

_TEXT_CFG = text_config()
BASE_URL = _TEXT_CFG["base_url"]
MODEL = _TEXT_CFG["model"]
BATCH = 3

SYSTEM = """你是 AI 应用开发方向的技术面试辅导老师。请根据给定的题目，写一份适合「口述自测 / 知识复习」的参考答案。
要求：
1. 每个题目输出一个 JSON 对象，字段：
   - id：原样抄回题目 id
   - answer：150~260 字的中文参考回答，先给结论再展开，口语化但专业
   - key_points：3~5 条答题要点，每条 10~30 字
   - pitfalls：1~3 条常见误区或容易漏掉的点，每条 10~35 字
   - follow_ups：1~2 条面试官可能的追问
2. 内容必须准确、克制，不要编造不存在的论文、数据或版本号；不确定的细节用有条件表述。
3. 只输出 JSON 数组，不要 Markdown 代码围栏，不要任何解释文字。
4. 数组顺序和 id 必须与输入一一对应。"""


def parse_array(text):
    if not text:
        return None
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, list) else None


def generate_batch(client, items):
    payload = [{"id": q["id"], "question": q["question"],
                "category": q.get("category", ""), "difficulty": q.get("difficulty", "")}
               for q in items]
    user = ("请为下面这些题目各写一份复习参考（严格按 JSON 数组返回）：\n"
            + json.dumps(payload, ensure_ascii=False, indent=1))
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": user}],
        temperature=0.35,
        max_tokens=2600,
    )
    text = resp.choices[0].message.content or ""
    return parse_array(text) or []


def clean_text(value, limit):
    if not isinstance(value, str):
        return ""
    text = re.sub(r"\s+", " ", value).strip()
    return text[:limit]


def clean_list(value, limit, max_items):
    if not isinstance(value, list):
        return []
    out = []
    for item in value[:max_items]:
        text = clean_text(item, limit)
        if text:
            out.append(text)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pack")
    parser.add_argument("--force", action="store_true", help="覆盖已有答案")
    args = parser.parse_args()

    key = text_config()["api_key"]
    if not key:
        raise SystemExit("缺少 DEEPSEEK_API_KEY（请在仓库根目录 .env 填写）")
    with open(args.pack, encoding="utf-8") as fh:
        pack = json.load(fh)

    todo = [q for q in pack["questions"]
            if args.force or not str(q.get("answer", "")).strip()]
    if not todo:
        print("没有需要生成答案的题目")
        return

    client = OpenAI(api_key=key, base_url=BASE_URL, timeout=120.0, max_retries=1)
    by_id = {q["id"]: q for q in pack["questions"]}
    for start in range(0, len(todo), BATCH):
        batch = todo[start:start + BATCH]
        print(f"[{start + len(batch)}/{len(todo)}] 生成 {', '.join(q['id'] for q in batch)} ...",
              flush=True)
        results = []
        for attempt in range(3):
            try:
                results = generate_batch(client, batch)
            except Exception as error:
                print("  调用失败：", error, flush=True)
                results = []
            if len(results) >= len(batch):
                break
            time.sleep(2)
        res_by_id = {str(item.get("id", "")): item for item in results if isinstance(item, dict)}
        for q in batch:
            item = res_by_id.get(q["id"], {})
            answer = clean_text(item.get("answer"), 700)
            points = clean_list(item.get("key_points"), 80, 5)
            if not answer or len(points) < 2:
                print("  跳过（模型没给出可用答案）：", q["id"], flush=True)
                continue
            q["answer"] = answer
            q["key_points"] = points
            q["pitfalls"] = clean_list(item.get("pitfalls"), 90, 3)
            q["follow_ups"] = clean_list(item.get("follow_ups"), 100, 2)
            q["origin"] = "ai-draft"
            q["reviewed"] = False
            by_id[q["id"]] = q
        with open(args.pack, "w", encoding="utf-8") as fh:
            json.dump(pack, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    missing = [q["id"] for q in pack["questions"] if not str(q.get("answer", "")).strip()]
    print("完成；仍缺答案：", missing or "无")
    if missing:
        sys.exit(1)


if __name__ == "__main__":
    main()
