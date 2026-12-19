"""模型配置加载（2026-12-19）。

规则：
- 语音相关（ASR / TTS）→ 小米 MIMO：MIMO_API_KEY / MIMO_BASE_URL；
- 其他所有文本 LLM（面试官、评分、学习自测、复核 Agent、生成脚本）→ DeepSeek：
  DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL / DEEPSEEK_MODEL。

密钥放在**仓库根目录 `.env`**（已进 .gitignore，不随代码提交）；读取时进程环境变量优先，
`.env` 只补未设置的键，因此测试里 `os.environ[...] = "dummy"` 仍然生效。
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = Path(os.environ.get("PREVIEW_ENV_FILE") or (ROOT / ".env"))


def load_env_file(path=None):
    """极简 .env 解析（不依赖 python-dotenv）。已存在的环境变量不会被覆盖。"""
    path = Path(path or ENV_FILE)
    if not path.is_file():
        return
    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception:  # noqa: BLE001
        return
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file()


def text_config():
    """文本 LLM：DeepSeek。"""
    return {
        "provider": "deepseek",
        "api_key": os.environ.get("DEEPSEEK_API_KEY", "").strip(),
        "base_url": (os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").strip()
                     or "https://api.deepseek.com/v1").rstrip("/"),
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat",
    }


def voice_config():
    """语音 ASR / TTS：小米 MIMO（OpenAI 兼容的 /v1 语音接口）。

    MIMO_BASE_URL 若被填成 /anthropic（文本兼容地址），ASR/TTS 仍需要同一主机的 /v1
    语音接口；可用 MIMO_VOICE_BASE_URL 显式覆盖。
    """
    raw = (os.environ.get("MIMO_VOICE_BASE_URL", "").strip()
           or os.environ.get("MIMO_BASE_URL", "https://api.xiaomimimo.com/v1").strip()
           or "https://api.xiaomimimo.com/v1").rstrip("/")
    if not os.environ.get("MIMO_VOICE_BASE_URL", "").strip() and raw.endswith("/anthropic"):
        raw = raw[:-len("/anthropic")].rstrip("/") + "/v1"
    return {
        "provider": "mimo",
        "api_key": os.environ.get("MIMO_API_KEY", "").strip(),
        "base_url": raw,
        "asr_model": os.environ.get("MIMO_ASR_MODEL", "mimo-v2.5-asr").strip() or "mimo-v2.5-asr",
        "tts_model": os.environ.get("MIMO_TTS_MODEL", "mimo-v2.5-tts").strip() or "mimo-v2.5-tts",
    }
