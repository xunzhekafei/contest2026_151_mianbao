#!/usr/bin/env python3
"""把复核 Agent 通过的题目按岗位合并进 `study/packs/<role-slug>-verified.json`。

用法（从仓库根目录）：
    python tools/merge_reviewed_to_packs.py study-review-agent/outbox/xxx.reviewed.json [...]
    python tools/merge_reviewed_to_packs.py study-review-agent/outbox/*.reviewed.json --dry-run

规则：
- 只取 `review.passed == True`（或 `trusted-open-source`）且答案非空的题；
- 按题干（压标点/大小写）去重，已存在于任意 study/packs 题单的跳过；
- 每个岗位一个题单文件，id 形如 `frontend-verified`，标题「前端工程师 · 复核精选题」；
- 只写学习页需要的字段，不把整段 review 过程塞进题单。
"""
import argparse
import datetime
import json
import re
import sys
import unicodedata
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKS_DIR = ROOT / "study" / "packs"

ROLE_SLUGS = {
    "AI 应用开发": "ai-app",
    "智能体开发": "agent",
    "机器学习工程师": "ml",
    "数据科学家": "data-scientist",
    "数据分析师": "data-analyst",
    "前端工程师": "frontend",
    "后端开发工程师": "backend",
    "算法工程师": "algorithm",
}

PACK_FIELDS = (
    "id", "role", "category", "difficulty", "question", "answer",
    "key_points", "pitfalls", "follow_ups", "source", "license",
    "origin", "review_method", "reviewed", "reviewed_at",
)

_PUNCT_RE = re.compile(r"[\W_]+", re.UNICODE)


def norm(text):
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    return _PUNCT_RE.sub("", text)


def _read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)


def existing_questions():
    seen = set()
    if PACKS_DIR.is_dir():
        for path in sorted(PACKS_DIR.glob("*.json")):
            try:
                pack = _read_json(path)
            except Exception:  # noqa: BLE001
                continue
            for q in pack.get("questions") or []:
                if isinstance(q, dict) and q.get("question"):
                    seen.add(norm(q["question"]))
    return seen


def is_passed(item):
    review = item.get("review") or {}
    if review.get("passed") is True:
        return True
    return item.get("review_status") == "trusted-open-source" and bool(item.get("answer"))


def clean_item(item, today):
    out = {}
    for field in PACK_FIELDS:
        if field in item:
            out[field] = item[field]
    out.setdefault("key_points", [])
    out.setdefault("pitfalls", [])
    out.setdefault("follow_ups", [])
    out.setdefault("source", "question_bank")
    out.setdefault("license", "MIT")
    origin = out.get("origin") or "ai-draft"
    out["origin"] = origin if origin in ("ai-draft", "open-source", "manual") else "ai-draft"
    out["review_method"] = "dual-score-agent"
    out["reviewed"] = True
    out["reviewed_at"] = str(item.get("reviewed_at") or today)
    # 固定字段顺序，方便 diff
    ordered = {field: out[field] for field in PACK_FIELDS if field in out}
    return ordered


def load_items(paths):
    items = []
    for raw_path in paths:
        data = _read_json(Path(raw_path))
        if isinstance(data, dict):
            data = data.get("items") or data.get("questions") or []
        if not isinstance(data, list):
            raise SystemExit(f"无法解析输入：{raw_path}")
        items.extend(it for it in data if isinstance(it, dict))
    return items


def merge(paths, dry_run=False):
    today = datetime.date.today().isoformat()
    seen = existing_questions()
    by_role = OrderedDict()
    skipped = 0
    for item in load_items(paths):
        if not is_passed(item) or not str(item.get("answer") or "").strip():
            skipped += 1
            continue
        question = str(item.get("question") or "").strip()
        key = norm(question)
        if not question or key in seen:
            skipped += 1
            continue
        role = str(item.get("role") or "").strip()
        slug = ROLE_SLUGS.get(role)
        if not slug:
            print(f"[warn] 未知岗位「{role}」，跳过：{question[:40]}", file=sys.stderr)
            skipped += 1
            continue
        seen.add(key)
        by_role.setdefault(role, []).append(clean_item(item, today))

    summary = []
    for role, new_items in by_role.items():
        slug = ROLE_SLUGS[role]
        pack_id = f"{slug}-verified"
        path = PACKS_DIR / f"{pack_id}.json"
        if path.is_file():
            pack = _read_json(path)
            questions = list(pack.get("questions") or [])
            pack["title"] = f"{role} · 岗位精选题"
            pack["description"] = ("来自题库的岗位题目，适合口述自测与知识复习；"
                                   "参考答案来自 MIT 开源题库或经双评分复核通过。")
        else:
            pack = {
                "pack_id": pack_id,
                "title": f"{role} · 岗位精选题",
                "role": role,
                "description": ("来自题库的岗位题目，适合口述自测与知识复习；"
                                "参考答案来自 MIT 开源题库或经双评分复核通过。"),
                "version": 1,
                "created_at": today,
                "questions": [],
            }
            questions = []
        all_ids = {str(q.get("id") or "") for q in questions}
        added = []
        for item in new_items:
            qid = str(item.get("id") or "")
            if not qid or qid in all_ids:
                skipped += 1
                continue
            all_ids.add(qid)
            added.append(item)
        if not added:
            continue
        questions.extend(added)
        pack["questions"] = questions
        pack["updated_at"] = today
        if not dry_run:
            _write_json(path, pack)
        summary.append((pack_id, role, len(added), len(questions)))

    verb = "将写入" if dry_run else "已写入"
    for pack_id, role, added, total in summary:
        print(f"{verb} study/packs/{pack_id}.json：{role} +{added} 题（共 {total} 题）")
    if not summary:
        print("没有可合并的新通过题目")
    print(f"跳过 {skipped} 题（未通过/重复/缺答案）")


def main():
    parser = argparse.ArgumentParser(description="把复核通过的题目按岗位合并进 study/packs")
    parser.add_argument("inputs", nargs="+", help="reviewed JSON 文件（可多个）")
    parser.add_argument("--dry-run", action="store_true", help="只打印结果，不写文件")
    args = parser.parse_args()
    merge(args.inputs, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
