#!/usr/bin/env python3
"""固定题目答案复核 Agent（2026-12-18）。

流程（每道题）：
1. 题目没有答案 → 先让模型写一版参考答案（answer / key_points / pitfalls / follow_ups）
2. 对当前答案调用模型 **两次** 独立评分（0~10）；低于 9 分的评分必须给出具体理由
3. 两次都 ≥ 9 → 通过
4. 否则把两条理由交给模型重新作答一次，再评两轮
5. 达到最大轮数仍未通过 → 标记 failed，保留每轮分数/理由供人工处理

`trusted: true` 或 `origin == "open-source"`（且已有 answer）的题目直接视为通过，
不调用模型（用于从开源题库直接搬来的答案；可用 --review-trusted 强制复核）。

模型：非语音文本 LLM 使用 DeepSeek（密钥读仓库根目录 .env 的 DEEPSEEK_API_KEY）。

用法：
    cloud/.venv/Scripts/python.exe study-review-agent/review_agent.py \
        --input study-review-agent/inbox/batch.json \
        --output study-review-agent/outbox/batch.reviewed.json \
        --concurrency 4 --max-rounds 2

也可以 --input 传目录：按文件名顺序处理目录下所有 *.json（跳过 *.reviewed.json），
输出到 --output 目录。
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cloud"))
try:
    from llm_compat import AnthropicCompatClient as OpenAI
except Exception as exc:  # pragma: no cover
    raise SystemExit("需要 requests 包（用 cloud/.venv 运行）：" + str(exc))

from model_config import text_config  # noqa: E402

_TEXT_CFG = text_config()
BASE_URL = _TEXT_CFG["base_url"]
MODEL = _TEXT_CFG["model"]
PASS_SCORE = 9
SCORER_TEMPERATURES = (0.1, 0.4)
WRITER_TEMPERATURE = 0.45

WRITER_SYSTEM = """你是 AI 应用开发方向的技术面试辅导老师。请根据题目写一份适合「口述自测 / 知识复习」的参考答案。
严格要求：
1. answer 150~300 字中文，先给结论再展开，口语化但专业，覆盖题目的关键要点、必要机制与取舍；
2. 不要编造不存在的论文、数据、版本号，不确定的细节用有条件表述；
3. key_points 3~5 条，每条 10~30 字；pitfalls 1~3 条常见误区；follow_ups 1~2 条可能的追问；
4. 只输出一个 JSON 对象，不要 Markdown 代码围栏、不要解释文字：
{"answer": "……", "key_points": ["……"], "pitfalls": ["……"], "follow_ups": ["……"]}
如果提供了「上一版回答」和「评审意见」，请逐条修正意见指出的问题，保留原答案中正确的部分。"""

SCORER_SYSTEM = """你是严格但公正的技术面试评审。请对候选人的回答打分，分数范围 0~10（整数）。

评分标准（只看内容质量，不看长度和语气）：
· 9~10：回答准确，覆盖题目的关键要点，有必要的机制、取舍或例子，基本没有遗漏或明显错误；
· 7~8：方向正确、覆盖主要要点，但有少量遗漏或不够具体；
· 5~6：基本理解，但遗漏关键点、表述空泛或只背了定义；
· 3~4：有明显错误，或只沾到题目边缘；
· 0~2：几乎没有回答、完全跑题或答非所问。

