#!/usr/bin/env python3
"""把 source-fresh-*.reviewed.json 中通过检验的剩余开源答案按岗位并入 study/packs/*-verified.json。

- 通过且首轮未重写：保留输入原始答案（保留代码换行），origin=open-source；
- 通过但经重写（第 2 轮）：用重写后的答案/要点，origin=ai-draft、review_method=dual-score-agent；
- 未通过/报错：不入库，由 collect_failed_reviews.py 汇总。
"""
import datetime
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INBOX = ROOT / "study-review-agent" / "inbox"
OUTBOX = ROOT / "study-review-agent" / "outbox"
PACKS = ROOT / "study" / "packs"


def collapse(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def main():
    today = datetime.date.today().isoformat()
    packs = {}
    role_pack = {}
    for p in sorted(PACKS.glob("*-verified.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        packs[p] = d
        role_pack[d.get("role")] = d
    stats = {role: Counter() for role in role_pack}
    total = 0
    for inp in sorted(INBOX.glob("source-fresh-chunk*.json")):
        out_path = OUTBOX / (inp.stem + ".reviewed.json")
        if not out_path.is_file():
            print("[warn] 缺少结果文件", out_path.name)
            continue
        in_items = {it["id"]: it for it in json.loads(inp.read_text(encoding="utf-8"))["items"]}
        out_data = json.loads(out_path.read_text(encoding="utf-8"))
        for rev in out_data.get("items") or []:
            total += 1
            role = rev.get("role")
            pack = role_pack.get(role)
            if not pack:
                print("[warn] 未知岗位", role)
                continue
            orig = in_items.get(rev.get("id"), {})
            rv = rev.get("review") or {}
            passed = rv.get("passed") is True and rev.get("reviewed") is True
            if not passed:
                stats[role]["failed"] += 1
                continue
            qs = pack["questions"]
            if any(q.get("id") == rev.get("id") for q in qs):
                stats[role]["dup_skip"] += 1
                continue
            rounds = rv.get("rounds") or []
            rewritten = len(rounds) > 1 or collapse(rev.get("answer")) != collapse(orig.get("answer"))
            item = {
                "id": rev.get("id"),
                "role": role,
                "category": rev.get("category") or orig.get("category") or "",
                "difficulty": rev.get("difficulty") or orig.get("difficulty") or "",
                "question": rev.get("question") or orig.get("question") or "",
                "answer": (rev.get("answer") if rewritten else orig.get("answer")) or rev.get("answer") or "",
                "key_points": ((rev.get("key_points") if rewritten else orig.get("key_points")) or rev.get("key_points") or [])[:4],
                "pitfalls": ((rev.get("pitfalls") if rewritten else orig.get("pitfalls")) or []),
                "follow_ups": ((rev.get("follow_ups") if rewritten else orig.get("follow_ups")) or []),
                "source": rev.get("source") or orig.get("source") or "question_bank",
                "license": rev.get("license") or orig.get("license") or "MIT",
                "origin": "ai-draft" if rewritten else "open-source",
                "review_method": "dual-score-agent" if rewritten else "open-source-import",
                "reviewed": True,
                "reviewed_at": (rev.get("reviewed_at") or today) if rewritten else (orig.get("reviewed_at") or today),
                "verified_at": today,
                "verified_scores": rv.get("final_scores") or [],
            }
            opts = rev.get("options") or orig.get("options")
            if opts:
                item["options"] = opts
            qs.append(item)
            stats[role]["passed_rewritten" if rewritten else "passed_unchanged"] += 1
    for p, d in packs.items():
        d["updated_at"] = today
        p.write_bytes((json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print("处理检验结果", total)
    for role, st in stats.items():
        if st:
            print(f"- {role}: {dict(st)} -> 题单 {len(role_pack[role]['questions'])} 题")


if __name__ == "__main__":
    main()
