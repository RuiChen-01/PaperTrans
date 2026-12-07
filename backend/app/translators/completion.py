"""翻译段落与子进程退出状态。公开错误仅使用本地定义的代码。"""

import httpx

from app.core.errors import TranslationError

# 退出码是隔离进程与 Worker 之间的协议。75 兼容旧引擎。
EXIT_ERRORS = {
    20: ("model_unauthorized", False),
    21: ("model_forbidden", False),
    22: ("model_quota", False),
    23: ("model_not_found", False),
    24: ("model_bad_request", False),
    25: ("model_rate_limited", True),
    26: ("model_timeout", True),
    27: ("model_unavailable", True),
    28: ("model_truncated", False),
    29: ("model_refused", False),
    30: ("model_invalid_response", False),
    31: ("engine_output_empty", False),
    75: ("engine_transient", True),
}


def response_error(response):
    try:
        error = response.json().get("error", {})
        identifiers = (error.get("code"), error.get("type"))
    except (ValueError, AttributeError):
        identifiers = ()
    if response.status_code == 402 or "insufficient_quota" in identifiers:
        return "model_quota"
    if "model_not_found" in identifiers or response.status_code == 404:
        return "model_not_found"
    if response.status_code >= 500:
        return "model_unavailable"
    return {
        401: "model_unauthorized",
        403: "model_forbidden",
        408: "model_timeout",
        429: "model_rate_limited",
    }.get(response.status_code, "model_bad_request")


def translate_segment(client, url, headers, translator, text):
    try:
        response = client.post(
            url,
            headers=headers,
            json={
                "model": translator.model,
                "messages": translator.prompt(text, translator.prompttext),
                "temperature": 0,
                "max_tokens": 4096,
            },
        )
    except httpx.TimeoutException:
        raise TranslationError("model_timeout") from None
    except httpx.HTTPError:
        raise TranslationError("engine_transient") from None
    if response.status_code != 200:
        raise TranslationError(response_error(response))
    try:
        choice = response.json()["choices"][0]
        reason = choice.get("finish_reason")
        if reason == "length":
            raise TranslationError("model_truncated")
        message = choice["message"]
        if reason == "content_filter" or message.get("refusal"):
            raise TranslationError("model_refused")
        if reason != "stop":
            raise TranslationError("model_invalid_response")
        content = message["content"]
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        raise TranslationError("model_invalid_response") from None
    if not isinstance(content, str):
        raise TranslationError("model_invalid_response")
    result = translator.think_filter_regex.sub("", content).strip()
    if not result:
        raise TranslationError("engine_output_empty")
    return result
