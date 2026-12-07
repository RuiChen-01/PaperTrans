import hmac
from urllib.parse import urlsplit

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, TranslationError
from app.core.secrets import decrypt_key, encrypt_key, signature
from app.models.entities import ModelProfile
from app.services.model_gateway import discover_models, normalize_base_url


def owned_profile(db: Session, profile_id: str, user_id: str) -> ModelProfile:
    profile = db.scalar(
        select(ModelProfile).where(ModelProfile.id == profile_id, ModelProfile.user_id == user_id)
    )
    if profile is None:
        raise AppError(404, "profile_not_found", "模型配置不存在")
    return profile


def profile_view(profile: ModelProfile) -> dict:
    return {
        "id": profile.id,
        "name": profile.name,
        "provider": "custom",
        "models": profile.models if profile.encrypted_api_key else [],
        "default_model": profile.default_model,
        "base_url": profile.base_url or "",
        "has_api_key": bool(profile.encrypted_api_key),
        "api_key_masked": "••••••••" if profile.encrypted_api_key else "",
        "available": bool(profile.base_url and profile.encrypted_api_key),
        "updated_at": profile.updated_at,
    }


def connection_key(
    db: Session,
    user_id: str,
    base_url: str,
    supplied: SecretStr | None,
    profile_id: str | None = None,
) -> tuple[str, str]:
    base = normalize_base_url(base_url)
    profile = owned_profile(db, profile_id, user_id) if profile_id else None
    key = supplied.get_secret_value().strip() if supplied else ""
    if not key:
        if profile and profile.encrypted_api_key and profile.base_url == base:
            key = decrypt_key(profile.encrypted_api_key)
        else:
            raise AppError(422, "api_key_required", "请输入 API Key；修改接口地址后需重新输入密钥")
    if any(ord(character) < 32 or ord(character) == 127 for character in key) or len(key) > 8192:
        raise AppError(422, "invalid_api_key", "API Key 格式无效，请检查是否包含换行或多余内容")
    return base, key


def inspect_connection(db: Session, user_id: str, data) -> dict:
    base, key = connection_key(db, user_id, data.base_url, data.api_key, data.profile_id)
    db.rollback()  # 外部网络等待期间不占用业务连接，凭据只保留在当前栈内。
    result = discover_models(base, key)
    result["models_signature"] = signature(
        "model-list", user_id, result["base_url"], key, result["models"]
    )
    return result


def store_profile(
    db: Session, user_id: str, data, profile: ModelProfile | None = None
) -> ModelProfile:
    base, key = connection_key(
        db, user_id, data.base_url, data.api_key, profile.id if profile else None
    )
    models = list(dict.fromkeys(data.models))
    unchanged = bool(
        profile
        and profile.base_url == base
        and profile.encrypted_api_key
        and hmac.compare_digest(decrypt_key(profile.encrypted_api_key), key)
    )
    if models:
        expected = signature("model-list", user_id, base, key, models)
        signed = data.models_signature and hmac.compare_digest(expected, data.models_signature)
        if not signed and not (unchanged and profile and models == profile.models):
            raise AppError(
                422,
                "stale_model_list",
                "模型列表与当前接口或密钥不匹配，请重新获取，或清空列表后手动填写模型 ID",
            )
    if profile is None:
        profile = ModelProfile(user_id=user_id)
        db.add(profile)
    profile.name, profile.provider = data.name, "custom"
    profile.base_url, profile.encrypted_api_key = base, encrypt_key(key)
    profile.models, profile.default_model = models, data.default_model
    return profile


def resolve_profile(db: Session, user_id: str, profile_id: str | None, model: str | None) -> dict:
    if profile_id:
        profile = owned_profile(db, profile_id, user_id)
        if not profile.base_url or not profile.encrypted_api_key:
            raise AppError(
                409, "profile_requires_credentials", "请编辑旧配置并填写 Base URL 和 API Key"
            )
        key = decrypt_key(profile.encrypted_api_key)
        return {
            "model": model or profile.default_model,
            "endpoint": profile.base_url,
            "provider": "custom",
            "provider_name": urlsplit(profile.base_url).hostname,
            "profile_id": profile.id,
            "profile_name": profile.name,
            "encrypted_api_key": profile.encrypted_api_key,
            "credential_fingerprint": signature("credential", key),
        }
    cfg = get_settings()
    return {
        "model": model or cfg.default_model,
        "endpoint": cfg.openai_base_url,
        "provider": "default",
        "provider_name": urlsplit(cfg.openai_base_url).hostname,
        "profile_id": None,
        "profile_name": "服务默认",
        "encrypted_api_key": None,
    }


def credential_for(options: dict) -> str:
    private_key = options.get("_api_key")
    if isinstance(private_key, SecretStr):
        return private_key.get_secret_value()
    cfg = get_settings()
    legacy = {
        "default": cfg.openai_api_key,
        "deepseek": cfg.deepseek_api_key,
        "kimi": cfg.kimi_api_key if cfg.kimi_api_key.get_secret_value() else cfg.moonshot_api_key,
        "compatible": cfg.compatible_api_key,
    }
    key = legacy.get(options.get("provider", "default"))
    if key is None or not key.get_secret_value():
        raise TranslationError("model_api_key_missing")
    if (
        options.get("provider", "default") == "default"
        and options.get("endpoint") != cfg.openai_base_url
    ):
        raise TranslationError("provider_config_changed")
    return key.get_secret_value()
