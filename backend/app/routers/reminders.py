"""Payment reminder draft, approval, and manual-send tracking routes."""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ..auth import AuthContext, get_auth
from ..database import get_db
from ..schemas import ReminderDraftRequest, ReminderUpdateRequest
from ..services import business_tools as bt

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.post("/draft", status_code=status.HTTP_201_CREATED)
def draft(body: ReminderDraftRequest, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.draft_reminder(db, auth.shop, body.customer_id, language=body.language)


@router.get("")
def list_reminders(
    status_filter: str | None = Query(default=None, alias="status"),
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    return bt.list_reminders(db, auth.shop.id, status_filter=status_filter)


@router.patch("/{reminder_id}")
def update_draft(
    reminder_id: int, body: ReminderUpdateRequest, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)
):
    return bt.update_reminder_draft(db, auth.shop.id, reminder_id, body.message)


@router.post("/{reminder_id}/approve")
def approve(reminder_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.approve_reminder(db, auth.shop.id, reminder_id)


@router.post("/{reminder_id}/mark-sent")
def mark_sent(reminder_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return bt.mark_reminder_sent(db, auth.shop.id, reminder_id)


@router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reminder(reminder_id: int, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    bt.delete_reminder(db, auth.shop.id, reminder_id)
