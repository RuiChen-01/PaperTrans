"""隔离引擎与其配置缓存，不将第三方输出或异常正文写入服务日志。"""

import os
import signal
import sys
from pathlib import Path
from threading import Lock
from unittest.mock import patch

from app.core.errors import TranslationError
from app.translators.completion import EXIT_ERRORS, translate_segment


def main() -> int:
    if sys.platform == "linux":
        import ctypes

        parent = os.getppid()
        # Worker 被 SIGKILL 时，内核同时终止独立会话中的引擎子进程。
        if ctypes.CDLL(None).prctl(1, signal.SIGKILL) != 0:
            return 1
        if parent == 1 or os.getppid() != parent:
            return 1
    try:
        from pdf2zh import converter
        from pdf2zh.doclayout import OnnxModel
        from pdf2zh.high_level import translate_stream
        from pdf2zh.translator import OpenAITranslator

        from app.services.model_gateway import model_client, normalize_base_url

        source, output, lang_in, lang_out, model = sys.argv[1:]
        url = normalize_base_url(os.environ["OPENAI_BASE_URL"]) + "/chat/completions"
        headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}
        failure_lock = Lock()
        first_error = None
        with model_client(timeout=60) as client:

            def translate_text(translator, text):
                nonlocal first_error
                with failure_lock:
                    if first_error:
                        raise TranslationError(first_error)
                try:
                    return translate_segment(client, url, headers, translator, text)
                except TranslationError as exc:
                    with failure_lock:
                        first_error = first_error or exc.code
                    raise

            # PDF2ZH 1.9.11 在每页的 worker 上动态应用无限重试。由任务层统一重试。
            with (
                patch.object(converter, "retry", lambda **_: lambda worker: worker),
                patch.object(OpenAITranslator, "do_translate", translate_text),
            ):
                mono, _dual = translate_stream(
                    Path(source).read_bytes(),
                    lang_in=lang_in,
                    lang_out=lang_out,
                    service=f"openai:{model}",
                    thread=2,
                    model=OnnxModel.load_available(),
                    ignore_cache=True,
                )
        # PDF2ZH may suppress paragraph exceptions inside PDF form objects.
        if first_error:
            raise TranslationError(first_error)
        (Path(output) / "translated.pdf").write_bytes(mono)
        return 0
    except TranslationError as exc:
        return next((status for status, (code, _) in EXIT_ERRORS.items() if code == exc.code), 1)
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(main())
