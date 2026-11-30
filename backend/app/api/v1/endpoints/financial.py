"""Financial ledger, summary, cash collections, commissions, captain dues, and settlements endpoints."""

from datetime import datetime, timezone
import math
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import (
    get_accessible_city_ids,
    require_admin,
    require_permission,
    verify_city_access,
    verify_city_read_access,
)
from app.models.audit import AdminActionType
from app.models.captain import Captain
from app.models.city import City
from app.models.financial import (
    CashCollection,
    CommissionConfiguration,
    DispatchSubmissionStatus,
    FinancialLedger,
    LedgerEntityType,
    LedgerTransactionType,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Settlement,
    SettlementStatus,
)
from app.models.ride import Ride, RideRequest
from app.models.user import User, UserProfile
from app.schemas.weekly_dispatch import (
    AdminWeeklyDispatchListResponse,
    DispatchQRConfigResponse,
    WeeklyDispatchApproveRequest,
    WeeklyDispatchItemResponse,
    WeeklyDispatchRejectRequest,
)
from app.services.audit_service import record_admin_action
from app.services.notification_service import create_and_push_notification
from app.services.ride_engine_service import _append_ledger_entry
from app.services.site_settings_service import get_or_create_platform_settings
from app.services.weekly_dispatch_service import (
    approve_weekly_dispatch,
    build_qr_config_response,
    list_admin_weekly_dispatches,
    reject_weekly_dispatch,
    update_dispatch_qr_config,
)
from app.websockets.manager import ws_manager

router = APIRouter()


class SettlementCreate(BaseModel):
    captain_id: UUID
    period_start: datetime
    period_end: datetime
    total_rides: int
    total_fare_paise: int
    total_commission_paise: int
    total_adjustments_paise: int = 0
    net_payable_paise: int
    notes: Optional[str] = None


class SettlementGenerateRequest(BaseModel):
    captain_id: UUID
    adjustments_paise: int = 0
    notes: Optional[str] = None


class SettlementMarkPaidRequest(BaseModel):
    payment_method: PaymentMethod = PaymentMethod.bank_transfer
    reference_number: Optional[str] = None


class CommissionCreateRequest(BaseModel):
    city_id: Optional[UUID] = None
    commission_rate_percent: float = Field(..., ge=0, le=100)
    minimum_commission_paise: int = Field(0, ge=0)
    effective_from: datetime
    effective_until: Optional[datetime] = None


class CommissionUpdateRequest(BaseModel):
    commission_rate_percent: Optional[float] = Field(None, ge=0, le=100)
    minimum_commission_paise: Optional[int] = Field(None, ge=0)
    is_active: Optional[bool] = None
    effective_until: Optional[datetime] = None


