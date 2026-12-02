"""Benchmark harness comparing ocr_llm, vision_llm, and hybrid extraction strategies."""

import argparse
import json
import os
import statistics
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from dotenv import load_dotenv  # noqa: E402

from app.modules.extraction.evidence import OcrCandidate, match_evidence  # noqa: E402
from app.modules.extraction.provider import (  # noqa: E402
    ExtractionStrategy,
    GeminiExtractionProvider,
)
from app.modules.ocr.preprocess import preprocess_document  # noqa: E402
from app.modules.ocr.provider import EmbeddedTextOCRProvider  # noqa: E402

EVAL_FIELDS = (
    "vendor_name",
    "vendor_gstin",
    "invoice_number",
    "invoice_date",
    "subtotal_amount",
    "total_amount",
)


def _field_matches(expected: str, actual: str | None) -> bool:
    if actual is None:
        return False
    exp_s = expected.strip().lower()
    act_s = actual.strip().lower()
    if exp_s == act_s:
        return True
    try:
        return abs(Decimal(exp_s) - Decimal(act_s.replace(",", ""))) <= Decimal("0.01")
    except InvalidOperation:
        return exp_s in act_s or act_s in exp_s


def run_benchmark(*, limit: int = 35, live: bool = False) -> dict[str, dict[str, float]]:
    load_dotenv(ROOT / ".env")
    fixtures_dir = ROOT / "benchmarks" / "fixtures" / "generated"
    gt_files = sorted(fixtures_dir.glob("*.ground_truth.json"))[:limit]
    if not gt_files:
        raise RuntimeError("No fixtures found. Run generate_fixtures.py first.")

    api_key = os.getenv("GEMINI_API_KEY", "")
    if live and not api_key:
        raise RuntimeError("GEMINI_API_KEY is required for --live benchmark.")

    provider = GeminiExtractionProvider(api_key=api_key) if live else None
    embedded_ocr = EmbeddedTextOCRProvider()

    summary: dict[str, dict[str, float]] = {}
    for strategy in (
        ExtractionStrategy.OCR_LLM,
        ExtractionStrategy.VISION_LLM,
        ExtractionStrategy.HYBRID,
    ):
        field_hits = 0
        field_total = 0
        ev_hits = 0
        ev_total = 0
        costs: list[float] = []
        latencies_s: list[float] = []

        for gt_path in gt_files:
            gt = json.loads(gt_path.read_text(encoding="utf-8"))
            doc_path = fixtures_dir / gt["file"]
            mime = "application/pdf" if doc_path.suffix == ".pdf" else "image/jpeg"
            pages = preprocess_document(doc_path.read_bytes(), mime_type=mime)

            ocr_text_by_page: dict[int, str] = {}
            candidates: list[OcrCandidate] = []
            for p in pages:
                blocks = embedded_ocr.extract_page(p) if p.has_embedded_text else []
                ocr_text_by_page[p.page_number] = "\n".join(b.text for b in blocks)
                for b in blocks:
                    candidates.append(
                        OcrCandidate(p.page_number, b.text, b.bbox, b.confidence)
                    )

            if provider is None:
                continue

            out = provider.extract(
                strategy=strategy,
                ocr_text_by_page=ocr_text_by_page,
                page_images=[p.png_bytes for p in pages],
            )
            costs.append(float(out.cost_usd))
            latencies_s.append(out.latency_ms / 1000.0)

            for fname in EVAL_FIELDS:
                field_total += 1
                actual_val = getattr(out.data, fname)
                if _field_matches(gt["expected_fields"][fname], actual_val):
                    field_hits += 1
                if actual_val:
                    ev_total += 1
                    if strategy != ExtractionStrategy.VISION_LLM and match_evidence(
                        str(actual_val), candidates
                    ):
                        ev_hits += 1

        summary[strategy.value] = {
            "docs_evaluated": float(len(gt_files)),
            "field_accuracy": round(field_hits / field_total, 4) if field_total else 0.0,
            "evidence_hit_rate": round(ev_hits / ev_total, 4) if ev_total else 0.0,
            "mean_cost_usd": round(statistics.mean(costs), 6) if costs else 0.0,
            "p50_latency_s": round(statistics.median(latencies_s), 3) if latencies_s else 0.0,
        }

    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=35)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    results = run_benchmark(limit=args.limit, live=args.live)
    print(json.dumps(results, indent=2))
