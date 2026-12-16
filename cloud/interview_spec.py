# -*- coding: utf-8 -*-
import re
"""面试评分口径的**唯一来源**（2026-11-01 从同作者 myagent 的 interview_spec 思路拿过来）。

维度名、权重、版本号只在这里定义一次：
  * `score_guard` 用它们清洗模型输出、算总分；
  * `growth` 用它们做跨场维度对比/薄弱点；
  * `llm_service` 用它们拼报告提示词里的维度清单；
  * 网页/PDF 只读评分结果里的 dimensions，不硬编码维度名。

改这里任何一项（维度、权重、分制）都必须递增 SCORING_VERSION —— 否则成长曲线
会把「口径变了」误画成「水平变了」。

版本历史：
  v1 —— 四维简单平均（2026-10-27 之前的场次）
  v2 —— 按 30/30/25/15 加权；缺维度时按已有权重重新归一化（2026-10-31 起）
  v3 —— 2026-11-10 校准：评分提示词加「分档锚点」（各维 8~10/5~7/1~4 的行为
        特征）与「长度不参与评分」约束。权重与维度名不变，但给分语义变了 ——
        因此递增版本号，成长曲线会把 v2/v3 混用标出来（不误当成水平变化）。
  v4 —— 2026-12-16 从 myagent 搬来：反问、问候、空回答、复制题目、主动跳过等
        无效作答不计分（classify_answer）；语音转写的技术名词拼写错误不扣技术分。
  v5 —— 2026-12-16 从 myagent 搬来：评分标尺按维度拆分（技术正确性 9-10 不强制
        量化数字；深度/工程保留证据要求；回答长不加分）+ 逐题分数聚合出维度分
        （见 score_guard），汇总只写定性文字，统计行由代码确定性地生成。
"""

SCORING_VERSION = 5

# 顺序有语义：评分卡、成长页的维度对比、报告里的维度顺序都按它。
DIMENSIONS = (
    ("技术正确性", 0.30),
    ("深度与原理", 0.30),
    ("工程与场景思考", 0.25),
    ("表达与结构", 0.15),
)

DIMENSION_NAMES = tuple(name for name, _ in DIMENSIONS)
DIMENSION_WEIGHTS = dict(DIMENSIONS)

# 报告提示词里用的中文顿号清单（如「技术正确性、深度与原理、…」）
DIMENSION_TEXT = "、".join(DIMENSION_NAMES)


def weighted_total(dims) -> int:
    """按权重算 0~100 总分（不是四维简单平均）。

    dims 可以是：
      * [{"name": "技术正确性", "score": 8}, ...]
      * {"技术正确性": 8, ...}

    缺维度时只对**已评维度**的权重重新归一化 —— 未考察的维度不应该按 0 分
    拉低总分（与 myagent 的 weighted_overall 同一条规则）。
    """
    if isinstance(dims, dict):
        pairs = dims.items()
    else:
        pairs = ((d.get("name"), d.get("score")) for d in (dims or []) if isinstance(d, dict))
    total = 0.0
    weight_sum = 0.0
    for name, score in pairs:
        weight = DIMENSION_WEIGHTS.get(name, 0.0)
        if not weight or not isinstance(score, (int, float)) or isinstance(score, bool):
            continue
        total += float(score) * weight
        weight_sum += weight
    if weight_sum <= 0:
        return 0
    return int(round(total / weight_sum * 10))


# ---------------- 无效作答识别（2026-12-16 从 myagent 的 interview_spec 搬来） ----------------

# 语音提交的回答在评分提示里带这个标注：ASR 会把技术名词听错（同音字/拼写），
# 那不算候选人说错。标记由 score_interview 按会话 input_mode=voice 加在问答清单里。
VOICE_MARK = "语音转写"

_REVERSE_MARKERS = ("有什么想问我的", "有什么问题要问我", "想问我什么", "有问题问我")
_GREETING_RE = re.compile(
    r"^(你好|您好|hi|hello|嗨|在吗|嗯+|哦+|好的|好吧|行|可以|谢谢|thanks|thankyou|ok|okay)$")
_SKIP_RE = re.compile(r"^(跳过|下一题|pass|skip|不答了)$")
_PUNCT_RE = re.compile(r"[\W_]+", re.UNICODE)


def _normalize_answer(text) -> str:
    return _PUNCT_RE.sub("", str(text or "")).lower()


def is_reverse_question(question) -> bool:
    q = _normalize_answer(question)
    return any(marker in q for marker in _REVERSE_MARKERS)


def classify_answer(question, answer) -> str:
    """判断一轮问答该不该计分。

    返回：
      score     正常回答，计分
      reverse   反问环节，不计分
      copy      回答与问题几乎相同（误触/复制题目）
      greeting  只有问候或语气词
      empty     空回答
      skip      候选人主动跳过
    """
    if is_reverse_question(question):
        return "reverse"
    q = _normalize_answer(question)
    a = _normalize_answer(answer)
    if not a:
        return "empty"
    if a == q:
        return "copy"
    # 把题目整段抄回来（允许少量前后缀），但回答明显更长时不算
    if len(q) >= 8 and q in a and len(a) <= len(q) * 1.25:
        return "copy"
    if len(a) <= 8 and _GREETING_RE.match(a):
        return "greeting"
    if _SKIP_RE.match(a):
        return "skip"
    return "score"


SKIP_REASONS = {
    "reverse": "反问环节，不计入评分",
    "copy": "回答与问题几乎相同，疑似误触或复制题目",
    "greeting": "只有问候/语气词，没有实际作答",
    "empty": "空回答",
    "skip": "候选人主动跳过",
    "invalid": "评分模型未给出有效分数（全 0 分）",
}
