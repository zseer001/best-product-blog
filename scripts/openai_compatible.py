"""Small OpenAI-compatible HTTP client for official and relay APIs."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


DEFAULT_BASE_URL = "https://api.openai.com/v1"
SUPPORTED_MODES = {"responses", "chat_completions"}
SUPPORTED_AUTH_TYPES = {"bearer", "x-api-key", "api-key"}


@dataclass(frozen=True)
class APIConfig:
    api_key: str
    model: str
    base_url: str = DEFAULT_BASE_URL
    mode: str = "responses"
    auth_type: str = "bearer"

    def validated(self) -> "APIConfig":
        api_key = self.api_key.strip()
        model = self.model.strip()
        base_url = self.base_url.strip().rstrip("/")
        mode = self.mode.strip().lower()
        auth_type = self.auth_type.strip().lower()

        if not api_key:
            raise ValueError("没有配置 API Key。")
        if not model:
            raise ValueError("没有配置模型名称。")
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("API Base URL 必须以 http:// 或 https:// 开头。")
        if mode not in SUPPORTED_MODES:
            raise ValueError("接口格式必须是 responses 或 chat_completions。")
        if auth_type not in SUPPORTED_AUTH_TYPES:
            raise ValueError("不支持该鉴权方式。")

        return APIConfig(
            api_key=api_key,
            model=model,
            base_url=base_url,
            mode=mode,
            auth_type=auth_type,
        )


def request_text(
    config: APIConfig,
    *,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int,
    timeout: int = 120,
) -> str:
    normalized = config.validated()
    if normalized.mode == "chat_completions":
        payload = {
            "model": normalized.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": max_tokens,
        }
    else:
        payload = {
            "model": normalized.model,
            "input": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_output_tokens": max_tokens,
        }

    response = request_json(normalized, payload, timeout=timeout)
    text = extract_output_text(response, normalized.mode)
    if not text:
        raise RuntimeError("API 返回成功，但没有找到文本内容。")
    return text


def request_json(config: APIConfig, payload: dict[str, Any], *, timeout: int = 120) -> dict[str, Any]:
    normalized = config.validated()
    request = urllib.request.Request(
        endpoint_url(normalized),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=request_headers(normalized),
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def endpoint_url(config: APIConfig) -> str:
    base_url = config.base_url.rstrip("/")
    known_suffixes = ("/responses", "/chat/completions")
    if base_url.endswith(known_suffixes):
        return base_url
    suffix = "/responses" if config.mode == "responses" else "/chat/completions"
    return base_url + suffix


def request_headers(config: APIConfig) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if config.auth_type == "x-api-key":
        headers["x-api-key"] = config.api_key
    elif config.auth_type == "api-key":
        headers["api-key"] = config.api_key
    else:
        headers["Authorization"] = f"Bearer {config.api_key}"
    return headers


def extract_output_text(payload: dict[str, Any], mode: str) -> str:
    if mode == "chat_completions":
        choices = payload.get("choices") or []
        if not choices:
            return ""
        message = choices[0].get("message") or {}
        return content_to_text(message.get("content"))

    if isinstance(payload.get("output_text"), str):
        return str(payload["output_text"])

    chunks: list[str] = []
    for item in payload.get("output", []) or []:
        for content in item.get("content", []) or []:
            if content.get("type") in {"output_text", "text"}:
                value = content.get("text")
                if isinstance(value, str):
                    chunks.append(value)
    return "\n".join(chunks).strip()


def content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                chunks.append(item["text"])
        return "\n".join(chunks).strip()
    return ""


def parse_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines:
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    try:
        value = json.loads(cleaned)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    for index, character in enumerate(cleaned):
        if character != "{":
            continue
        try:
            value, _ = decoder.raw_decode(cleaned[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise RuntimeError("API 返回内容不是有效 JSON，请尝试更换模型或接口格式。")


def describe_http_error(error: urllib.error.HTTPError, *, model: str, endpoint: str) -> str:
    detail = error.read().decode("utf-8", errors="replace")
    message = extract_error_message(detail)
    if error.code == 401:
        return f"API 鉴权失败：{message}"
    if error.code == 403:
        return f"API 拒绝访问：{message}"
    if error.code == 404:
        return f"接口或模型不存在：{endpoint}，模型 {model}。请检查 Base URL 和接口格式。"
    if error.code == 429:
        return "API 余额不足、配额不足或请求频率过高。"
    return f"API 请求失败（HTTP {error.code}）：{message}"


def extract_error_message(detail: str) -> str:
    try:
        payload = json.loads(detail)
        error = payload.get("error")
        if isinstance(error, dict) and error.get("message"):
            return str(error["message"])
        if isinstance(error, str):
            return error
        if payload.get("message"):
            return str(payload["message"])
    except (json.JSONDecodeError, AttributeError):
        pass
    return detail.strip()[:500] or "未知错误"
