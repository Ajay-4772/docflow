"""Upload validation: safe filenames, extension/MIME checks, and magic-byte verification."""

import os
import re

from fastapi import HTTPException, status

ALLOWED_MIME_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

MAGIC_PREFIXES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
}


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal, control chars, and normalize filename."""
    base = os.path.basename(filename.strip().replace("\\", "/"))
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename",
        )
    return cleaned[:160]


def validate_upload_metadata(
    *,
    filename: str,
    mime_type: str,
    file_size_bytes: int,
    max_size_bytes: int,
) -> tuple[str, str, str]:
    """Validate filename, extension, MIME type, and size.

    Returns (sanitized_filename, normalized_ext, canonical_mime).
    """
    safe_name = sanitize_filename(filename)
    _, ext = os.path.splitext(safe_name.lower())
    expected_mime = ALLOWED_MIME_BY_EXT.get(ext)
    if expected_mime is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file extension. Allowed: .pdf, .jpg, .jpeg, .png",
        )
    norm_mime = mime_type.lower().strip()
    if norm_mime != expected_mime:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MIME type {norm_mime} does not match extension {ext}",
        )
    if file_size_bytes <= 0 or file_size_bytes > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File size must be between 1 byte and {max_size_bytes} bytes",
        )
    return safe_name, ext, expected_mime


def verify_magic_bytes(header: bytes, mime_type: str) -> None:
    """Verify actual file header bytes match the declared MIME type."""
    prefixes = MAGIC_PREFIXES.get(mime_type)
    if prefixes is None or not any(header.startswith(prefix) for prefix in prefixes):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content magic bytes do not match declared file type",
        )
