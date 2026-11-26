"""Support ticket endpoints with ownership checks, enriched threads, and notifications."""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import get_current_user, require_admin
from app.models.audit import AdminActionType
from app.models.captain import Captain
from app.models.passenger import Passenger
from app.models.support import (
    SupportTicket,
    TicketCategory,
    TicketMessage,
    TicketPriority,
    TicketStatus,
)
from app.models.user import User, UserProfile, UserType
from app.services.audit_service import record_admin_action
from app.services.notification_service import create_and_push_notification

router = APIRouter()


class TicketCreate(BaseModel):
    category: TicketCategory = TicketCategory.other
    subject: str
    message: str
    ride_id: Optional[UUID] = None
    priority: TicketPriority = TicketPriority.medium


class TicketUpdate(BaseModel):
    status: Optional[TicketStatus] = None
    priority: Optional[TicketPriority] = None
    assigned_to: Optional[UUID] = None


class TicketMessageCreate(BaseModel):
    message: str
    is_internal_note: bool = False


async def _get_ticket_owner_user_id(ticket: SupportTicket, db: AsyncSession) -> Optional[UUID]:
    if ticket.passenger_id:
        return (
            await db.execute(select(Passenger.user_id).where(Passenger.id == ticket.passenger_id))
        ).scalar_one_or_none()
    if ticket.captain_id:
        return (
            await db.execute(select(Captain.user_id).where(Captain.id == ticket.captain_id))
        ).scalar_one_or_none()
    return None


async def _enforce_ticket_access(
    ticket: SupportTicket, current_user: User, db: AsyncSession
) -> None:
    utype = current_user.user_type.value if hasattr(current_user.user_type, "value") else str(current_user.user_type)
    if utype == UserType.admin.value:
        return
    if utype == UserType.passenger.value:
        p = (await db.execute(select(Passenger).where(Passenger.user_id == current_user.id))).scalar_one_or_none()
        if p and ticket.passenger_id == p.id:
            return
    elif utype == UserType.captain.value:
        c = (await db.execute(select(Captain).where(Captain.user_id == current_user.id))).scalar_one_or_none()
        if c and ticket.captain_id == c.id:
            return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Not authorized to access this support ticket",
    )


