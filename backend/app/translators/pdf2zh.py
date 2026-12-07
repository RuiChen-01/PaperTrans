import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import TranslationError
from app.services.providers import credential_for
from app.translators.completion import EXIT_ERRORS


def terminate(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=10)


class PDF2ZHTranslator:
    def translate(
        self, source: Path, output: Path, options: dict, heartbeat: Callable[[str], None]
    ) -> Path:
        cfg = get_settings()
        api_key = credential_for(options)
        # 密钥只通过环境传递；引擎会保存配置，因此 HOME 隔离到任务临时目录。
        home = output / "home"
        home.mkdir()
        env = os.environ.copy()
        env.update(
            {
                "HOME": str(home),
                "USERPROFILE": str(home),
                "XDG_CONFIG_HOME": str(home / ".config"),
                "OPENAI_API_KEY": api_key,
                "OPENAI_BASE_URL": options["endpoint"],
            }
        )
        command = [
            sys.executable,
            "-m",
            "app.translators.runner",
            str(source),
            str(output),
            options["source"],
            options["target"],
            options["model"],
        ]
        process = subprocess.Popen(
            command,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=os.name != "nt",
        )
        started = time.monotonic()
        try:
            while process.poll() is None:
                heartbeat("translating")
                if time.monotonic() - started > cfg.task_timeout:
                    raise TranslationError("translation_timeout", retryable=True)
                time.sleep(0.5)
            if process.returncode != 0:
                code, retryable = EXIT_ERRORS.get(process.returncode, ("engine_failed", False))
                raise TranslationError(code, retryable)
            result = output / "translated.pdf"
            if not result.is_file():
                raise TranslationError("engine_output_missing")
            return result
        finally:
            terminate(process)
