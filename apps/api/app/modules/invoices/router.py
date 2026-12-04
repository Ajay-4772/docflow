"""In-app outgoing GST invoice builder API routes."""

import uuid

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.deps import ActorContext, get_current_actor, require_roles
from app.modules.invoices.schemas import (
    InvoiceCreateRequest,
    IssuedInvoiceListOut,
    IssuedInvoiceOut,
)
from app.modules.invoices.service import (
    create_issued_invoice,
    list_issued_invoices,
    render_invoice_pdf,
    transition_invoice_status,
)

router = APIRouter(prefix="/api/v1/invoices", tags=["invoices"])


@router.get("", response_model=IssuedInvoiceListOut)
def get_issued_invoices(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> IssuedInvoiceListOut:
    """List outgoing invoices created in this organization."""
    return IssuedInvoiceListOut(
        items=list_issued_invoices(db, organization_id=actor.organization_id)
    )


@router.post("", response_model=IssuedInvoiceOut, status_code=status.HTTP_201_CREATED)
def post_create_invoice(
    payload: InvoiceCreateRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer")),
    db: Session = Depends(get_db),
) -> IssuedInvoiceOut:
    """Create a draft or issued GST invoice."""
    return create_issued_invoice(db, actor=actor, payload=payload, request=request)


@router.post("/{invoice_id}/issue", response_model=IssuedInvoiceOut)
def post_issue_invoice(
    invoice_id: uuid.UUID,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer")),
    db: Session = Depends(get_db),
) -> IssuedInvoiceOut:
    """Issue a DRAFT invoice."""
    return transition_invoice_status(
        db, invoice_id=invoice_id, target_status="ISSUED", actor=actor, request=request
    )


@router.post("/{invoice_id}/void", response_model=IssuedInvoiceOut)
def post_void_invoice(
    invoice_id: uuid.UUID,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> IssuedInvoiceOut:
    """Void an outgoing invoice (owner/admin only)."""
    return transition_invoice_status(
        db, invoice_id=invoice_id, target_status="VOID", actor=actor, request=request
    )


@router.get("/{invoice_id}/pdf")
def get_invoice_pdf(
    invoice_id: uuid.UUID,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> Response:
    """Download a generated PDF copy of the invoice."""
    filename, pdf_bytes = render_invoice_pdf(
        db, invoice_id=invoice_id, organization_id=actor.organization_id
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
