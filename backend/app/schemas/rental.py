"""Pydantic v2 schemas for Reisen Rent a Car Multi-Provider Marketplace."""

from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.auth import clean_indian_mobile


# ─── Provider Onboarding, Provisioning & Profile ──────────────────────────────


class ProviderApplicationCreate(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=180)
    business_type: Literal["individual", "agency", "fleet_operator"] = "agency"
    owner_name: str = Field(..., min_length=2, max_length=160)
    mobile_number: str = Field(..., min_length=10, max_length=20)
    email: str = Field(..., min_length=5, max_length=255)
    primary_city_id: UUID
    business_address: str = Field(..., min_length=5, max_length=1000)
    service_areas: list[str] = Field(default_factory=list)
    operating_city_ids: list[UUID] = Field(default_factory=list)
    years_in_operation: Optional[int] = Field(None, ge=0, le=100)
    fleet_size_estimate: Optional[int] = Field(None, ge=1, le=5000)
    gst_number: Optional[str] = Field(None, max_length=40)
    pan_number: Optional[str] = Field(None, max_length=30)
    operational_notes: Optional[str] = Field(None, max_length=2000)

    @field_validator("mobile_number")
    @classmethod
    def _clean_mobile(cls, v: str) -> str:
        return clean_indian_mobile(v)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Enter a valid email address")
        return cleaned


class ProviderApplicationResubmit(BaseModel):
    application_code: str = Field(..., min_length=4, max_length=40)
    upload_token: str = Field(..., min_length=16, max_length=200)
    operational_notes: Optional[str] = Field(None, max_length=2000)
    business_address: Optional[str] = Field(None, min_length=5, max_length=1000)
    service_areas: Optional[list[str]] = None
    gst_number: Optional[str] = Field(None, max_length=40)
    pan_number: Optional[str] = Field(None, max_length=30)


class ProviderApplicationCreateResponse(BaseModel):
    id: UUID
    application_code: str
    status: str
    upload_token: str
    message: str
    created_at: datetime


class ProviderDocumentOut(BaseModel):
    id: UUID
    application_id: Optional[UUID] = None
    provider_id: Optional[UUID] = None
    document_type: str
    file_name: str
    mime_type: str
    file_size_bytes: int
    storage_backend: str
    status: str
    rejection_reason: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


class ProviderStatusHistoryOut(BaseModel):
    id: UUID
    previous_status: Optional[str] = None
    new_status: str
    reason: Optional[str] = None
    created_at: datetime


class ProviderApplicationPublicStatusOut(BaseModel):
    application_code: str
    business_name: str
    status: str
    info_request_message: Optional[str] = None
    rejection_reason: Optional[str] = None
    documents_count: int
    updated_at: datetime


class ProviderApplicationDetailOut(BaseModel):
    id: UUID
    application_code: str
    primary_city_id: UUID
    primary_city_name: Optional[str] = None
    business_name: str
    business_type: str
    owner_name: str
    mobile_number: str
    email: str
    business_address: str
    service_areas: list[str] = Field(default_factory=list)
    operating_city_ids: list[str] = Field(default_factory=list)
    years_in_operation: Optional[int] = None
    fleet_size_estimate: Optional[int] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    operational_notes: Optional[str] = None
    status: str
    review_notes: Optional[str] = None
    rejection_reason: Optional[str] = None
    info_request_message: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    provider_id: Optional[UUID] = None
    provider_status: Optional[str] = None
    documents: list[ProviderDocumentOut] = Field(default_factory=list)
    status_history: list[ProviderStatusHistoryOut] = Field(default_factory=list)


class AdminApplicationReviewRequest(BaseModel):
    action: Literal["under_review", "request_info", "approve", "reject", "suspend"]
    notes: Optional[str] = Field(None, max_length=2000)
    reason: Optional[str] = Field(None, max_length=2000)


