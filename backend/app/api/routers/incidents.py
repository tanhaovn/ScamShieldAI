"""Explicitly shared SME incidents, isolated by organization membership."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from backend.app.api.dependencies import get_current_user
from backend.app.db.database import get_db
from backend.app.db.models import Organization, OrganizationMember, Incident, IncidentEvent, ScanHistory, User

router = APIRouter(tags=['SME incidents'])


class OrganizationInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class MemberInput(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class IncidentInput(BaseModel):
    scan_id: int
    title: str = Field(min_length=1, max_length=200)
    priority: Literal['low', 'medium', 'high', 'critical'] = 'medium'
    note: str = Field(default='', max_length=4000)


class IncidentUpdate(BaseModel):
    status: Literal['open', 'investigating', 'resolved', 'dismissed'] | None = None
    priority: Literal['low', 'medium', 'high', 'critical'] | None = None
    assignee_id: int | None = None
    note: str = Field(default='', max_length=4000)


def membership(db, org_id, user):
    member = db.get(OrganizationMember, (org_id, user.id))
    if member is None:
        raise HTTPException(404, 'Không tìm thấy không gian doanh nghiệp.')
    return member


def incident_json(row):
    return {key: getattr(row, key) for key in ('id', 'organization_id', 'title', 'status', 'priority',
            'assignee_id', 'created_by', 'risk_score', 'evidence', 'created_at', 'updated_at')}


@router.get('/organizations')
def organizations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Organization, OrganizationMember.role).join(OrganizationMember, Organization.id == OrganizationMember.organization_id).filter(OrganizationMember.user_id == user.id).all()
    return [{'id': row.id, 'name': row.name, 'role': role} for row, role in rows]


@router.post('/organizations', status_code=201)
def create_organization(payload: OrganizationInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not payload.name.strip():
        raise HTTPException(422, 'Nhập tên doanh nghiệp.')
    row = Organization(name=payload.name.strip())
    db.add(row)
    db.flush()
    db.add(OrganizationMember(organization_id=row.id, user_id=user.id, role='owner'))
    db.commit()
    return {'id': row.id, 'name': row.name, 'role': 'owner'}


@router.get('/organizations/{org_id}/members')
def members(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership(db, org_id, user)
    rows = db.query(User, OrganizationMember.role).join(OrganizationMember, OrganizationMember.user_id == User.id).filter(OrganizationMember.organization_id == org_id).all()
    return [{'id': row.id, 'name': row.full_name or row.email, 'email': row.email, 'role': role} for row, role in rows]


@router.post('/organizations/{org_id}/members', status_code=201)
def add_member(org_id: int, payload: MemberInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if membership(db, org_id, user).role != 'owner':
        raise HTTPException(403, 'Chỉ chủ không gian được thêm thành viên.')
    target = db.query(User).filter(User.email == payload.email.strip().lower(), User.is_active.is_(True)).first()
    if target is None:
        raise HTTPException(422, 'Thành viên cần đăng ký tài khoản trước.')
    if not db.get(OrganizationMember, (org_id, target.id)):
        db.add(OrganizationMember(organization_id=org_id, user_id=target.id, role='member'))
        db.commit()
    return {'id': target.id, 'name': target.full_name, 'email': target.email}


@router.get('/organizations/{org_id}/incidents')
def incidents(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership(db, org_id, user)
    rows = db.query(Incident).filter(Incident.organization_id == org_id).order_by(Incident.updated_at.desc(), Incident.id.desc()).limit(200).all()
    return [incident_json(row) for row in rows]


@router.post('/organizations/{org_id}/incidents', status_code=201)
def create_incident(org_id: int, payload: IncidentInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership(db, org_id, user)
    scan = db.query(ScanHistory).filter(ScanHistory.id == payload.scan_id, ScanHistory.user_id == user.id).first()
    if scan is None:
        raise HTTPException(404, 'Không tìm thấy lượt kiểm tra thuộc tài khoản của bạn.')
    if not payload.title.strip():
        raise HTTPException(422, 'Nhập tiêu đề sự cố.')
    details = scan.highlighted_regions if isinstance(scan.highlighted_regions, dict) else {}
    # Sharing is explicit. Do not expose raw files, account history, or arbitrary
    # client-supplied risk scores to organization members.
    evidence = {'source_type': details.get('source_type'), 'filename': scan.original_filename,
                'explanation': scan.explanation, 'suggested_action': scan.suggested_action,
                'terms': details.get('terms', []),
                'timeline': details.get('analysis', {}).get('media_analysis', {}).get('conversation', {}).get('evidence', [])}
    row = Incident(organization_id=org_id, created_by=user.id, scan_id=scan.id,
                   title=payload.title.strip(), priority=payload.priority, risk_score=scan.risk_score,
                   evidence=evidence, status='open')
    db.add(row)
    db.flush()
    db.add(IncidentEvent(incident_id=row.id, user_id=user.id, action='created', note=payload.note))
    db.commit()
    db.refresh(row)
    return incident_json(row)


def get_incident(db, org_id, incident_id, user):
    membership(db, org_id, user)
    row = db.query(Incident).filter(Incident.id == incident_id, Incident.organization_id == org_id).first()
    if row is None:
        raise HTTPException(404, 'Không tìm thấy sự cố.')
    return row


@router.patch('/organizations/{org_id}/incidents/{incident_id}')
def update_incident(org_id: int, incident_id: int, payload: IncidentUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = get_incident(db, org_id, incident_id, user)
    if payload.status in {'resolved', 'dismissed'} and not payload.note.strip():
        raise HTTPException(422, 'Ghi rõ kết quả xác minh trước khi đóng sự cố.')
    changes = []
    for key in ('status', 'priority'):
        value = getattr(payload, key)
        if value is not None and value != getattr(row, key):
            changes.append(f'{key}: {getattr(row, key)} → {value}')
            setattr(row, key, value)
    if 'assignee_id' in payload.model_fields_set:
        if payload.assignee_id is not None and not db.get(OrganizationMember, (org_id, payload.assignee_id)):
            raise HTTPException(422, 'Người xử lý phải thuộc doanh nghiệp này.')
        changes.append(f'assignee: {row.assignee_id} → {payload.assignee_id}')
        row.assignee_id = payload.assignee_id
    if not changes and not payload.note.strip():
        raise HTTPException(422, 'Chưa có cập nhật hoặc ghi chú.')
    db.add(IncidentEvent(incident_id=row.id, user_id=user.id, action='updated', note='; '.join(changes) + '\n' + payload.note.strip()))
    db.commit()
    db.refresh(row)
    return incident_json(row)


@router.get('/organizations/{org_id}/incidents/{incident_id}/events')
def events(org_id: int, incident_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_incident(db, org_id, incident_id, user)
    rows = db.query(IncidentEvent).filter(IncidentEvent.incident_id == incident_id).order_by(IncidentEvent.id).all()
    return [{'id': row.id, 'user_id': row.user_id, 'action': row.action, 'note': row.note, 'created_at': row.created_at} for row in rows]
