"""固定题目学习包与学习进度存储（2026-12-17）。

- 题单是仓库根目录 `study/packs/*.json`（纯内容，进版本库；含参考答案与要点）
- 学习进度按账号存 `cloud/data/study_progress/<user_id>.json`（原子写；失败只记日志）
- 只依赖标准库，坏文件/坏输入一律优雅退化，不炸服务
"""
import json
import logging
import os
import re
import time

logger = logging.getLogger(__name__)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKS_DIR = os.path.join(ROOT, "study", "packs")
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "study_progress")

_PACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_STATUSES = ("known", "fuzzy", "unknown")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as error:  # noqa: BLE001
        logger.warning(f"[学习] 读取 {path} 失败：{error}")
        return None


def _validate_pack(pack, fallback_id=""):
    if not isinstance(pack, dict):
        return None
    pack_id = str(pack.get("pack_id") or fallback_id).strip()
    questions = pack.get("questions")
    if not _PACK_ID_RE.match(pack_id) or not isinstance(questions, list) or not questions:
        return None
    clean_questions = []
    for item in questions:
        if not isinstance(item, dict):
            continue
        if not str(item.get("id", "")).strip() or not str(item.get("question", "")).strip():
            continue
        clean_questions.append(item)
    if not clean_questions:
        return None
    pack = dict(pack)
    pack["pack_id"] = pack_id
    pack["questions"] = clean_questions
    return pack


def list_packs():
    """返回全部学习包摘要（不含答案正文）。"""
    packs = []
    if not os.path.isdir(PACKS_DIR):
        return packs
    for name in sorted(os.listdir(PACKS_DIR)):
        if not name.endswith(".json"):
            continue
        pack = _validate_pack(_read_json(os.path.join(PACKS_DIR, name)), name[:-5])
        if not pack:
            continue
        categories = []
        for item in pack["questions"]:
            cat = str(item.get("category") or "").strip()
            if cat and cat not in categories:
                categories.append(cat)
        packs.append({
            "pack_id": pack["pack_id"],
            "title": str(pack.get("title") or pack["pack_id"]),
            "role": str(pack.get("role") or ""),
            "description": str(pack.get("description") or ""),
            "count": len(pack["questions"]),
            "categories": categories,
            "version": pack.get("version", 1),
        })
    return packs


def get_pack(pack_id):
    """按 pack_id 读取完整学习包；不存在或形状不对返回 None。"""
    pack_id = str(pack_id or "").strip()
    if not _PACK_ID_RE.match(pack_id):
        return None
    path = os.path.join(PACKS_DIR, pack_id + ".json")
    # 防路径穿越：正则已挡住 / 和 ..，这里再确认落在目录内
    if os.path.commonpath([os.path.abspath(PACKS_DIR), os.path.abspath(path)]) != os.path.abspath(PACKS_DIR):
        return None
    return _validate_pack(_read_json(path), pack_id)


# ---------------- 学习进度 ----------------

def _progress_path(user_id):
    user_id = str(user_id or "").strip()
    if not _USER_ID_RE.match(user_id):
        return None
    return os.path.join(DATA_DIR, user_id + ".json")


def _clean_items(raw, allowed_ids):
    items = {}
    if not isinstance(raw, dict):
        return items
    for qid, value in raw.items():
        if qid not in allowed_ids or not isinstance(value, dict):
            continue
        status = value.get("status")
        if status not in _STATUSES:
            status = None
        # 自测评分（1~10）与评分时间；没有掌握度状态但有评分也要保存（学习成长统计用）
        score = None
        raw_score = value.get("score")
        if raw_score is not None and not isinstance(raw_score, bool):
            try:
                numeric = float(raw_score)
                if 0 <= numeric <= 10:
                    score = int(round(numeric)) if abs(numeric - round(numeric)) < 1e-6 else round(numeric, 1)
            except (TypeError, ValueError):
                score = None
        if status is None and score is None:
            continue
        try:
            updated = float(value.get("updated_at") or 0)
            next_review = float(value.get("next_review") or 0)
            count = max(0, int(value.get("review_count") or 0))
            score_at = float(value.get("score_at") or 0)
        except (TypeError, ValueError):
            updated, next_review, count, score_at = 0, 0, 0, 0
        item = {
            "updated_at": updated,
            "next_review": next_review,
            "review_count": count,
        }
        if status is not None:
            item["status"] = status
        if score is not None:
            item["score"] = score
            item["score_at"] = score_at
        items[qid] = item
    return items


def load_progress(user_id, pack_id):
    """读取某个用户在某个题单上的进度；没有/坏文件返回空结构。"""
    if not isinstance(pack_id, str) or not _PACK_ID_RE.match(pack_id):
        return {"items": {}, "last_id": ""}
    path = _progress_path(user_id)
    if not path:
        return {"items": {}, "last_id": ""}
    data = _read_json(path) or {}
    packs = data.get("packs") if isinstance(data, dict) else {}
    entry = packs.get(pack_id) if isinstance(packs, dict) else {}
    if not isinstance(entry, dict):
        return {"items": {}, "last_id": ""}
    pack = get_pack(pack_id) or {"questions": []}
    allowed = {str(q.get("id", "")) for q in pack.get("questions", []) if isinstance(q, dict)}
    return {
        "items": _clean_items(entry.get("items"), allowed),
        "last_id": str(entry.get("last_id") or "")[:80],
    }


def save_progress(user_id, pack_id, items, last_id=""):
    """保存某用户某题单的进度；返回是否成功。"""
    if not isinstance(pack_id, str) or not _PACK_ID_RE.match(pack_id):
        return False
    path = _progress_path(user_id)
    if not path:
        return False
    pack = get_pack(pack_id)
    if not pack:
        return False
    allowed = {str(q.get("id", "")) for q in pack.get("questions", []) if isinstance(q, dict)}
    clean = _clean_items(items, allowed)
    data = _read_json(path)
    if not isinstance(data, dict):
        data = {}
    packs = data.get("packs")
    if not isinstance(packs, dict):
        packs = {}
    packs[pack_id] = {
        "items": clean,
        "last_id": str(last_id or "")[:80],
        "updated_at": time.time(),
    }
    data["packs"] = packs
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return True
    except Exception as error:  # noqa: BLE001
        logger.warning(f"[学习] 保存进度失败 user={str(user_id)[:8]}… pack={pack_id}：{error}")
        return False