class AdminProviderSuspendRequest(BaseModel):
    action: Literal["suspend", "reactivate"]
    reason: Optional[str] = Field(None, max_length=1000)


class ProviderActivationVerifyResponse(BaseModel):
    valid: bool
    business_name: str
    owner_name: str
    masked_email: str
    masked_mobile: str
    expires_at: datetime


class ProviderActivateCompleteRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_email: str = Field(..., min_length=5, max_length=255)
    confirm_mobile: str = Field(..., min_length=10, max_length=20)
    accept_terms: bool = True

    @field_validator("confirm_mobile")
    @classmethod
    def _clean_mobile(cls, v: str) -> str:
        return clean_indian_mobile(v)


class ProviderProfileOut(BaseModel):
    id: UUID
    user_id: UUID
    primary_city_id: UUID
    primary_city_name: Optional[str] = None
    business_name: str
    slug: str
    business_type: str
    owner_name: str
    contact_phone: str
    contact_email: str
    business_address: str
    description: Optional[str] = None
    logo_url: Optional[str] = None
    operating_hours: Optional[dict[str, Any]] = None
    service_areas: list[str] = Field(default_factory=list)
    service_cities: list[dict[str, Any]] = Field(default_factory=list)
    pickup_drop_policy: Optional[str] = None
    cancellation_policy: Optional[str] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    status: str
    is_verified: bool
    requires_reverification: bool
    suspension_reason: Optional[str] = None
    commission_rate_override_percent: Optional[float] = None
    approved_at: Optional[datetime] = None
    documents: list[ProviderDocumentOut] = Field(default_factory=list)


class ProviderProfileUpdateRequest(BaseModel):
    business_name: Optional[str] = Field(None, min_length=2, max_length=180)
    owner_name: Optional[str] = Field(None, min_length=2, max_length=160)
    contact_phone: Optional[str] = Field(None, min_length=10, max_length=20)
    business_address: Optional[str] = Field(None, min_length=5, max_length=1000)
    description: Optional[str] = Field(None, max_length=2000)
    operating_hours: Optional[dict[str, Any]] = None
    service_areas: Optional[list[str]] = None
    service_city_ids: Optional[list[UUID]] = None
    pickup_drop_policy: Optional[str] = Field(None, max_length=2000)
    cancellation_policy: Optional[str] = Field(None, max_length=2000)
    gst_number: Optional[str] = Field(None, max_length=40)
    pan_number: Optional[str] = Field(None, max_length=30)

    @field_validator("contact_phone")
    @classmethod
    def _clean_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return clean_indian_mobile(v)


# ─── Vehicle, Images, Pricing, Driver & Calendar ──────────────────────────────


class ExtraChargeItem(BaseModel):
    label: str = Field(..., min_length=1, max_length=100)
    amount_paise: int = Field(..., ge=0, le=50_000_000)
    charge_type: Literal["per_booking", "per_day"] = "per_booking"


class SeasonalPricingRule(BaseModel):
    label: str = Field(..., min_length=1, max_length=80)
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    daily_rate_paise: Optional[int] = Field(None, ge=0, le=100_000_000)
    multiplier: Optional[float] = Field(None, gt=0.1, le=10.0)


class RentalVehiclePricingIn(BaseModel):
    hourly_rate_paise: Optional[int] = Field(None, ge=100, le=10_000_000)
    daily_rate_paise: int = Field(..., ge=1000, le=100_000_000)
    weekly_rate_paise: Optional[int] = Field(None, ge=1000, le=500_000_000)
    weekend_rate_paise: Optional[int] = Field(None, ge=1000, le=100_000_000)
    weekend_days: list[int] = Field(default_factory=lambda: [5, 6])  # 0=Mon..6=Sun
    seasonal_rules: list[SeasonalPricingRule] = Field(default_factory=list)
    peak_date_rules: list[SeasonalPricingRule] = Field(default_factory=list)
    included_km_per_day: Optional[int] = Field(None, ge=0, le=5000)
    included_km_per_hour: Optional[int] = Field(None, ge=0, le=1000)
    extra_km_charge_paise: int = Field(0, ge=0, le=1_000_000)
    security_deposit_paise: int = Field(0, ge=0, le=50_000_000)
    tax_percent: float = Field(0.0, ge=0.0, le=50.0)
    extra_charges: list[ExtraChargeItem] = Field(default_factory=list)

    @field_validator("weekend_days")
    @classmethod
    def _validate_days(cls, v: list[int]) -> list[int]:
        return sorted({d for d in v if 0 <= d <= 6})


