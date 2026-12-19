#!/usr/bin/env python3
"""审计题目来源仓库里有多少原题自带答案（只读本地已 clone 的仓库，不联网）。"""
import json, re, sys, unicodedata
from pathlib import Path

REPO = Path(r"d:/面包包/contest2026_151_mianbao")
SRC = Path(r"C:/Users/18137/AppData/Local/Temp/src_banks_check_20261218")
PUNCT = re.compile(r"[\W_]+", re.UNICODE)
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF☀-➿️]")
MD_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
TAG = re.compile(r"<[^>]+>")

def norm(s):
    return PUNCT.sub("", unicodedata.normalize("NFKC", str(s or "")).lower())

def clean(s):
    s = MD_LINK.sub(r"\1", EMOJI.sub("", str(s)))
    s = TAG.sub(" ", s)
    s = re.sub(r"[#*`>\-—]+", " ", s)
    s = re.sub(r"^\s*\d+(?:[.\-、]\d+)*[.\-、]?\s*", "", s)
    s = re.sub(r"^[0-9]+-[^\d]*", "", s)
    s = re.sub(r"^\s*[Qq]\d+\s*[：:.、]\s*", "", s)
    return " ".join(s.split()).strip(" .：:")

def plain_len(body):
    t = TAG.sub(" ", body)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"[\s#*`>\-—|]", "", t)
    return len(t)

def parse_level_blocks(text, heading_re, same_level_re):
    """按指定标题切块；same_level_re 匹配到下一个同级（或更高级）标题才结束，避免被答案内小标题截断。"""
    blocks = []
    cur = None
    for line in text.splitlines():
        m = heading_re.match(line)
        if m:
            if cur is not None:
                blocks.append((cur[0], "\n".join(cur[1])))
            cur = [m.group(1), []]
            continue
        if cur is not None and same_level_re.match(line):
            blocks.append((cur[0], "\n".join(cur[1])))
            cur = None
            continue
        if cur is not None:
            cur[1].append(line)
    if cur is not None:
        blocks.append((cur[0], "\n".join(cur[1])))
    return blocks

def load_bank():
    recs = []
    for f in ("zh_questions.json","ai_questions.json","fe_questions.json","backend_questions.json","algorithm_questions.json"):
        for r in json.loads((REPO/"question_bank"/"data"/f).read_text(encoding="utf-8")):
            r = dict(r); r["_file"] = f; recs.append(r)
    return recs

def build_ai_guide():
    m = {}
    for md in sorted((SRC/"ai-guide"/"docs").glob("*/README.md")):
        if any(x in md.as_posix() for x in ("16-resume-interview-tips","27-project-experience")):
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        blocks = parse_level_blocks(
            text,
            re.compile(r"^###\s*Q\d+\s*[:：.、]\s*(.+)$"),
            re.compile(r"^(?:###\s*Q\d+\s*[:：.、]|##\s)"),
        )
        for head, body in blocks:
            k = norm(clean(head))
            if plain_len(body) >= 30:
                m.setdefault(k, body)
    return m

def build_agent_guide():
    m = {}
    files = sorted((SRC/"agent-guide"/"docs"/"01-面试八股文").glob("*.md")) + [SRC/"agent-guide"/"docs"/"06-面试问答集"/"README.md"]
    for md in files:
        if not md.is_file(): continue
        text = md.read_text(encoding="utf-8", errors="replace")
        # ## N. 主题：答案含其下 ### 小节，直到下一个 ##
        for head, body in parse_level_blocks(
                text,
                re.compile(r"^##\s+(?:\d+(?:\.\d+)*\s*[.、]?\s*)?(.+)$"),
                re.compile(r"^##\s")):
            k = norm(clean(head))
            if k and plain_len(body) >= 50:
                m.setdefault(k, body)
        # ### Qn：题干：直到下一个 ### 或 ##
        for head, body in parse_level_blocks(
                text,
                re.compile(r"^###\s*Q\d+\s*[：:]\s*(.+)$"),
                re.compile(r"^#{2,3}\s")):
            k = norm(clean(head))
            if k and plain_len(body) >= 30:
                m.setdefault(k, body)
    return m

def build_nanobot():
    m = {}
    p = SRC/"nanobot"/"docs"/"13-interview-bagua"/"README.md"
    text = p.read_text(encoding="utf-8", errors="replace")
    for head, body in parse_level_blocks(
            text,
            re.compile(r"^###\s*Q\d+\s*[.、:：]\s*(.+)$"),
            re.compile(r"^###\s*Q\d+|^##\s")):
        k = norm(clean(head))
        if plain_len(body) >= 30: m.setdefault(k, body)
    return m

def build_bat():
    specs = [("Python面试题及答案.md", "AI 应用开发"), ("前端面试题及答案.md", "前端工程师"), ("机器学习.md", "算法工程师")]
    m = {}
    pat = re.compile(r"^\s*#{2,6}\s*(?:\d+\s*[、. ]\s*)?(.+)$")
    stop = re.compile(r"^\s*#{1,3}\s")
    for fn, role in specs:
        p = SRC/"bat"/fn
        if not p.is_file(): continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for head, body in parse_level_blocks(text, pat, stop):
            k = norm(clean(head))
            if plain_len(body) >= 8:
                m.setdefault((role, k), body)
    return m

