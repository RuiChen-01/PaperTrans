"""初始化部署密钥，兼容仓库及独立后端；不打印或替换已有主密钥。"""

import os
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
local = root / ".env"
shared = root.parent / ".env"
destination = (
    local if local.exists() or not (root.parent / "docker-compose.yml").is_file() else shared
)
values = dotenv_values(destination)
existing = os.environ.get("CREDENTIAL_ENCRYPTION_KEY") or values.get("CREDENTIAL_ENCRYPTION_KEY")
if not existing and destination != shared and shared.is_file():
    existing = dotenv_values(shared).get("CREDENTIAL_ENCRYPTION_KEY")
if existing:
    Fernet(existing.encode())
if values.get("CREDENTIAL_ENCRYPTION_KEY") or os.environ.get("CREDENTIAL_ENCRYPTION_KEY"):
    print("Credential encryption key already configured; kept unchanged.")
else:
    content = destination.read_text(encoding="utf-8") if destination.exists() else ""
    lines = [
        line for line in content.splitlines() if not line.startswith("CREDENTIAL_ENCRYPTION_KEY=")
    ]
    lines.append("CREDENTIAL_ENCRYPTION_KEY=" + (existing or Fernet.generate_key().decode()))
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Credential encryption key initialized in ignored local .env (redacted).")