class RentalVehiclePricingOut(RentalVehiclePricingIn):
    id: UUID
    vehicle_id: UUID
    pricing_version: int
    updated_at: datetime


class RentalVehicleImageOut(BaseModel):
    id: UUID
    vehicle_id: UUID
    image_category: str
    file_name: str
    mime_type: str
    file_size_bytes: int
    width: Optional[int] = None
    height: Optional[int] = None
    sort_order: int
    is_cover: bool
    is_hidden_by_admin: bool
    moderation_note: Optional[str] = None
    url: str
    thumb_url: str
    created_at: datetime


class RentalImageReorderRequest(BaseModel):
    image_ids: list[UUID] = Field(..., min_length=1)


class RentalImageUpdateRequest(BaseModel):
    image_category: Optional[Literal["cover", "exterior", "interior", "dashboard", "other"]] = None
    is_cover: Optional[bool] = None


class RentalVehicleCreateRequest(BaseModel):
    city_id: Optional[UUID] = None
    title: str = Field(..., min_length=3, max_length=180)
    manufacturer: str = Field(..., min_length=2, max_length=100)
    model: str = Field(..., min_length=1, max_length=100)
    variant: Optional[str] = Field(None, max_length=100)
    model_year: Optional[int] = Field(None, ge=1995, le=2035)
    vehicle_category: Literal["hatchback", "sedan", "compact_suv", "suv", "mpv", "luxury", "ev"] = "hatchback"
    color: Optional[str] = Field(None, max_length=50)
    registration_number: Optional[str] = Field(None, max_length=30)
    seating_capacity: int = Field(5, ge=2, le=15)
    luggage_capacity: Optional[str] = Field(None, max_length=80)
    transmission: Literal["manual", "automatic"] = "manual"
    fuel_type: Literal["petrol", "diesel", "cng", "electric", "hybrid"] = "petrol"
    has_ac: bool = True
    mileage_info: Optional[str] = Field(None, max_length=80)
    description: Optional[str] = Field(None, max_length=3000)

    supports_self_drive: bool = True
    supports_with_driver: bool = False
    driver_available: bool = False
    driver_charge_paise: int = Field(0, ge=0, le=5_000_000)
    driver_charge_type: Literal["per_day", "per_booking", "per_hour"] = "per_day"
    driver_availability_hours: Optional[str] = Field(None, max_length=120)
    driver_terms: Optional[str] = Field(None, max_length=1500)

    pickup_location_address: str = Field(..., min_length=3, max_length=1000)
    pickup_latitude: Optional[float] = Field(None, ge=-90, le=90)
    pickup_longitude: Optional[float] = Field(None, ge=-180, le=180)
    pickup_drop_instructions: Optional[str] = Field(None, max_length=1500)
    cancellation_policy: Optional[str] = Field(None, max_length=1500)
    rental_terms: Optional[str] = Field(None, max_length=2000)
    is_available_toggle: bool = True
    publish: bool = False

    pricing: RentalVehiclePricingIn


