"""通用 OpenAI 协议请求；不依赖任何供应商目录或静态模型列表。"""

import ipaddress
import json
import re
import socket
import time
from urllib.parse import urlsplit, urlunsplit

import httpcore
import httpx
from httpcore._backends.sync import SyncBackend

from app.core.config import get_settings
from app.core.errors import AppError

MAX_RESPONSE_BYTES = 2 * 1024 * 1024


def normalize_base_url(value: str) -> str:
    try:
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or not parsed.port
            and parsed.netloc.endswith(":")
        ):
            raise ValueError("invalid URL")
        _ = parsed.port
        path = parsed.path.rstrip("/")
        for suffix in ("/chat/completions", "/models"):
            if path.endswith(suffix):
                path = path[: -len(suffix)].rstrip("/")
                break
        hostname = parsed.hostname.lower()
        authority = f"[{hostname}]" if ":" in hostname else hostname
        if parsed.port and parsed.port != (443 if parsed.scheme == "https" else 80):
            authority += f":{parsed.port}"
        return urlunsplit((parsed.scheme, authority, path, "", ""))
    except (ValueError, TypeError) as exc:
        raise AppError(
            422,
            "invalid_base_url",
            "Base URL 必须是有效的 HTTP(S) 地址，不得包含账号、密钥、查询参数或片段",
        ) from exc


class PublicNetworkBackend(SyncBackend):
    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            addresses = list(
                dict.fromkeys(
                    item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
                )
            )
        except OSError as exc:
            raise httpcore.ConnectError("Model endpoint DNS lookup failed") from exc
        if not addresses:
            raise httpcore.ConnectError("Model endpoint DNS lookup failed")
        cfg = get_settings()
        allowed_networks = [
            ipaddress.ip_network(item.strip())
            for item in cfg.model_endpoint_allowed_cidrs.split(",")
            if item.strip()
        ]
        if not cfg.allow_private_model_endpoints and any(
            not ipaddress.ip_address(address).is_global
            and not any(ipaddress.ip_address(address) in network for network in allowed_networks)
            for address in addresses
        ):
            raise AppError(
                422,
                "private_endpoint_blocked",
                "该地址指向内网或保留网络；本地模型需由管理员显式开启内网访问",
            )
        # 连接到已验证的 IP，TLS 主机名仍由 httpcore 使用原始域名校验，防止 DNS 重绑定。
        deadline = time.monotonic() + timeout if timeout is not None else None
        for index, address in enumerate(addresses):
            remaining = max(0.001, deadline - time.monotonic()) if deadline is not None else None
            try:
                return super().connect_tcp(address, port, remaining, local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout):
                if (
                    index == len(addresses) - 1
                    or deadline is not None
                    and time.monotonic() >= deadline
                ):
                    raise


def model_client(timeout: float | None = None) -> httpx.Client:
    transport = httpx.HTTPTransport(trust_env=False, retries=0)
    # HTTPX 没有公开 network_backend 参数；此适配点集中封装并固定依赖版本、进行真实连接测试。
    transport._pool._network_backend = PublicNetworkBackend()
    return httpx.Client(
        transport=transport,
        trust_env=False,
        follow_redirects=False,
        timeout=timeout or get_settings().model_request_timeout,
    )


def upstream_error(status: int) -> AppError:
    errors = {
        401: (422, "upstream_unauthorized", "API Key 无效或已过期，请检查密钥"),
        403: (422, "upstream_forbidden", "密钥没有访问权限，或密钥与接口区域不匹配"),
        404: (
            422,
            "models_not_supported",
            "未找到模型列表接口，请检查 Base URL；若服务不支持 /models，可手动填写模型 ID",
        ),
        405: (422, "models_not_supported", "该服务不支持模型列表查询，可手动填写模型 ID"),
        429: (429, "upstream_rate_limited", "模型服务请求过于频繁或额度不足，请稍后重试"),
    }
    if 300 <= status < 400:
        return AppError(422, "upstream_redirect", "接口返回重定向，请直接填写最终 API 地址")
    code, name, message = errors.get(
        status, (502, "upstream_unavailable", "模型服务返回异常，请检查接口或稍后重试")
    )
    return AppError(code, name, message)


def discover_models(base_url: str, api_key: str) -> dict:
    base = normalize_base_url(base_url)
    candidates = [base]
    # 只在未带版本且服务明确返回 404 时尝试 /v1，不重复拼接已存在的版本路径。
    if not re.search(r"/v\d+(?:beta\d*)?$", urlsplit(base).path):
        candidates.append(base + "/v1")
    start = time.monotonic()
    try:
        with model_client() as client:
            for index, candidate in enumerate(candidates):
                with client.stream(
                    "GET", candidate + "/models", headers={"Authorization": f"Bearer {api_key}"}
                ) as response:
                    if response.status_code == 404 and index + 1 < len(candidates):
                        continue
                    if response.status_code != 200:
                        raise upstream_error(response.status_code)
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_RESPONSE_BYTES:
                            raise AppError(
                                502,
                                "model_response_too_large",
                                "模型列表响应过大，请手动填写模型 ID",
                            )
                    try:
                        payload = json.loads(body)
                        entries = payload["data"]
                        if not isinstance(entries, list):
                            raise ValueError("invalid data")
                        models = list(
                            dict.fromkeys(
                                entry["id"]
                                for entry in entries
                                if isinstance(entry, dict)
                                and isinstance(entry.get("id"), str)
                                and 0 < len(entry["id"]) <= 200
                                and not any(ord(c) < 32 for c in entry["id"])
                            )
                        )
                    except (ValueError, TypeError, KeyError) as exc:
                        raise AppError(
                            502,
                            "invalid_models_response",
                            "接口未返回 OpenAI 兼容的模型列表，请检查地址或手动输入模型 ID",
                        ) from exc
                    return {
                        "base_url": candidate,
                        "models": models[:1000],
                        "truncated": len(models) > 1000,
                        "count": len(models),
                        "elapsed_ms": round((time.monotonic() - start) * 1000),
                    }
    except httpx.TimeoutException as exc:
        raise AppError(
            504, "model_request_timeout", "模型服务请求超时，请检查网络或稍后重试"
        ) from exc
    except httpx.HTTPError as exc:
        raise AppError(
            502, "model_connection_failed", "无法连接模型服务，请检查地址、DNS、端口和 HTTPS 证书"
        ) from exc
    raise AppError(502, "model_connection_failed", "无法连接模型服务")
