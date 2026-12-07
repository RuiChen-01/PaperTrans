from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

ModelName = Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[^\x00-\x1f\x7f]+$")]


class ModelProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    base_url: str = Field(min_length=1, max_length=2048)
    api_key: SecretStr | None = None
    models: list[ModelName] = Field(default_factory=list, max_length=1000)
    default_model: ModelName
    models_signature: str | None = Field(None, max_length=64)

    @model_validator(mode="after")
    def validate_models(self) -> "ModelProfileInput":
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Configuration name cannot be blank")
        self.models = list(dict.fromkeys(self.models))
        self.default_model = self.default_model.strip()
        if not self.default_model:
            raise ValueError("Default model cannot be blank")
        return self


class ModelConnectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_url: str = Field(min_length=1, max_length=2048)
    api_key: SecretStr | None = None
    profile_id: str | None = Field(None, pattern=r"^[a-f0-9-]{36}$")


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=128)


class TaskCreate(BaseModel):
    file_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    source: str = Field("en", pattern=r"^[a-zA-Z-]{2,12}$")
    target: str = Field("zh", pattern=r"^[a-zA-Z-]{2,12}$")
    model: ModelName | None = None
    profile_id: str | None = Field(None, pattern=r"^[a-f0-9-]{36}$")


def task_view(task, file=None) -> dict:
    return {
        key: getattr(task, key)
        for key in (
            "id",
            "file_id",
            "status",
            "stage",
            "error",
            "attempts",
            "generation",
            "created_at",
            "updated_at",
            "duration",
            "cache_hits",
        )
    } | {
        "progress": None,
        "options": task.options,
        "file_name": file.name if file else None,
        "file_size": file.size if file else None,
    }
