import hashlib
import hmac
import json

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError


def cipher() -> Fernet:
    try:
        return Fernet(get_settings().credential_encryption_key.get_secret_value().encode())
    except (ValueError, TypeError) as exc:
        raise AppError(
            503, "credential_storage_unavailable", "服务端尚未配置有效的凭据加密密钥"
        ) from exc


def encrypt_key(value: str) -> str:
    return cipher().encrypt(value.encode()).decode()


def decrypt_key(value: str) -> str:
    try:
        return cipher().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise AppError(
            503, "credential_decryption_failed", "凭据无法解密，请联系管理员检查加密密钥"
        ) from exc


def signature(*values: object) -> str:
    secret = get_settings().credential_encryption_key.get_secret_value().encode()
    cipher()  # 签名前也要求存在有效、独立的服务端加密密钥。
    return hmac.new(
        secret,
        json.dumps(values, ensure_ascii=True, separators=(",", ":")).encode(),
        hashlib.sha256,
    ).hexdigest()
