"""Document status state machine with server-side transition enforcement."""

from enum import StrEnum


class DocumentStatus(StrEnum):
    """Canonical document lifecycle states."""

    UPLOADED = "UPLOADED"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    OCR_COMPLETED = "OCR_COMPLETED"
    EXTRACTION_COMPLETED = "EXTRACTION_COMPLETED"
    VALIDATING = "VALIDATING"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


ALLOWED_TRANSITIONS: dict[DocumentStatus, set[DocumentStatus]] = {
    DocumentStatus.UPLOADED: {DocumentStatus.QUEUED, DocumentStatus.FAILED},
    DocumentStatus.QUEUED: {DocumentStatus.PROCESSING, DocumentStatus.FAILED},
    DocumentStatus.PROCESSING: {DocumentStatus.OCR_COMPLETED, DocumentStatus.FAILED},
    DocumentStatus.OCR_COMPLETED: {DocumentStatus.EXTRACTION_COMPLETED, DocumentStatus.FAILED},
    DocumentStatus.EXTRACTION_COMPLETED: {DocumentStatus.VALIDATING, DocumentStatus.FAILED},
    DocumentStatus.VALIDATING: {
        DocumentStatus.NEEDS_REVIEW,
        DocumentStatus.APPROVED,
        DocumentStatus.FAILED,
    },
    DocumentStatus.NEEDS_REVIEW: {DocumentStatus.APPROVED, DocumentStatus.REJECTED},
    DocumentStatus.APPROVED: set(),
    DocumentStatus.REJECTED: set(),
    DocumentStatus.FAILED: {DocumentStatus.QUEUED},
}


class InvalidStateTransitionError(ValueError):
    """Raised when an illegal document status transition is attempted."""


def assert_valid_transition(current: str, target: str) -> DocumentStatus:
    """Validate and return target DocumentStatus or raise InvalidStateTransitionError."""
    cur_enum = DocumentStatus(current)
    tgt_enum = DocumentStatus(target)
    if tgt_enum not in ALLOWED_TRANSITIONS[cur_enum]:
        raise InvalidStateTransitionError(
            f"Cannot transition document from {cur_enum.value} to {tgt_enum.value}"
        )
    return tgt_enum
