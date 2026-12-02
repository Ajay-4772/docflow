"""Evidence matcher: links extracted field values back to OCR blocks and bounding boxes."""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class OcrCandidate:
    """Flattened OCR block with its page number."""

    page_number: int
    text: str
    bbox: dict[str, Any]
    confidence: Decimal | None


@dataclass(frozen=True)
class EvidenceMatch:
    """Matched evidence snippet, page, bounding box, and OCR confidence."""

    evidence_text: str
    page_number: int
    bbox: dict[str, Any]
    ocr_confidence: Decimal | None


def _normalize(val: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "", val.lower())


def match_evidence(value: str | None, candidates: list[OcrCandidate]) -> EvidenceMatch | None:
    """Find the best matching OCR block for an extracted value."""
    if not value:
        return None
    val_clean = value.strip()
    if not val_clean:
        return None

    val_lower = val_clean.lower()
    val_norm = _normalize(val_clean)

    # 1. Exact substring match (case-insensitive)
    for cand in candidates:
        if val_lower in cand.text.lower():
            return EvidenceMatch(
                evidence_text=cand.text,
                page_number=cand.page_number,
                bbox=cand.bbox,
                ocr_confidence=cand.confidence,
            )

    # 2. Normalized alphanumeric match (handles spaces/commas/currency formatting)
    if val_norm:
        for cand in candidates:
            if val_norm in _normalize(cand.text):
                return EvidenceMatch(
                    evidence_text=cand.text,
                    page_number=cand.page_number,
                    bbox=cand.bbox,
                    ocr_confidence=cand.confidence,
                )

    # 3. Token overlap match for multi-word vendor names / descriptions
    tokens = [t for t in re.split(r"\s+", val_lower) if len(t) >= 3]
    if len(tokens) >= 2:
        best_cand: OcrCandidate | None = None
        best_score = 0.0
        for cand in candidates:
            cand_lower = cand.text.lower()
            hits = sum(1 for t in tokens if t in cand_lower)
            score = hits / len(tokens)
            if score >= 0.5 and score > best_score:
                best_score = score
                best_cand = cand
        if best_cand is not None:
            return EvidenceMatch(
                evidence_text=best_cand.text,
                page_number=best_cand.page_number,
                bbox=best_cand.bbox,
                ocr_confidence=best_cand.confidence,
            )

    return None
