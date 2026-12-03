"""Administrator account management using the existing authentication roles."""
import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, selectinload

from backend.app.api.dependencies import get_current_user
from backend.app.core.security import resolve_account_type
from backend.app.db.database import get_db
from backend.app.db.models import (
    AuthIdentity, ExplanationRating, Incident, IncidentEvent, OrganizationMember,
    ResearchEvaluation, ScanFeedback, ScanHistory, SystemActivityLog,
    TrainingDataset, User, UserProfile,
)


router = APIRouter(prefix="/admin/accounts", tags=["Account administration"])


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "admin"]
    account_type: Literal["personal", "sme"]
    is_active: bool


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ Admin được quản lý tài khoản")
    return user


def account_record(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "account_type": resolve_account_type(user),
        "is_active": user.is_active,
        "created_at": user.created_at,
    }


@router.get("")
def list_accounts(
    q: str = Query(default="", max_length=255),
    kind: Literal["all", "personal", "sme", "admin"] = "all",
    status: Literal["all", "active", "locked"] = "all",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(User).outerjoin(UserProfile).options(selectinload(User.profile))
    if q.strip():
        query = query.filter(or_(User.email.contains(q.strip(), autoescape=True), User.full_name.contains(q.strip(), autoescape=True)))
    if kind == "admin":
        query = query.filter(User.role == "admin")
    elif kind in {"personal", "sme"}:
        query = query.filter(User.role == "user", func.coalesce(UserProfile.account_type, "personal") == kind)
    if status != "all":
        query = query.filter(User.is_active == (status == "active"))
    total = query.count()
    rows = query.order_by(User.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [account_record(user) for user in rows], "total": total, "page": page, "page_size": page_size}


@router.patch("/{user_id}")
def update_account(
    user_id: int,
    payload: AccountUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).with_for_update().first()
    if user is None:
        raise HTTPException(status_code=404, detail="Tài khoản không tồn tại")
    if user.id == admin.id and (payload.role != "admin" or not payload.is_active):
        raise HTTPException(status_code=409, detail="Không thể tự thu hồi quyền Admin hoặc khóa tài khoản đang sử dụng")
    before = {key: value for key, value in account_record(user).items() if key in {"role", "account_type", "is_active"}}
    user.role = payload.role
    account_type = "sme" if payload.role == "admin" else payload.account_type
    if user.profile is None:
        user.profile = UserProfile(account_type=account_type)
    else:
        user.profile.account_type = account_type
    user.is_active = payload.is_active
    after = {"role": user.role, "account_type": account_type, "is_active": user.is_active}
    if before != after:
        db.add(SystemActivityLog(admin_id=admin.id, action_type="account_permissions_updated", description=json.dumps({"user_id": user.id, "before": before, "after": after}, ensure_ascii=False)))
    db.commit()
    db.refresh(user)
    return account_record(user)


@router.delete("/{user_id}")
def delete_account(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).with_for_update().first()
    if user is None:
        raise HTTPException(status_code=404, detail="Tài khoản không tồn tại")
    if user.role == "admin":
        raise HTTPException(status_code=409, detail="Không thể xóa tài khoản Admin")
    # Shared incident records retain their original authors and audit history.
    if (
        db.query(Incident.id).filter(Incident.created_by == user.id).first()
        or db.query(IncidentEvent.id).filter(IncidentEvent.user_id == user.id).first()
    ):
        raise HTTPException(
            status_code=409,
            detail="Tài khoản có lịch sử xử lý sự cố doanh nghiệp. Hãy khóa tài khoản để giữ nguyên lịch sử này.",
        )

    scan_ids = db.query(ScanHistory.id).filter(ScanHistory.user_id == user.id)
    db.query(ScanFeedback).filter(ScanFeedback.scan_id.in_(scan_ids)).update(
        {ScanFeedback.scan_id: None}, synchronize_session=False,
    )
    db.query(Incident).filter(Incident.scan_id.in_(scan_ids)).update(
        {Incident.scan_id: None}, synchronize_session=False,
    )
    db.query(Incident).filter(Incident.assignee_id == user.id).update(
        {Incident.assignee_id: None}, synchronize_session=False,
    )
    db.query(ExplanationRating).filter(or_(
        ExplanationRating.user_id == user.id, ExplanationRating.scan_id.in_(scan_ids),
    )).delete(synchronize_session=False)
    db.query(ScanHistory).filter(ScanHistory.user_id == user.id).delete(synchronize_session=False)
    db.query(TrainingDataset).filter(TrainingDataset.uploaded_by == user.id).delete(synchronize_session=False)
    db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).delete(synchronize_session=False)
    db.query(AuthIdentity).filter(AuthIdentity.user_id == user.id).delete(synchronize_session=False)
    db.query(UserProfile).filter(UserProfile.user_id == user.id).delete(synchronize_session=False)
    db.query(SystemActivityLog).filter(SystemActivityLog.admin_id == user.id).update(
        {SystemActivityLog.admin_id: None}, synchronize_session=False,
    )
    db.query(ResearchEvaluation).filter(ResearchEvaluation.admin_id == user.id).update(
        {ResearchEvaluation.admin_id: None}, synchronize_session=False,
    )
    deleted = {"id": user.id, "email": user.email}
    db.delete(user)
    db.add(SystemActivityLog(
        admin_id=admin.id,
        action_type="account_deleted",
        description=json.dumps({"user_id": deleted["id"], "email": deleted["email"]}, ensure_ascii=False),
        created_at=datetime.now(timezone.utc),
    ))
    db.commit()
    return deleted
