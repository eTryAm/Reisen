"""Pydantic schemas for Admin UPI QR config and Captain weekly commission dispatch."""

from datetime import datetime
import re
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


UPI_ID_REGEX = re.compile(r"^[a-zA-Z0-9._-]{2,64}@[a-zA-Z0-9.-]{2,64}$")
UTR_REGEX = re.compile(r"^[A-Z0-9][A-Z0-9-]{4,62}[A-Z0-9]$")


def normalize_upi_id(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    cleaned = raw.strip().lower()
    if not cleaned:
        return None
    if not UPI_ID_REGEX.match(cleaned):
        raise ValueError("Enter a valid UPI ID (e.g. reisen@okaxis)")
    return cleaned


def normalize_utr_reference(raw: str) -> str:
    cleaned = re.sub(r"\s+", "", (raw or "")).upper()
    if not UTR_REGEX.match(cleaned):
        raise ValueError(
            "Enter a valid UTR / Transaction Reference ID (6-64 letters or digits)"
        )
    return cleaned


class DispatchQRConfigResponse(BaseModel):
    qr_configured: bool
    qr_image_data: Optional[str] = None
    upi_id: Optional[str] = None
    payee_name: Optional[str] = None
    payment_note: Optional[str] = None
    updated_at: Optional[datetime] = None


class WeeklyDispatchItemResponse(BaseModel):
    id: str
    captain_id: str
    captain_name: Optional[str] = None
    captain_mobile: Optional[str] = None
    city_name: Optional[str] = None
    settlement_id: Optional[str] = None
    week_key: str
    week_label: str
    period_start: datetime
    period_end: datetime
    amount_paise: int
    paid_confirmed: bool
    utr_reference: str
    payment_method: str
    has_proof_image: bool = False
    proof_image_data: Optional[str] = None
    captain_note: Optional[str] = None
    status: str
    submitted_at: datetime
    reviewed_at: Optional[datetime] = None
    admin_note: Optional[str] = None
    rejection_reason: Optional[str] = None


class CaptainWeeklyDispatchOverviewResponse(BaseModel):
    week_key: str
    week_label: str
    period_start: datetime
    period_end: datetime
    outstanding_dues_paise: int
    this_week_commission_paise: int
    this_week_approved_paise: int
    dispatch_done_this_week: bool
    qr_config: DispatchQRConfigResponse
    pending_submission: Optional[WeeklyDispatchItemResponse] = None
    latest_submission: Optional[WeeklyDispatchItemResponse] = None
    recent_dispatches: List[WeeklyDispatchItemResponse] = []


class AdminWeeklyDispatchListResponse(BaseModel):
    items: List[WeeklyDispatchItemResponse]
    total: int
    page: int
    size: int
    pages: int


class WeeklyDispatchApproveRequest(BaseModel):
    admin_note: Optional[str] = Field(None, max_length=400)


class WeeklyDispatchRejectRequest(BaseModel):
    rejection_reason: str = Field(..., min_length=3, max_length=400)

    @field_validator("rejection_reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 3:
            raise ValueError("Please provide a rejection reason (at least 3 characters)")
        return cleaned