class RentalVehicleUpdateRequest(BaseModel):
    city_id: Optional[UUID] = None
    title: Optional[str] = Field(None, min_length=3, max_length=180)
    manufacturer: Optional[str] = Field(None, min_length=2, max_length=100)
    model: Optional[str] = Field(None, min_length=1, max_length=100)
    variant: Optional[str] = Field(None, max_length=100)
    model_year: Optional[int] = Field(None, ge=1995, le=2035)
    vehicle_category: Optional[Literal["hatchback", "sedan", "compact_suv", "suv", "mpv", "luxury", "ev"]] = None
    color: Optional[str] = Field(None, max_length=50)
    registration_number: Optional[str] = Field(None, max_length=30)
    seating_capacity: Optional[int] = Field(None, ge=2, le=15)
    luggage_capacity: Optional[str] = Field(None, max_length=80)
    transmission: Optional[Literal["manual", "automatic"]] = None
    fuel_type: Optional[Literal["petrol", "diesel", "cng", "electric", "hybrid"]] = None
    has_ac: Optional[bool] = None
    mileage_info: Optional[str] = Field(None, max_length=80)
    description: Optional[str] = Field(None, max_length=3000)

    supports_self_drive: Optional[bool] = None
    supports_with_driver: Optional[bool] = None
    driver_available: Optional[bool] = None
    driver_charge_paise: Optional[int] = Field(None, ge=0, le=5_000_000)
    driver_charge_type: Optional[Literal["per_day", "per_booking", "per_hour"]] = None
    driver_availability_hours: Optional[str] = Field(None, max_length=120)
    driver_terms: Optional[str] = Field(None, max_length=1500)

    pickup_location_address: Optional[str] = Field(None, min_length=3, max_length=1000)
    pickup_latitude: Optional[float] = Field(None, ge=-90, le=90)
    pickup_longitude: Optional[float] = Field(None, ge=-180, le=180)
    pickup_drop_instructions: Optional[str] = Field(None, max_length=1500)
    cancellation_policy: Optional[str] = Field(None, max_length=1500)
    rental_terms: Optional[str] = Field(None, max_length=2000)
    is_available_toggle: Optional[bool] = None

    pricing: Optional[RentalVehiclePricingIn] = None


class RentalVehicleStatusUpdateRequest(BaseModel):
    status: Optional[Literal["draft", "published", "paused"]] = None
    is_available_toggle: Optional[bool] = None


class RentalAvailabilityBlockCreate(BaseModel):
    start_at: datetime
    end_at: datetime
    block_type: Literal["manual_block", "maintenance"] = "manual_block"
    reason: Optional[str] = Field(None, max_length=500)


class RentalAvailabilityBlockOut(BaseModel):
    id: UUID
    vehicle_id: UUID
    start_at: datetime
    end_at: datetime
    block_type: str
    reason: Optional[str] = None
    created_at: datetime


class RentalPublicProviderSummary(BaseModel):
    id: UUID
    business_name: str
    slug: str
    business_type: str
    primary_city_name: Optional[str] = None
    is_verified: bool
    operating_hours: Optional[dict[str, Any]] = None
    pickup_drop_policy: Optional[str] = None
    cancellation_policy: Optional[str] = None
    logo_url: Optional[str] = None


class RentalVehicleOut(BaseModel):
    id: UUID
    provider_id: UUID
    city_id: UUID
    city_name: Optional[str] = None
    title: str
    manufacturer: str
    model: str
    variant: Optional[str] = None
    model_year: Optional[int] = None
    vehicle_category: str
    color: Optional[str] = None
    registration_masked: Optional[str] = None
    registration_number: Optional[str] = None  # Populated ONLY for owner provider & admins
    seating_capacity: int
    luggage_capacity: Optional[str] = None
    transmission: str
    fuel_type: str
    has_ac: bool
    mileage_info: Optional[str] = None
    description: Optional[str] = None

    supports_self_drive: bool
    supports_with_driver: bool
    driver_available: bool
    driver_charge_paise: int
    driver_charge_type: str
    driver_availability_hours: Optional[str] = None
    driver_terms: Optional[str] = None

    pickup_location_address: str
    pickup_latitude: Optional[float] = None
    pickup_longitude: Optional[float] = None
    pickup_drop_instructions: Optional[str] = None
    cancellation_policy: Optional[str] = None
    rental_terms: Optional[str] = None

    status: str
    moderation_status: str
    moderation_note: Optional[str] = None
    is_available_toggle: bool
    is_currently_available: bool = True
    availability_note: Optional[str] = None

    cover_image_url: Optional[str] = None
    cover_thumb_url: Optional[str] = None
    images: list[RentalVehicleImageOut] = Field(default_factory=list)
    pricing: Optional[RentalVehiclePricingOut] = None
    provider: Optional[RentalPublicProviderSummary] = None
    created_at: datetime
    updated_at: datetime


