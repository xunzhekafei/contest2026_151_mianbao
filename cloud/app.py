"""
AI模拟面试官 — 云端 Flask 服务
"""
from flask import Flask, request, jsonify, send_file, Response
import base64
import io
import json
import os
import queue
import threading
import uuid
import time
import collections
import html as html_mod
import logging
import model_config
from llm_service import (DEFAULT_PRESSURE, PRESSURE_LEVELS, extract_note,
                         llm_interview, review_one, score_interview,
                         score_study_answer)
from asr_service import asr_audio_to_text
from tts_service import tts_text_to_audio
from reply_guard import flatten_for_tts, strip_meta
from speech_metrics import speech_metrics
from growth import build_growth
from session_manager import SessionManager
from question_bank import warmup as warmup_question_bank, normalize_role
import interview_stage
from live_stream import SentenceAccumulator
import report_export
import session_store
import study_store
import user_store

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)
session_manager = SessionManager()


def _snapshot(session_id=None):
    """取一份会话快照：**内存优先，磁盘兜底**；都没有则返回 None。

    磁盘兜底是为了让重启不再等于"上一场没了"：会话在每轮结束时落盘
    （见 cloud/session_store.py），重启后网页仍能看到上一场、也仍能导出报告。
    只读，不创建会话 —— 展示层调用它不会产生任何副作用。
    """
    snap = session_manager.snapshot(session_id)
    if snap is not None:
        return snap
    return session_store.load(session_id) if session_id else session_store.load_latest()


def _current_user():
    """网页当前用户：来自 `uid` cookie；没有就返回 None（公共浏览模式）。

    刻意**不做强制登录**：演示时评委用电脑直接打开 `/` 和 `/history` 仍能看
    （这是只读展示页）；登录只影响"我的记录"过滤。
    """
    uid = request.cookies.get("uid", "")
    return user_store.user_for_id(uid) if uid else None


def _user_from_request(data=None):
    """接口调用者：优先请求体 `user_token`（设备），其次网页 cookie。"""
    token = ""
    if isinstance(data, dict):
        token = (data.get("user_token") or "").strip()
    user = user_store.user_for_token(token) if token else None
    return user or _current_user()


def _start_scoring(session_id):
    """报告轮之后，**在后台线程里**跑结构化评分（P2）。

    三条纪律，每条都有代价换来的理由：

    * **只"发起"不"等待"** —— 评分是额外一次 LLM 调用（实测十几秒），而板子正
      阻塞等这个回包。放在请求线程里就是把那十几秒加到板子头上，违反"云端处理
      不能让端侧多等"这条底线。所以线程在这里起、响应紧接着返回。
    * **绝不改端侧响应体** —— 评分只进会话快照（网页 / 导出 / 落盘），
      `handle_interview` 里那段 jsonify 一个字段都不动。板子只解析 5 个字段、
      缓冲 8MB，多塞东西没有半点好处。
    * **失败只记日志** —— 评分是锦上添花，不能影响一场已经完成的面试。
      整段包在 try 里，异常一律吞掉记 warning。

    返回刚起的那个线程（调用方直接丢掉），**为的是让测试能 join 它** ——
    否则"评分到底有没有写进会话"只能靠 sleep 去猜，那是最不可靠的一种测试。
    """
    def _work():
        try:
            session = session_manager.get_session(session_id)
            if session is None:
                return                      # 会话已被清理，那就算了
            score = score_interview(session.role, list(session.history),
                                    input_mode=getattr(session, "input_mode", "text") or "text")
            if not score:
                logger.warning(f"[评分] session={session_id} 未拿到可用评分（跳过）")
                return
            session.score = score
            # 落一份带评分的存档。session_store 的原子写**本来就是为"后台线程与
            # 主线程先后写同一个文件"设计的**（见它的 docstring 第二条）。
            session_store.save(session_manager.snapshot(session_id))
            logger.info(f"[评分] session={session_id} 完成：总分 {score.get('total')}，"
                        f"{len(score.get('dimensions', []))} 个维度")
        except Exception as error:          # noqa: BLE001 —— 见上面第三条
            logger.warning(f"[评分] session={session_id} 评分线程出错"
                           f"（不影响这场面试）：{error}")

    thread = threading.Thread(target=_work, name=f"score-{session_id[:8]}", daemon=True)
    thread.start()
    return thread


def _last_question(session):
    """这一轮回答对应的提问（history 里最近一条 assistant）。

    调用点必须在 `add_user_message()` **之后**：此时 history[-1] 是刚记下的
    回答，往前找最近一条 assistant 就是它要回答的那个问题。
    """
    for message in reversed(session.get_history()):
        if message.get("role") == "assistant":
            return message.get("content", "")
    return ""


def _start_note(session_id, round_no, question, answer):
    """每轮回答后，在后台把这一轮整理成结构化笔记（2026-11-10）。

    纪律同 _start_scoring：只发起不等待（不增加端侧延迟）、失败静默、
    只写会话快照（网页 / 导出 / 落盘），绝不改端侧响应体。
    """
    def _work():
        try:
            session = session_manager.get_session(session_id)
            if session is None:
                return                      # 会话已被清理（舍弃本场），那就算了
            note = extract_note(session.role, question, answer)
            if not note:
                return
            session.add_note({
                "round": round_no,
                "question": (question or "")[:120],
                "answer": (answer or "")[:200],
                "note": note,
                "created_at": time.time(),
            })
            session_store.save(session_manager.snapshot(session_id))
            _event("笔记", f"第 {round_no} 轮已整理", session_id)
            logger.info(f"[笔记] session={session_id} 第 {round_no} 轮已整理")
        except Exception as error:          # noqa: BLE001 —— 见上面"失败静默"
            logger.warning(f"[笔记] session={session_id} 整理失败（不影响面试）：{error}")

    thread = threading.Thread(target=_work, name=f"note-{session_id[:8]}", daemon=True)
    thread.start()
    return thread


def _question_pairs(session):
    """把 history 折成 [(题号, 问题, 回答), ...]（报告正文不会被当成问题）。

    规则：assistant 消息是"当前问题"；每条 user 消息与最近一条 assistant 配对。
    报告轮里最后一条 assistant 是报告正文（之后没有 user），不会被配上。
    """
    pairs = []
    question = "（开场，没有前置问题）"
    for message in session.get_history():
        role = message.get("role")
        content = message.get("content", "")
        if role == "assistant":
            question = content
        elif role == "user":
            pairs.append((len(pairs) + 1, question, content))
    return pairs


def _start_review_stream(session_id):
    """报告轮之后，**逐题**生成复盘条目（2026-11-10，后台线程）。

    与 _start_scoring 并行：评分整体要十几秒才回来，而这里每完成一题就把
    `per_question_live` 落一次盘 —— 网页轮询（每 2 秒）时能一条条看到，
    不用干等。评分到达后其 `per_question` 是权威版本，展示层优先用它。

    纪律：只发起不等待 / 失败静默 / 只写会话快照，不动端侧响应。
    """
    def _work():
        try:
            session = session_manager.get_session(session_id)
            if session is None:
                return
            for index, question, answer in _question_pairs(session):
                if not (answer or "").strip():
                    continue
                item = review_one(session.role, question, answer)
                if not item:
                    continue
                session.add_live_review({
                    "index": index,
                    "question": (question or "")[:120],
                    "evidence": item.get("evidence", ""),
                    "suggestion": item.get("suggestion", ""),
                })
                session_store.save(session_manager.snapshot(session_id))
                _event("复盘", f"第 {index} 题已生成", session_id)
        except Exception as error:          # noqa: BLE001 —— 见上面"失败静默"
            logger.warning(f"[复盘] session={session_id} 逐题生成失败（不影响报告）：{error}")

    thread = threading.Thread(target=_work, name=f"review-{session_id[:8]}", daemon=True)
    thread.start()
    return thread

