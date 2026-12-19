#!/usr/bin/env python3
"""汇总 outbox 里尚未通过的题，生成待复核队列（第一轮全部做完后再统一复评）。

用法（从仓库根目录）：
    python tools/collect_failed_reviews.py
    python tools/collect_failed_reviews.py --dir study-review-agent/outbox \\
        --json study-review-agent/failed-review-queue.json \\
        --md study-review-agent/failed-review-queue.md

规则：
- 扫描 outbox 下全部 *.reviewed.json；
- 同一题干只要在任意批次里通过过一次，就不算未通过（复评通过后会自动移出队列）；
- 未通过的题保留最近一次答案与历次评分/理由，输出格式可直接作为 review_agent.py 的 --input。
"""
import argparse
import datetime
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTBOX = ROOT / "study-review-agent" / "outbox"
DEFAULT_JSON = ROOT / "study-review-agent" / "failed-review-queue.json"
DEFAULT_MD = ROOT / "study-review-agent" / "failed-review-queue.md"

_PUNCT_RE = re.compile(r"[\W_]+", re.UNICODE)
KEEP_FIELDS = (
    "id", "role", "category", "difficulty", "question", "answer",
    "key_points", "pitfalls", "follow_ups", "source", "license",
    "origin", "reviewed", "options",
)


def norm(text):
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    return _PUNCT_RE.sub("", text)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as error:  # noqa: BLE001
        print(f"[warn] 读取 {path.name} 失败：{error}")
        return None


def scan(outbox_dir):
    passed = set()
    failed = {}
    files = sorted(Path(outbox_dir).glob("*.reviewed.json"))
    for path in files:
        data = _read_json(path)
        if not isinstance(data, dict):
            continue
        batch_name = str(data.get("batch_id") or path.name)
        for item in data.get("items") or []:
            if not isinstance(item, dict):
                continue
            question = str(item.get("question") or "").strip()
            if not question:
                continue
            key = norm(question)
            review = item.get("review") or {}
            if review.get("passed") is True or item.get("review_status") == "trusted-open-source":
                passed.add(key)
                continue
            # 未通过：记录最近一次尝试（按 finished_at 排序，越晚越新）
            finished = str(review.get("finished_at") or "")
            record = {
                "batch": batch_name,
                "finished_at": finished,
                "status": str(review.get("status") or item.get("review_status") or "failed"),
                "final_scores": review.get("final_scores") or [],
                "final_reasons": [str(r) for r in (review.get("final_reasons") or []) if r],
                "rounds": len(review.get("rounds") or []),
                "error": str(review.get("error") or ""),
            }
            prev = failed.get(key)
            if prev is None or finished >= prev["_latest"]:
                history = list(prev["item"]["fail_history"]) if prev else []
                if prev and prev["item"].get("last_batch") != batch_name:
                    history.append({k: v for k, v in prev["item"]["last_attempt"].items()})
                clean = {field: item.get(field) for field in KEEP_FIELDS if field in item}
                clean["reviewed"] = False
                clean["fail_history"] = history
                clean["last_batch"] = batch_name
                clean["last_attempt"] = record
                failed[key] = {"_latest": finished, "item": clean}

    items = []
    for entry in failed.values():
        if entry["_latest"] and entry["item"]["question"] and norm(entry["item"]["question"]) in passed:
            continue
        items.append({k: v for k, v in entry["item"].items()})
    # 过滤掉后来已通过的
    items = [it for it in items if norm(it["question"]) not in passed]
    items.sort(key=lambda it: (str(it.get("role") or ""), str(it.get("id") or "")))
    return items, [p.name for p in files]


def write_outputs(items, files, json_path, md_path):
    now = datetime.datetime.now().isoformat(timespec="seconds")
    by_role = dict(sorted(Counter(str(it.get("role") or "") for it in items).items()))
    payload = {
        "agent": "study-answer-review-agent",
        "purpose": "failed-pending-retry",
        "updated_at": now,
        "source_files": files,
        "summary": {"failed": len(items), "by_role": by_role},
        "items": items,
    }
    json_path = Path(json_path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    lines = [
        "# 待复核（未通过）题目队列",
        "",
        f"> 自动生成于 {now}，来源：`study-review-agent/outbox/*.reviewed.json`；",
        "> 第一轮全部完成后，用 `review_agent.py --input study-review-agent/failed-review-queue.json --max-rounds 3` 统一复评。",
        "",
        f"共 **{len(items)}** 题：" + "、".join(f"{k} {v}" for k, v in by_role.items()),
        "",
        "| 岗位 | 题号 | 题目 | 最近分数 | 最近批次 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for it in items:
        attempt = it.get("last_attempt") or {}
        scores = "/".join(str(s) for s in (attempt.get("final_scores") or [])) or "-"
        question = str(it.get("question") or "").replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {it.get('role', '')} | `{it.get('id', '')}` | {question} | {scores} | {it.get('last_batch', '')} |")
    lines.append("")
    Path(md_path).write_bytes("\n".join(lines).encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description="汇总未通过的复核题，生成待复核队列")
    parser.add_argument("--dir", default=str(DEFAULT_OUTBOX), help="outbox 目录")
    parser.add_argument("--json", default=str(DEFAULT_JSON), help="输出 JSON")
    parser.add_argument("--md", default=str(DEFAULT_MD), help="输出 Markdown 清单")
    args = parser.parse_args()
    items, files = scan(args.dir)
    write_outputs(items, files, args.json, args.md)
    print(f"已汇总 {len(items)} 道未通过题 -> {args.json} / {args.md}")


if __name__ == "__main__":
    main()