class PaginatedRentalVehiclesResponse(BaseModel):
    items: list[RentalVehicleOut]
    total: int
    page: int
    page_size: int
    total_pages: int


# ─── Quote, Booking & Lifecycle ───────────────────────────────────────────────


class RentalQuoteRequest(BaseModel):
    start_at: datetime
    end_at: datetime
    with_driver: bool = False


class RentalQuoteBreakdownOut(BaseModel):
    vehicle_id: UUID
    start_at: datetime
    end_at: datetime
    duration_hours: float
    billable_days: int
    pricing_unit_applied: str
    rental_mode: str
    with_driver: bool
    is_available: bool
    availability_reason: Optional[str] = None

    base_rental_paise: int
    weekend_peak_adjustment_paise: int
    driver_charge_paise: int
    extra_charges_paise: int
    extra_charges_items: list[dict[str, Any]] = Field(default_factory=list)
    tax_paise: int
    platform_fee_paise: int
    discount_paise: int
    total_rental_paise: int
    security_deposit_paise: int
    total_payable_paise: int
    platform_commission_paise: int
    provider_net_paise: int
    pricing_version: int


class RentalBookingCreateRequest(BaseModel):
    vehicle_id: UUID
    start_at: datetime
    end_at: datetime
    with_driver: bool = False
    pickup_type: Literal["provider_hub", "delivery"] = "provider_hub"
    pickup_address: Optional[str] = Field(None, max_length=1000)
    dropoff_address: Optional[str] = Field(None, max_length=1000)
    customer_name: Optional[str] = Field(None, max_length=160)
    customer_phone: Optional[str] = Field(None, min_length=10, max_length=20)
    customer_email: Optional[str] = Field(None, max_length=255)
    special_requests: Optional[str] = Field(None, max_length=1500)
    payment_method: Literal["pay_at_pickup_cash", "provider_direct_upi"] = "pay_at_pickup_cash"
    idempotency_key: Optional[str] = Field(None, max_length=120)

    @field_validator("customer_phone")
    @classmethod
    def _clean_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return clean_indian_mobile(v)


class RentalBookingActionRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=1000)


class RentalBookingPaymentUpdateRequest(BaseModel):
    record_type: Literal["rental_charge", "security_deposit", "deposit_refund", "rental_refund"]
    payment_method: Literal["cash", "provider_direct_upi", "bank_transfer"] = "cash"
    amount_paise: int = Field(..., ge=0, le=100_000_000)
    status: Literal["pending", "verified_paid", "refunded", "failed"] = "verified_paid"
    external_reference: Optional[str] = Field(None, max_length=255)
    notes: Optional[str] = Field(None, max_length=1000)


class RentalPaymentRecordOut(BaseModel):
    id: UUID
    booking_id: UUID
    record_type: str
    payment_method: str
    amount_paise: int
    status: str
    external_reference: Optional[str] = None
    verified_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: datetime


class RentalBookingStatusHistoryOut(BaseModel):
    id: UUID
    previous_status: Optional[str] = None
    new_status: str
    actor_role: str
    reason: Optional[str] = None
    created_at: datetime