@router.get("/summary")
async def get_financial_summary(
    city_id: Optional[UUID] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate platform/city gross fare, commission, captain payout, dues, and settlements."""
    accessible = await get_accessible_city_ids(current_user.id, db)
    if city_id is not None:
        await verify_city_read_access(current_user.id, city_id, db)
        scoped_cities: Optional[set[UUID]] = {city_id}
    else:
        scoped_cities = accessible

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    cc_filters = []
    cap_filters = []
    if scoped_cities is not None:
        if not scoped_cities:
            return {
                "total_gross_fare_paise": 0,
                "total_commission_paise": 0,
                "total_captain_payout_paise": 0,
                "outstanding_captain_dues_paise": 0,
                "settled_total_paise": 0,
                "pending_settlements_count": 0,
                "collections_count": 0,
                "today_gross_fare_paise": 0,
                "today_commission_paise": 0,
            }
        cc_filters.append(RideRequest.city_id.in_(scoped_cities))
        cap_filters.append(Captain.city_id.in_(scoped_cities))

    totals = (
        await db.execute(
            select(
                func.coalesce(func.sum(CashCollection.total_fare_paise), 0),
                func.coalesce(func.sum(CashCollection.commission_paise), 0),
                func.coalesce(func.sum(CashCollection.captain_earning_paise), 0),
                func.count(CashCollection.id),
            )
            .join(Ride, Ride.id == CashCollection.ride_id)
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(*cc_filters)
        )
    ).one()

    today_totals = (
        await db.execute(
            select(
                func.coalesce(func.sum(CashCollection.total_fare_paise), 0),
                func.coalesce(func.sum(CashCollection.commission_paise), 0),
            )
            .join(Ride, Ride.id == CashCollection.ride_id)
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(*cc_filters, CashCollection.collected_at >= today_start)
        )
    ).one()

    outstanding_dues = (
        await db.execute(
            select(func.coalesce(func.sum(Captain.outstanding_dues_paise), 0)).where(*cap_filters)
        )
    ).scalar() or 0

    settled_total = (
        await db.execute(
            select(func.coalesce(func.sum(Settlement.net_payable_paise), 0))
            .join(Captain, Captain.id == Settlement.captain_id)
            .where(*cap_filters, Settlement.status == SettlementStatus.paid)
        )
    ).scalar() or 0

    pending_settlements_count = (
        await db.execute(
            select(func.count(Settlement.id))
            .join(Captain, Captain.id == Settlement.captain_id)
            .where(*cap_filters, Settlement.status == SettlementStatus.pending)
        )
    ).scalar() or 0

    return {
        "total_gross_fare_paise": int(totals[0]),
        "total_commission_paise": int(totals[1]),
        "total_captain_payout_paise": int(totals[2]),
        "outstanding_captain_dues_paise": int(outstanding_dues),
        "settled_total_paise": int(settled_total),
        "pending_settlements_count": int(pending_settlements_count),
        "collections_count": int(totals[3]),
        "today_gross_fare_paise": int(today_totals[0]),
        "today_commission_paise": int(today_totals[1]),
    }


@router.get("/ledger")
async def get_ledger(
    entity_id: Optional[UUID] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get financial ledger entries (legacy list endpoint)."""
    stmt = select(FinancialLedger).order_by(FinancialLedger.created_at.desc())
    if entity_id:
        stmt = stmt.where(FinancialLedger.entity_id == entity_id)
    stmt = stmt.offset(skip).limit(limit)
    entries = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(e.id),
            "entity_type": e.entity_type.value if hasattr(e.entity_type, "value") else str(e.entity_type),
            "entity_id": str(e.entity_id),
            "transaction_type": e.transaction_type.value if hasattr(e.transaction_type, "value") else str(e.transaction_type),
            "ride_id": str(e.ride_id) if e.ride_id else None,
            "amount_paise": e.amount_paise,
            "balance_after_paise": e.balance_after_paise,
            "description": e.description,
            "created_at": e.created_at.isoformat(),
        }
        for e in entries
    ]


