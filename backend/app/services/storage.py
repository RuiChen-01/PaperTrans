import hashlib
import re
import uuid
from pathlib import Path

from fastapi import UploadFile
from pypdf import PdfReader

from app.core.config import get_settings
from app.core.errors import AppError


def storage_path(relative: str) -> Path:
    root = get_settings().storage_dir.resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise AppError(400, "unsafe_path", "非法存储路径")
    return target


def safe_name(name: str) -> str:
    return re.sub(r"[^\w.\- ]", "_", name.replace("\\", "/").split("/")[-1])[:160] or "paper.pdf"


def validate_pdf(path: Path) -> None:
    try:
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("invalid magic")
            stream.seek(0)
            reader = PdfReader(stream, strict=True)
            if reader.is_encrypted or not 0 < len(reader.pages) <= get_settings().max_pages:
                raise ValueError("unsupported pages or encryption")
    except Exception as exc:
        raise AppError(422, "invalid_pdf", "PDF 无效、加密或页数超限") from exc


def save_upload(file: UploadFile, user_id: str) -> tuple[str, int, str]:
    if file.content_type not in ("application/pdf", "application/octet-stream") or not (
        file.filename and file.filename.lower().endswith(".pdf")
    ):
        raise AppError(415, "unsupported_file", "仅支持 PDF 文件")
    directory = storage_path(f"uploads/{user_id}")
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f"{uuid.uuid4().hex}.part"
    digest = hashlib.sha256()
    size = 0
    try:
        with temporary.open("wb") as stream:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > get_settings().max_upload_bytes:
                    raise AppError(413, "file_too_large", "文件大小超过限制")
                digest.update(chunk)
                stream.write(chunk)
        validate_pdf(temporary)
        relative = f"uploads/{user_id}/{digest.hexdigest()}.pdf"
        temporary.replace(storage_path(relative))
        return digest.hexdigest(), size, relative
    finally:
        temporary.unlink(missing_ok=True)
        file.file.close()