硬性要求：
1. 如果给出 9 分以下（0~8），必须在 reason 里明确、具体地指出缺了什么或哪里错了——不能只写「不够好」「可以更深入」；
2. 如果给出 9 分及以上，reason 简短说明优点或可再补充的一点即可；
3. 不要因为回答长就加分；不要放水，也不要因为措辞不同扣分；
4. 只输出一个 JSON 对象，不要 Markdown 代码围栏、不要任何解释：
{"score": 8, "reason": "……"}"""

_THREAD = threading.local()
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def _client():
    if not hasattr(_THREAD, "client"):
        cfg = text_config()
        key = cfg["api_key"]
        if not key:
            raise RuntimeError("缺少 DEEPSEEK_API_KEY 环境变量（请在仓库根目录 .env 填写）")
        _THREAD.client = OpenAI(api_key=key, base_url=cfg["base_url"],
                                timeout=120.0, max_retries=2)
    return _THREAD.client


def _extract_json(text):
    """从模型输出里挖第一个完整 JSON 对象；失败返回 None。"""
    if not text:
        return None
    raw = text.strip()
    fence = _JSON_FENCE_RE.search(raw)
    if fence:
        raw = fence.group(1).strip()
    start = raw.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    escaped = False
    for i in range(start, len(raw)):
        ch = raw[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    data = json.loads(raw[start:i + 1])
                except ValueError:
                    return None
                return data if isinstance(data, dict) else None
    return None


def _call_json(system, user, temperature, max_tokens, label, attempts=3):
    """调用模型并解析 JSON；网络/格式失败时重试（429/5xx 指数退避）。"""
    last_error = ""
    client = _client()
    for attempt in range(1, attempts + 1):
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            text = resp.choices[0].message.content or ""
            data = _extract_json(text)
            if isinstance(data, dict):
                return data, ""
            last_error = "模型没有返回 JSON 对象：" + text[:80]
        except Exception as error:  # noqa: BLE001 —— 网络错误统一重试
            last_error = str(error)
        if attempt < attempts:
            time.sleep(min(2 ** attempt, 8))
    return None, last_error


def parse_score_output(data):
    """校验评分输出，返回 (score:int|None, reason:str, error:str)。"""
    if not isinstance(data, dict):
        return None, "", "评分为空"
    value = data.get("score")
    if isinstance(value, bool) or value is None:
        return None, "", "score 不是数字"
    if isinstance(value, str):
        text = value.strip().rstrip("分").strip()
        try:
            value = float(text)
        except ValueError:
            return None, "", "score 不是数字"
    if not isinstance(value, (int, float)):
        return None, "", "score 不是数字"
    score = int(max(0, min(10, round(value))))
    reason = " ".join(str(data.get("reason") or "").split())
    if score < PASS_SCORE and not reason:
        return None, "", "9 分以下没有给出理由"
    if not reason:
        reason = "覆盖要点，无明显问题"
    return score, reason, ""


def _clean_text(value, limit):
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()[:limit]


def _clean_list(value, limit, max_items):
    if not isinstance(value, list):
        return []
    out = []
    for item in value[:max_items]:
        text = _clean_text(item, limit)
        if text:
            out.append(text)
    return out


def _item_context(item, include_reference=True):
    bits = [f"题目：{item.get('question', '')}"]
    if item.get("role"):
        bits.append(f"岗位：{item['role']}")
    if item.get("category"):
        bits.append(f"分类：{item['category']}")
    if item.get("difficulty"):
        bits.append(f"难度：{item['difficulty']}")
    opts = item.get("options") or []
    if opts:
        bits.append("选项：\n" + "\n".join(str(o) for o in opts))
    if include_reference and item.get("answer"):
        bits.append("参考答案（供参考，不必逐字一致）：\n" + str(item["answer"]))
    points = item.get("key_points") or []
    if include_reference and points:
        bits.append("参考要点：\n" + "\n".join(f"- {p}" for p in points))
    return "\n".join(bits)


def writer_call(item, previous_answer="", reasons=None):
    """让模型写/重写答案；返回 dict 或 None。"""
    user = _item_context(item, include_reference=bool(item.get("reference_answer")))
    if item.get("reference_answer"):
        user += "\n\n参考材料：\n" + str(item["reference_answer"])
    if previous_answer:
        user += "\n\n上一版回答：\n" + previous_answer
    if reasons:
        user += "\n\n评审意见（必须逐条解决）：\n" + "\n".join(
            f"{i}. {r}" for i, r in enumerate(reasons, 1))
    user += "\n\n请输出 JSON 对象。"
    data, error = _call_json(WRITER_SYSTEM, user, WRITER_TEMPERATURE, 1800,
                             "writer" if not previous_answer else "reviser")
    if not data:
        return None, error
    answer = _clean_text(data.get("answer"), 1200)
    points = _clean_list(data.get("key_points"), 100, 5)
    if not answer or len(points) < 2:
        return None, "模型没有给出可用答案（answer 为空或要点不足 2 条）"
    return {
        "answer": answer,
        "key_points": points,
        "pitfalls": _clean_list(data.get("pitfalls"), 110, 3),
        "follow_ups": _clean_list(data.get("follow_ups"), 120, 2),
    }, ""


def score_call(item, answer, temperature, slot):
    """一次独立评分；返回 {score, reason}，失败时 score=None 并带 error。"""
    user = (
        _item_context(item, include_reference=False)
        + "\n\n候选人回答：\n" + answer
        + f"\n\n你是第 {slot}/2 位独立评审，请独立打分。只输出 JSON 对象。"
    )
    extra = ""
    for attempt in range(2):
        data, error = _call_json(SCORER_SYSTEM, user + extra, temperature, 400,
                                 f"scorer-{slot}")
        if data is not None:
            score, reason, bad = parse_score_output(data)
            if score is not None:
                return {"score": score, "reason": reason}
            error = bad
        extra = ("\n\n上一次输出不合格：" + (error or "格式错误")
                 + "。请重新输出严格 JSON：score 为 0~10 整数；score 低于 9 时必须给出具体 reason。")
    return {"score": None, "reason": "", "error": error or "评分调用失败"}


def review_item(item, *, max_rounds=2, review_trusted=False, score_only=False, log=None):
    """复核单道题；返回带有 `review` 字段的 item 副本。"""
    out = dict(item)
    out_id = str(item.get("id", ""))
    answer = _clean_text(item.get("answer"), 2000)
    trusted = bool(item.get("trusted")) or (item.get("origin") == "open-source" and bool(answer))
    now = lambda: datetime.datetime.now().isoformat(timespec="seconds")

    if trusted and not review_trusted and answer:
        out["reviewed"] = True
        out["review_status"] = "trusted-open-source"
        out["review"] = {
            "passed": True,
            "status": "trusted-open-source",
            "threshold": PASS_SCORE,
            "final_scores": [],
            "rounds": [],
            "note": "开源答案直接采用，未跑模型复核",
            "finished_at": now(),
        }
        if log:
            log(f"{out_id} trusted-open-source")
        return out

    rounds = []
    final_scores = []
    final_reasons = []
    status = "failed"
    error_note = ""

    if not answer:
        generated, err = writer_call(out)
        if not generated:
            out["reviewed"] = False
            out["review_status"] = "error"
            out["review"] = {
                "passed": False, "status": "error", "threshold": PASS_SCORE,
                "error": err or "生成答案失败", "rounds": [], "final_scores": [],
                "finished_at": now(),
            }
            if log:
                log(f"{out_id} error: {err}")
            return out
        answer = generated["answer"]
        out.update(generated)

    for round_no in range(1, max(1, max_rounds) + 1):
        scores = []
        for slot, temp in enumerate(SCORER_TEMPERATURES, 1):
            scores.append(score_call(out, answer, temp, slot))
        final_scores = scores
        valid = [s for s in scores if isinstance(s.get("score"), int)]
        passed = len(valid) == 2 and all(s["score"] >= PASS_SCORE for s in valid)
        rounds.append({"round": round_no, "answer": answer, "scores": scores,
                       "passed": passed})
        final_reasons = [s.get("reason", "") for s in scores
                         if isinstance(s.get("score"), int) and s["score"] < PASS_SCORE]
        if passed:
            status = "passed"
            out["answer"] = answer
            out["origin"] = out.get("origin") or "ai-draft"
            out["reviewed"] = True
            out["reviewed_at"] = datetime.date.today().isoformat()
            if log:
                log(f"{out_id} passed round {round_no} scores={[s.get('score') for s in scores]}")
            break

        failure_reasons = []
        for s in scores:
            if isinstance(s.get("score"), int):
                if s["score"] < PASS_SCORE and s.get("reason"):
                    failure_reasons.append(s["reason"])
            elif s.get("error"):
                failure_reasons.append("评分失败：" + s["error"])
        if not failure_reasons:
            failure_reasons = ["两个评分未同时达到 9 分，请进一步完善答案"]
        if score_only:
            status = "failed"
            error_note = "检验未通过：" + "；".join(failure_reasons)
            out["reviewed"] = False
            out["review_status"] = "failed"
            if log:
                log(f"{out_id} failed(score-only) scores={[s.get('score') for s in scores]}")
            break
        if round_no >= max_rounds:
            error_note = "达到最大轮数仍未通过：" + "；".join(failure_reasons)
            out["reviewed"] = False
            out["review_status"] = "failed"
            if log:
                log(f"{out_id} failed round {round_no} scores={[s.get('score') for s in scores]}")
            break

        revised, err = writer_call(out, previous_answer=answer, reasons=failure_reasons)
        if not revised:
            error_note = "重写作答失败：" + (err or "模型未返回可用答案")
            status = "error"
            out["reviewed"] = False
            out["review_status"] = "error"
            if log:
                log(f"{out_id} revise error: {err}")
            break
        answer = revised["answer"]
        out.update(revised)

    out["answer"] = answer
    out["review_status"] = status
    out["reviewed"] = (status == "passed")
    out["review"] = {
        "passed": status == "passed",
        "status": status,
        "threshold": PASS_SCORE,
        "max_rounds": max_rounds,
        "final_scores": [s.get("score") for s in final_scores],
        "final_reasons": final_reasons,
        "rounds": rounds,
        "error": error_note,
        "model": MODEL,
        "finished_at": now(),
    }
    if status == "passed":
        out["reviewed_at"] = datetime.date.today().isoformat()
    return out


def load_batch(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, list):
        return {"batch_id": Path(path).stem, "items": data}
    if isinstance(data, dict):
        if isinstance(data.get("items"), list):
            batch = dict(data)
            batch["batch_id"] = batch.get("batch_id") or Path(path).stem
            return batch
        if isinstance(data.get("questions"), list):
            batch = {k: v for k, v in data.items() if k != "questions"}
            batch["batch_id"] = batch.get("batch_id") or data.get("pack_id") or Path(path).stem
            batch["items"] = data["questions"]
            return batch
    raise ValueError("输入 JSON 既不是题目列表，也没有 items/questions 数组")


def process_batch(input_path, output_path, *, concurrency=4, max_rounds=2,
                  review_trusted=False, score_only=False, limit=0):
    batch = load_batch(input_path)
    items = batch.get("items") or []
    if limit and limit > 0:
        items = items[:limit]
    total = len(items)
    results = [None] * total
    lock = threading.Lock()
    done = 0
    started = datetime.datetime.now().isoformat(timespec="seconds")

    def log(msg):
        nonlocal done
        with lock:
            done += 1
            print(f"[{done}/{total}] {msg}", flush=True)

    def task(index, item):
        try:
            return index, review_item(item, max_rounds=max_rounds,
                                      review_trusted=review_trusted,
                                      score_only=score_only, log=log)
        except Exception as error:  # noqa: BLE001
            bad = dict(item)
            bad["reviewed"] = False
            bad["review_status"] = "error"
            bad["review"] = {
                "passed": False, "status": "error",
                "error": f"{type(error).__name__}: {error}",
                "rounds": [], "final_scores": [],
                "finished_at": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            log(f"{item.get('id', '?')} error: {error}")
            return index, bad

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = [pool.submit(task, i, item) for i, item in enumerate(items)]
        for future in concurrent.futures.as_completed(futures):
            idx, result = future.result()
            results[idx] = result

    passed = sum(1 for r in results if isinstance(r, dict) and r.get("review", {}).get("passed"))
    trusted = sum(1 for r in results if isinstance(r, dict)
                  and r.get("review_status") == "trusted-open-source")
    failed = total - passed
    out = {"agent": "study-answer-review-agent", "model": MODEL,
           "threshold": PASS_SCORE, "max_rounds": max_rounds,
           "created_at": started,
           "finished_at": datetime.datetime.now().isoformat(timespec="seconds"),
           "summary": {"total": total, "passed": passed, "failed": failed,
                       "trusted": trusted},
           "items": results}
    # 保留输入批次的元信息（pack_id/title/role/description/version/batch_id）
    for key in ("batch_id", "pack_id", "title", "role", "description", "version"):
        if key in batch:
            out[key] = batch[key]
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, out_path)
    return out


def main():
    parser = argparse.ArgumentParser(description="固定题目答案复核 Agent（双评分 >=9 通过）")
    parser.add_argument("--input", required=True, help="输入 JSON 文件或目录（*.json）")
    parser.add_argument("--output", help="输出 JSON 文件；input 为目录时表示输出目录（默认 outbox）")
    parser.add_argument("--concurrency", type=int, default=4,
                        help="并发处理的题目数（默认 4；建议 4~6，最高不建议超过 8）")
    parser.add_argument("--max-rounds", type=int, default=2,
                        help="最多评几轮（默认 2 = 初稿 + 重答一次）")
    parser.add_argument("--review-trusted", action="store_true",
                        help="对 trusted/open-source 答案也强制跑评分复核")
    parser.add_argument("--score-only", action="store_true",
                        help="只做双评分检验（不重写答案）；未通过标 failed 留待复盘")
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 题（调试用）")
    args = parser.parse_args()

    src = Path(args.input)
    if src.is_dir():
        out_dir = Path(args.output) if args.output else Path(__file__).resolve().parent / "outbox"
        out_dir.mkdir(parents=True, exist_ok=True)
        files = sorted(p for p in src.glob("*.json") if not p.name.endswith(".reviewed.json"))
        if not files:
            raise SystemExit(f"目录里没有可处理的 JSON：{src}")
        for path in files:
            out_path = out_dir / f"{path.stem}.reviewed.json"
            print(f"=== {path.name} -> {out_path.name} ===", flush=True)
            out = process_batch(path, out_path, concurrency=args.concurrency,
                                max_rounds=args.max_rounds,
                                review_trusted=args.review_trusted,
                                score_only=args.score_only, limit=args.limit)
            print("summary:", json.dumps(out["summary"], ensure_ascii=False), flush=True)
    else:
        out_path = args.output or str(Path(__file__).resolve().parent / "outbox" /
                                      f"{src.stem}.reviewed.json")
        out = process_batch(src, out_path, concurrency=args.concurrency,
                            max_rounds=args.max_rounds,
                            review_trusted=args.review_trusted,
                            score_only=args.score_only, limit=args.limit)
        print("summary:", json.dumps(out["summary"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
