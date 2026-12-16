"""
AI模拟面试官 — 会话管理
负责：C同学
"""
import time, logging
logger = logging.getLogger(__name__)

class InterviewSession:
    def __init__(self, session_id: str, role: str, pressure: str = "标准",
                 target_rounds: int = 10, input_mode: str = "text"):
        self.session_id = session_id
        self.role = role
        # 回答来源：voice（设备 ASR）/ text（文字演练）。
        # 评分时 voice 回答会打「语音转写」标注，ASR 拼写错误不扣技术分（2026-12-16）。
        self.input_mode = input_mode if input_mode in ("voice", "text") else "text"
        # 压力档位（温和 / 标准 / 压力）：**建会话时钉住**，同 role ——
        # 中途客户端传了新档位也不改（见 get_or_create_session）。
        self.pressure = pressure
        # 目标问答轮数（2026-11-01）：同样建会话时钉住；报告在第 N+1 次 K1。
        # 旧客户端不带这个字段时用默认 10（与原行为一致）。
        self.target_rounds = target_rounds
        self.history = []
        self.created_at = time.time()
        self.updated_at = time.time()
        self.question_count = 0
        self.is_finished = False
        # P2 的结构化评分。**默认 None**（未评分 / 评分失败 / 老数据）——
        # 消费方（网页、导出）都必须能接受它不存在，见 snapshot() 的注释。
        self.score = None
        # 副语言指标（2026-10-27）：每轮回答一条，见 speech_metrics.py。
        # 只给展示/导出用，**绝不进 LLM 的 messages**（同 score 的纪律）。
        self.expression = []
        # 结构化面试笔记（2026-11-10）：每轮回答后由**后台线程**异步整理
        # （见 app.py 的 _start_note）。同样只给展示/导出用，不进 messages。
        # 条目格式：{"round", "question", "answer", "note": {...}, "created_at"}
        self.notes = []
        # 逐题复盘·流式版（2026-11-10）：报告轮之后由后台线程**逐题**生成，
        # 每完成一题就落库 —— 网页轮询时一条条出现（不等评分整体算完）。
        # 条目格式：{"index", "question", "evidence", "suggestion"}
        self.per_question_live = []
        # 账号归属（2026-10-27）：扫码绑定的用户 id；未绑定为空串。
        # 建会话时钉住 —— 一场面试中途换账号不会把记录劈成两半。
        self.user_id = ""
    def add_user_message(self, text: str):
        self.history.append({"role": "user", "content": text})
        self.updated_at = time.time()
    def add_ai_message(self, text: str):
        self.history.append({"role": "assistant", "content": text})
        self.question_count += 1
        self.updated_at = time.time()
    def add_expression(self, metrics: dict):
        """记一轮表达指标（speech_metrics.speech_metrics 的返回值 + 轮次号）。"""
        if not metrics:
            return
        entry = {"round": len(self.expression) + 1}
        entry.update(metrics)
        self.expression.append(entry)
        self.updated_at = time.time()
    def add_note(self, entry: dict):
        """记一条结构化笔记（后台线程调用；格式见 __init__ 的 notes 注释）。"""
        if not entry:
            return
        self.notes.append(entry)
        self.updated_at = time.time()
    def add_live_review(self, entry: dict):
        """记一条逐题复盘（后台线程调用；同题号重复到达时以最新为准）。"""
        if not entry:
            return
        index = entry.get("index")
        for i, old in enumerate(self.per_question_live):
            if old.get("index") == index:
                self.per_question_live[i] = entry
                self.updated_at = time.time()
                return
        self.per_question_live.append(entry)
        self.updated_at = time.time()
    def get_history(self):
        return self.history
    def finish(self):
        self.is_finished = True
        self.updated_at = time.time()