class RentalBookingOut(BaseModel):
    id: UUID
    booking_code: str
    customer_user_id: UUID
    provider_id: UUID
    vehicle_id: UUID
    city_id: UUID
    city_name: Optional[str] = None

    start_at: datetime
    end_at: datetime
    rental_mode: str
    with_driver: bool
    pricing_unit_applied: str
    pickup_type: str
    pickup_address: Optional[str] = None
    dropoff_address: Optional[str] = None

    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    special_requests: Optional[str] = None

    status: str
    payment_method: str
    payment_status: str

    base_rental_paise: int
    weekend_peak_adjustment_paise: int
    driver_charge_paise: int
    extra_charges_paise: int
    tax_paise: int
    platform_fee_paise: int
    discount_paise: int
    security_deposit_paise: int
    total_rental_paise: int
    total_payable_paise: int
    platform_commission_paise: int
    provider_net_paise: int

    pricing_snapshot: dict[str, Any]
    policy_snapshot: Optional[dict[str, Any]] = None
    rejection_reason: Optional[str] = None
    cancellation_reason: Optional[str] = None
    cancelled_by: Optional[str] = None
    cancelled_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None
    pickup_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    provider_driver_disabled_conflict: bool = False

    provider_summary: Optional[dict[str, Any]] = None
    vehicle_summary: Optional[dict[str, Any]] = None
    status_history: list[RentalBookingStatusHistoryOut] = Field(default_factory=list)
    payment_records: list[RentalPaymentRecordOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ─── Disputes & Admin Governance ──────────────────────────────────────────────


class RentalDisputeCreateRequest(BaseModel):
    booking_id: UUID
    category: Literal[
        "pricing_dispute",
        "vehicle_condition",
        "driver_issue",
        "deposit_refund",
        "cancellation_dispute",
        "other",
    ] = "other"
    subject: str = Field(..., min_length=4, max_length=200)
    description: str = Field(..., min_length=10, max_length=3000)


class RentalDisputeResolveRequest(BaseModel):
    status: Literal["under_review", "resolved", "closed"]
    resolution_notes: str = Field(..., min_length=3, max_length=2000)


class RentalDisputeOut(BaseModel):
    id: UUID
    dispute_code: str
    booking_id: UUID
    provider_id: UUID
    raised_by_user_id: UUID
    raised_by_role: str
    category: str
    subject: str
    description: str
    status: str
    resolution_notes: Optional[str] = None
    resolved_at: Optional[datetime] = None
    created_at: datetime


class AdminVehicleModerationRequest(BaseModel):
    action: Literal["approve", "reject", "flag", "suspend", "unsuspend"]
    note: Optional[str] = Field(None, max_length=1000)


class AdminImageModerationRequest(BaseModel):
    is_hidden: bool
    note: Optional[str] = Field(None, max_length=500)


class RentalMarketplaceSettingsOut(BaseModel):
    is_marketplace_enabled: bool
    default_commission_percent: float
    require_vehicle_moderation: bool
    max_images_per_vehicle: int
    max_image_size_mb: int
    allowed_categories: list[str]
    default_cancellation_policy: str
    activation_link_ttl_hours: int
    min_rental_hours: int
    max_rental_days: int
    updated_at: Optional[datetime] = None


class RentalMarketplaceSettingsUpdate(BaseModel):
    is_marketplace_enabled: Optional[bool] = None
    default_commission_percent: Optional[float] = Field(None, ge=0.0, le=50.0)
    require_vehicle_moderation: Optional[bool] = None
    max_images_per_vehicle: Optional[int] = Field(None, ge=1, le=30)
    max_image_size_mb: Optional[int] = Field(None, ge=1, le=20)
    allowed_categories: Optional[list[str]] = None
    default_cancellation_policy: Optional[str] = Field(None, min_length=10, max_length=2000)
    activation_link_ttl_hours: Optional[int] = Field(None, ge=1, le=336)
    min_rental_hours: Optional[int] = Field(None, ge=1, le=72)
    max_rental_days: Optional[int] = Field(None, ge=1, le=365)
