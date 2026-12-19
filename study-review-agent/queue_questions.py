#!/usr/bin/env python3
"""从现有题库按「岗位 + 数量」取题，生成复核 Agent 的输入批次（inbox/*.json）。

用法（从仓库根目录）：
    python study-review-agent/queue_questions.py --role "AI 应用开发" --count 30 \
        --out study-review-agent/inbox/ai-app-batch2.json
    python study-review-agent/queue_questions.py --role "智能体开发" --count 20 --shuffle --seed 7 ...
    python study-review-agent/queue_questions.py --list-roles

默认跳过 `study/packs/*.json` 里已经有的题，以及 `study-review-agent/inbox/*.json`
里之前批次出过的题（去重按题干压标点后比较；`--include-existing` 可两者都不跳过）。
如果某些题已经从开源仓库找到了答案，可以用 `--answers-json` 带进来：
JSON 可以是 {题干: 答案} 或 [{question, answer, source, license, key_points?}, ...]，
匹配上的题会自动填入 answer / origin=open-source / trusted=true（复核 Agent 会直接采用）。
"""
import argparse
import datetime
import hashlib
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cloud"))
import question_bank as qb  # noqa: E402  （stdlib-only 模块）

PACKS_DIR = ROOT / "study" / "packs"
_PUNCT_RE = re.compile(r"[\W_]+", re.UNICODE)


def norm(text):
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    return _PUNCT_RE.sub("", text)


def load_records():
    """按 BANK_FILES 白名单读取题库，并保留文件名作为 source。"""
    out = []
    data_dir = ROOT / "question_bank" / "data"
    for name in qb.BANK_FILES:
        path = data_dir / name
        if not path.is_file():
            continue
        try:
            records = json.loads(path.read_text(encoding="utf-8"))
        except Exception as error:  # noqa: BLE001
            print(f"[warn] 读取 {path.name} 失败：{error}", file=sys.stderr)
            continue
        if not isinstance(records, list):
            continue
        for rec in records:
            if isinstance(rec, dict):
                item = dict(rec)
                item["_file"] = name
                out.append(item)
    return out