class SessionManager:
    def __init__(self):
        self.sessions = {}
    def get_or_create_session(self, session_id: str, role: str,
                              pressure: str = "标准",
                              target_rounds: int = 10,
                              input_mode: str = "text") -> InterviewSession:
        if session_id in self.sessions:
            return self.sessions[session_id]
        session = InterviewSession(session_id, role, pressure, target_rounds,
                                   input_mode)
        self.sessions[session_id] = session
        return session
    def discard_session(self, session_id: str) -> bool:
        """舍弃一场会话：只从**内存**移除（落盘那份由 session_store.delete 删）。

        与 `finish()` 的区别：finish 是"正常结束、要出报告"；discard 是"这整场
        **不要了**"—— 用于误触 K1 / 岗位选错（板子 K2 长按）。
        """
        return self.sessions.pop(session_id, None) is not None

    def get_session(self, session_id: str):
        return self.sessions.get(session_id)
    def clean_expired_sessions(self, max_age: int = 3600):
        """清掉太久没更新的会话（默认 1 小时）。

        调用点在 `app.py` 的**新建会话**路径上 —— 正在进行的会话不在那条路径上，
        所以绝不会被误清。清理只影响内存；会话每轮都落盘（见 cloud/session_store.py），
        磁盘那份不受影响。
        """
        now = time.time()
        expired = [sid for sid, sess in self.sessions.items() if now - sess.updated_at > max_age]
        for sid in expired:
            # 用 pop 而不是 del：这条路径今天看着不会并发，但"顺手删一个可能已经
            # 不存在的键"是 KeyError 的经典来源，而它的后果是 500 —— 对一次面试来说
            # 代价远大于这五个字符。
            self.sessions.pop(sid, None)

    # ------------------------------------------------------------------
    # 以下两个方法**只读**，专供网页展示用（cloud/app.py 的 /api/history）。
    # 不创建、不修改、不清理任何会话状态，因此对板子那条链路没有任何影响。
    # ------------------------------------------------------------------
    def get_latest_session(self):
        """返回最近更新的一场会话；一个会话都没有时返回 None。"""
        if not self.sessions:
            return None
        return max(self.sessions.values(), key=lambda s: s.updated_at)

    def snapshot(self, session_id: str = None):
        """把一场会话导出成可直接 jsonify 的纯数据；找不到则返回 None。

        ⚠️ 刻意只**读取**、不往 history 的字典里加字段（比如时间戳）：
        history 会被原样送进 LLM 的 `messages` 参数（见 llm_service.next_question），
        多出来的键可能被 OpenAI SDK 一并序列化发出去。要展示的信息一律在此
        新建字典，绝不改动 session.history 本身。
        """
        session = self.sessions.get(session_id) if session_id else self.get_latest_session()
        if session is None:
            return None

        # 先取快照，避免遍历时工作线程正好在 append
        messages = list(session.history)
        return {
            "session_id": session.session_id,
            "role": session.role,
            "pressure": session.pressure,
            "target_rounds": session.target_rounds,
            "input_mode": getattr(session, "input_mode", "text"),
            "question_count": session.question_count,
            "is_finished": session.is_finished,
            # P2 的评分由**后台线程**写入（见 app.py 的 _start_scoring），所以这里
            # 读到的可能是旧值 —— 评分的消费者只有网页和导出，晚一拍无妨；
            # 而它**绝不进端侧那条响应**（那边是 app.py 里单独 jsonify 的固定字段）。
            "score": session.score,
            # 副语言指标：老会话/落盘老数据没有这个字段 → 消费方按空列表处理。
            "expression": list(session.expression),
            # 结构化面试笔记（2026-11-10）：后台线程逐轮追加，按轮次排序导出。
            # 老数据同样可能没有 → 消费方按空列表处理。
            "notes": sorted(list(session.notes),
                            key=lambda n: n.get("round", 0)),
            # 逐题复盘·流式版（2026-11-10）：题号排序；评分里的 per_question
            # 到达后是权威版本，网页/导出优先用它，这个只做"生成中"的渐进展示。
            "per_question_live": sorted(list(session.per_question_live),
                                        key=lambda n: n.get("index", 0)),
            "user_id": session.user_id,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        }
