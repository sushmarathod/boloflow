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