# ---- 启动时校验模型密钥：空 key 直接拒绝启动 ----
# 语音（ASR/TTS）走 MIMO_API_KEY；文本 LLM（面试官/评分/学习/复核）走 DEEPSEEK_API_KEY。
# 两个都在仓库根目录 .env（已被 .gitignore 忽略）或环境变量里配置。
# 空 key 的症状很难查（例如 TTS 仍 HTTP 200 但 tts_audio 为空），宁可启动时就退出。
_VOICE_KEY = os.environ.get("MIMO_API_KEY", "").strip()
_TEXT_KEY = os.environ.get("DEEPSEEK_API_KEY", "").strip()
_missing = []
if not _VOICE_KEY:
    _missing.append("MIMO_API_KEY（语音 ASR/TTS）")
if not _TEXT_KEY:
    _missing.append("DEEPSEEK_API_KEY（文本 LLM）")
if _missing:
    logger.error("=" * 74)
    logger.error("⛔ 缺少模型密钥：%s，拒绝启动。" % "、".join(_missing))
    logger.error("   请在仓库根目录 .env 中填写（该文件不入库，也不要提交到 git）：")
    logger.error(r"     D:\面包包\contest2026_151_mianbao\.env")
    logger.error("     MIMO_API_KEY=...          # 语音 ASR/TTS")
    logger.error("     DEEPSEEK_API_KEY=...      # 其他文本模型")
    logger.error("   填好后重新启动 Flask 即可；密钥不会被打进日志。")
    logger.error("=" * 74)
    raise SystemExit(1)
logger.info("[密钥] MIMO_API_KEY 已加载（长度 %d）；DEEPSEEK_API_KEY 已加载（长度 %d）"
            % (len(_VOICE_KEY), len(_TEXT_KEY)))

# ---- 启动时预热题库（见 cloud/question_bank.py）----
# Flask dev server 默认多线程，第一次请求进来再加载会有并发竞争；预热一次之后就只读缓存。
# ⚠️ 演示当天**必须看这几行日志**：题库没加载成功不会报错，只会静默退化成自由提问
#    （面试照样能跑，但选题不再走题库）—— 缺了数据要当场发现，别到台上才发现。
_bank = warmup_question_bank()
if _bank["loaded"]:
    logger.info(f"[题库] 就绪：{_bank['records']} 道题，岗位：{'、'.join(_bank['roles'])}")
else:
    logger.warning(f"[题库] 未加载到题目（目录 {_bank['dir']}）—— 面试将退化为自由提问，"
                   f"不注入参考题。检查 question_bank/data/ 是否随代码一起拷过去了。")


# ---- 已结束会话的幂等返回 & 同一会话的并发闸（2026-10-18）----
#
# 背景（真机日志）：文字演练页连发两条「结束面试」→ 同一场里生成**两份报告**、
# 触发两次评分、历史里出现连续两条候选人消息。前端有防连点（按钮置灰），但报告轮
# ~10 秒的窗口里仍可能被绕过 —— 在服务端兜底：
#   1. **已结束**：不跑 ASR/LLM、不写历史，原样回最后一条（报告）；
#   2. **并发**：同一 session_id 同时只处理一个请求，后来的直接 409。
# 板子那条链路是单工作线程，正常**永远不会**触发这两条 —— 它们只为
# "网页/脚本乱发" 与 "网络重试" 兜底。
_inflight_lock = threading.Lock()
_inflight = set()


def _begin_request(session_id):
    with _inflight_lock:
        if session_id in _inflight:
            return False
        _inflight.add(session_id)
        return True


def _end_request(session_id):
    with _inflight_lock:
        _inflight.discard(session_id)


# ---- 云端事件面板（2026-11-06）----
# 用户反馈"上传失败时看不到云端发生了什么"。这里用内存环形缓冲记最近事件，
# 提供 /status 网页与 /api/status JSON —— 只服务排练/演示排查，不参与面试逻辑。
_EVENTS = collections.deque(maxlen=300)
_EVENT_LOCK = threading.Lock()


def _event(kind, detail, session_id=""):
    with _EVENT_LOCK:
        _EVENTS.append({
            "ts": time.strftime("%H:%M:%S"),
            "kind": kind,
            "session": (session_id or "")[:8],
            "detail": str(detail),
        })


def _finished_payload(session_id, session):
    """已结束的会话再收到请求：幂等返回报告。

    TTS 照常合成 —— 板子的成功判据是"tts_audio 非空"，返回空音频会被它当成
    故障去重试（见 network_client 的判据）。多花一次 TTS 换的是"同一场最多
    一份报告"。
    """
    last = ""
    for message in reversed(session.get_history()):
        if message.get("role") == "assistant":
            last = message.get("content", "")
            break
    return {
        "type": "report",
        "text": last,
        "tts_audio": tts_text_to_audio(flatten_for_tts(last),
                                       style="专业、友好、有洞察力的面试官") if last else "",
        "session_id": session_id,
        "next_action": "finish",
        "user_text": "",
    }