def existing_questions():
    seen = set()
    if PACKS_DIR.is_dir():
        for path in sorted(PACKS_DIR.glob("*.json")):
            try:
                pack = json.loads(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            for q in pack.get("questions") or []:
                if isinstance(q, dict) and q.get("question"):
                    seen.add(norm(q["question"]))
    return seen


def prior_batch_questions():
    """inbox 里历史批次出过的题（含未通过的），避免下一轮重复取到。"""
    seen = set()
    inbox_dir = Path(__file__).resolve().parent / "inbox"
    if not inbox_dir.is_dir():
        return seen
    for path in sorted(inbox_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        items = data.get("items") if isinstance(data, dict) else data
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("question"):
                seen.add(norm(item["question"]))
    return seen


def load_answers(path):
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    if isinstance(data, dict):
        for question, answer in data.items():
            if isinstance(answer, str):
                out[norm(question)] = {"answer": answer}
            elif isinstance(answer, dict):
                out[norm(question)] = dict(answer)
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get("question"):
                out[norm(item["question"])] = dict(item)
    return out


def list_roles():
    records = load_records()
    counts = {}
    for rec in records:
        canonical = qb.normalize_role(str(rec.get("role") or ""))
        if canonical:
            counts[canonical] = counts.get(canonical, 0) + 1
    for role, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"{count:6d}  {role}")


def make_id(role, question):
    digest = hashlib.sha1((role + "|" + question).encode("utf-8")).hexdigest()[:10]
    return "q-" + digest


def main():
    parser = argparse.ArgumentParser(description="按岗位和数量生成学习题单的待复核批次")
    parser.add_argument("--list-roles", action="store_true", help="只列出题库岗位与题量")
    parser.add_argument("--role", help="岗位名（支持别名，如 AI 应用开发 / 智能体开发）")
    parser.add_argument("--all-roles", action="store_true",
                        help="对题库里全部岗位各取 --per-role 道（忽略 --role）")
    parser.add_argument("--per-role", type=int, default=2,
                        help="配合 --all-roles：每个岗位取几道（默认 2）")
    parser.add_argument("--count", type=int, default=30, help="取题数量")
    parser.add_argument("--out", help="输出 inbox JSON 路径")
    parser.add_argument("--batch-id", help="批次 id（默认 role + 数量）")
    parser.add_argument("--category", default="", help="只取类别包含该子串的题")
    parser.add_argument("--shuffle", action="store_true", help="按 seed 打乱顺序")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--include-existing", action="store_true",
                        help="不跳过 study/packs 里已有的题和 inbox 历史批次的题")
    parser.add_argument("--answers-json", default="",
                        help="开源答案 JSON（{题干: 答案} 或对象数组），匹配上的题直接带答案")
    args = parser.parse_args()

    if args.list_roles:
        list_roles()
        return
    if not args.out:
        raise SystemExit("需要 --out（或使用 --list-roles）")
    if not args.all_roles and not args.role:
        raise SystemExit("需要 --role 或 --all-roles")

    records = load_records()
    exclude = set() if args.include_existing else (existing_questions() | prior_batch_questions())
    answers = load_answers(args.answers_json)

    if args.all_roles:
        roles = sorted({qb.normalize_role(str(r.get("role") or "")) for r in records}
                       - {""})
        targets = [(role, max(1, int(args.per_role))) for role in roles]
        scope_label = "全岗位"
    else:
        canonical = qb.normalize_role(args.role)
        if not canonical:
            raise SystemExit(f"无法把岗位「{args.role}」映射到题库岗位；可先 --list-roles 查看")
        targets = [(canonical, max(1, int(args.count)))]
        scope_label = canonical

    seen = set(exclude)
    items = []
    remaining = 0
    for role_index, (canonical, count) in enumerate(targets):
        candidates = []
        for rec in records:
            if qb.normalize_role(str(rec.get("role") or "")) != canonical:
                continue
            if args.category and args.category.lower() not in str(rec.get("category") or "").lower():
                continue
            question = str(rec.get("question") or "").strip()
            key = norm(question)
            if not question or key in seen:
                continue
            seen.add(key)
            candidates.append(rec)
        if args.shuffle:
            random.Random(args.seed + role_index).shuffle(candidates)
        picked = candidates[:count]
        remaining += max(0, len(candidates) - len(picked))
        if len(picked) < count:
            print(f"[warn] 岗位「{canonical}」可用的新题只有 {len(picked)} 道，少于请求的 {count} 道",
                  file=sys.stderr)
        for rec in picked:
            question = str(rec.get("question") or "").strip()
            item = {
                "id": make_id(canonical, question),
                "role": canonical,
                "category": str(rec.get("category") or "").strip(),
                "difficulty": str(rec.get("difficulty") or "").strip(),
                "question": question,
                "answer": "",
                "key_points": [],
                "pitfalls": [],
                "follow_ups": [],
                "source": "question_bank:" + rec.get("_file", ""),
                "license": "MIT",
                "origin": "ai-draft",
                "reviewed": False,
            }
            answer = answers.get(norm(question))
            if answer:
                item["answer"] = str(answer.get("answer") or "").strip()
                item["origin"] = "open-source"
                item["trusted"] = True
                if answer.get("source"):
                    item["source"] = str(answer["source"])
                if answer.get("license"):
                    item["license"] = str(answer["license"])
                for field in ("key_points", "pitfalls", "follow_ups"):
                    if isinstance(answer.get(field), list):
                        item[field] = answer[field]
            items.append(item)

    default_id = (f"all-roles-{args.per_role}each" if args.all_roles
                  else f"{scope_label}-{len(items)}")
    batch_id = args.batch_id or default_id
    batch = {
        "batch_id": batch_id,
        "role": scope_label,
        "count": len(items),
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "items": items,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(batch, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    print(f"已生成 {out_path}：{len(items)} 题（{scope_label}"
          + (f"，题库剩余 {remaining} 道可继续取" if remaining else "")
          + "）")


if __name__ == "__main__":
    main()
