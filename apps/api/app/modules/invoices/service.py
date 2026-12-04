"""In-app GST invoice calculation, lifecycle, and PDF generation service."""

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

import fitz
from fastapi import HTTPException, Request, status
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.models.identity import Organization
from app.models.invoice import IssuedInvoice, IssuedInvoiceLine
from app.modules.audit.service import record_audit_event
from app.modules.auth.deps import ActorContext
from app.modules.invoices.schemas import (
    InvoiceCreateRequest,
    InvoiceLineOut,
    IssuedInvoiceOut,
)

_Q2 = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _serialize_invoice(inv: IssuedInvoice, lines: list[IssuedInvoiceLine]) -> IssuedInvoiceOut:
    out = IssuedInvoiceOut.model_validate(inv)
    out.lines = [InvoiceLineOut.model_validate(ln) for ln in lines]
    return out


def list_issued_invoices(
    db: Session, *, organization_id: uuid.UUID
) -> list[IssuedInvoiceOut]:
    """List all outgoing invoices and their lines for an organization."""
    invoices = list(
        db.scalars(
            select(IssuedInvoice)
            .where(IssuedInvoice.organization_id == organization_id)
            .order_by(desc(IssuedInvoice.created_at))
        ).all()
    )
    if not invoices:
        return []
    inv_ids = [i.id for i in invoices]
    lines = list(
        db.scalars(
            select(IssuedInvoiceLine)
            .where(
                IssuedInvoiceLine.organization_id == organization_id,
                IssuedInvoiceLine.invoice_id.in_(inv_ids),
            )
            .order_by(asc(IssuedInvoiceLine.line_index))
        ).all()
    )
    lines_by_inv: dict[uuid.UUID, list[IssuedInvoiceLine]] = {}
    for ln in lines:
        lines_by_inv.setdefault(ln.invoice_id, []).append(ln)
    return [_serialize_invoice(inv, lines_by_inv.get(inv.id, [])) for inv in invoices]


def create_issued_invoice(
    db: Session,
    *,
    actor: ActorContext,
    payload: InvoiceCreateRequest,
    request: Request | None = None,
) -> IssuedInvoiceOut:
    """Create a draft or issued GST invoice with server-computed tax totals."""
    org = db.get(Organization, actor.organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    inv_number = payload.invoice_number.strip()
    dup = db.scalar(
        select(IssuedInvoice.id).where(
            IssuedInvoice.organization_id == actor.organization_id,
            IssuedInvoice.invoice_number == inv_number,
        )
    )
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invoice number '{inv_number}' already exists",
        )

    seller_state = org.state_code.strip() if org.state_code else None
    if not seller_state and org.gstin and len(org.gstin) >= 2:
        seller_state = org.gstin[:2]
    pos = payload.place_of_supply.strip() if payload.place_of_supply else None
    if not pos and payload.buyer_gstin and len(payload.buyer_gstin.strip()) >= 2:
        pos = payload.buyer_gstin.strip()[:2]

    subtotal = Decimal("0")
    total_tax = Decimal("0")
    line_rows: list[IssuedInvoiceLine] = []
    inv_id = uuid.uuid4()

    for idx, ln in enumerate(payload.lines, start=1):
        taxable = _q2(ln.quantity * ln.unit_price)
        tax_amt = _q2(taxable * ln.tax_rate / Decimal("100"))
        line_total = taxable + tax_amt
        subtotal += taxable
        total_tax += tax_amt
        line_rows.append(
            IssuedInvoiceLine(
                id=uuid.uuid4(),
                organization_id=actor.organization_id,
                invoice_id=inv_id,
                line_index=idx,
                description=ln.description.strip(),
                hsn_sac=ln.hsn_sac.strip()[:8] if ln.hsn_sac else None,
                quantity=ln.quantity,
                unit_price=ln.unit_price,
                tax_rate=ln.tax_rate,
                taxable_value=taxable,
                tax_amount=tax_amt,
                total_amount=line_total,
            )
        )

    is_intra_state = bool(seller_state and pos and seller_state == pos)
    if is_intra_state:
        cgst = _q2(total_tax / Decimal("2"))
        sgst = total_tax - cgst
        igst = Decimal("0.00")
    else:
        cgst = Decimal("0.00")
        sgst = Decimal("0.00")
        igst = total_tax

    now = datetime.now(UTC)
    inv_status = "ISSUED" if payload.issue_now else "DRAFT"
    inv = IssuedInvoice(
        id=inv_id,
        organization_id=actor.organization_id,
        created_by=actor.user_id,
        invoice_number=inv_number,
        status=inv_status,
        issue_date=payload.issue_date,
        due_date=payload.due_date,
        seller_name=org.name,
        seller_gstin=org.gstin,
        seller_state_code=seller_state,
        buyer_name=payload.buyer_name.strip(),
        buyer_gstin=payload.buyer_gstin.strip().upper()[:15] if payload.buyer_gstin else None,
        buyer_email=str(payload.buyer_email) if payload.buyer_email else None,
        place_of_supply=pos,
        currency=payload.currency.upper(),
        subtotal_amount=subtotal,
        cgst_amount=cgst,
        sgst_amount=sgst,
        igst_amount=igst,
        tax_amount=total_tax,
        total_amount=subtotal + total_tax,
        notes=payload.notes.strip() if payload.notes else None,
        issued_at=now if payload.issue_now else None,
    )
    db.add(inv)
    db.flush()
    for row in line_rows:
        db.add(row)

    record_audit_event(
        db,
        event_type="invoice.create",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="issued_invoice",
        resource_id=inv.id,
        request=request,
        metadata={"invoice_number": inv_number, "status": inv_status},
    )
    db.commit()
    db.refresh(inv)
    return _serialize_invoice(inv, line_rows)