def _interview_core(data):
    """语音面试主链路核心 —— JSON 入口与流式上传入口共用（2026-11-10）。"""
    acquired = False
    try:
        if not data:
            return jsonify({"type": "error", "text": "请求体不能为空", "tts_audio": "", "session_id": "", "next_action": "finish"}), 400

        session_id = data.get('session_id', '')
        audio_base64 = data.get('audio', '')
        audio_format = data.get('audio_format', 'wav')
        # 默认岗位与端侧 Kconfig 的默认值保持一致（板子每次都显式带 role，
        # 这里只影响手工 curl 测试）。改成题库里有的岗位，手工测时也能拿到参考题。
        role = data.get('role', 'AI 应用开发')
        # 压力档位：客户端传什么就认什么（未知值退回标准）；实际生效值以
        # **建会话时**为准（见 get_or_create_session 与 llm_interview 调用点）。
        pressure = data.get('pressure')
        if pressure not in PRESSURE_LEVELS:
            pressure = DEFAULT_PRESSURE
        # 目标问答轮数（2026-11-01）：建会话时钉住；旧客户端不带 → 默认 10。
        target_rounds = interview_stage.normalize_target(data.get('target_rounds'))
        state = data.get('state', '')
        history = data.get('history', [])

        if not session_id:
            session_id = str(uuid.uuid4())
            logger.info(f"创建新会话: {session_id}")

        # 获取或创建会话（压力档位同 role：建会话时钉住）
        is_new = session_manager.get_session(session_id) is None
        session = session_manager.get_or_create_session(session_id, role, pressure,
                                                        target_rounds,
                                                        input_mode="voice")
        # 账号归属：只在新会话上写一次（中途换账号不改已有场次）。
        if is_new:
            user = _user_from_request(data)
            session.user_id = user.get("id", "") if user else ""

        # 只在"开新会话"这一条路径上清理过期会话：正在进行的会话绝不会被扫到
        # —— 走这条路径时它根本不在内存里。清理是为了让长期挂着的进程内存不
        # 无界增长（会话现在还会落盘，磁盘那份不受影响）。
        if is_new:
            session_manager.clean_expired_sessions()

        t_req = time.time()
        _event("请求", "语音 state=%s role=%s audio=%dKB" % (state, role,
               len(audio_base64) // 1024), session_id)

        # 已结束：幂等返回既有报告（见 _finished_payload 的注释）
        if session.is_finished:
            logger.info(f"[session={session_id}] 已结束，返回既有报告（不重复处理）")
            _event("幂等", "会话已结束，返回既有报告", session_id)
            return jsonify(_finished_payload(session_id, session))

        # 并发闸：同一会话同时只处理一个请求
        if not _begin_request(session_id):
            logger.warning(f"[session={session_id}] 上一条还在处理，拒绝并发请求")
            _event("拒绝409", "上一条还在处理（并发闸）—— 端侧会显示上传失败",
                   session_id)
            return jsonify({"type": "error", "text": "上一条还在处理，请稍候",
                            "tts_audio": "", "session_id": session_id,
                            "next_action": "continue"}), 409
        acquired = True

        # 如果有音频数据，先进行 ASR 识别
        user_text = ""
        if audio_base64 and state == "recording_finished":
            logger.info(f"[session={session_id}] 开始 ASR 识别...")
            t_asr = time.time()
            user_text = asr_audio_to_text(audio_base64, audio_format, "zh")
            _event("ASR", "%d 字 / %dms：%s" % (
                len(user_text or ""),
                int((time.time() - t_asr) * 1000),
                (user_text or "")[:40]), session_id)
            if user_text:
                logger.info(f"[session={session_id}] ASR 识别结果: {user_text[:100]}...")
                session.add_user_message(user_text)
                # 结构化面试笔记（2026-11-10）：后台异步整理，不增加端侧延迟
                _start_note(session_id, max(1, session.question_count),
                            _last_question(session), user_text)
                # 副语言指标（语速/口头语/停顿）。纯统计、无额外 API 调用；
                # 失败只记日志 —— 它只影响报告里的一栏，绝不能拖垮这一轮面试。
                try:
                    session.add_expression(speech_metrics(
                        user_text, base64.b64decode(audio_base64)))
                except Exception as metrics_error:   # noqa: BLE001
                    logger.warning(f"[表达] 指标计算失败（不影响面试）：{metrics_error}")
            else:
                logger.warning(f"[session={session_id}] ASR 识别失败或未识别到语音")

            # ---- 空识别短路 ----
            # 用户没说话（整轮静音）或 ASR 失败时，绝不能让 LLM 自由发挥：
            # 实测过一次静音轮，LLM 生成了超长回复，TTS 音频 base64 让整个响应体
            # 冲破端侧的 8MB 缓冲上限（`CLOUD_RESP_MAX`），端侧直接报错中止。
            # 这里固定回一句短的，响应大小可控，且对用户是合理的交互。
            if not user_text.strip():
                reply = "抱歉，我没听清，请再说一次。"
                logger.info(f"[session={session_id}] 空识别 -> 短路回复：{reply}")
                # ⚠️ 这一句**刻意不写进历史**（原先是 add_ai_message）。
                # 它没有对应的 user 消息，塞进去会让历史变成奇数条，而报告判据是
                # `len(history) - 1 >= 2 × target_rounds`（默认 10 轮 = 20 条）
                # —— 一次静音轮就把报告推迟一次 K1，而演示脚本按"第 N+1 次出报告"
                # 排练。静音不是一段对话，不该进记录。
                # 语音照常播（TTS 在下）、响应照常返回，只是不留痕。
                return jsonify({
                    "type": "question",
                    "text": reply,
                    "tts_audio": tts_text_to_audio(
                        flatten_for_tts(reply), style="专业、友好、有洞察力的面试官"
                    ),
                    "session_id": session_id,
                    "next_action": "continue",
                    "user_text": ""
                })

        # 调用 LLM 生成回复
        logger.info(f"[session={session_id}] 调用 LLM...")
        t_llm = time.time()
        llm_result = llm_interview(role, session.get_history(), state, audio_base64,
                                   session.pressure, session.target_rounds)
        _event("LLM", "%d 字 / %dms → %s" % (
            len(llm_result.get("text", "")),
            int((time.time() - t_llm) * 1000),
            llm_result.get("next_action", "?")), session_id)
        ai_text = llm_result.get('text', '')
        next_action = llm_result.get('next_action', 'continue')

        # 将AI回复存入会话
        session.add_ai_message(ai_text)

        # 报告轮 = 这一场到此结束。此前 `is_finished` **恒为 False**：finish() 写了
        # 却从来没有调用者，于是"结束了没有"这个状态在云端根本不存在，网页也就
        # 无从判断该不该渲染报告卡片。判据与响应体里的 type 完全一致，不另立标准。
        if next_action != "continue":
            session.finish()
            logger.info(f"[session={session_id}] 面试结束（{session.question_count} 轮），"
                        f"本轮为报告轮")

        # TTS 合成
        logger.info(f"[session={session_id}] 开始 TTS...")
        t_tts = time.time()
        tts_audio_base64 = tts_text_to_audio(
            flatten_for_tts(ai_text),
            style="专业、友好、有洞察力的面试官"
        )
        _event("TTS", "%dKB / %dms" % (len(tts_audio_base64) // 1024,
               int((time.time() - t_tts) * 1000)), session_id)

        # ---- 落盘 ----
        # 位置是刻意的：**TTS 之后、return 之前**。
        #   * 放前面就把 ASR+LLM+TTS 之后又叠一次磁盘 I/O 到响应延迟上（板子正阻塞
        #     等这个回包）；
        #   * save() 自己吞掉所有异常（见 cloud/session_store.py），落盘失败只是
        #     少一份存档，绝不能把一次成功的面试变成 500。
        session_store.save(_snapshot(session_id))

        # 报告轮：起一个后台线程去评分。**在 return 之前"发起"，但不在这里等** ——
        # 线程已经跑起来，而响应马上返回，板子拿到的延迟与没有评分时完全一样。
        if next_action != "continue":
            _start_review_stream(session_id)
            _start_scoring(session_id)

        _event("完成", "type=%s 总用时 %dms" % (
            "question" if next_action == "continue" else "report",
            int((time.time() - t_req) * 1000)), session_id)
        return jsonify({
            "type": "question" if next_action == "continue" else "report",
            "text": ai_text,
            "tts_audio": tts_audio_base64,
            "session_id": session_id,
            "next_action": next_action,
            "user_text": user_text  # 返回 ASR 识别结果，便于调试
        })

    except Exception as e:
        logger.error(f"处理请求时发生错误: {str(e)}", exc_info=True)
        _event("错误", "%s: %s" % (type(e).__name__, e),
               locals().get("session_id", ""))
        return jsonify({
            "type": "error",
            "text": f"服务器内部错误: {str(e)}",
            "tts_audio": "",
            "session_id": session_id if 'session_id' in locals() else '',
            "next_action": "continue"
        }), 500
    finally:
        if acquired:
            _end_request(session_id)


@app.route('/api/interview', methods=['POST'])
def handle_interview():
    return _interview_core(request.get_json())


def _pcm16_to_wav(pcm, rate=16000, channels=1, sampwidth=2):
    """给裸 PCM 补 44 字节 WAV 头（流式上传在设备侧只发裸流，云端补头）。"""
    import struct as _struct
    data_len = len(pcm)
    header = b"RIFF" + _struct.pack("<I", 36 + data_len) + b"WAVE"
    header += b"fmt " + _struct.pack("<IHHIIHH", 16, 1, channels, rate,
                                     rate * channels * sampwidth,
                                     channels * sampwidth, 16)
    header += b"data" + _struct.pack("<I", data_len)
    return header + pcm


@app.route('/api/interview/stream', methods=['POST'])
def handle_interview_stream():
    """流式上传入口（2026-11-10，边录边传）。

    请求体 = 裸 PCM16（16k 单声道小端）字节流，chunked 或带 Content-Length；
    元数据走请求头（角色/压力档含中文 → 设备侧 URL 编码）：
      X-Session-Id / X-Role / X-Pressure / X-Target-Rounds / X-User-Token
    云端补 WAV 头后走与 /api/interview 完全相同的处理链路。

    ⚠️ 与本接口的「中断即丢弃」约定：设备中止传输时不会发 chunked 结束块，
    werkzeug 会在读流时抛 ClientDisconnected —— 本轮不会被处理，也就不会
    出现「半截音频被当成一次回答」。
    """
    import urllib.parse as _url

    def _h(name, default=""):
        return request.headers.get(name, default) or default

    session_id = _h("X-Session-Id")
    role = _url.unquote(_h("X-Role", "AI 应用开发"))
    pressure = _url.unquote(_h("X-Pressure", "标准"))
    target_rounds = _h("X-Target-Rounds", "10")
    user_token = _h("X-User-Token")

    t0 = time.time()
    buf = bytearray()
    while True:
        chunk = request.stream.read(65536)
        if not chunk:
            break
        buf.extend(chunk)
    recv = max(time.time() - t0, 1e-3)
    kb = len(buf) // 1024
    _event("上传", "流式 %dKB / %.1fs / %dKB/s" % (kb, recv, int(kb / recv)),
           session_id)

    if not buf:
        return jsonify({"type": "error", "text": "音频为空",
                        "tts_audio": "", "session_id": session_id,
                        "next_action": "continue"}), 400

    # ---- 设备流式模式（Phase 2，2026-11-11）：X-Live: 1 → SSE 边收边播 ----
    if _h("X-Live") == "1":
        if not session_id:
            session_id = str(uuid.uuid4())
        is_new = session_manager.get_session(session_id) is None
        session = session_manager.get_or_create_session(session_id, role, pressure,
                                                        interview_stage.normalize_target(
                                                            target_rounds),
                                                        input_mode="voice")
        if is_new:
            token = user_token.strip()
            user = user_store.user_for_token(token) if token else None
            session.user_id = user.get("id", "") if user else ""
        if session.is_finished:
            last = next((m.get("content", "") for m in reversed(session.get_history())
                         if m.get("role") == "assistant"), "")
            body = (_sse_pack("meta", {"session_id": session_id, "type": "report"}) +
                    _sse_pack("done", {"type": "report", "next_action": "finish",
                                        "session_id": session_id, "text": last}))
            return Response(body, mimetype="text/event-stream")
        if not _begin_request(session_id):
            return jsonify({"error": "上一条还在处理，请稍候再发",
                            "session_id": session_id,
                            "next_action": "continue"}), 409
        audio_b64 = base64.b64encode(_pcm16_to_wav(bytes(buf))).decode("ascii")
        return _live_response(session_id, session, "recording_finished",
                              audio_b64=audio_b64, audio_format="wav")

    data = {
        "session_id": session_id,
        "audio": base64.b64encode(_pcm16_to_wav(bytes(buf))).decode("ascii"),
        "audio_format": "wav",
        "role": role,
        "pressure": pressure,
        "target_rounds": target_rounds,
        "state": "recording_finished",
        "user_token": user_token,
    }
    return _interview_core(data)


@app.route('/api/interview/text', methods=['POST'])
def handle_interview_text():
    """文字演练 —— **无硬件的降级通道**，不是正式使用方式。

    三条刻意的边界：

    * **新开端点，不复用 `/api/interview`**：板子那条链路的请求体与响应体有单测守着
      （`test_scoring.py` 断言响应字段**恰好** 6 个），不该为了省几行代码去动它。
    * **不打 TTS**：文字演练的全部意义就是跳过语音通路 —— 每轮省掉 2 次语音调用，
      成本约为 PC 排练的 1/4。
    * **它不该被当成产品**：面试练习的核心是"开口说"，文字版丢掉了语速、卡壳、
      口头语这些真问题。所以页面上会写明"正式使用请对着板子说"。

    两个动作：

    | `state` | 做什么 |
    |---|---|
    | `"start"` | 创建会话，**让面试官先说第一句** —— 走 `start_interview`，那是设备链路上不可达（板子永远先录音）、专为"云端先开口"留的分支 |
    | 其余（默认） | 提交一次文字回答，拿下一句追问或报告 |
    """
    data = request.get_json() or {}
    role = data.get("role") or "AI 应用开发"
    pressure = data.get("pressure")
    if pressure not in PRESSURE_LEVELS:
        pressure = DEFAULT_PRESSURE
    target_rounds = interview_stage.normalize_target(data.get("target_rounds"))
    state = data.get("state") or "recording_finished"
    answer = (data.get("text") or "").strip()
    session_id = data.get("session_id") or ""

    if not session_id:
        session_id = str(uuid.uuid4())

    acquired = False
    try:
        is_new = session_manager.get_session(session_id) is None
        session = session_manager.get_or_create_session(session_id, role, pressure,
                                                        target_rounds,
                                                        input_mode="text")
        if is_new:
            user = _user_from_request(data)
            session.user_id = user.get("id", "") if user else ""
        # 已存在的会话**以它自己的岗位与压力档位为准**：刷新页面之后客户端可能忘了
        # 当初选的是哪个，而面试官人设、题库检索、追问强度都跟着它们走 ——
        # 不能让客户端的一次疏忽把整场带偏。
        role = session.role

        t_req = time.time()
        _event("请求", "文字 state=%s role=%s" % (state, role), session_id)

        # 已结束：幂等返回（文字演练不走 TTS，所以这里用轻量版，不白合成音频）
        if session.is_finished:
            last = next((m.get("content", "") for m in reversed(session.get_history())
                         if m.get("role") == "assistant"), "")
            logger.info(f"[session={session_id}] 已结束，返回既有报告（不重复处理）")
            _event("幂等", "文字：会话已结束，返回既有报告", session_id)
            return jsonify({"type": "report", "text": last,
                            "session_id": session_id, "next_action": "finish"})

        # 并发闸：报告轮要跑 ~10 秒，这期间连发第二条就会生成两份报告（2026-10-18 实测）
        if not _begin_request(session_id):
            logger.warning(f"[session={session_id}] 上一条还在处理，拒绝并发请求")
            _event("拒绝409", "文字：上一条还在处理", session_id)
            return jsonify({"error": "上一条还在处理，请稍候再发",
                            "session_id": session_id, "next_action": "continue"}), 409
        acquired = True

        if state == "start":
            result = llm_interview(role, session.get_history(), "start",
                                   pressure=session.pressure,
                                   target_rounds=session.target_rounds)
        else:
            if not answer:
                return jsonify({"error": "文本不能为空"}), 400
            session.add_user_message(answer)
            # 结构化面试笔记（2026-11-10）：与语音链路一致，后台异步整理
            _start_note(session_id, max(1, session.question_count),
                        _last_question(session), answer)
            # 文字演练只有文本：口头语/字数可算，时长/语速/停顿一律留空
            # （speech_metrics 对无音频的情况返回 None，前端显示"—"）。
            try:
                session.add_expression(speech_metrics(answer))
            except Exception as metrics_error:   # noqa: BLE001
                logger.warning(f"[表达] 指标计算失败（不影响演练）：{metrics_error}")
            t_llm = time.time()
            result = llm_interview(role, session.get_history(), state,
                                   pressure=session.pressure,
                                   target_rounds=session.target_rounds)
            _event("LLM", "%d 字 / %dms" % (
                len(result.get("text", "")),
                int((time.time() - t_llm) * 1000)), session_id)

        ai_text = result.get("text", "")
        next_action = result.get("next_action", "continue")
        session.add_ai_message(ai_text)

        if next_action != "continue":
            session.finish()
            logger.info(f"[session={session_id}] 文字演练结束（{session.question_count} 轮）")

        session_store.save(_snapshot(session_id))

        # 与设备链路一致：报告轮之后在后台评分（**同样只发起、不等待**）
        if next_action != "continue":
            _start_review_stream(session_id)
            _start_scoring(session_id)

        _event("完成", "文字 type=%s 总用时 %dms" % (
            "question" if next_action == "continue" else "report",
            int((time.time() - t_req) * 1000)), session_id)
        return jsonify({
            "type": "question" if next_action == "continue" else "report",
            "text": ai_text,
            "session_id": session_id,
            "next_action": next_action,
        })
    except Exception as error:
        logger.error(f"文字演练出错: {error}", exc_info=True)
        _event("错误", "文字：%s: %s" % (type(error).__name__, error),
               locals().get("session_id", ""))
        return jsonify({"error": f"服务器内部错误: {error}", "text": "",
                        "session_id": session_id, "next_action": "continue"}), 500
    finally:
        if acquired:
            _end_request(session_id)


def _sse_pack(event, payload):
    """SSE 帧格式：event + data，空行分隔。"""
    return "event: %s\ndata: %s\n\n" % (
        event, json.dumps(payload, ensure_ascii=False))


@app.route('/api/interview/live', methods=['POST'])
def handle_interview_live():
    """流式问答（2026-11-10，Phase 1：网页边出字边播报）。

    POST 同 /api/interview/text；响应 text/event-stream：
      event: meta      {"session_id", "type"}
      event: sentence  {"text", "audio"}   # audio 可能为空串（TTS 失败只出字）
      event: done      {"type", "next_action", "session_id", "text"}
      event: error     {"error"}

    LLM 用 stream=True 逐 token 收；按句切分后**每句单独过 reply_guard、单独 TTS**，
    前端边出字边播报 —— 首音延迟从"整段生成+整段合成"降到第一句的时间。
    """
    data = request.get_json() or {}
    role = data.get("role") or "AI 应用开发"
    pressure = data.get("pressure")
    if pressure not in PRESSURE_LEVELS:
        pressure = DEFAULT_PRESSURE
    target_rounds = interview_stage.normalize_target(data.get("target_rounds"))
    state = data.get("state") or "recording_finished"
    answer = (data.get("text") or "").strip()
    session_id = data.get("session_id") or ""

    if not session_id:
        session_id = str(uuid.uuid4())

    is_new = session_manager.get_session(session_id) is None
    session = session_manager.get_or_create_session(session_id, role, pressure,
                                                    target_rounds,
                                                    input_mode="text")
    if is_new:
        user = _user_from_request(data)
        session.user_id = user.get("id", "") if user else ""
    role = session.role

    if session.is_finished:
        last = next((m.get("content", "") for m in reversed(session.get_history())
                     if m.get("role") == "assistant"), "")
        body = (_sse_pack("meta", {"session_id": session_id, "type": "report"}) +
                _sse_pack("done", {"type": "report", "next_action": "finish",
                                    "session_id": session_id, "text": last}))
        return Response(body, mimetype="text/event-stream")

    if not _begin_request(session_id):
        return jsonify({"error": "上一条还在处理，请稍候再发",
                        "session_id": session_id, "next_action": "continue"}), 409

    return _live_response(session_id, session, state, answer=answer)


def _live_response(session_id, session, state, answer=None,
                   audio_b64=None, audio_format="wav"):
    """SSE 流式回答的**共享主体**（2026-11-10/11，Phase 1+2）。

    调用方负责：建会话 / 已结束判定 / 拿到并发闸（_begin_request）。
    这里负责：LLM 流式（有音频先 ASR）→ 按句过闸+TTS → 队列 → SSE。
    中止/结束都会在 worker 的 finally 里释放并发闸。
    """
    role = session.role
    q = queue.Queue()

    def emit(kind, payload):
        q.put((kind, payload))

    emitted_sentences = []

    def stream_sentence(sentence):
        """一句 → 过闸 → TTS → 推给前端（TTS 失败只出字）。"""
        clean = strip_meta(sentence)
        if not clean:
            return
        audio = ""
        try:
            audio = tts_text_to_audio(flatten_for_tts(clean),
                                      style="专业、友好、有洞察力的面试官")
        except Exception as tts_error:      # noqa: BLE001 —— 一句失败不阻塞后面
            logger.warning(f"[流式] 本句 TTS 失败（只出字）：{tts_error}")
        emit("sentence", {"text": clean, "audio": audio or ""})
        emitted_sentences.append(clean)

    acc = SentenceAccumulator()

    def on_token(delta):
        for sentence in acc.feed(delta):
            stream_sentence(sentence)

    def work():
        try:
            user_text = (answer or "").strip()
            if audio_b64:
                # 设备链路：先 ASR，再做流式；空识别短路与 /api/interview 同口径
                try:
                    user_text = asr_audio_to_text(audio_b64, audio_format, "zh") or ""
                except Exception as asr_error:      # noqa: BLE001
                    logger.warning(f"[流式] ASR 失败：{asr_error}")
                    user_text = ""
                if user_text.strip():
                    session.add_user_message(user_text)
                    try:
                        session.add_expression(speech_metrics(
                            user_text, base64.b64decode(audio_b64)))
                    except Exception as metrics_error:  # noqa: BLE001
                        logger.warning(f"[流式] 表达指标失败（不影响）：{metrics_error}")
                    _start_note(session_id, max(1, session.question_count),
                                _last_question(session), user_text)
                else:
                    reply = "抱歉，我没听清，请再说一次。"
                    stream_sentence(reply)      # 照常出声，但不进历史
                    emit("done", {"type": "question", "next_action": "continue",
                                  "session_id": session_id, "text": reply})
                    return
            elif state != "start":
                if not user_text:
                    emit("error", {"error": "文本不能为空"})
                    return
                session.add_user_message(user_text)
                _start_note(session_id, max(1, session.question_count),
                            _last_question(session), user_text)

            result = llm_interview(role, session.get_history(), state,
                                   pressure=session.pressure,
                                   target_rounds=session.target_rounds,
                                   stream_cb=on_token)
            for sentence in acc.flush():
                stream_sentence(sentence)
            ai_text = result.get("text", "")
            next_action = result.get("next_action", "continue")
            # 报告分支不走 LLM 流式，因此不会经过 on_token；必须在这里补发报告
            # TTS，否则设备只收到 done 文本，会误以为音频已分段播完而静音。
            # 2026-12-20：报告也按句子拆成多个 sentence 帧 —— 整段 200 字报告合成
            # 成 ~2.5MB base64 单帧，端侧行/帧缓冲 + JSON + WAV 同时峰值过高，
            # 会把板子内存打爆（TTS 已生成却听不到报告）；拆句后每帧几百 KB，
            # 与普通追问同路径。
            if next_action != "continue" and not emitted_sentences:
                for sentence in acc.feed(ai_text):
                    stream_sentence(sentence)
                for sentence in acc.flush():
                    stream_sentence(sentence)
            session.add_ai_message(ai_text)
            if next_action != "continue":
                session.finish()
            session_store.save(session_manager.snapshot(session_id))
            if next_action != "continue":
                _start_review_stream(session_id)
                _start_scoring(session_id)
            emit("done", {"type": "question" if next_action == "continue"
                           else "report",
                           "next_action": next_action,
                           "session_id": session_id, "text": ai_text})
        except Exception as error:          # noqa: BLE001
            logger.error(f"[流式] 生成失败: {error}", exc_info=True)
            emit("error", {"error": str(error)})
        finally:
            _end_request(session_id)
            q.put((None, None))

    def gen():
        yield _sse_pack("meta", {"session_id": session_id, "type": "question"})
        threading.Thread(target=work, name=f"live-{session_id[:8]}",
                         daemon=True).start()
        while True:
            kind, payload = q.get()
            if kind is None:
                break
            yield _sse_pack(kind, payload)

    resp = Response(gen(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"
    return resp


@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({"status": "ok", "message": "AI模拟面试官云端服务运行中"})


@app.route('/api/status', methods=['GET'])
def api_status():
    """最近的云端事件 + 正在处理中的会话（JSON）。"""
    with _EVENT_LOCK:
        events = list(_EVENTS)[-100:]
    with _inflight_lock:
        inflight = sorted(_inflight)
    return jsonify({"inflight": inflight, "events": events})


@app.route('/status', methods=['GET'])
def status_page():
    """云端事件面板：打开就能看到最近每轮请求做了什么 / 卡在哪（排练排查用）。"""
    with _EVENT_LOCK:
        events = list(_EVENTS)[-120:][::-1]
    with _inflight_lock:
        inflight = sorted(_inflight)

    rows = "".join(
        "<tr class='k-%s'><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
        % (html_mod.escape(e["kind"]), e["ts"], html_mod.escape(e["kind"]),
           html_mod.escape(e["session"]), html_mod.escape(e["detail"]))
        for e in events
    ) or "<tr><td colspan='4' class='muted'>暂无事件 —— 打一轮面试就会出现</td></tr>"

    busy = ("、".join(html_mod.escape(x[:8]) for x in inflight)
            if inflight else "无（会话没被占用）")

    page = (
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        "<meta http-equiv='refresh' content='2'>"
        "<title>云端状态 · 预面</title><style>"
        "body{font:14px/1.6 -apple-system,'Segoe UI','Microsoft YaHei',sans-serif;"
        "background:#0f1b2a;color:#e6edf3;margin:24px}"
        "h1{font-size:18px;margin:0 0 6px} .sub{color:#9fb3c8;margin-bottom:14px}"
        ".busy{background:#1c2c3e;border-radius:8px;padding:8px 12px;margin-bottom:14px}"
        "table{border-collapse:collapse;width:100%%}"
        "th,td{text-align:left;padding:6px 10px;border-bottom:1px solid #22334a;"
        "vertical-align:top}"
        "th{color:#9fb3c8;font-weight:500}"
        "td{font-family:Consolas,monospace;font-size:13px}"
        ".k-拒绝409 td{color:#ffb4b4} .k-错误 td{color:#ff8080}"
        ".k-完成 td{color:#9be3b4} .muted{color:#9fb3c8}"
        "</style></head><body>"
        "<h1>云端状态 · 预面</h1>"
        "<div class='sub'>每 2 秒自动刷新。最近 120 条事件（新→旧）。排练与演示排查用。</div>"
        "<div class='busy'>正在处理中的会话：%s</div>"
        "<table><tr><th>时间</th><th>事件</th><th>会话</th><th>详情</th></tr>%s</table>"
        "</body></html>" % (busy, rows)
    )
    return page


# ============================================================
# 对话展示页（只读）
#
# 给评委和组员看面试对话内容用的 —— 比在串口里看方便得多。
#
# ⚠️ 这一节是**纯增量**：没有改动 handle_interview 的任何一行，板子走的那条
#    链路完全不变。页面只**读**不写，既不创建也不污染会话，所以不存在"网页
#    把板子那场面试搅乱"的风险；也刻意不做网页发消息的输入框 —— 那会让网页
#    也去调 /api/interview、多出一个 session。
#
# 页面文件是 cloud/static/index.html，由 Flask 自带的静态目录直接提供（和
# app.py 同级的 static/），不引入任何新依赖，也不依赖任何外部 CDN ——
# 演示现场是手机热点，外网不一定通。
# ============================================================

@app.route('/', methods=['GET'])
def index():
    """对话展示页。"""
    return app.send_static_file('index.html')


@app.route('/api/history', methods=['GET'])
def history():
    """只读快照：不带参数返回最近更新的那场会话；带 session_id 则返回指定会话。

    内存里没有时回落到磁盘（重启后仍能看到上一场）。都没有才返回 waiting=True，
    前端据此显示"等待面试开始"。
    """
    snap = _snapshot(request.args.get('session_id'))
    if snap is None:
        return jsonify({"waiting": True, "session_id": "", "messages": []})
    # 登录用户只能看自己的场次；没绑定过的旧场次仍然公开（演示页只读）。
    user = _current_user()
    if user and snap.get("user_id") and snap.get("user_id") != user["id"]:
        return jsonify({"error": "这场面试属于其他账号"}), 404
    return jsonify(snap)


@app.route('/api/sessions/<session_id>', methods=['DELETE'])
def discard_session(session_id):
    """舍弃一场面试：**内存 + 落盘一并删除**（板子 K2 长按用，2026-10-18）。

    用户要的是"误触 K1 / 岗位选错时**连记录都不要**" —— 所以不是标记结束（那会在
    /history 里留一条"未结束"，正是用户抱怨的现象），而是直接删：列表里消失、不会再被
    评分或导出，也就不出现在任何视图里。

    ⚠️ 与"正常结束"（finish → 出报告）是两条路：这里**不生成报告**。
    """
    if not session_store.is_valid_id(session_id):
        return jsonify({"error": "非法的 session_id"}), 400

    in_memory = session_manager.discard_session(session_id)
    disk_removed = session_store.delete(session_id)
    logger.info(f"[舍弃] session={session_id} 内存={in_memory} 落盘删除={disk_removed}")
    return jsonify({"discarded": True, "session_id": session_id,
                    "was_in_memory": in_memory, "disk_removed": disk_removed})


@app.route('/api/growth', methods=['GET'])
def growth():
    """跨场成长追踪（只读，2026-10-27 加 P0-1）。

    `?limit=` 默认 20、上限 50；`?role=` 可选，按岗位过滤（不同岗位的分数
    不该画在同一条曲线上 —— 曲线只回答"我在这个岗位上有没有变好"）。
    数据来自落盘快照：活会话每轮也落盘，所以刚结束的那场也在里面。
    """
    try:
        limit = int(request.args.get('limit', 20))
    except (TypeError, ValueError):
        limit = 20
    limit = max(2, min(limit, 50))

    role = (request.args.get('role') or '').strip()
    snapshots = session_store.recent_snapshots(limit)
    # 登录后成长曲线也只算自己的场次。
    user = _current_user()
    if user:
        snapshots = [s for s in snapshots
                     if (s.get("user_id") or "") == user["id"]]
    if role:
        snapshots = [s for s in snapshots if _role_label(s.get('role')) == role]
    result = build_growth(snapshots, limit=limit)
    for point in result.get("points", []):
        point["role_label"] = _role_label(point.get("role"))
    return jsonify(result)


def _role_label(role):
    """把历史场次里的旧岗位名（含英文）归一到当前中文岗位名。"""
    raw = (role or "").strip()
    return normalize_role(raw) or raw


def _summary_time(session):
    """列表排序用的时间：优先文件 mtime，其次 updated_at/created_at。"""
    for key in ("mtime", "updated_at", "created_at"):
        raw = session.get(key)
        if isinstance(raw, (int, float)) and raw == raw:
            return float(raw)
        if isinstance(raw, str) and raw.strip():
            try:
                return float(raw)
            except ValueError:
                pass
    return None


@app.route('/api/sessions', methods=['GET'])
def sessions():
    """历史场次列表（只读，服务端全量筛选/排序/分页）。

    公共设备上"我刚面完的那场"就是从这里认出来的 —— 网页的主路径是 `/`（直接显示
    最近一场），这里是"看更早的"那条路。

    查询参数：
      q       关键词（岗位名 + 首句回答，大小写不敏感）
      role    岗位精确筛选
      sort    time-desc（默认）/ time-asc / score-desc / score-asc
      limit   默认 20、上限 100
      offset  分页偏移，默认 0

    返回里的 total 是用户全部场次数，filtered 是筛选后的数量，roles 是用户全部
    岗位（供筛选下拉使用）；这样搜索和岗位筛选不会只覆盖最近一页。
    """
    try:
        limit = int(request.args.get('limit', 20))
    except (TypeError, ValueError):
        limit = 20
    limit = max(1, min(limit, 100))
    try:
        offset = int(request.args.get('offset', 0))
    except (TypeError, ValueError):
        offset = 0
    offset = max(0, offset)

    q = (request.args.get('q') or '').strip()
    role = (request.args.get('role') or '').strip()
    sort = (request.args.get('sort') or 'time-desc').strip()

    # 登录后只列自己的场次；未登录（评委/演示）照旧看全部。
    summaries = session_store.list_summaries(None)
    user = _current_user()
    if user:
        summaries = [s for s in summaries
                     if (s.get("user_id") or "") == user["id"]]

    summaries = [dict(s, role_label=_role_label(s.get("role"))) for s in summaries]
    total = len(summaries)
    roles = sorted({s.get("role_label") for s in summaries if s.get("role_label")})

    if role:
        summaries = [s for s in summaries
                     if (s.get("role_label") or s.get("role")) == role]
    if q:
        needle = q.lower()
        summaries = [
            s for s in summaries
            if needle in (str(s.get("role_label") or s.get("role") or "") + "\n" +
                          str(s.get("first_answer") or "")).lower()
        ]

    if sort in ("score-desc", "score-asc"):
        summaries.sort(
            key=lambda s: (s.get("score_total") is None,
                           -(s.get("score_total") or 0)
                           if sort == "score-desc"
                           else (s.get("score_total") or 0)))
    elif sort == "time-asc":
        summaries.sort(key=lambda s: (
            _summary_time(s) is None,
            _summary_time(s) if _summary_time(s) is not None else 0))
    else:
        sort = "time-desc"
        summaries.sort(key=lambda s: (
            _summary_time(s) is None,
            -_summary_time(s) if _summary_time(s) is not None else 0))

    filtered = len(summaries)
    page = summaries[offset:offset + limit]
    return jsonify({
        "sessions": page,
        "limit": limit,
        "offset": offset,
        "total": total,
        "filtered": filtered,
        "has_more": offset + len(page) < filtered,
        "roles": roles,
        "sort": sort,
    })


# ============================================================
# 账号与扫码绑定（2026-10-27）
#
# 流程：设备 POST /api/bind/start 拿 token → 把 bind_url 显示成二维码 →
# 手机扫码打开 /bind?token=… → 填昵称 → POST /api/bind 建立账号并种下 uid
# cookie → 设备把 token 存到 /data/ai_interview_user，之后每次请求带上，
# 会话就归到这个账号名下。
# ============================================================

@app.route('/api/bind/start', methods=['POST'])
def bind_start():
    """设备申请绑定 token。

    `bind_url` 用的是**请求里的 Host**：板子用 `CLOUD_URL`（局域网 IP）请求，
    手机在同一热点下就能打开；用 127.0.0.1 请求时得到的链接手机打不开 ——
    `account.html` 会就此给出提示。
    """
    token = user_store.create_token()
    base = request.host_url.rstrip('/')
    return jsonify({"token": token,
                    "bind_url": f"{base}/bind?token={token}",
                    "expires_in": 86400})


@app.route('/api/bind', methods=['POST'])
def bind_account():
    data = request.get_json() or {}
    user = user_store.bind(data.get('token', ''), data.get('nickname', ''),
                           data.get('phone', ''))
    if user is None:
        return jsonify({"error": "绑定失败：二维码无效，或昵称不合法（1~24 字）"}), 400
    response = jsonify({"user": {"id": user["id"],
                                 "nickname": user["nickname"]}})
    # 30 天免登录：同一部手机下次打开 /history 直接是自己的记录。
    response.set_cookie("uid", user["id"], max_age=30 * 24 * 3600,
                        samesite="Lax")
    logger.info(f"[账号] 手机绑定成功 user={user['id'][:8]}…")
    return response


@app.route('/api/me', methods=['GET'])
def current_account():
    user = _current_user()
    return jsonify({"user": ({"id": user["id"], "nickname": user["nickname"]}
                             if user else None)})


@app.route('/api/logout', methods=['POST'])
def logout():
    response = jsonify({"ok": True})
    response.delete_cookie("uid")
    return response


@app.route('/bind', methods=['GET'])
def bind_page():
    """手机扫码落点：填昵称 → 绑定账号。"""
    return app.send_static_file('bind.html')


@app.route('/account', methods=['GET'])
def account_page():
    """账号页：显示当前账号 + 生成绑定链接（没有板子也能用手机试）。"""
    return app.send_static_file('account.html')


# ============================================================
# 固定题目学习（2026-12-17）
#   /study                     学习页（固定题单 + 参考答案 + 掌握度）
#   /api/study/packs           题单列表
#   /api/study/packs/<id>      单套题单（含答案）
#   /api/study/progress        GET/POST 学习进度（登录账号存服务端，否则前端用 localStorage）
# ============================================================

@app.route('/study', methods=['GET'])
def study_page():
    return app.send_static_file('study.html')


@app.route('/api/study/packs', methods=['GET'])
def study_packs():
    return jsonify({"packs": study_store.list_packs()})


@app.route('/api/study/packs/<pack_id>', methods=['GET'])
def study_pack(pack_id):
    pack = study_store.get_pack(pack_id)
    if not pack:
        return jsonify({"error": "题单不存在"}), 404
    return jsonify({"pack": pack})


@app.route('/api/study/progress', methods=['GET'])
def study_get_progress():
    user = _current_user()
    if not user:
        return jsonify({"user": None, "items": {}, "last_id": ""})
    pack_id = request.args.get("pack_id", "")
    if not study_store.get_pack(pack_id):
        return jsonify({"error": "题单不存在"}), 404
    progress = study_store.load_progress(user["id"], pack_id)
    return jsonify({"user": {"id": user["id"], "nickname": user["nickname"]},
                    "items": progress.get("items", {}),
                    "last_id": progress.get("last_id", "")})


@app.route('/api/study/progress', methods=['POST'])
def study_save_progress():
    user = _current_user()
    if not user:
        return jsonify({"error": "未登录"}), 401
    data = request.get_json(silent=True) or {}
    pack_id = data.get("pack_id", "")
    if not study_store.get_pack(pack_id):
        return jsonify({"error": "题单不存在"}), 404
    ok = study_store.save_progress(user["id"], pack_id,
                                   data.get("items") or {},
                                   data.get("last_id", ""))
    if not ok:
        return jsonify({"error": "保存失败"}), 500
    return jsonify({"ok": True})


@app.route('/api/study/score', methods=['POST'])
def study_score_answer():
    """固定题目自测评分（1~10）：服务端从题单查参考答案，不信任客户端提交的答案文本。"""
    data = request.get_json(silent=True) or {}
    pack = study_store.get_pack(data.get("pack_id", ""))
    if not pack:
        return jsonify({"error": "题单不存在"}), 404
    qid = str(data.get("question_id") or "")
    question = next((q for q in pack.get("questions", [])
                     if isinstance(q, dict) and q.get("id") == qid), None)
    if not question:
        return jsonify({"error": "题目不存在"}), 404
    answer = str(data.get("answer") or "").strip()
    if not answer:
        return jsonify({"error": "请先写下你的回答"}), 400
    if len(answer) > 4000:
        return jsonify({"error": "回答太长，请精简到 4000 字以内"}), 400
    result = score_study_answer(question.get("question", ""), answer,
                                question.get("answer", ""),
                                question.get("key_points") or [])
    if not result:
        return jsonify({"error": "评分服务暂时不可用，请稍后重试"}), 502
    return jsonify(result)


@app.route('/history', methods=['GET'])
def history_page():
    """历史列表页。

    与展示页**共用同一个 HTML 文件**（前端按 `location.pathname` 分支，见
    static/index.html 的"视图模式"一段）—— 列表与详情九成的样式和工具函数都一样，
    拆成两个文件迟早会出现两边不一致。
    """
    return app.send_static_file('index.html')


@app.route('/text', methods=['GET'])
def text_page():
    """文字演练页（无硬件的降级通道）。

    与前两个视图**共用同一个 HTML**（前端按 `location.pathname` 分支）——
    消息渲染、报告卡片、评分区那几段完全一样，拆开只会让两边慢慢不一致。
    """
    return app.send_static_file('index.html')


def _export_pdf(snap):
    """PDF 导出（2026-10-27）。

    reportlab 是**可选依赖**：没装时给可读的 503，而不是让整站 import 失败、
    也不是答 500 —— 与 app.py 顶部"缺 key 就拒绝启动"相反：缺 PDF 只是一项
    导出格式不可用，面试本身完全不受影响。
    """
    try:
        import report_pdf
    except Exception as error:          # noqa: BLE001
        logger.error(f"[PDF] 模块导入失败（多半没装 reportlab）：{error}")
        return jsonify({"error": "PDF 导出不可用：未安装 reportlab，"
                                 "请执行 pip install -r requirements.txt"}), 503
    if not report_pdf.available():
        return jsonify({"error": "PDF 导出不可用：未安装 reportlab"}), 503
    try:
        body = report_pdf.render(snap)
    except Exception as error:          # noqa: BLE001 —— 导出失败不能变 500 裸错误
        logger.error(f"[PDF] 生成失败 session={snap.get('session_id')}: {error}",
                     exc_info=True)
        return jsonify({"error": "PDF 生成失败，请改用 Markdown 导出"}), 500

    payload = io.BytesIO(body)
    payload.seek(0)
    return send_file(payload, mimetype="application/pdf", as_attachment=True,
                     download_name=report_export.filename(snap, "pdf"))


@app.route('/api/export/<session_id>', methods=['GET'])
def export_session(session_id):
    """把一场面试导出成可下载的文件：`?format=md`（默认）/ `json` / `pdf`。

    纯增量：只**读**会话，不创建、不修改，因此对板子那条链路没有任何影响。
    内存优先、磁盘兜底 —— 重启之后照样能把上一场的报告导出来。
    """
    snap = _snapshot(session_id)
    if snap is None:
        return jsonify({"error": "找不到这场面试（会话不存在或已过期）"}), 404

    fmt = (request.args.get('format', 'md') or 'md').lower()
    if fmt == 'pdf':
        return _export_pdf(snap)

    rendered = report_export.export(snap, fmt)
    if rendered is None:
        return jsonify({"error": "不支持的格式，可选 md / json / pdf"}), 400

    body, mimetype, filename = rendered
    # BytesIO 直接送，不落临时文件：报告只有几十 KB，且没有"下载完要清理"的问题。
    # 文件名是纯 ASCII（见 report_export.filename），所以不涉及 RFC 5987 编码。
    payload = io.BytesIO(body.encode('utf-8'))
    payload.seek(0)
    return send_file(payload, mimetype=mimetype, as_attachment=True,
                     download_name=filename)


@app.route('/api/test/asr', methods=['POST'])
def test_asr():
    """测试 ASR 功能"""
    try:
        data = request.get_json()
        audio_base64 = data.get('audio', '')
        audio_format = data.get('format', 'wav')

        if not audio_base64:
            return jsonify({"error": "音频数据为空"}), 400

        result = asr_audio_to_text(audio_base64, audio_format, "zh")
        return jsonify({"text": result})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/test/tts', methods=['POST'])
def test_tts():
    """测试 TTS 功能"""
    try:
        data = request.get_json()
        text = data.get('text', '')

        if not text:
            return jsonify({"error": "文字内容为空"}), 400

        result = tts_text_to_audio(text, style="专业、友好")
        return jsonify({"audio": result})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == '__main__':
    logger.info("启动 AI模拟面试官 云端服务...")
    app.run(host='0.0.0.0', port=5000, debug=False)
