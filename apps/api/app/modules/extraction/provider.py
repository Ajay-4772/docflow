"""Provider-agnostic LLM extraction interface and Google Gemini implementation."""

import time
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol

from app.core.config import get_settings
from app.modules.extraction.prompts import (
    PROMPT_VERSION,
    SYSTEM_INSTRUCTION,
    build_ocr_user_prompt,
    build_vision_user_prompt,
)
from app.modules.extraction.schemas import InvoiceExtractionSchema


class ExtractionStrategy(StrEnum):
    """Supported OCR/LLM extraction strategies."""

    OCR_LLM = "ocr_llm"
    VISION_LLM = "vision_llm"
    HYBRID = "hybrid"


class ExtractionProviderError(Exception):
    """Raised when the configured LLM provider fails or is misconfigured."""


@dataclass(frozen=True)
class ExtractionOutput:
    """Normalized output from any ExtractionProvider."""

    data: InvoiceExtractionSchema
    provider: str
    model: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    latency_ms: int
    raw_response_json: dict[str, Any]


class ExtractionProvider(Protocol):
    """Provider-agnostic interface for structured invoice extraction."""

    provider_name: str
    model_name: str

    def extract(
        self,
        *,
        strategy: ExtractionStrategy,
        ocr_text_by_page: dict[int, str],
        page_images: list[bytes],
    ) -> ExtractionOutput: ...


# Approximate Gemini 2.5 Flash pricing (USD per 1M tokens)
_INPUT_USD_PER_M = Decimal("0.15")
_OUTPUT_USD_PER_M = Decimal("0.60")


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> Decimal:
    """Calculate exact Decimal LLM cost in USD."""
    in_cost = (Decimal(input_tokens) / Decimal(1_000_000)) * _INPUT_USD_PER_M
    out_cost = (Decimal(output_tokens) / Decimal(1_000_000)) * _OUTPUT_USD_PER_M
    return (in_cost + out_cost).quantize(Decimal("0.000001"))


class GeminiExtractionProvider:
    """Google Gemini extraction provider using the official google-genai SDK."""

    provider_name = "gemini"

    def __init__(self, *, api_key: str, model: str = "gemini-2.5-flash") -> None:
        if not api_key:
            raise ExtractionProviderError("GEMINI_API_KEY is not configured")
        self._api_key = api_key
        self.model_name = model

    def extract(
        self,
        *,
        strategy: ExtractionStrategy,
        ocr_text_by_page: dict[int, str],
        page_images: list[bytes],
    ) -> ExtractionOutput:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self._api_key)
        contents: list[Any] = []

        if strategy == ExtractionStrategy.OCR_LLM:
            contents.append(build_ocr_user_prompt(ocr_text_by_page))
        elif strategy == ExtractionStrategy.VISION_LLM:
            if not page_images:
                raise ExtractionProviderError(
                    "vision_llm strategy requires at least one page image"
                )
            for img_bytes in page_images:
                contents.append(types.Part.from_bytes(data=img_bytes, mime_type="image/png"))
            contents.append(build_vision_user_prompt(None))
        else:  # HYBRID
            for img_bytes in page_images:
                contents.append(types.Part.from_bytes(data=img_bytes, mime_type="image/png"))
            contents.append(build_vision_user_prompt(ocr_text_by_page))

        started = time.perf_counter()
        last_exc: Exception | None = None
        response: Any = None
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        temperature=0.0,
                        response_mime_type="application/json",
                        response_schema=InvoiceExtractionSchema,
                    ),
                )
                break
            except Exception as exc:
                last_exc = exc
                msg = str(exc)
                if attempt < 2 and ("503" in msg or "429" in msg or "UNAVAILABLE" in msg):
                    time.sleep(2**attempt)
                    continue
                raise ExtractionProviderError(f"Gemini API call failed: {exc}") from exc
        if response is None:
            raise ExtractionProviderError(f"Gemini API call failed: {last_exc}")

        latency_ms = int((time.perf_counter() - started) * 1000)

        parsed = response.parsed
        if not isinstance(parsed, InvoiceExtractionSchema):
            if not response.text:
                raise ExtractionProviderError("Gemini returned empty response")
            try:
                parsed = InvoiceExtractionSchema.model_validate_json(response.text)
            except Exception as exc:
                raise ExtractionProviderError(f"Failed to parse Gemini JSON output: {exc}") from exc

        usage = getattr(response, "usage_metadata", None)
        in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)

        return ExtractionOutput(
            data=parsed,
            provider=self.provider_name,
            model=self.model_name,
            prompt_version=PROMPT_VERSION,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=estimate_cost_usd(in_tok, out_tok),
            latency_ms=latency_ms,
            raw_response_json=parsed.model_dump(mode="json"),
        )


def get_extraction_provider() -> ExtractionProvider:
    """Return the explicitly configured LLM extraction provider."""
    settings = get_settings()
    if settings.llm_provider == "gemini":
        return GeminiExtractionProvider(
            api_key=settings.gemini_api_key,
            model=settings.llm_model,
        )
    raise ExtractionProviderError(
        f"Unsupported or unconfigured LLM provider: {settings.llm_provider}"
    )