@router.post("/tickets", status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: TicketCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a support ticket."""
    passenger_id = None
    captain_id = None
    utype = current_user.user_type.value if hasattr(current_user.user_type, "value") else str(current_user.user_type)
    if utype == UserType.passenger.value:
        p = (await db.execute(select(Passenger).where(Passenger.user_id == current_user.id))).scalar_one_or_none()
        passenger_id = p.id if p else None
    elif utype == UserType.captain.value:
        c = (await db.execute(select(Captain).where(Captain.user_id == current_user.id))).scalar_one_or_none()
        captain_id = c.id if c else None

    ticket_num = f"TKT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{str(uuid4())[:6].upper()}"
    ticket = SupportTicket(
        ticket_number=ticket_num,
        passenger_id=passenger_id,
        captain_id=captain_id,
        ride_id=payload.ride_id,
        category=payload.category,
        subject=payload.subject,
        priority=payload.priority,
    )
    db.add(ticket)
    await db.flush()

    db.add(
        TicketMessage(
            ticket_id=ticket.id,
            sender_id=current_user.id,
            message=payload.message,
            is_internal_note=False,
        )
    )
    await db.flush()
    return {
        "id": str(ticket.id),
        "ticket_number": ticket.ticket_number,
        "status": ticket.status.value if hasattr(ticket.status, "value") else str(ticket.status),
    }


@router.get("/tickets")
async def list_tickets(
    status_filter: Optional[TicketStatus] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List tickets filtered by user role and optional status_filter."""
    stmt = select(SupportTicket).order_by(SupportTicket.created_at.desc())
    utype = current_user.user_type.value if hasattr(current_user.user_type, "value") else str(current_user.user_type)
    if utype == UserType.passenger.value:
        p = (await db.execute(select(Passenger).where(Passenger.user_id == current_user.id))).scalar_one_or_none()
        if not p:
            return []
        stmt = stmt.where(SupportTicket.passenger_id == p.id)
    elif utype == UserType.captain.value:
        c = (await db.execute(select(Captain).where(Captain.user_id == current_user.id))).scalar_one_or_none()
        if not c:
            return []
        stmt = stmt.where(SupportTicket.captain_id == c.id)

    if status_filter is not None:
        stmt = stmt.where(SupportTicket.status == status_filter)

    tickets = (await db.execute(stmt)).scalars().all()

    p_ids = {t.passenger_id for t in tickets if t.passenger_id}
    c_ids = {t.captain_id for t in tickets if t.captain_id}

    p_names: dict[UUID, str] = {}
    if p_ids:
        for pid, fname in (
            await db.execute(
                select(Passenger.id, UserProfile.full_name)
                .outerjoin(UserProfile, UserProfile.user_id == Passenger.user_id)
                .where(Passenger.id.in_(p_ids))
            )
        ).all():
            p_names[pid] = fname or "Passenger"

    c_names: dict[UUID, str] = {}
    if c_ids:
        for cid, fname in (
            await db.execute(
                select(Captain.id, UserProfile.full_name)
                .outerjoin(UserProfile, UserProfile.user_id == Captain.user_id)
                .where(Captain.id.in_(c_ids))
            )
        ).all():
            c_names[cid] = fname or "Captain"

    return [
        {
            "id": str(t.id),
            "ticket_number": t.ticket_number,
            "subject": t.subject,
            "category": t.category.value if hasattr(t.category, "value") else str(t.category),
            "status": t.status.value if hasattr(t.status, "value") else str(t.status),
            "priority": t.priority.value if hasattr(t.priority, "value") else str(t.priority),
            "passenger_id": str(t.passenger_id) if t.passenger_id else None,
            "captain_id": str(t.captain_id) if t.captain_id else None,
            "ride_id": str(t.ride_id) if t.ride_id else None,
            "passenger_name": p_names.get(t.passenger_id) if t.passenger_id else None,
            "captain_name": c_names.get(t.captain_id) if t.captain_id else None,
            "created_at": t.created_at.isoformat(),
        }
        for t in tickets
    ]


@router.get("/tickets/{ticket_id}")
async def get_ticket(
    ticket_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get ticket details and message thread (filtering internal notes for non-admins)."""
    ticket = (await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))).scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    await _enforce_ticket_access(ticket, current_user, db)

    utype = current_user.user_type.value if hasattr(current_user.user_type, "value") else str(current_user.user_type)
    is_admin = utype == UserType.admin.value

    msg_rows = (
        await db.execute(
            select(TicketMessage, User, UserProfile)
            .join(User, User.id == TicketMessage.sender_id)
            .outerjoin(UserProfile, UserProfile.user_id == User.id)
            .where(TicketMessage.ticket_id == ticket.id)
            .order_by(TicketMessage.created_at.asc())
        )
    ).all()

    messages = []
    for msg, sender, prof in msg_rows:
        if msg.is_internal_note and not is_admin:
            continue
        s_role = sender.user_type.value if hasattr(sender.user_type, "value") else str(sender.user_type)
        messages.append(
            {
                "id": str(msg.id),
                "sender_id": str(msg.sender_id),
                "sender_name": (prof.full_name if prof and prof.full_name else s_role.title()),
                "sender_role": s_role,
                "message": msg.message,
                "is_internal_note": msg.is_internal_note,
                "created_at": msg.created_at.isoformat(),
            }
        )

    return {
        "id": str(ticket.id),
        "ticket_number": ticket.ticket_number,
        "subject": ticket.subject,
        "category": ticket.category.value if hasattr(ticket.category, "value") else str(ticket.category),
        "status": ticket.status.value if hasattr(ticket.status, "value") else str(ticket.status),
        "priority": ticket.priority.value if hasattr(ticket.priority, "value") else str(ticket.priority),
        "ride_id": str(ticket.ride_id) if ticket.ride_id else None,
        "created_at": ticket.created_at.isoformat(),
        "messages": messages,
    }


@router.put("/tickets/{ticket_id}")
async def update_ticket(
    ticket_id: UUID,
    payload: TicketUpdate,
    request: Request,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update ticket status or assignment and notify the ticket owner."""
    ticket = (await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))).scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

    if payload.status is not None:
        ticket.status = payload.status
        if payload.status == TicketStatus.resolved:
            ticket.resolved_at = datetime.now(timezone.utc)
    if payload.priority is not None:
        ticket.priority = payload.priority
    if payload.assigned_to is not None:
        ticket.assigned_to = payload.assigned_to

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.ticket_update,
        description=f"Updated ticket {ticket.ticket_number} -> status={ticket.status}",
        affected_entity_type="support_ticket",
        affected_entity_id=ticket.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()

    owner_uid = await _get_ticket_owner_user_id(ticket, db)
    if owner_uid:
        status_str = ticket.status.value if hasattr(ticket.status, "value") else str(ticket.status)
        await create_and_push_notification(
            db,
            user_id=owner_uid,
            subject=f"Support Ticket {ticket.ticket_number} Updated",
            body=f"Your support ticket '{ticket.subject}' status is now {status_str}.",
            metadata={"ticket_id": str(ticket.id), "status": status_str},
        )
        await db.flush()

    return {
        "id": str(ticket.id),
        "status": ticket.status.value if hasattr(ticket.status, "value") else str(ticket.status),
    }


@router.post("/tickets/{ticket_id}/messages", status_code=status.HTTP_201_CREATED)
async def add_ticket_message(
    ticket_id: UUID,
    payload: TicketMessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a message to a support ticket (ownership enforced; admin public replies notify owner)."""
    ticket = (await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))).scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    await _enforce_ticket_access(ticket, current_user, db)

    utype = current_user.user_type.value if hasattr(current_user.user_type, "value") else str(current_user.user_type)
    is_admin = utype == UserType.admin.value
    is_internal = payload.is_internal_note if is_admin else False

    msg = TicketMessage(
        ticket_id=ticket.id,
        sender_id=current_user.id,
        message=payload.message,
        is_internal_note=is_internal,
    )
    db.add(msg)
    await db.flush()
    await db.refresh(msg)

    if is_admin and not is_internal:
        owner_uid = await _get_ticket_owner_user_id(ticket, db)
        if owner_uid:
            await create_and_push_notification(
                db,
                user_id=owner_uid,
                subject=f"New Reply on Ticket {ticket.ticket_number}",
                body=payload.message[:180],
                metadata={"ticket_id": str(ticket.id)},
            )
            await db.flush()

    return {
        "id": str(msg.id),
        "ticket_id": str(ticket.id),
        "message": msg.message,
        "is_internal_note": msg.is_internal_note,
        "created_at": msg.created_at.isoformat(),
    }
