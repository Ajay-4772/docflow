"""Pydantic schemas for in-app outgoing GST invoices."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class InvoiceLineIn(BaseModel):
    """Line item input for creating an invoice."""

    description: str = Field(min_length=1, max_length=300)
    hsn_sac: str | None = Field(default=None, max_length=8)
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_price: Decimal = Field(ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("18"), ge=Decimal("0"), le=Decimal("100"))


class InvoiceCreateRequest(BaseModel):
    """Create a draft or immediately issued GST invoice."""

    invoice_number: str = Field(min_length=1, max_length=60)
    issue_date: date
    due_date: date | None = None
    buyer_name: str = Field(min_length=1, max_length=200)
    buyer_gstin: str | None = Field(default=None, max_length=15)
    buyer_email: EmailStr | None = None
    place_of_supply: str | None = Field(default=None, max_length=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    notes: str | None = Field(default=None, max_length=1000)
    issue_now: bool = False
    lines: list[InvoiceLineIn] = Field(min_length=1, max_length=100)


class InvoiceLineOut(BaseModel):
    """Serialized outgoing invoice line item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    line_index: int
    description: str
    hsn_sac: str | None
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    taxable_value: Decimal
    tax_amount: Decimal
    total_amount: Decimal


class IssuedInvoiceOut(BaseModel):
    """Serialized outgoing GST invoice with line items."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invoice_number: str
    status: str
    issue_date: date
    due_date: date | None
    seller_name: str
    seller_gstin: str | None
    seller_state_code: str | None
    buyer_name: str
    buyer_gstin: str | None
    buyer_email: str | None
    place_of_supply: str | None
    currency: str
    subtotal_amount: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    notes: str | None
    issued_at: datetime | None
    created_at: datetime
    lines: list[InvoiceLineOut] = Field(default_factory=list)


class IssuedInvoiceListOut(BaseModel):
    """List of outgoing invoices."""

    items: list[IssuedInvoiceOut]
