#!/usr/bin/env python3
"""把 retry-failed-chunk*.reviewed.json 中复查通过的题目重新并入 job packs。"""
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
    stats = {r: Counter() for r in role_pack}
    files = sorted(OUTBOX.glob("retry*-failed-chunk*.reviewed.json"))
    for out_path in files:
        inp_path = INBOX / (out_path.name.replace(".reviewed.json", ".json"))
        if not inp_path.is_file():
            continue
        orig_by_id = {it["id"]: it for it in json.loads(inp_path.read_text(encoding="utf-8"))["items"]}
        data = json.loads(out_path.read_text(encoding="utf-8"))
        for rev in data.get("items") or []:
            role = rev.get("role")
            pack = role_pack.get(role)
            if not pack:
                continue
            rv = rev.get("review") or {}
            if not (rv.get("passed") is True and rev.get("reviewed") is True):
                stats[role]["failed_still"] += 1
                continue
            qs = pack["questions"]
            if any(q.get("id") == rev.get("id") for q in qs):
                stats[role]["dup_skip"] += 1
                continue
            orig = orig_by_id.get(rev.get("id"), {})
            rounds = rv.get("rounds") or []
            rewritten = len(rounds) > 1 or collapse(rev.get("answer")) != collapse(orig.get("answer"))
            origin = orig.get("origin") or "ai-draft"
            if rewritten:
                origin = "ai-draft"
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
                "origin": origin,
                "review_method": "dual-score-agent" if rewritten else orig.get("review_method") or "open-source-import",
                "reviewed": True,
                "reviewed_at": rev.get("reviewed_at") or today,
                "verified_at": today,
                "verified_scores": rv.get("final_scores") or [],
            }
            opts = rev.get("options") or orig.get("options")
            if opts:
                item["options"] = opts
            qs.append(item)
            stats[role]["passed"] += 1
    for p, d in packs.items():
        d["updated_at"] = today
        p.write_bytes((json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    for role, st in stats.items():
        if st:
            print(f"{role}: {dict(st)} -> 题单 {len(role_pack[role]['questions'])} 题")


if __name__ == "__main__":
    main()
