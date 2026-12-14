from dataclasses import dataclass
from pathlib import Path
import re
import uuid

from fastapi import HTTPException, status

from app.core.config import settings


CONNECT_ATTACHMENT_MAX_BYTES = 10 * 1024 * 1024  # 10 MB

_ALLOWED_EXTENSIONS: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".zip": "application/zip",
}

IMAGE_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp", "image/gif"})
INLINE_SAFE_MIME_TYPES = IMAGE_MIME_TYPES | frozenset({"application/pdf"})

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")


@dataclass(frozen=True)
class StoredConnectAttachment:
    storage_key: str
    filename: str
    mime_type: str
    size: int


def _storage_root() -> Path:
    root = Path(settings.CV_UPLOAD_STORAGE_ROOT).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sanitize_filename(raw_name: str | None, ext: str) -> str:
    leaf = Path(raw_name or f"attachment{ext}").name
    cleaned = _CONTROL_RE.sub("", leaf).replace("/", "_").replace("\\", "_").strip(" .")
    if not cleaned:
        cleaned = f"attachment{ext}"
    if len(cleaned) > 200:
        stem = Path(cleaned).stem[: 200 - len(ext)]
        cleaned = f"{stem}{ext}"
    return cleaned


def _matches_magic_bytes(ext: str, payload: bytes) -> bool:
    if ext in (".jpg", ".jpeg"):
        return payload.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return payload.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".gif":
        return payload.startswith((b"GIF87a", b"GIF89a"))
    if ext == ".webp":
        return len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP"
    if ext == ".pdf":
        return payload.lstrip().startswith(b"%PDF-")
    if ext in (".docx", ".xlsx", ".pptx", ".zip"):
        return payload.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"))
    if ext in (".doc", ".xls", ".ppt"):
        return payload.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if ext in (".txt", ".csv"):
        return b"\x00" not in payload[:4096]
    return False


def save_connect_attachment(
    conversation_id: uuid.UUID,
    raw_filename: str | None,
    payload: bytes,
) -> StoredConnectAttachment:
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Tệp đính kèm rỗng, vui lòng chọn tệp khác.",
        )
    if len(payload) > CONNECT_ATTACHMENT_MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Tệp đính kèm vượt quá giới hạn tối đa 10 MB.",
        )

    ext = Path(raw_filename or "").suffix.lower()
    mime_type = _ALLOWED_EXTENSIONS.get(ext)
    if mime_type is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Định dạng tệp chưa được hỗ trợ. Hỗ trợ ảnh (JPG, PNG, WebP, GIF) và tài liệu (PDF, Word, Excel, PowerPoint, TXT, CSV, ZIP).",
        )

    if not _matches_magic_bytes(ext, payload):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Nội dung tệp không khớp với định dạng đã chọn.",
        )

    safe_name = _sanitize_filename(raw_filename, ext)
    rel_key = f"connect_attachments/{conversation_id}/{uuid.uuid4().hex}{ext}"
    root = _storage_root()
    target = (root / rel_key).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Đường dẫn lưu tệp không hợp lệ.",
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)

    return StoredConnectAttachment(
        storage_key=rel_key,
        filename=safe_name,
        mime_type=mime_type,
        size=len(payload),
    )


def resolve_connect_attachment_path(storage_key: str) -> Path | None:
    if not storage_key or not storage_key.startswith("connect_attachments/"):
        return None
    root = _storage_root()
    candidate = (root / storage_key).resolve()
    if not candidate.is_relative_to(root):
        return None
    if not candidate.is_file():
        return None
    return candidate


def delete_connect_attachment(storage_key: str | None) -> None:
    if not storage_key:
        return
    path = resolve_connect_attachment_path(storage_key)
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
