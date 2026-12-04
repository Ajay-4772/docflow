"""Export API routes for JSON, CSV, and Tally XML."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.deps import ActorContext, get_current_actor
from app.modules.exports.service import (
    build_batch_csv_export,
    build_csv_export,
    build_json_export,
    build_tally_xml_export,
)

router = APIRouter(prefix="/api/v1/exports", tags=["exports"])


@router.get("/documents/{document_id}", response_model=None)
def export_document(
    document_id: uuid.UUID,
    format: Literal["json", "csv", "tally_xml"] = Query(default="json"),
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> Response:
    """Export a processed invoice in canonical JSON, CSV, or Tally Prime XML format."""
    if format == "json":
        payload = build_json_export(
            db,
            organization_id=actor.organization_id,
            document_id=document_id,
            actor_user_id=actor.user_id,
        )
        return JSONResponse(
            content=payload,
            headers={
                "Content-Disposition": f'attachment; filename="invoice-{document_id}.json"'
            },
        )
    if format == "csv":
        csv_text = build_csv_export(
            db,
            organization_id=actor.organization_id,
            document_id=document_id,
            actor_user_id=actor.user_id,
        )
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="invoice-{document_id}.csv"'
            },
        )
    xml_text = build_tally_xml_export(
        db,
        organization_id=actor.organization_id,
        document_id=document_id,
        actor_user_id=actor.user_id,
    )
    return Response(
        content=xml_text,
        media_type="application/xml; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="tally-{document_id}.xml"'
        },
    )


@router.get("/batch.csv")
def export_batch_csv(
    status: str | None = Query(default=None),
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> Response:
    """Export organization invoices as a summary CSV."""
    csv_text = build_batch_csv_export(
        db,
        organization_id=actor.organization_id,
        status_filter=status,
        actor_user_id=actor.user_id,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="vorzon-docs-invoices.csv"'},
    )