def build_fei():
    m = {}
    skip = ("09.面试复盘","02.数据结构与算法","13.实战篇")
    for md in sorted((SRC/"fei").glob("*/*.md")):
        if any(s in md.relative_to(SRC/"fei").as_posix() for s in skip): continue
        text = md.read_text(encoding="utf-8", errors="replace")
        for head, body in parse_level_blocks(text, re.compile(r"^##\s+(.+)$"), re.compile(r"^##\s")):
            k = norm(clean(head))
            if plain_len(body) >= 20: m.setdefault(k, body)
    return m

def build_feguide():
    m = {}
    for md in sorted((SRC/"feguide").glob("**/*.md")):
        if "imgs/" in md.as_posix(): continue
        text = md.read_text(encoding="utf-8", errors="replace")
        for head, body in parse_level_blocks(text, re.compile(r"^###\s+(.+)$"), re.compile(r"^###\s")):
            k = norm(clean(head))
            if plain_len(body) >= 10: m.setdefault(k, body)
    return m

def build_backend():
    m = {}
    for md in sorted((SRC/"backend").glob("**/*.md")):
        if md.name in ("README.md",) and md.parent == SRC/"backend":
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        stem = clean(md.stem)
        # 文件名即题目：正文就是答案（跳过纯链接/导航页）
        if plain_len(text) >= 120:
            m.setdefault(("stem", norm(stem)), text)
        # 文内标题（含 ###1.xxx 这种无空格格式）
        for head, body in parse_level_blocks(text, re.compile(r"^#{1,6}\s*(.+)$"), re.compile(r"^#{1,6}\s*")):
            k = norm(clean(head))
            if k and plain_len(body) >= 60:
                m.setdefault(("head", k), body)
    return m

def build_llm_faq():
    tree = json.loads((SRC/"tree_llm-faq.json").read_text(encoding="utf-8"))
    m = {}
    for e in tree.get("tree", []):
        if e.get("type") == "blob" and e["path"].endswith(".md"):
            m[norm(Path(e["path"]).stem)] = e.get("size", 0)
    return m

def main():
    bank = load_bank()
    maps = {
        "guocong-bincai/ai-interview-guide": build_ai_guide(),
        "bcefghj/ai-agent-interview-guide": build_agent_guide(),
        "bcefghj/learn-nanobot": build_nanobot(),
        "lengyue1024/BAT_interviews": build_bat(),
        "lf2021/Front-End-Interview": build_fei(),
        "FEGuideTeam/FEGuide": build_feguide(),
        "yongxinz/backend-interview (MIT)": build_backend(),
    }
    faq_sizes = build_llm_faq()
    by_source = {}
    for r in bank:
        by_source.setdefault(r.get("source") or "(none)", []).append(r)

    for src, recs in sorted(by_source.items()):
        if src.startswith("(none"):
            print(f"\n{src}: {len(recs)} 题（HF 数据集，导入说明确认无答案）")
            continue
        if src == "YaxeZhang/Just-Code (MIT)":
            # 统计题库题干在仓库中的命中与解法文件
            all_md = [p for p in (SRC/"justcode").glob("**/*.md") if p.name not in ("bytedance.md",)]
            texts = {p.as_posix(): p.read_text(encoding="utf-8", errors="replace") for p in all_md}
            has_sol = 0; in_repo = 0
            for r in recs:
                key = norm(r["question"])
                if any(key and key in norm(t) for t in texts.values()):
                    in_repo += 1
                    hit = [t for t in texts.values() if key in norm(t)]
                    if any(re.search(r"```|解法|思路", t) for t in hit):
                        has_sol += 1
            print(f"\n{src}: {len(recs)} 题；仓库中能匹配到 {in_repo}，带解法/代码 {has_sol}")
            continue
        if src == "aceliuchanghong/FAQ_Of_LLM_Interview":
            ok = 0
            for r in recs:
                m = re.search(r"「(.+?)」", r["question"])
                topic = norm(m.group(1)) if m else norm(r["question"])
                if faq_sizes.get(topic, 0) >= 500: ok += 1
            print(f"\n{src}: {len(recs)} 题；对应笔记文件非空 {ok}")
            continue
        mp = maps.get(src, {})
        ok = 0; miss = []
        for r in recs:
            k = norm(r["question"])
            if src == "lengyue1024/BAT_interviews":
                hit = ("AI 应用开发", k) in mp if r["role"] == "AI 应用开发" else \
                      ("前端工程师", k) in mp if r["role"] == "前端工程师" else \
                      ("算法工程师", k) in mp
            elif src == "yongxinz/backend-interview (MIT)":
                hit = ("stem", k) in mp or ("head", k) in mp
            else:
                hit = k in mp
            if hit: ok += 1
            else: miss.append(r["question"])
        print(f"\n{src}: {len(recs)} 题；解析到答案 {ok}（未命中 {len(miss)}）")
        for q in miss[:5]:
            print("   miss:", q[:70])

if __name__ == "__main__":
    main()
