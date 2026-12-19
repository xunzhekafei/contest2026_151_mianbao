#!/usr/bin/env python3
"""从题目来源仓库（MIT）抽取现成答案，按岗位写入学习题单。

来源仓库（浅克隆到本地，默认路径见 --sources-dir）：
  ai-guide      guocong-bincai/ai-interview-guide   AI 应用开发
  agent-guide   bcefghj/ai-agent-interview-guide    智能体开发
  nanobot       bcefghj/learn-nanobot               智能体开发
  feguide       FEGuideTeam/FEGuide                 前端工程师
  fei           lf2021/Front-End-Interview          前端工程师
  bat           lengyue1024/BAT_interviews          全部（当前只用前端/算法）
  backend       yongxinz/backend-interview          后端开发工程师
  llm-faq       aceliuchanghong/FAQ_Of_LLM_Interview 算法工程师

用法：
    python tools/import_source_answers.py --list 5
    python tools/import_source_answers.py --target 10 --dry-run
    python tools/import_source_answers.py --target 10

导入的答案标 `origin=open-source`、`trusted=true`、`review_method=open-source-import`，
不调用模型；同时保留题干原 source 字段与 MIT 许可。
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
BANK_DIR = ROOT / "question_bank" / "data"
PACKS_DIR = ROOT / "study" / "packs"
DEFAULT_SRC = Path(r"C:/Users/18137/AppData/Local/Temp/src_banks_check_20261218")

BANK_FILES = ("zh_questions.json", "ai_questions.json", "fe_questions.json",
              "backend_questions.json", "algorithm_questions.json")
ROLE_SLUGS = {
    "AI 应用开发": "ai-app",
    "智能体开发": "agent",
    "前端工程师": "frontend",
    "后端开发工程师": "backend",
    "算法工程师": "algorithm",
}

# 第一轮人工挑过的题目（质量/可读性/主题分布）；找不到就报错，避免静默换题。
CURATED = {
    "AI 应用开发": [
        "在项目中如何落地 AI 编程工具？有哪些最佳实践？",
        "DDP、FSDP 和 ZeRO 分别解决什么问题？",
        "AI 服务的配置、密钥和结构化日志应该怎么设计？",
        "Transformer 的 FFN 做什么？SwiGLU 为什么常见？",
        "如何判断微调过拟合、数据泄漏或只是评测噪声？",
    ],
    "智能体开发": [
        "Function Calling 和「让模型输出 JSON」有什么本质区别？",
        "情景记忆与语义记忆",
        "状态管理与同步",
        "Nanobot 的 AgentRunner 如何控制迭代次数？为什么主 Agent 是 40 次而子 Agent 是 15 次？",
        "幻觉问题的工程解决方案",
        "RAG 和微调如何选择？",
    ],
    "前端工程师": [
        "清除浮动的原理",
        "什么是 jsx、渲染原理",
        "哪些操作会造成内存泄漏？",
        "attribute 和 property 的区别是什么？",
        "什么是闭包（closure），为什么要用它？",
        "HTTP 与 HTTPS 的区别",
    ],
    "后端开发工程师": [
        "Flask 和 Django 路由映射的区别？",
        "Redis 缺点",
        "Python垃圾回收机制",
        "并行（parallel）和并发（concurrency）?",
        "什么是线程安全，什么是互斥锁？",
        "Redis回收进程是如何工作的",
    ],
    "算法工程师": [
        "请讲讲「Transformer模型结构」的关键点，并结合实际场景举例。",
        "请讲讲「训练与推理」的关键点，并结合实际场景举例。",
        "请讲讲「向量数据库」的关键点，并结合实际场景举例。",
        "请讲讲「微调优化」的关键点，并结合实际场景举例。",
        "请讲讲「聚类.分类_算法」的关键点，并结合实际场景举例。",
        "请讲讲「LoRA..ETC」的关键点，并结合实际场景举例。",
    ],
}
_PUNCT_RE = re.compile(r"[\W_]+", re.UNICODE)
_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF☀-➿️]")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_TAG_RE = re.compile(r"<[^>]+>")
_FENCE_RE = re.compile(r"```([^\n`]*)\n(.*?)```", re.S)


def norm(text):
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    return _PUNCT_RE.sub("", text)


def clean_title(text):
    text = _MD_LINK_RE.sub(r"\1", _EMOJI_RE.sub("", str(text or "")))
    text = _TAG_RE.sub(" ", text)
    text = re.sub(r"[#*`>\-—]+", " ", text)
    text = re.sub(r"^\s*\d+(?:[.\-、]\d+)*[.\-、]?\s*", "", text)
    text = re.sub(r"^[0-9]+-[^\d]*", "", text)
    text = re.sub(r"^\s*[Qq]\d+\s*[：:.、]\s*", "", text)
    return " ".join(text.split()).strip(" .：:")


def strip_fences(text, keep_labels=("text",)):
    """把 fenced code 块变成纯文本：text/无标签保留内容，代码块默认丢弃。"""
    def repl(match):
        label = match.group(1).strip().lower()
        body = match.group(2)
        if label in keep_labels or label == "":
            return "\n" + body + "\n"
        return "\n"
    return _FENCE_RE.sub(repl, text)


def clean_md(text, keep_fences=("text",), max_len=900, strip_html=True):
    text = str(text or "")
    text = _FENCE_RE.sub(
        lambda m: ("\n" + m.group(2) + "\n") if (m.group(1).strip().lower() in keep_fences or m.group(1).strip() == "") else "\n",
        text,
    )
    text = _IMG_RE.sub("", text)
    text = _MD_LINK_RE.sub(r"\1", text)
    if strip_html:
        text = _TAG_RE.sub(" ", text)
    text = _EMOJI_RE.sub("", text)
    text = re.sub(r"(?m)^\s*\|?[\s:|-]+\|?\s*$", "", text)  # 表格分隔线
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # 表格行 -> "列1：列2"
        if line.startswith("|") and "|" in line[1:]:
            cells = [c.strip() for c in line.strip("|").split("|") if c.strip()]
            if len(cells) >= 2:
                line = cells[0] + "：" + "，".join(cells[1:])
            elif cells:
                line = cells[0]
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = re.sub(r"^>\s*", "", line)
        line = re.sub(r"^[-*+]\s+", "", line)
        line = re.sub(r"^\d+[.、)]\s*", "", line)
        line = re.sub(r"[*_`]+", "", line)
        line = " ".join(line.split())
        if line:
            lines.append(line)
    # 段落/条目用中文分号/句号衔接，避免 p 标签把换行折叠成一团
    out = ""
    for i, line in enumerate(lines):
        if not out:
            out = line
        elif out[-1] in "。！？；：，、":
            out += line
        elif line.endswith(("：", ":")):
            out += line
        else:
            out += "；" + line
    out = re.sub(r"\s*；\s*", "；", out)
    out = re.sub(r"；{2,}", "；", out).strip("； ")
    if len(out) > max_len:
        cut = out[:max_len]
        # 尽量在句末截断
        pos = max(cut.rfind("。"), cut.rfind("；"), cut.rfind("！"), cut.rfind("？"))
        if pos >= max_len * 0.55:
            cut = cut[:pos + 1]
        else:
            cut = cut.rstrip("，、； ") + "…"
        out = cut
    return out


def parse_blocks(text, heading_re, stop_re):
    blocks = []
    cur = None
    for line in text.splitlines():
        m = heading_re.match(line)
        if m:
            if cur is not None:
                blocks.append((cur[0], "\n".join(cur[1])))
            cur = [m.group(1), []]
            continue
        if cur is not None:
            if stop_re.match(line):
                blocks.append((cur[0], "\n".join(cur[1])))
                cur = None
            else:
                cur[1].append(line)
    if cur is not None:
        blocks.append((cur[0], "\n".join(cur[1])))
    return blocks


# ---------------- 各来源答案抽取 ----------------

def extract_ai_guide(src, bank_by_q):
    """返回 {norm(question): {answer_raw, answer, source_file}}"""
    out = {}
    for md in sorted((src / "ai-guide" / "docs").glob("*/README.md")):
        rel = md.relative_to(src / "ai-guide").as_posix()
        if any(x in rel for x in ("16-resume-interview-tips", "27-project-experience")):
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        for head, body in parse_blocks(
                text,
                re.compile(r"^###\s*Q\d+\s*[:：.、]\s*(.+)$"),
                re.compile(r"^(?:###\s*Q\d+\s*[:：.、]|##\s)")):
            k = norm(clean_title(head))
            if not k:
                continue
            details = re.search(r"<details>.*?</details>", body, re.S)
            raw = details.group(0) if details else body
            raw = re.sub(r"<summary>.*?</summary>", "", raw, flags=re.S)
            raw = re.sub(r"</?details>", "", raw)
            # 记忆点单独提取，作为答案开头一句
            mem = re.search(r"<sub>\s*记忆点[:：]\s*(.*?)</sub>", body, re.S)
            mem_text = re.sub(r"<[^>]+>", "", mem.group(1)).strip() if mem else ""
            ans = clean_md(raw, max_len=900)
            if mem_text and mem_text not in ans:
                ans = f"记忆点：{mem_text} {ans}".strip()
            ans = re.sub(r"[；;，,]?\s*点击图片可查看原图[。.]?", "", ans).strip()
            if ans:
                out[k] = {"answer": ans, "raw": body, "source_file": rel}
    return out


def extract_agent_guide(src, bank_by_q):
    out = {}
    files = sorted((src / "agent-guide" / "docs" / "01-面试八股文").glob("*.md"))
    extra = src / "agent-guide" / "docs" / "06-面试问答集" / "README.md"
    if extra.is_file():
        files.append(extra)
    for md in files:
        rel = md.relative_to(src / "agent-guide").as_posix()
        text = md.read_text(encoding="utf-8", errors="replace")
        # 问答型 ### Qn：题干
        for head, body in parse_blocks(
                text,
                re.compile(r"^###\s*Q\d+\s*[：:]\s*(.+)$"),
                re.compile(r"^#{2,3}\s")):
            k = norm(clean_title(head))
            if not k:
                continue
            m = re.search(r"\*\*A[:：]\*\*\s*(.*?)(?=\n\*\*追问[:：]\*\*|\n---|\Z)", body, re.S)
            raw = m.group(1) if m else body
            ans = clean_md(raw, max_len=800)
            ans = re.sub(r"^A[:：]\s*", "", ans)
            if ans:
                out.setdefault(k, {"answer": ans, "raw": body, "source_file": rel})
        # 主题型 ## N. 标题：取「概念解释 + 原理详解」两节
        for head, body in parse_blocks(
                text,
                re.compile(r"^##\s+(?:\d+(?:\.\d+)*\s*[.、]?\s*)?(.+)$"),
                re.compile(r"^##\s")):
            k = norm(clean_title(head))
            if not k:
                continue
            parts = []
            for sub_pat in (r"^###[^\n]*概念解释[^\n]*$", r"^###[^\n]*原理详解[^\n]*$"):
                m = re.search(sub_pat, body, re.M)
                if not m:
                    continue
                rest = body[m.end():]
                nxt = re.search(r"^###\s", rest, re.M)
                parts.append(rest[:nxt.start()] if nxt else rest)
            raw = "\n".join(parts) if parts else body
            ans = clean_md(raw, max_len=800)
            if ans and len(ans) >= 80:
                out.setdefault(k, {"answer": ans, "raw": raw, "source_file": rel})
    return out


def extract_nanobot(src, bank_by_q):
    out = {}
    p = src / "nanobot" / "docs" / "13-interview-bagua" / "README.md"
    if not p.is_file():
        return out
    text = p.read_text(encoding="utf-8", errors="replace")
    for head, body in parse_blocks(
            text,
            re.compile(r"^###\s*Q\d+\s*[.、:：]\s*(.+)$"),
            re.compile(r"^###\s*Q\d+|^##\s")):
        k = norm(clean_title(head))
        if not k:
            continue
        m = re.search(r"\*\*答案[:：]\*\*\s*(.*?)(?=\n\*\*面试加分点|\n---|\Z)", body, re.S)
        raw = m.group(1) if m else body
        ans = clean_md(raw, max_len=800)
        if ans:
            out[k] = {"answer": ans, "raw": body, "source_file": p.relative_to(src / "nanobot").as_posix()}
    return out


def extract_feguide(src, bank_by_q):
    out = {}
    for md in sorted((src / "feguide").glob("**/*.md")):
        if "imgs/" in md.as_posix() or md.name.lower().startswith("readme"):
            # README.md 里也有问答内容，不能因为叫 README 就跳过；这里只跳过 imgs
            if "imgs/" in md.as_posix():
                continue
        rel = md.relative_to(src / "feguide").as_posix()
        text = md.read_text(encoding="utf-8", errors="replace")
        for head, body in parse_blocks(text, re.compile(r"^###\s+(.+)$"), re.compile(r"^###\s")):
            k = norm(clean_title(head))
            if not k:
                continue
            ans = clean_md(body, max_len=700, strip_html=False)
            if ans:
                out.setdefault(k, {"answer": ans, "raw": body, "source_file": rel})
    return out


def extract_fei(src, bank_by_q):
    out = {}
    skip = ("09.面试复盘", "02.数据结构与算法", "13.实战篇")
    for md in sorted((src / "fei").glob("*/*.md")):
        rel = md.relative_to(src / "fei").as_posix()
        if any(s in rel for s in skip):
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        for head, body in parse_blocks(text, re.compile(r"^##\s+(.+)$"), re.compile(r"^##\s")):
            k = norm(clean_title(head))
            if not k:
                continue
            ans = clean_md(body, max_len=700, strip_html=False)
            if ans:
                out.setdefault(k, {"answer": ans, "raw": body, "source_file": rel})
    return out


def extract_backend(src, bank_by_q):
    out = {}
    for md in sorted((src / "backend").glob("**/*.md")):
        if md.name == "LICENSE.md":
            continue
        rel = md.relative_to(src / "backend").as_posix()
        if md.name == "README.md" and md.parent == src / "backend":
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        stem_key = norm(clean_title(md.stem))
        if stem_key and len(re.sub(r"\s", "", text)) >= 80:
            out.setdefault(stem_key, {"answer": clean_md(text, max_len=700, strip_html=False), "raw": text,
                                      "source_file": rel, "category_hint": md.parent.name})
        for head, body in parse_blocks(text, re.compile(r"^#{1,6}\s*(.+)$"),
                                       re.compile(r"^#{1,6}\s*")):
            k = norm(clean_title(head))
            if not k:
                continue
            ans = clean_md(body, max_len=700, strip_html=False)
            if ans and len(ans) >= 50:
                out.setdefault(k, {"answer": ans, "raw": body, "source_file": rel,
                                   "category_hint": md.parent.name})
    return out


def extract_llm_faq(src, bank_by_q):
    out = {}
    base = src / "llm-faq"
    if not base.is_dir():
        return out
    by_topic = {}
    for md in base.rglob("*.md"):
        by_topic.setdefault(norm(md.stem), md)
    for q, rec in bank_by_q.items():
        if rec.get("source") != "aceliuchanghong/FAQ_Of_LLM_Interview":
            continue
        m = re.search(r"「(.+?)」", rec["question"])
        topic = norm(m.group(1)) if m else norm(rec["question"])
        md = by_topic.get(topic)
        if not md:
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        if len(text.strip()) < 300:
            continue
        # 保留 text 代码块内容，丢弃 python 代码块；优先取第一个 text 块 / 前半部分
        blocks = re.findall(r"```text\n(.*?)```", text, re.S)
        raw_part = blocks[0] if blocks else text
        # 若首段太短，拼接前两个 text 块
        if len(clean_md(raw_part, max_len=900)) < 120 and len(blocks) > 1:
            raw_part = "\n".join(blocks[:2])
        # 少数主题文件结构较杂，人工指定抽取段落，避免把无关或残缺内容搬进来
        if topic == norm("LoRA..ETC"):
            m = re.search(r"###\s*Fine-tune和prompt-tune.*?(?=###\s*How LoRA)", text, re.S)
            if m:
                raw_part = m.group(0)
        elif topic == norm("微调优化"):
            raw_part = "\n".join(blocks[:2]) if len(blocks) >= 2 else raw_part
        ans = clean_md(raw_part, max_len=800)
        if topic == norm("Transformer模型结构"):
            ans = ans.replace("即上图中N=6", "（N=6）")
            cut = ans.find("核心:")
            if cut > 80:
                ans = ans[:cut].rstrip("；; ") + "。"
        if ans:
            out[q] = {"answer": ans, "raw": text, "source_file": md.relative_to(base).as_posix()}
    return out


def clean_code_answer(text, max_len=1600):
    """代码类答案：保留代码缩进与换行（页面用 pre-wrap 展示），去掉图片/HTML/markdown 噪声。"""
    text = _IMG_RE.sub("", str(text or ""))
    text = _MD_LINK_RE.sub(r"\1", text)
    lines = []
    in_code = False
    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or line.startswith((" ", "\t")):
            lines.append(line)
            continue
        if not stripped:
            lines.append("")
            continue
        if stripped.startswith("#"):
            continue
        if stripped.startswith("!["):
            continue
        line = re.sub(r"\*\*([^*]*)\*\*", r"\1", line)
        line = _EMOJI_RE.sub("", line)
        lines.append(line.strip())
    out = "\n".join(lines).strip()
    out = re.sub(r"\n{3,}", "\n\n", out)
    if len(out) > max_len:
        out = out[:max_len].rstrip() + "\n…"
    return out


def extract_bat(src, bank_by_q):
    """BAT_interviews 三个文件；返回 {role: {norm(question): entry}}。
    机器学习.md 是选择题：额外解析 options，答案写成「答案：X。解析：...」。"""
    out = {"AI 应用开发": {}, "前端工程师": {}, "算法工程师": {}}
    specs = [
        ("Python面试题及答案.md", "AI 应用开发"),
        ("前端面试题及答案.md", "前端工程师"),
        ("机器学习.md", "算法工程师"),
    ]
    pat = re.compile(r"^\s*#{2,6}\s*(?:\d+\s*[、. ]\s*)?(.+)$")
    stop = re.compile(r"^\s*#{1,3}\s")
    for fn, role in specs:
        path = src / "bat" / fn
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for head, body in parse_blocks(text, pat, stop):
            k = norm(clean_title(head))
            if not k:
                continue
            options = []
            for m in re.finditer(r"^\s*([A-D])[.、．]\s*(.+)$", body, re.M):
                txt = " ".join(m.group(2).split())
                if txt:
                    options.append(f"{m.group(1)}. {txt}")
            if role == "算法工程师":
                m = re.search(r"答案[:：]\s*([^\n]+)", body)
                if not m:
                    continue
                choice = m.group(1).strip()
                me = re.search(r"解析[:：]\s*(.*)", body, re.S)
                exp = clean_md(me.group(1), max_len=650, strip_html=False) if me else ""
                ans = f"答案：{choice}。"
                if exp:
                    ans += f"解析：{exp}"
                if len(ans) < 20:
                    continue
                out[role].setdefault(k, {"answer": ans, "raw": body,
                                         "source_file": fn, "options": options})
            else:
                ans = clean_md(body, max_len=700, strip_html=(role != "前端工程师"))
                if ans:
                    out[role].setdefault(k, {"answer": ans, "raw": body,
                                             "source_file": fn, "options": options})
    return out


def _md_sections(text):
    """把 markdown 按标题切成 (level, title, body)；body 含其下更小标题的内容。"""
    lines = text.splitlines()
    heads = []
    for idx, line in enumerate(lines):
        m = re.match(r"^(#{1,4})\s+(.+)$", line)
        if m:
            heads.append((idx, len(m.group(1)), m.group(2)))
    sections = []
    for pos, (idx, level, title) in enumerate(heads):
        end = len(lines)
        for idx2, level2, _ in heads[pos + 1:]:
            if level2 <= level:
                end = idx2
                break
        body = "\n".join(lines[idx + 1:end])
        sections.append((level, title, body))
    return sections


def extract_justcode(src, bank_by_q):
    """Just-Code（MIT）：把题目对应到仓库里的题解段落；答案保留代码换行。"""
    out = {}
    root = src / "justcode"
    if not root.is_dir():
        return out
    wanted = {norm(q) for q, r in bank_by_q.items()
              if r.get("role") == "算法工程师"
              and "Just-Code" in str(r.get("source") or "")}
    if not wanted:
        return out
    files = sorted(root.rglob("*.md"), key=lambda p: (
        0 if p.as_posix().endswith("BAT/Algorithm.md") else
        1 if p.parent.name == "BAT" else
        2 if "剑指offer" in p.as_posix() else 3,
        p.as_posix()))
    for path in files:
        if path.name in ("bytedance.md", "knowledge.md"):
            continue
        rel = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        if "```" not in text and "解法" not in text and "Solution" not in text:
            continue
        for _level, title, body in _md_sections(text):
            k = norm(clean_title(title))
            if not k or k not in wanted or k in out:
                continue
            if "```" not in body and "解法" not in body and "思路" not in body:
                continue
            # 去掉题目段，优先保留解法段
            sol = body
            m = re.search(r"(?im)^#{2,5}\s*(?:Python\s*Solution|Java\s*Solution|解法|思路)[^\n]*$", body)
            if m:
                sol = body[m.end():]
            else:
                m = re.search(r"(?im)^#{2,5}\s*题目[^\n]*$", body)
                if m:
                    sol = body[m.end():]
            ans = clean_code_answer(sol, max_len=1500)
            if len(re.sub(r"\s", "", ans)) < 30:
                continue
            out[k] = {"answer": ans, "raw": body, "source_file": rel}
    return out


# ---------------- 候选打分与输出 ----------------

def derive_key_points(answer):
    parts = [p.strip(" ，,;；:：") for p in re.split(r"[；。！？]", answer) if p.strip()]
    parts = [p for p in parts if len(p) >= 6]
    if len(parts) < 2:
        parts = [p.strip(" ，,;；:：") for p in re.split(r"[，,]", answer) if len(p.strip()) >= 6]
    points = []
    for p in parts:
        text = p if len(p) <= 60 else p[:58].rstrip("，,；; ") + "…"
        if text not in points:
            points.append(text)
        if len(points) >= 4:
            break
    return points


def load_bank():
    recs = {}
    for f in BANK_FILES:
        for r in json.loads((BANK_DIR / f).read_text(encoding="utf-8")):
            q = str(r.get("question") or "").strip()
            if q:
                recs[q] = r
    return recs


def existing_questions():
    seen = set()
    if PACKS_DIR.is_dir():
        for p in sorted(PACKS_DIR.glob("*.json")):
            pack = json.loads(p.read_text(encoding="utf-8"))
            for q in pack.get("questions") or []:
                seen.add(norm(q.get("question")))
    return seen


def unpack(bank_by_q, src):
    """返回 per-role candidate list: {question, record, answer, source_file, key_points, ...}"""
    by_norm = {norm(q): r for q, r in bank_by_q.items()}
    bat_maps = extract_bat(src, by_norm)
    maps = {
        "AI 应用开发": {**extract_ai_guide(src, by_norm), **bat_maps.get("AI 应用开发", {})},
        "智能体开发": {**extract_nanobot(src, by_norm), **extract_agent_guide(src, by_norm)},
        "前端工程师": {**extract_feguide(src, by_norm), **extract_fei(src, by_norm),
                   **bat_maps.get("前端工程师", {})},
        "后端开发工程师": extract_backend(src, by_norm),
        "算法工程师": {**extract_llm_faq(src, by_norm), **bat_maps.get("算法工程师", {}),
                  **extract_justcode(src, by_norm)},
    }
    out = {role: [] for role in maps}
    for q, rec in bank_by_q.items():
        role = rec.get("role")
        if role not in maps:
            continue
        # haizlin/fe-interview 的答案不在仓库里（在 issue 评论区）；避免误用其它仓库的同题
        if role == "前端工程师" and rec.get("source") == "haizlin/fe-interview":
            continue
        key = norm(q)
        entry = maps[role].get(key)
        if not entry:
            continue
        ans = entry["answer"]
        if len(ans) < 40:
            continue
        raw = entry.get("raw", "")
        code_chars = sum(len(m.group(2)) for m in _FENCE_RE.finditer(raw)
                         if m.group(1).strip().lower() not in ("text", ""))
        code_ratio = code_chars / max(1, len(raw))
        plain = len(re.sub(r"\s", "", ans))
        cand = {
            "question": q,
            "record": rec,
            "answer": ans,
            "source_file": entry.get("source_file", ""),
            "code_ratio": round(code_ratio, 2),
            "plain_len": plain,
            "key_points": derive_key_points(ans),
        }
        if entry.get("options"):
            cand["options"] = entry["options"]
        out[role].append(cand)
    return out


_URL_RE = re.compile(r"https?://\S+")


def quality_key(c):
    plain = c["plain_len"]
    urls = len(_URL_RE.findall(c["answer"]))
    ideal = abs(plain - 280)
    return (1 if plain < 70 else 0, urls, round(c["code_ratio"], 2), ideal, -plain)


_BAT_BAD_RE = re.compile(
    r"如图|下图|上图|图中|所示|蓝色曲线|绿色和黑色|三张图|残差图|如下数据集|"
    r"下面是交叉验证|下面哪个对应|下面哪项|下图|图示|figure|image", re.I)


def _bat_ok(c):
    if not c.get("options"):
        return False
    joined = " ".join([c["question"], c["answer"]] + list(c.get("options") or []))
    if _BAT_BAD_RE.search(joined):
        return False
    for opt in c.get("options") or []:
        text = re.sub(r"^[A-D]\.\s*", "", opt).strip()
        if len(re.sub(r"\s", "", text)) < 2:
            return False
    return True


def choose(candidates, existing, need, role):
    # 先过滤已有题，并去掉同一道题的不同措辞重复
    seen = set(existing)
    fresh = []
    for c in candidates:
        k = norm(c["question"])
        if k in seen:
            continue
        ans = c["answer"]
        plain = c["plain_len"]
        urls = _URL_RE.findall(ans)
        if plain < 40:
            continue
        if len(urls) >= 2 and plain - sum(len(u) for u in urls) < 80:
            continue
        seen.add(k)
        fresh.append(c)
    if role == "算法工程师":
        # 算法岗混合：Just-Code 代码题解 + 文本型 BAT 选择题（带选项+解析）；跳过依赖图片的题
        jc = [c for c in fresh if "Just-Code" in str(c["record"].get("source") or "")]
        bat = [c for c in fresh if c.get("options") and _bat_ok(c)]
        other = [c for c in fresh if c not in jc and c not in bat]
        for bucket in (jc, bat, other):
            bucket.sort(key=quality_key)
        picked = []
        jc_cap = max(need // 2, min(len(jc), 50)) if len(jc) <= 60 else need // 2
        picked.extend(jc[:jc_cap])
        picked.extend(bat[:need - len(picked)])
        if len(picked) < need:
            picked.extend(other[:need - len(picked)])
        return picked[:need]
    fresh.sort(key=quality_key)
    return fresh[:need]


def make_id(role, question):
    import hashlib
    digest = hashlib.sha1((role + "|" + question).encode("utf-8")).hexdigest()[:10]
    return "q-" + digest


def build_item(candidate, today):
    rec = candidate["record"]
    role = str(rec.get("role") or "").strip()
    question = str(rec.get("question") or "").strip()
    answer = candidate["answer"].strip()
    points = candidate.get("key_points") or derive_key_points(answer)
    if len(points) < 2:
        # 最后兜底：按逗号切可读点
        bits = [b.strip() for b in re.split(r"[，,]", answer) if len(b.strip()) >= 5]
        for b in bits:
            if b[:70] not in points:
                points.append(b[:70])
            if len(points) >= 2:
                break
    item = {
        "id": make_id(role, question),
        "role": role,
        "category": str(rec.get("category") or "").strip(),
        "difficulty": str(rec.get("difficulty") or rec.get("level") or "").strip(),
        "question": question,
        "answer": answer,
        "key_points": points[:4],
        "pitfalls": [],
        "follow_ups": [],
        "source": str(rec.get("source") or "question_bank").strip(),
        "license": "MIT",
        "origin": "open-source",
        "review_method": "open-source-import",
        "reviewed": True,
        "reviewed_at": today,
    }
    if candidate.get("options"):
        item["options"] = candidate["options"]
    return item


def write_plan(plan, dry_run=False):
    today = datetime.date.today().isoformat()
    for role, picked in plan.items():
        if not picked:
            continue
        slug = ROLE_SLUGS[role]
        path = PACKS_DIR / f"{slug}-verified.json"
        pack = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
            "pack_id": f"{slug}-verified",
            "title": f"{role} · 岗位精选题",
            "role": role,
            "description": "来自题库的岗位题目，适合口述自测与知识复习。",
            "version": 1,
            "created_at": today,
            "questions": [],
        }
        questions = list(pack.get("questions") or [])
        existing_ids = {str(q.get("id") or "") for q in questions}
        added = []
        for c in picked:
            item = build_item(c, today)
            if item["id"] in existing_ids:
                continue
            existing_ids.add(item["id"])
            added.append(item)
        questions.extend(added)
        pack["title"] = f"{role} · 岗位精选题"
        pack["description"] = ("来自题库的岗位题目，适合口述自测与知识复习；"
                               "参考答案来自 MIT 开源题库或经双评分复核通过。")
        pack["questions"] = questions
        pack["updated_at"] = today
        if not dry_run:
            path.write_bytes((json.dumps(pack, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(f"{'[dry-run] ' if dry_run else ''}{role}: 写入 {path.name} +{len(added)} 题（共 {len(questions)} 题）")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources-dir", default=str(DEFAULT_SRC))
    ap.add_argument("--target", type=int, default=10, help="每个岗位目标总题数")
    ap.add_argument("--list", type=int, default=0, help="只列出每岗位前 N 个候选")
    ap.add_argument("--auto", action="store_true", help="不按 CURATED 人工清单，直接按质量自动选")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    src = Path(args.sources_dir)
    if not src.is_dir():
        raise SystemExit(f"来源目录不存在：{src}")
    bank = load_bank()
    unpacked = unpack(bank, src)
    existing = existing_questions()
    if args.list:
        for role, cands in unpacked.items():
            fresh = [c for c in cands if norm(c["question"]) not in existing]
            fresh.sort(key=quality_key)
            print(f"\n=== {role} 候选 {len(fresh)} 题 ===")
            for c in fresh[:args.list]:
                print(f"- [{c['plain_len']}字 code={c['code_ratio']}] {c['question'][:55]} | {c['source_file']}")
                print("   ", c["answer"][:180].replace("\n", " "))
        return
    counts = {}
    for role, slug in ROLE_SLUGS.items():
        p = PACKS_DIR / f"{slug}-verified.json"
        n = 0
        if p.is_file():
            n = len(json.loads(p.read_text(encoding="utf-8")).get("questions") or [])
        counts[role] = n
    plan = {}
    for role in ROLE_SLUGS:
        need = max(0, args.target - counts[role])
        if args.auto:
            picked = choose(unpacked[role], existing, need, role)
        else:
            by_q = {norm(c["question"]): c for c in unpacked[role]}
            picked = []
            for q in CURATED.get(role, []):
                c = by_q.get(norm(q))
                if not c:
                    raise SystemExit(f"人工清单里的题在来源答案里找不到：{role} / {q}")
                if norm(c["question"]) in existing:
                    continue
                picked.append(c)
            picked = picked[:need]
        plan[role] = picked
        print(f"{role}: 已有 {counts[role]}，补 {len(picked)} 题")
        for c in picked:
            print(f"  + [{c['plain_len']}字] {c['question'][:50]} ({c['source_file']})")
    if args.dry_run:
        return
    write_plan(plan, dry_run=False)


if __name__ == "__main__":
    main()
