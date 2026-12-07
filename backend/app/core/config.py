from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 仓库根目录配置用于 Compose；独立后端可用自身 .env 覆盖。
    model_config = SettingsConfigDict(
        env_file=(
            Path(__file__).resolve().parents[3] / ".env",
            Path(__file__).resolve().parents[2] / ".env",
        ),
        extra="ignore",
    )
    database_url: str = "mysql+pymysql://papertrans:papertrans@127.0.0.1:23306/papertrans"
    redis_url: str = "redis://127.0.0.1:26379/0"
    storage_dir: Path = Path("storage")
    jwt_secret: SecretStr = SecretStr("development-only-change-this-secret-32chars")
    jwt_minutes: int = Field(60, ge=1)
    environment: str = "development"
    max_upload_bytes: int = Field(30 * 1024 * 1024, ge=1024)
    max_pages: int = Field(300, ge=1)
    max_active_tasks: int = Field(3, ge=1)
    rate_limit: int = Field(60, ge=1)
    rate_window: int = Field(60, ge=1)
    task_timeout: int = Field(900, ge=1)
    lease_seconds: int = Field(45, ge=5)
    max_attempts: int = Field(3, ge=1, le=10)
    retry_base: float = Field(5, ge=0.1)
    engine_version: str = "pdf2zh-1.9.11-adapter-1"
    openai_api_key: SecretStr = SecretStr("")
    openai_base_url: str = ""
    deepseek_api_key: SecretStr = SecretStr("")
    kimi_api_key: SecretStr = SecretStr("")
    moonshot_api_key: SecretStr = SecretStr("")
    compatible_api_key: SecretStr = SecretStr("")
    compatible_base_url: str = ""
    compatible_default_model: str = ""
    credential_encryption_key: SecretStr = SecretStr("")
    model_request_timeout: float = Field(15, gt=0, le=120)
    allow_private_model_endpoints: bool = False
    model_endpoint_allowed_cidrs: str = ""
    default_model: str = ""
    translator: str = "pdf2zh"
    test_mode: bool = False
    fake_delay: float = Field(0.05, ge=0)

    @model_validator(mode="after")
    def safe_config(self) -> "Settings":
        if self.translator != "pdf2zh" and not self.test_mode:
            raise ValueError("Test translators require TEST_MODE=true")
        if self.environment == "production" and (
            self.jwt_secret.get_secret_value().startswith("development-")
            or len(self.jwt_secret.get_secret_value()) < 32
            or self.test_mode
        ):
            raise ValueError("Production requires a strong JWT_SECRET and TEST_MODE=false")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
