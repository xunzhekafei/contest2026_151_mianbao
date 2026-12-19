#!/usr/bin/env python3
"""把 source-verify-*.reviewed.json 的检验结果应用回 study/packs/*-verified.json。

规则（对应 2026-12-19 用户选择：先验现有 479 题，双评分 + 未过重写一轮）：
- 通过且未重写（第 1 轮即双 ≥9）：保留原开源答案与 origin=open-source，仅补 verified 标记；
- 通过但经过重写（第 2 轮通过）：用重写后的答案/要点，origin=ai-draft、review_method=dual-score-agent；
- 未通过/报错：从题单移除（理由保留在 failed-review-queue.json/.md 等待复盘）。
"""
import argparse
import datetime
import glob
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKS = ROOT / "study" / "packs"
OUTBOX = ROOT / "study-review-agent" / "outbox"


def collapse(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pattern", default="source-verify-chunk*.reviewed.json")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    files = sorted(OUTBOX.glob(args.pattern))
    if not files:
        raise SystemExit("没有找到检验结果文件")
    today = datetime.date.today().isoformat()
    # role -> pack json
    packs = {}
    pack_by_role = {}
    for p in sorted(PACKS.glob("*-verified.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        packs[p] = d
        pack_by_role[d.get("role")] = d
    stats = {role: Counter() for role in pack_by_role}
    reviewed_count = 0
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        for it in data.get("items") or []:
            reviewed_count += 1
            role = it.get("role")
            pack = pack_by_role.get(role)
            if not pack:
                print("[warn] 未知岗位", role, it.get("id"))
                continue
            qs = pack["questions"]
            idx = next((i for i, q in enumerate(qs) if q.get("id") == it.get("id")), None)
            if idx is None:
                stats[role]["missing"] += 1
                continue
            existing = qs[idx]
            rv = it.get("review") or {}
            passed = rv.get("passed") is True and it.get("reviewed") is True
            if not passed:
                stats[role]["failed_removed"] += 1
                qs.pop(idx) if not args.dry_run else None
                if args.dry_run:
                    # dry-run 下也标记一下避免后续索引错位影响统计：直接移除副本
                    pass
                continue
            rounds = rv.get("rounds") or []
            rewritten = len(rounds) > 1 or collapse(it.get("answer")) != collapse(existing.get("answer"))
            existing["verified_at"] = today
            existing["verified_scores"] = rv.get("final_scores") or []
            if rewritten:
                existing["answer"] = it.get("answer") or existing.get("answer")
                existing["key_points"] = it.get("key_points") or existing.get("key_points")
                existing["pitfalls"] = it.get("pitfalls") or []
                existing["follow_ups"] = it.get("follow_ups") or []
                existing["origin"] = "ai-draft"
                existing["review_method"] = "dual-score-agent"
                existing["reviewed"] = True
                existing["reviewed_at"] = it.get("reviewed_at") or today
                stats[role]["passed_rewritten"] += 1
            else:
                stats[role]["passed_unchanged"] += 1
    if args.dry_run:
        # dry-run 没有真正删题，需重新计算删除数不精确；仅做流程验证
        print("dry-run: 不写文件")
    else:
        for p, d in packs.items():
            p.write_bytes((json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print("检验结果题数:", reviewed_count)
    for role, st in stats.items():
        total = sum(st.values())
        print(f"- {role}: {dict(st)} (合计 {total})")
        if not args.dry_run:
            pack = pack_by_role[role]
            print(f"  题单剩余 {len(pack['questions'])} 题")


if __name__ == "__main__":
    main()
