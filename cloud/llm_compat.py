"""Anthropic Messages API 兼容的最小 OpenAI  Client 适配层（2026-12-19）。

背景：用户把 DEEPSEEK_BASE_URL 配成了 Anthropic 兼容接口
（如 https://api.deepseek.com/anthropic），而现有业务代码都按 OpenAI
`client.chat.completions.create(...)` 的方式调用。本模块用 requests 调
Anthropic Messages API（POST <base>/v1/messages），并包装成相同的返回形状：

    completion.choices[0].message.content

支持非流式、SSE 流式（stream=True 迭代 chunk.choices[0].delta.content）、
system 消息转顶层 system、temperature/max_tokens/timeout/简单重试。
只依赖标准库 + requests（cloud/.venv 已安装）。
"""
import json
import time
from types import SimpleNamespace

import requests

ANTHROPIC_VERSION = "2023-06-01"


def _message_url(base_url: str) -> str:
    base = str(base_url or "").strip().rstrip("/")
    if base.endswith("/anthropic"):
        return base + "/v1/messages"
    if base.endswith("/v1"):
        return base + "/messages"
    return base + "/v1/messages"


def _merge_messages(messages):
    """拆出 system 文本并把连续同角色消息合并（Anthropic 更喜欢交替 user/assistant）。"""
    system_parts = []
    converted = []
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user")
        content = msg.get("content", "")
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)
        if role == "system":
            if content:
                system_parts.append(content)
            continue
        if role not in ("user", "assistant"):
            role = "user"
        if converted and converted[-1]["role"] == role:
            converted[-1]["content"] += "\n\n" + content
        else:
            converted.append({"role": role, "content": content})
    return "\n\n".join(system_parts), converted


def _extract_text(data):
    content = data.get("content")
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text") or ""))
    return "".join(parts)


def _wrap_response(data):
    text = _extract_text(data)
    message = SimpleNamespace(content=text)
    choice = SimpleNamespace(message=message, delta=message)
    usage = data.get("usage") or {}
    return SimpleNamespace(choices=[choice], usage=usage, raw=data)


class _Completions:
    def __init__(self, parent):
        self._parent = parent

    def create(self, **kwargs):
        return self._parent._create(**kwargs)


class _Chat:
    def __init__(self, parent):
        self.completions = _Completions(parent)


class AnthropicCompatClient:
    """模拟 OpenAI client 的最小接口；只实现 chat.completions.create。"""

    def __init__(self, api_key="", base_url="", timeout=90.0, max_retries=1, **_ignored):
        self.api_key = str(api_key or "")
        self.base_url = str(base_url or "")
        self.url = _message_url(self.base_url)
        self.timeout = timeout
        self.max_retries = max(0, int(max_retries or 0))
        self.chat = _Chat(self)

    def _headers(self):
        return {
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        }

    def _payload(self, messages, model, temperature, max_tokens, stream):
        system, msgs = _merge_messages(messages)
        payload = {
            "model": model,
            "max_tokens": int(max_tokens or 1024),
            "messages": msgs,
            # DeepSeek / MIMO 的 Anthropic 兼容接口支持关闭 thinking：
            # 避免思考块吃掉 max_tokens 导致正文为空/JSON 截断（2026-12-20 实测）。
            "thinking": {"type": "disabled"},
        }
        if system:
            payload["system"] = system
        if temperature is not None:
            payload["temperature"] = temperature
        if stream:
            payload["stream"] = True
        return payload

    def _create(self, *, model="", messages=None, temperature=None, max_tokens=None,
                stream=False, extra_body=None, **kwargs):
        payload = self._payload(messages, model, temperature, max_tokens, stream)
        # extra_body 兼容旧参数（例如 MIMO thinking）；Anthropic 官方无该字段时忽略
        if isinstance(extra_body, dict) and extra_body:
            for key, value in extra_body.items():
                if key not in payload:
                    payload[key] = value
        if stream:
            return self._create_stream(payload)
        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = requests.post(self.url, headers=self._headers(), json=payload,
                                     timeout=self.timeout)
                if resp.status_code >= 400:
                    raise RuntimeError("Anthropic API %s: %s" % (resp.status_code, resp.text[:300]))
                return _wrap_response(resp.json())
            except Exception as error:  # noqa: BLE001
                last_error = error
                if attempt < self.max_retries:
                    time.sleep(min(2 ** (attempt + 1), 8))
                    continue
                raise
        raise last_error

    def _create_stream(self, payload):
        resp = requests.post(self.url, headers=self._headers(), json=payload,
                             timeout=self.timeout, stream=True)
        if resp.status_code >= 400:
            text = resp.text[:300]
            resp.close()
            raise RuntimeError("Anthropic API %s: %s" % (resp.status_code, text))

        def gen():
            try:
                for raw_line in resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    line = raw_line.strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        event = json.loads(data)
                    except ValueError:
                        continue
                    etype = event.get("type")
                    if etype == "error":
                        raise RuntimeError("Anthropic stream error: %s" % json.dumps(event, ensure_ascii=False)[:300])
                    if etype == "content_block_delta":
                        delta = event.get("delta") or {}
                        if delta.get("type") == "text_delta" and delta.get("text"):
                            yield SimpleNamespace(choices=[SimpleNamespace(
                                delta=SimpleNamespace(content=delta["text"]))])
                    elif etype == "content_block_start":
                        block = event.get("content_block") or {}
                        if block.get("type") == "text" and block.get("text"):
                            yield SimpleNamespace(choices=[SimpleNamespace(
                                delta=SimpleNamespace(content=block["text"]))])
                    elif etype == "message_stop":
                        break
            finally:
                resp.close()
        return gen()
