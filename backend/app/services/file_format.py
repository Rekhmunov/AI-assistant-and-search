"""Detect upload format from filename, MIME, and file signature."""

from __future__ import annotations

from app.services.file_parser import DOCUMENT_EXT, IMAGE_EXT

ALLOWED_EXT = DOCUMENT_EXT | IMAGE_EXT | frozenset({"heic", "heif"})

_MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/heic": "heic",
    "image/heif": "heif",
    "application/pdf": "pdf",
    "text/plain": "txt",
    "text/csv": "csv",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-excel": "xls",
}


def sniff_ext_from_bytes(data: bytes) -> str | None:
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand in (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"heif"):
            return "heic"
    if len(data) >= 4 and data[:4] == b"%PDF":
        return "pdf"
    return None


def _looks_like_zip(data: bytes) -> bool:
    return data.startswith(b"PK\x03\x04") or data.startswith(b"PK\x05\x06") or data.startswith(b"PK\x07\x08")


def _looks_like_ole(data: bytes) -> bool:
    return data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")


def _looks_like_pdf(data: bytes) -> bool:
    head = data[:1024]
    if head.startswith(b"\xef\xbb\xbf"):
        head = head[3:]
    return head.lstrip().startswith(b"%PDF")


def _looks_like_utf16(data: bytes) -> bool:
    if not (data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff")):
        return False
    try:
        text = data.decode("utf-16")
    except UnicodeDecodeError:
        return False
    if not text:
        return False
    sample = text[:4096]
    return "\x00" not in sample


def _looks_like_text(data: bytes) -> bool:
    if _looks_like_utf16(data):
        return True
    sample = data[:8192]
    if b"\x00" in sample:
        return False
    if sniff_ext_from_bytes(data) or _looks_like_zip(data) or _looks_like_ole(data) or _looks_like_pdf(data):
        return False
    return True


def content_matches_extension(ext: str, data: bytes) -> bool:
    """True when file bytes match the declared upload type."""
    kind = "jpg" if ext == "jpeg" else ext
    sniffed = sniff_ext_from_bytes(data)
    if kind in {"jpg", "png", "webp", "heic", "heif"}:
        if kind in {"heic", "heif"}:
            return sniffed == "heic"
        return sniffed == kind
    if kind == "pdf":
        return _looks_like_pdf(data)
    if kind in {"docx", "xlsx"}:
        return _looks_like_zip(data)
    if kind == "xls":
        return _looks_like_ole(data) or _looks_like_zip(data)
    if kind in {"txt", "md", "json", "csv"}:
        return _looks_like_text(data)
    return False


def resolve_upload_extension(
    filename: str,
    content_type: str | None,
    data: bytes,
) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "jpeg":
        ext = "jpg"
    sniffed = sniff_ext_from_bytes(data)
    # MAX иногда присылает фото с чужим расширением. Берём тип по сигнатуре.
    if sniffed in ALLOWED_EXT and ext in IMAGE_EXT | {"heic", "heif", ""}:
        return sniffed
    if ext in ALLOWED_EXT:
        return ext

    if content_type:
        mime = content_type.split(";")[0].strip().lower()
        mapped = _MIME_TO_EXT.get(mime)
        if mapped:
            return mapped

    if sniffed:
        return sniffed

    return ext


def normalize_filename(filename: str, ext: str) -> str:
    base = filename.rsplit(".", 1)[0] if "." in filename else filename
    if not base or base == "blob":
        base = "upload"
    return f"{base}.{ext}"


UNSUPPORTED_FORMAT_MESSAGE = (
    "Формат не поддерживается. Допустимо: PDF, Word, Excel, CSV, текст, "
    "фото JPEG, PNG, WebP, HEIC."
)
