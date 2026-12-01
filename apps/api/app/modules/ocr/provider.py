"""Swappable OCR provider interface, embedded text adapter, and PaddleOCR implementation."""

import io
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from PIL import Image

from app.modules.ocr.preprocess import PreprocessedPage


@dataclass(frozen=True)
class OcrBlock:
    """Normalized OCR text block."""

    block_index: int
    text: str
    bbox: dict[str, float]  # {x1, y1, x2, y2} normalized 0..1
    confidence: Decimal


class OCRProvider(Protocol):
    """Swappable OCR engine interface."""

    engine_name: str

    def extract_page(self, page: PreprocessedPage) -> list[OcrBlock]: ...


class EmbeddedTextOCRProvider:
    """Extracts text blocks directly from digital PDFs without running image OCR."""

    engine_name = "pymupdf_embedded"

    def extract_page(self, page: PreprocessedPage) -> list[OcrBlock]:
        return [
            OcrBlock(
                block_index=idx,
                text=blk.text,
                bbox=blk.bbox,
                confidence=blk.confidence,
            )
            for idx, blk in enumerate(page.embedded_blocks)
        ]


class PaddleOCRProvider:
    """PaddleOCR implementation (lazy-initialized per worker process)."""

    engine_name = "paddleocr"

    def __init__(self) -> None:
        self._ocr: Any | None = None

    def _get_engine(self) -> Any:
        if self._ocr is None:
            from paddleocr import PaddleOCR

            self._ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
        return self._ocr

    def extract_page(self, page: PreprocessedPage) -> list[OcrBlock]:
        import numpy as np

        engine = self._get_engine()
        with Image.open(io.BytesIO(page.png_bytes)) as img:
            arr = np.array(img.convert("RGB"))

        result = engine.ocr(arr, cls=True)
        if not result or not result[0]:
            return []

        w = float(page.width_px) or 1.0
        h = float(page.height_px) or 1.0
        blocks: list[OcrBlock] = []
        for idx, line in enumerate(result[0]):
            poly, (text, conf) = line[0], line[1]
            xs = [float(pt[0]) for pt in poly]
            ys = [float(pt[1]) for pt in poly]
            bbox = {
                "x1": round(max(0.0, min(1.0, min(xs) / w)), 6),
                "y1": round(max(0.0, min(1.0, min(ys) / h)), 6),
                "x2": round(max(0.0, min(1.0, max(xs) / w)), 6),
                "y2": round(max(0.0, min(1.0, max(ys) / h)), 6),
            }
            blocks.append(
                OcrBlock(
                    block_index=idx,
                    text=str(text).strip(),
                    bbox=bbox,
                    confidence=Decimal(str(round(float(conf), 4))),
                )
            )
        return blocks


def get_ocr_provider() -> OCRProvider:
    """Factory returning the configured OCR provider."""
    return PaddleOCRProvider()