@router.get("/ledger/entries")
async def get_ledger_entries_paginated(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    entity_type: Optional[LedgerEntityType] = Query(None),
    transaction_type: Optional[LedgerTransactionType] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Paginated financial ledger entries with entity_type and transaction_type filters."""
    filters = []
    if entity_type is not None:
        filters.append(FinancialLedger.entity_type == entity_type)
    if transaction_type is not None:
        filters.append(FinancialLedger.transaction_type == transaction_type)

    total = (await db.execute(select(func.count(FinancialLedger.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(FinancialLedger)
            .where(*filters)
            .order_by(FinancialLedger.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).scalars().all()

    return {
        "items": [
            {
                "id": str(e.id),
                "entity_type": e.entity_type.value if hasattr(e.entity_type, "value") else str(e.entity_type),
                "entity_id": str(e.entity_id),
                "transaction_type": e.transaction_type.value if hasattr(e.transaction_type, "value") else str(e.transaction_type),
                "ride_id": str(e.ride_id) if e.ride_id else None,
                "amount_paise": e.amount_paise,
                "balance_after_paise": e.balance_after_paise,
                "description": e.description,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ],
        "total": int(total),
        "page": page,
        "size": size,
        "pages": max(1, math.ceil(total / size)) if total > 0 else 1,
    }


@router.get("/cash-collections")
async def list_cash_collections(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Paginated cash collection records with captain name."""
    total = (await db.execute(select(func.count(CashCollection.id)))).scalar() or 0
    rows = (
        await db.execute(
            select(CashCollection, UserProfile.full_name)
            .join(Captain, Captain.id == CashCollection.captain_id)
            .outerjoin(UserProfile, UserProfile.user_id == Captain.user_id)
            .order_by(CashCollection.collected_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()

    return {
        "items": [
            {
                "id": str(cc.id),
                "ride_id": str(cc.ride_id),
                "captain_id": str(cc.captain_id),
                "captain_name": cap_name or "Reisen Captain",
                "passenger_id": str(cc.passenger_id),
                "total_fare_paise": cc.total_fare_paise,
                "commission_paise": cc.commission_paise,
                "captain_earning_paise": cc.captain_earning_paise,
                "collected_at": cc.collected_at.isoformat(),
                "confirmed_at": cc.confirmed_at.isoformat() if cc.confirmed_at else None,
            }
            for cc, cap_name in rows
        ],
        "total": int(total),
        "page": page,
        "size": size,
        "pages": max(1, math.ceil(total / size)) if total > 0 else 1,
    }


@router.get("/commissions")
async def list_commissions(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all commission configurations with city names."""
    rows = (
        await db.execute(
            select(CommissionConfiguration, City.name)
            .outerjoin(City, City.id == CommissionConfiguration.city_id)
            .order_by(CommissionConfiguration.created_at.desc())
        )
    ).all()
    return [
        {
            "id": str(c.id),
            "city_id": str(c.city_id) if c.city_id else None,
            "city_name": city_name or "Platform Default",
            "commission_rate_percent": float(c.commission_rate_percent),
            "minimum_commission_paise": c.minimum_commission_paise,
            "is_active": c.is_active,
            "effective_from": c.effective_from.isoformat(),
            "effective_until": c.effective_until.isoformat() if c.effective_until else None,
            "created_at": c.created_at.isoformat(),
        }
        for c, city_name in rows
    ]


@router.post("/commissions", status_code=status.HTTP_201_CREATED)
async def create_commission(
    payload: CommissionCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("commission.update")),
    db: AsyncSession = Depends(get_db),
):
    """Create a versioned CommissionConfiguration, deactivating previous active config for the same scope."""
    if payload.city_id is not None:
        await verify_city_access(current_user.id, payload.city_id, "commission.update", db)
        prior_stmt = select(CommissionConfiguration).where(
            CommissionConfiguration.city_id == payload.city_id,
            CommissionConfiguration.is_active.is_(True),
        )
    else:
        prior_stmt = select(CommissionConfiguration).where(
            CommissionConfiguration.city_id.is_(None),
            CommissionConfiguration.is_active.is_(True),
        )

    now_utc = datetime.now(timezone.utc)
    for prev in (await db.execute(prior_stmt)).scalars().all():
        prev.is_active = False
        prev.effective_until = now_utc

    cfg = CommissionConfiguration(
        city_id=payload.city_id,
        commission_rate_percent=payload.commission_rate_percent,
        minimum_commission_paise=payload.minimum_commission_paise,
        is_active=True,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        created_by=current_user.id,
    )
    db.add(cfg)
    await db.flush()
    await db.refresh(cfg)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.commission_update,
        description=f"Created commission config ({payload.commission_rate_percent}%)",
        affected_entity_type="commission_configuration",
        affected_entity_id=cfg.id,
        city_id=payload.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()

    city_name = None
    if cfg.city_id:
        city_name = (await db.execute(select(City.name).where(City.id == cfg.city_id))).scalar_one_or_none()
    return {
        "id": str(cfg.id),
        "city_id": str(cfg.city_id) if cfg.city_id else None,
        "city_name": city_name or "Platform Default",
        "commission_rate_percent": float(cfg.commission_rate_percent),
        "minimum_commission_paise": cfg.minimum_commission_paise,
        "is_active": cfg.is_active,
        "effective_from": cfg.effective_from.isoformat(),
        "effective_until": cfg.effective_until.isoformat() if cfg.effective_until else None,
        "created_at": cfg.created_at.isoformat(),
    }


@router.put("/commissions/{config_id}")
async def update_commission(
    config_id: UUID,
    payload: CommissionUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permission("commission.update")),
    db: AsyncSession = Depends(get_db),
):
    """Update a CommissionConfiguration."""
    cfg = (
        await db.execute(select(CommissionConfiguration).where(CommissionConfiguration.id == config_id))
    ).scalar_one_or_none()
    if not cfg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commission configuration not found")
    if cfg.city_id is not None:
        await verify_city_access(current_user.id, cfg.city_id, "commission.update", db)

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(cfg, k, v)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.commission_update,
        description=f"Updated commission config {cfg.id}",
        affected_entity_type="commission_configuration",
        affected_entity_id=cfg.id,
        city_id=cfg.city_id,
        metadata=updates,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(cfg)

    city_name = None
    if cfg.city_id:
        city_name = (await db.execute(select(City.name).where(City.id == cfg.city_id))).scalar_one_or_none()
    return {
        "id": str(cfg.id),
        "city_id": str(cfg.city_id) if cfg.city_id else None,
        "city_name": city_name or "Platform Default",
        "commission_rate_percent": float(cfg.commission_rate_percent),
        "minimum_commission_paise": cfg.minimum_commission_paise,
        "is_active": cfg.is_active,
        "effective_from": cfg.effective_from.isoformat(),
        "effective_until": cfg.effective_until.isoformat() if cfg.effective_until else None,
        "created_at": cfg.created_at.isoformat(),
    }


@router.get("/captain-dues")
async def list_captain_dues(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List captains with earnings and outstanding commission dues."""
    accessible = await get_accessible_city_ids(current_user.id, db)
    stmt = (
        select(Captain, User.mobile_number, UserProfile.full_name, City.name)
        .join(User, User.id == Captain.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .outerjoin(City, City.id == Captain.city_id)
        .order_by(Captain.outstanding_dues_paise.desc())
    )
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(Captain.city_id.in_(accessible))

    rows = (await db.execute(stmt)).all()
    return [
        {
            "captain_id": str(cap.id),
            "full_name": full_name or "Reisen Captain",
            "mobile_number": mobile,
            "city_name": city_name,
            "total_rides": cap.total_rides,
            "total_earnings_paise": cap.total_earnings_paise,
            "outstanding_dues_paise": cap.outstanding_dues_paise,
        }
        for cap, mobile, full_name, city_name in rows
    ]


@router.get("/settlements")
async def list_settlements(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status_filter: Optional[SettlementStatus] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Paginated captain settlement records."""
    filters = []
    if status_filter is not None:
        filters.append(Settlement.status == status_filter)

    total = (await db.execute(select(func.count(Settlement.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(Settlement, UserProfile.full_name, User.mobile_number)
            .join(Captain, Captain.id == Settlement.captain_id)
            .join(User, User.id == Captain.user_id)
            .outerjoin(UserProfile, UserProfile.user_id == User.id)
            .where(*filters)
            .order_by(Settlement.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()

    return {
        "items": [
            {
                "id": str(s.id),
                "captain_id": str(s.captain_id),
                "captain_name": cap_name or "Reisen Captain",
                "captain_mobile": cap_mobile,
                "period_start": s.period_start.isoformat(),
                "period_end": s.period_end.isoformat(),
                "total_rides": s.total_rides,
                "total_fare_paise": s.total_fare_paise,
                "total_commission_paise": s.total_commission_paise,
                "total_adjustments_paise": s.total_adjustments_paise,
                "net_payable_paise": s.net_payable_paise,
                "status": s.status.value if hasattr(s.status, "value") else str(s.status),
                "settled_at": s.settled_at.isoformat() if s.settled_at else None,
                "created_at": s.created_at.isoformat(),
                "notes": s.notes,
            }
            for s, cap_name, cap_mobile in rows
        ],
        "total": int(total),
        "page": page,
        "size": size,
        "pages": max(1, math.ceil(total / size)) if total > 0 else 1,
    }


@router.get("/captains/{captain_id}/balance")
async def get_captain_balance(
    captain_id: UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get captain current balance and dues summary."""
    captain = (await db.execute(select(Captain).where(Captain.id == captain_id))).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")

    latest = (
        await db.execute(
            select(FinancialLedger)
            .where(
                FinancialLedger.entity_type == LedgerEntityType.captain,
                FinancialLedger.entity_id == captain_id,
            )
            .order_by(FinancialLedger.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return {
        "captain_id": str(captain.id),
        "ledger_balance_paise": latest.balance_after_paise if latest else 0,
        "total_earnings_paise": captain.total_earnings_paise,
        "outstanding_dues_paise": captain.outstanding_dues_paise,
    }


@router.post("/settlements", status_code=status.HTTP_201_CREATED)
async def create_settlement(
    payload: SettlementCreate,
    current_user: User = Depends(require_permission("settlement.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Create a manual captain settlement record."""
    if not (await db.execute(select(Captain).where(Captain.id == payload.captain_id))).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")

    settlement = Settlement(
        captain_id=payload.captain_id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        total_rides=payload.total_rides,
        total_fare_paise=payload.total_fare_paise,
        total_commission_paise=payload.total_commission_paise,
        total_adjustments_paise=payload.total_adjustments_paise,
        net_payable_paise=payload.net_payable_paise,
        status=SettlementStatus.pending,
        settled_by=current_user.id,
        notes=payload.notes,
    )
    db.add(settlement)
    await db.flush()
    return {
        "id": str(settlement.id),
        "captain_id": str(settlement.captain_id),
        "net_payable_paise": settlement.net_payable_paise,
        "status": settlement.status.value if hasattr(settlement.status, "value") else str(settlement.status),
    }


@router.post("/settlements/generate", status_code=status.HTTP_201_CREATED)
async def generate_settlement(
    payload: SettlementGenerateRequest,
    request: Request,
    current_user: User = Depends(require_permission("settlement.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate captain collections and outstanding dues into a pending Settlement."""
    captain = (
        await db.execute(select(Captain).where(Captain.id == payload.captain_id))
    ).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")

    last_paid = (
        await db.execute(
            select(Settlement)
            .where(
                Settlement.captain_id == captain.id,
                Settlement.status == SettlementStatus.paid,
            )
            .order_by(Settlement.period_end.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    cc_stmt = select(CashCollection).where(CashCollection.captain_id == captain.id)
    if last_paid:
        cc_stmt = cc_stmt.where(CashCollection.collected_at > last_paid.period_end)
    collections = (await db.execute(cc_stmt.order_by(CashCollection.collected_at.asc()))).scalars().all()

    now_utc = datetime.now(timezone.utc)
    period_start = collections[0].collected_at if collections else (last_paid.period_end if last_paid else captain.created_at)
    period_end = collections[-1].collected_at if collections else now_utc
    total_rides = len(collections)
    total_fare = sum(c.total_fare_paise for c in collections)
    total_commission = sum(c.commission_paise for c in collections)

    base_dues = captain.outstanding_dues_paise if captain.outstanding_dues_paise > 0 else total_commission
    net_payable = max(0, base_dues + payload.adjustments_paise)

    settlement = Settlement(
        captain_id=captain.id,
        period_start=period_start,
        period_end=period_end,
        total_rides=total_rides,
        total_fare_paise=total_fare,
        total_commission_paise=total_commission,
        total_adjustments_paise=payload.adjustments_paise,
        net_payable_paise=net_payable,
        status=SettlementStatus.pending,
        notes=payload.notes,
    )
    db.add(settlement)
    await db.flush()
    await db.refresh(settlement)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.settlement_manage,
        description=f"Generated settlement {settlement.id} for captain {captain.id} (net={net_payable}p)",
        affected_entity_type="settlement",
        affected_entity_id=settlement.id,
        city_id=captain.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()

    return {
        "id": str(settlement.id),
        "captain_id": str(settlement.captain_id),
        "period_start": settlement.period_start.isoformat(),
        "period_end": settlement.period_end.isoformat(),
        "total_rides": settlement.total_rides,
        "total_fare_paise": settlement.total_fare_paise,
        "total_commission_paise": settlement.total_commission_paise,
        "total_adjustments_paise": settlement.total_adjustments_paise,
        "net_payable_paise": settlement.net_payable_paise,
        "status": settlement.status.value,
        "notes": settlement.notes,
        "created_at": settlement.created_at.isoformat(),
    }


@router.post("/settlements/{settlement_id}/mark-paid")
async def mark_settlement_paid(
    settlement_id: UUID,
    request: Request,
    payload: Optional[SettlementMarkPaidRequest] = Body(default=None),
    current_user: User = Depends(require_permission("settlement.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Mark a settlement paid, create Payment + FinancialLedger entry, clear dues, and notify captain."""
    settlement = (
        await db.execute(select(Settlement).where(Settlement.id == settlement_id))
    ).scalar_one_or_none()
    if not settlement:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Settlement not found")
    if settlement.status == SettlementStatus.paid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Settlement is already paid")

    captain = (
        await db.execute(select(Captain).where(Captain.id == settlement.captain_id))
    ).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")

    now_utc = datetime.now(timezone.utc)
    pmethod = payload.payment_method if payload else PaymentMethod.bank_transfer
    ref_num = payload.reference_number if payload else None

    settlement.status = SettlementStatus.paid
    settlement.settled_by = current_user.id
    settlement.settled_at = now_utc

    payment = Payment(
        settlement_id=settlement.id,
        amount_paise=settlement.net_payable_paise,
        payment_method=pmethod,
        reference_number=ref_num,
        status=PaymentStatus.completed,
        created_by=current_user.id,
    )
    db.add(payment)

    await _append_ledger_entry(
        db,
        entity_type=LedgerEntityType.captain,
        entity_id=captain.id,
        transaction_type=LedgerTransactionType.settlement,
        ride_id=None,
        amount_paise=settlement.net_payable_paise,
        description=f"Settlement {settlement.id} marked paid ({pmethod.value})",
    )

    captain.outstanding_dues_paise = max(
        0, captain.outstanding_dues_paise - settlement.net_payable_paise
    )

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.settlement_manage,
        description=f"Marked settlement {settlement.id} paid ({settlement.net_payable_paise}p)",
        affected_entity_type="settlement",
        affected_entity_id=settlement.id,
        city_id=captain.city_id,
        metadata={"payment_method": pmethod.value, "reference_number": ref_num},
        ip_address=request.client.host if request.client else None,
    )

    await create_and_push_notification(
        db,
        user_id=captain.user_id,
        subject="Settlement Completed",
        body=f"Your commission settlement of ₹{settlement.net_payable_paise / 100:.2f} has been recorded as paid.",
        metadata={"settlement_id": str(settlement.id)},
    )
    await db.flush()

    return {
        "id": str(settlement.id),
        "status": settlement.status.value,
        "net_payable_paise": settlement.net_payable_paise,
        "settled_at": settlement.settled_at.isoformat() if settlement.settled_at else None,
        "captain_outstanding_dues_paise": captain.outstanding_dues_paise,
    }


# ─── Admin QR Setup & Weekly Captain Commission Dispatch Verification ─────────


@router.get("/dispatch-qr", response_model=DispatchQRConfigResponse)
async def get_dispatch_qr_config(
    _current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get configured Admin UPI QR code & payment details for captain weekly commission dispatches."""
    row = await get_or_create_platform_settings(db)
    return build_qr_config_response(row)


@router.put("/dispatch-qr", response_model=DispatchQRConfigResponse)
async def upsert_dispatch_qr_config(
    request: Request,
    upi_id: Optional[str] = Form(default=None),
    payee_name: Optional[str] = Form(default=None),
    payment_note: Optional[str] = Form(default=None),
    clear_qr_image: bool = Form(default=False),
    qr_file: Optional[UploadFile] = File(default=None),
    current_user: User = Depends(require_permission("settlement.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Upload or update Admin UPI QR image (PNG/JPG/WEBP) and payment details."""
    qr_bytes: Optional[bytes] = None
    if qr_file is not None and qr_file.filename:
        qr_bytes = await qr_file.read()

    cfg = await update_dispatch_qr_config(
        db,
        admin_user=current_user,
        upi_id=upi_id,
        payee_name=payee_name,
        payment_note=payment_note,
        qr_image_bytes=qr_bytes,
        clear_qr_image=clear_qr_image,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await ws_manager.broadcast_to_admins({"type": "admin_financial_update"})
    return cfg


@router.get("/weekly-dispatches", response_model=AdminWeeklyDispatchListResponse)
async def get_weekly_dispatches(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status_filter: Optional[DispatchSubmissionStatus] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List captain weekly QR dispatch payment submissions for verification."""
    accessible = await get_accessible_city_ids(current_user.id, db)
    return await list_admin_weekly_dispatches(
        db,
        accessible_city_ids=accessible,
        status_filter=status_filter,
        page=page,
        size=size,
    )


@router.post("/weekly-dispatches/{dispatch_id}/approve", response_model=WeeklyDispatchItemResponse)
async def approve_captain_weekly_dispatch(
    dispatch_id: UUID,
    request: Request,
    payload: Optional[WeeklyDispatchApproveRequest] = Body(default=None),
    current_user: User = Depends(require_permission("settlement.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Approve a captain's weekly QR payment, settle ledger & dues, and mark dispatch done."""
    item, captain_user_id, dues_after = await approve_weekly_dispatch(
        dispatch_id,
        admin_user=current_user,
        admin_note=payload.admin_note if payload else None,
        db=db,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await ws_manager.send_to_user(
        captain_user_id,
        {
            "type": "captain_dispatch_updated",
            "dispatch_id": item.id,
            "status": "approved",
            "dues_after_paise": dues_after,
        },
    )
    await ws_manager.send_to_user(
        captain_user_id,
        {
            "type": "notification",
            "subject": "This Week Dispatch Done",
            "body": f"Your weekly commission dispatch (UTR {item.utr_reference}) is approved.",
        },
    )
    await ws_manager.broadcast_to_admins(
        {"type": "admin_financial_update", "dispatch_id": item.id}
    )
    return item


@router.post("/weekly-dispatches/{dispatch_id}/reject", response_model=WeeklyDispatchItemResponse)
async def reject_captain_weekly_dispatch(
    dispatch_id: UUID,
    request: Request,
    payload: WeeklyDispatchRejectRequest,
    current_user: User = Depends(require_permission("settlement.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Reject an unverified weekly QR payment submission with a clear reason so captain can retry."""
    item, captain_user_id = await reject_weekly_dispatch(
        dispatch_id,
        admin_user=current_user,
        rejection_reason=payload.rejection_reason,
        db=db,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await ws_manager.send_to_user(
        captain_user_id,
        {
            "type": "captain_dispatch_updated",
            "dispatch_id": item.id,
            "status": "rejected",
            "reason": item.rejection_reason,
        },
    )
    await ws_manager.send_to_user(
        captain_user_id,
        {
            "type": "notification",
            "subject": "Weekly Dispatch Verification Rejected",
            "body": item.rejection_reason,
        },
    )
    await ws_manager.broadcast_to_admins(
        {"type": "admin_financial_update", "dispatch_id": item.id}
    )
    return item
