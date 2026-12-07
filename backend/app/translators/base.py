from collections.abc import Callable
from pathlib import Path
from typing import Protocol


class Translator(Protocol):
    def translate(
        self, source: Path, output: Path, options: dict, heartbeat: Callable[[str], None]
    ) -> Path: ...