def transition_invoice_status(
    db: Session,
    *,
    invoice_id: uuid.UUID,
    target_status: str,
    actor: ActorContext,
    request: Request | None = None,
) -> IssuedInvoiceOut:
    """Issue a DRAFT invoice or void a DRAFT/ISSUED invoice."""
    inv = db.scalar(
        select(IssuedInvoice).where(
            IssuedInvoice.id == invoice_id,
            IssuedInvoice.organization_id == actor.organization_id,
        )
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    if target_status == "ISSUED":
        if inv.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot issue invoice in status {inv.status}",
            )
        inv.status = "ISSUED"
        inv.issued_at = datetime.now(UTC)
    elif target_status == "VOID":
        if inv.status == "VOID":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Invoice is already VOID"
            )
        inv.status = "VOID"

    record_audit_event(
        db,
        event_type=f"invoice.{target_status.lower()}",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="issued_invoice",
        resource_id=inv.id,
        request=request,
        metadata={"invoice_number": inv.invoice_number},
    )
    db.commit()
    db.refresh(inv)
    lines = list(
        db.scalars(
            select(IssuedInvoiceLine)
            .where(
                IssuedInvoiceLine.invoice_id == inv.id,
                IssuedInvoiceLine.organization_id == actor.organization_id,
            )
            .order_by(asc(IssuedInvoiceLine.line_index))
        ).all()
    )
    return _serialize_invoice(inv, lines)


def render_invoice_pdf(
    db: Session, *, invoice_id: uuid.UUID, organization_id: uuid.UUID
) -> tuple[str, bytes]:
    """Render a clean GST tax invoice PDF using PyMuPDF."""
    inv = db.scalar(
        select(IssuedInvoice).where(
            IssuedInvoice.id == invoice_id,
            IssuedInvoice.organization_id == organization_id,
        )
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    lines = list(
        db.scalars(
            select(IssuedInvoiceLine)
            .where(
                IssuedInvoiceLine.invoice_id == inv.id,
                IssuedInvoiceLine.organization_id == organization_id,
            )
            .order_by(asc(IssuedInvoiceLine.line_index))
        ).all()
    )

    pdf = fitz.open()
    page = pdf.new_page(width=595, height=842)
    y = 48.0

    def draw(text: str, *, x: float = 48.0, size: float = 10.0, bold: bool = False) -> None:
        nonlocal y
        page.insert_text(
            (x, y),
            text,
            fontsize=size,
            fontname="helv" if not bold else "hebo",
        )

    draw("TAX INVOICE", size=18, bold=True)
    draw(f"Status: {inv.status}", x=420, size=10, bold=True)
    y += 24
    draw(f"Invoice #: {inv.invoice_number}", size=11, bold=True)
    draw(f"Issue Date: {inv.issue_date.isoformat()}", x=380, size=10)
    y += 16
    if inv.due_date:
        draw(f"Due Date: {inv.due_date.isoformat()}", x=380, size=10)
        y += 14

    y += 10
    draw("From:", size=10, bold=True)
    draw("Bill To:", x=310, size=10, bold=True)
    y += 14
    draw(inv.seller_name, size=10)
    draw(inv.buyer_name, x=310, size=10)
    y += 14
    if inv.seller_gstin or inv.buyer_gstin:
        draw(f"GSTIN: {inv.seller_gstin or 'N/A'}", size=9)
        draw(f"GSTIN: {inv.buyer_gstin or 'N/A'}", x=310, size=9)
        y += 14
    if inv.place_of_supply:
        draw(f"Place of Supply: {inv.place_of_supply}", x=310, size=9)
        y += 14

    y += 16
    draw("#", x=48, size=9, bold=True)
    draw("Description", x=72, size=9, bold=True)
    draw("HSN/SAC", x=275, size=9, bold=True)
    draw("Qty", x=340, size=9, bold=True)
    draw("Rate", x=385, size=9, bold=True)
    draw("Tax", x=445, size=9, bold=True)
    draw("Total", x=500, size=9, bold=True)
    y += 8
    page.draw_line((48, y), (547, y))
    y += 14

    for ln in lines:
        draw(str(ln.line_index), x=48, size=9)
        draw(ln.description[:34], x=72, size=9)
        draw(ln.hsn_sac or "-", x=275, size=9)
        draw(f"{ln.quantity:.2f}", x=340, size=9)
        draw(f"{ln.unit_price:.2f}", x=385, size=9)
        draw(f"{ln.tax_amount:.2f}", x=445, size=9)
        draw(f"{ln.total_amount:.2f}", x=500, size=9)
        y += 16

    y += 8
    page.draw_line((350, y), (547, y))
    y += 16
    draw(f"Subtotal: {inv.currency} {inv.subtotal_amount:.2f}", x=370, size=10)
    y += 14
    if inv.cgst_amount > 0 or inv.sgst_amount > 0:
        draw(f"CGST: {inv.currency} {inv.cgst_amount:.2f}", x=370, size=9)
        y += 13
        draw(f"SGST: {inv.currency} {inv.sgst_amount:.2f}", x=370, size=9)
        y += 13
    if inv.igst_amount > 0:
        draw(f"IGST: {inv.currency} {inv.igst_amount:.2f}", x=370, size=9)
        y += 13
    draw(f"Total: {inv.currency} {inv.total_amount:.2f}", x=370, size=11, bold=True)

    if inv.notes:
        y += 28
        draw(f"Notes: {inv.notes[:160]}", size=9)

    pdf_bytes = bytes(pdf.tobytes())
    pdf.close()
    filename = f"{inv.invoice_number.replace(' ', '_')}.pdf"
    return filename, pdf_bytes
