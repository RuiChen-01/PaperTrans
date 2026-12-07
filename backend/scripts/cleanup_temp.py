"""清理超过安全期限且没有有效租约的临时执行目录。"""

import shutil
import time
from pathlib import Path

from app.core.config import get_settings
from app.db.session import session_factory
from app.models.entities import Task
from app.services.storage import storage_path


def main() -> None:
    root = storage_path("tmp")
    if not root.exists():
        return
    cutoff = time.time() - get_settings().task_timeout - get_settings().lease_seconds - 120
    for candidate in root.iterdir():
        resolved: Path = candidate.resolve()
        if candidate.is_symlink() or not resolved.is_relative_to(root.resolve()):
            continue
        if not candidate.is_dir() or candidate.stat().st_mtime >= cutoff:
            continue
        task_id = candidate.name[:36]
        with session_factory()() as db:
            task = db.get(Task, task_id)
            if task and task.status == "RUNNING" and task.lease_until > time.time():
                continue
        shutil.rmtree(resolved)
        print(f"Removed expired execution directory: {candidate.name}")


if __name__ == "__main__":
    main()
