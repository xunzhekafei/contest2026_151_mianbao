#!/usr/bin/env python3
"""为「20 并发、每 200 题一节点」的批量写答案/复核生成批次（全部岗位轮询取未处理题）。

排除：study/packs 已有题、study-review-agent/inbox 历史批次、failed-review-queue 中已标记题。
默认跳过算法岗 BAT_interviews 的选择题（题干不含选项/部分依赖图片，无法作为普通口述题处理）。
"""
import argparse
import datetime
import hashlib
import json
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "study-review-agent"))
sys.path.insert(0, str(ROOT / "cloud"))
import question_bank as qb  # noqa: E402
import queue_questions as qq  # noqa: E402

ROLE_ORDER = ("AI 应用开发", "智能体开发", "机器学习工程师", "数据科学家",
              "数据分析师", "前端工程师", "后端开发工程师", "算法工程师")


def make_id(role, question):
    return "q-" + hashlib.sha1((role + "|" + question).encode("utf-8")).hexdigest()[:10]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=200)
    ap.add_argument("--prefix", default="node-01")
    ap.add_argument("--part-size", type=int, default=50)
    ap.add_argument("--include-algo-bat", action="store_true",
                    help="不跳过算法岗 BAT_interviews 选择题")
    ap.add_argument("--roles", default="",
                    help="只处理指定岗位（逗号分隔中文岗位名，默认全部 8 个）")
    args = ap.parse_args()

    records = qq.load_records()
    exclude = qq.existing_questions() | qq.prior_batch_questions()
    fq_path = ROOT / "study-review-agent" / "failed-review-queue.json"
    if fq_path.is_file():
        for it in json.loads(fq_path.read_text(encoding="utf-8")).get("items") or []:
            exclude.add(qq.norm(it.get("question")))
    wanted = [r.strip() for r in args.roles.split(",") if r.strip()] if args.roles else list(ROLE_ORDER)
    bad = [r for r in wanted if r not in ROLE_ORDER]
    if bad:
        raise SystemExit("未知岗位：" + "、".join(bad))
    role_order = tuple(r for r in ROLE_ORDER if r in wanted)
    pools = OrderedDict((role, []) for role in role_order)
    skipped_bat = 0
    for rec in records:
        role = qb.normalize_role(str(rec.get("role") or ""))
        if role not in pools:
            continue
        question = str(rec.get("question") or "").strip()
        key = qq.norm(question)
        if not question or key in exclude:
            continue
        if (role == "算法工程师" and not args.include_algo_bat
                and "BAT_interviews" in str(rec.get("source") or "")):
            skipped_bat += 1
            continue
        exclude.add(key)
        pools[role].append({
            "id": make_id(role, question),
            "role": role,
            "category": str(rec.get("category") or "").strip(),
            "difficulty": str(rec.get("difficulty") or rec.get("level") or "").strip(),
            "question": question,
            "answer": "",
            "key_points": [],
            "pitfalls": [],
            "follow_ups": [],
            "source": "question_bank:" + str(rec.get("_file") or ""),
            "license": "MIT",
            "origin": "ai-draft",
            "reviewed": False,
        })
    # 轮询各岗位取题
    picked = []
    idx = {role: 0 for role in ROLE_ORDER}
    active = [r for r in role_order if pools[r]]
    while len(picked) < args.size and active:
        for role in list(active):
            pool = pools[role]
            i = idx[role]
            if i >= len(pool):
                active.remove(role)
                continue
            picked.append(pool[i])
            idx[role] = i + 1
            if len(picked) >= args.size:
                break
            if idx[role] >= len(pool):
                active.remove(role)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    by_role = {r: sum(1 for x in picked if x["role"] == r) for r in role_order
               if any(x["role"] == r for x in picked)}
    batch = {"batch_id": args.prefix, "role": "全岗位", "count": len(picked),
             "created_at": now, "items": picked}
    inbox = ROOT / "study-review-agent" / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    main_path = inbox / f"{args.prefix}.json"
    main_path.write_bytes((json.dumps(batch, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    parts = []
    for n in range(0, len(picked), args.part_size):
        chunk = picked[n:n + args.part_size]
        part = {"batch_id": f"{args.prefix}-p{len(parts)+1:02d}",
                "parent_node": args.prefix, "role": chunk[0]["role"],
                "count": len(chunk), "created_at": now, "items": chunk}
        p = inbox / f"{args.prefix}-p{len(parts)+1:02d}.json"
        p.write_bytes((json.dumps(part, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        parts.append((p.name, len(chunk), chunk[0]["role"], chunk[-1]["role"]))
    print(f"节点 {args.prefix}: 取 {len(picked)} 题，岗位分布 {by_role}")
    print(f"剩余未处理（按岗位）: " + ", ".join(
        f"{r}={len(pools[r])-idx[r]}" for r in role_order if pools[r]))
    if skipped_bat:
        print(f"算法岗跳过 BAT_interviews 选择题 {skipped_bat} 道")
    for name, n, first, last in parts:
        print(f"  {name}: {n} 题（{first} → {last}）")


if __name__ == "__main__":
    main()
