"""Request/response models. Field names follow plan section 6 (the shared contract)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class WriteRequest(BaseModel):
    """Every write carries session_id and actor_id (contract rule). Used for the audit log."""
    session_id: str | None = None
    actor_id: str | None = None


# ---------- Field Sales ----------

class RetailerMatch(BaseModel):
    retailer_id: str
    name: str
    area: str
    score: float


class RetailerIn(WriteRequest):
    name: str = Field(min_length=2, max_length=80)
    area: str = Field(min_length=2, max_length=60)


class RetailerOut(BaseModel):
    retailer_id: str
    name: str
    area: str
    credit_limit: float
    status: str


class ProductIn(WriteRequest):
    name: str = Field(min_length=2, max_length=80)
    pack_size: str = Field(min_length=1, max_length=20, description='e.g. "500g", "1L", "200ml"')
    category: str = Field(description="staples, dairy, bakery, snacks, beverages, packaged food, "
                                      "personal care or home care")
    local_name: str = Field("", max_length=60, description='Spoken/local name, e.g. "dahi"')


class ProductAddOut(BaseModel):
    status: Literal["created", "out_of_domain"]
    sku: str | None = None
    name: str | None = None
    pack_size: str | None = None
    category: str | None = None
    price: float | None = Field(None, description="Simulated price per carton, INR")
    available_cartons: int | None = None
    reason: str | None = None


class PaymentStatus(BaseModel):
    retailer_id: str
    retailer_name: str
    order_id: str | None = Field(None, description="Latest order for this shop, if any")
    order_status: str | None = None
    amount: float | None = Field(None, description="Latest order's net total, INR")
    due_date: date | None = Field(None, description="Latest payment due date set for this shop")
    outstanding: float = Field(description="Ledger outstanding dues before new orders, INR")


class ProductMatch(BaseModel):
    sku: str
    name: str
    pack_size: str
    price: float = Field(description="Price per carton, INR")
    score: float


class Inventory(BaseModel):
    sku: str
    available_cartons: int


class Ledger(BaseModel):
    retailer_id: str
    outstanding: float
    credit_limit: float
    overdue: bool


class VisitIn(WriteRequest):
    retailer_id: str
    notes: str = ""


class VisitOut(BaseModel):
    visit_id: str
    status: str


class OrderLineIn(BaseModel):
    sku: str
    cartons: int = Field(gt=0)


class OrderIn(WriteRequest):
    retailer_id: str
    lines: list[OrderLineIn] = Field(min_length=1)
    discount_pct: float = Field(0, ge=0, le=100)
    allow_backorder: bool = False


class OrderLineOut(BaseModel):
    sku: str
    requested: int
    confirmed: int
    backordered: int


class OrderOut(BaseModel):
    order_id: str | None = None
    status: Literal["placed", "pending_approval", "needs_choice"]
    lines: list[OrderLineOut]
    approval_id: str | None = None
    reason: str | None = None


class DueDateIn(WriteRequest):
    retailer_id: str
    order_id: str | None = None
    due_date: date


class DueDateOut(BaseModel):
    entry_id: str
    status: str


class ScheduleIn(WriteRequest):
    retailer_id: str
    date: date
    notes: str = ""


class ScheduleOut(BaseModel):
    visit_id: str
    date: date
    status: str


# ---------- Approvals ----------

class DecisionIn(WriteRequest):
    decision: Literal["approved", "rejected"]
    comment: str = ""


# ---------- Metrics ----------

class MetricEventIn(BaseModel):
    session_id: str
    event: Literal["task_start", "task_complete", "task_failed"]
    language: str = "unknown"
    actions_count: int = Field(0, ge=0)
    channel: Literal["voice", "form"] = "voice"
    actor_id: str | None = None
