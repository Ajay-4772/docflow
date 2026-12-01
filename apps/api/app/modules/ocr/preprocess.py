"""Document preprocessing: PyMuPDF rendering/embedded text and Pillow EXIF/sizing."""

import io
from dataclasses import dataclass
from decimal import Decimal

import fitz  # PyMuPDF
from PIL import Image, ImageOps


class PreprocessingError(Exception):
    """Raised when a document cannot be parsed or exceeds page limits."""


@dataclass(frozen=True)
class EmbeddedTextBlock:
    """Text block extracted directly from a digital PDF."""

    text: str
    bbox: dict[str, float]
    confidence: Decimal = Decimal("1.0000")


@dataclass(frozen=True)
class PreprocessedPage:
    """Normalized page render and optional embedded text blocks."""

    page_number: int
    png_bytes: bytes
    width_px: int
    height_px: int
    rotation_applied: int
    has_embedded_text: bool
    embedded_blocks: tuple[EmbeddedTextBlock, ...]


def _clamp_bbox(x1: float, y1: float, x2: float, y2: float) -> dict[str, float]:
    return {
        "x1": round(max(0.0, min(1.0, x1)), 6),
        "y1": round(max(0.0, min(1.0, y1)), 6),
        "x2": round(max(0.0, min(1.0, x2)), 6),
        "y2": round(max(0.0, min(1.0, y2)), 6),
    }


def _preprocess_pdf(
    raw_bytes: bytes,
    *,
    max_pages: int,
    target_dpi: int,
    max_dim_px: int,
) -> list[PreprocessedPage]:
    try:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise PreprocessingError(f"Corrupted or unreadable PDF: {exc}") from exc

    try:
        if doc.page_count == 0:
            raise PreprocessingError("PDF contains zero pages")
        if doc.page_count > max_pages:
            raise PreprocessingError(
                f"PDF has {doc.page_count} pages, exceeding limit of {max_pages}"
            )

        pages: list[PreprocessedPage] = []
        for idx in range(doc.page_count):
            page = doc.load_page(idx)
            rect = page.rect
            page_w = float(rect.width) or 1.0
            page_h = float(rect.height) or 1.0

            # Extract embedded text blocks if present (digital PDF detection)
            raw_blocks = page.get_text("blocks")
            embedded: list[EmbeddedTextBlock] = []
            for blk in raw_blocks:
                # PyMuPDF block tuple: (x0, y0, x1, y1, text, block_no, block_type)
                if len(blk) >= 7 and blk[6] == 0:
                    text = str(blk[4]).strip()
                    if text:
                        embedded.append(
                            EmbeddedTextBlock(
                                text=text,
                                bbox=_clamp_bbox(
                                    float(blk[0]) / page_w,
                                    float(blk[1]) / page_h,
                                    float(blk[2]) / page_w,
                                    float(blk[3]) / page_h,
                                ),
                            )
                        )

            zoom = target_dpi / 72.0
            max_side = max(page_w * zoom, page_h * zoom)
            if max_side > max_dim_px:
                zoom = max_dim_px / max(page_w, page_h)

            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            png_bytes = pix.tobytes("png")
            pages.append(
                PreprocessedPage(
                    page_number=idx + 1,
                    png_bytes=png_bytes,
                    width_px=int(pix.width),
                    height_px=int(pix.height),
                    rotation_applied=0,
                    has_embedded_text=len(embedded) > 0,
                    embedded_blocks=tuple(embedded),
                )
            )
        return pages
    finally:
        doc.close()


def _preprocess_image(raw_bytes: bytes, *, max_dim_px: int) -> list[PreprocessedPage]:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            exif = img.getexif()
            orientation = exif.get(274, 1) if exif else 1
            rotation_map = {3: 180, 6: 270, 8: 90}
            rotation_applied = rotation_map.get(int(orientation), 0)

            transposed = ImageOps.exif_transpose(img) or img
            rgb = transposed.convert("RGB")
            w, h = rgb.size
            if max(w, h) > max_dim_px:
                scale = max_dim_px / float(max(w, h))
                rgb = rgb.resize(
                    (max(1, int(w * scale)), max(1, int(h * scale))),
                    Image.Resampling.LANCZOS,
                )
            out = io.BytesIO()
            rgb.save(out, format="PNG", optimize=True)
            return [
                PreprocessedPage(
                    page_number=1,
                    png_bytes=out.getvalue(),
                    width_px=rgb.width,
                    height_px=rgb.height,
                    rotation_applied=rotation_applied,
                    has_embedded_text=False,
                    embedded_blocks=(),
                )
            ]
    except Exception as exc:
        raise PreprocessingError(f"Corrupted or unreadable image: {exc}") from exc


def preprocess_document(
    raw_bytes: bytes,
    *,
    mime_type: str,
    max_pages: int = 25,
    target_dpi: int = 200,
    max_dim_px: int = 2400,
) -> list[PreprocessedPage]:
    """Preprocess PDF or image into normalized PNG pages without modifying original bytes."""
    if mime_type == "application/pdf":
        return _preprocess_pdf(
            raw_bytes,
            max_pages=max_pages,
            target_dpi=target_dpi,
            max_dim_px=max_dim_px,
        )
    if mime_type in {"image/jpeg", "image/png"}:
        return _preprocess_image(raw_bytes, max_dim_px=max_dim_px)
    raise PreprocessingError(f"Unsupported mime_type for preprocessing: {mime_type}")
