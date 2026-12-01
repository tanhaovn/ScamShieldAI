from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from backend.app.api.dependencies import get_current_user
from backend.app.db.database import get_db
from backend.app.db.models import ScanFeedback, ScanHistory, User, ExplanationRating
from backend.app.schemas.scan import ScanFeedbackRequest


router = APIRouter(tags=["Feedback"])


class ExplanationRatingInput(BaseModel):
    scan_id: int
    usefulness: int = Field(ge=1, le=5)
    note: str = Field(default='', max_length=2000)


@router.post('/explanation-ratings')
def rate_explanation(payload: ExplanationRatingInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not db.query(ScanHistory).filter(ScanHistory.id == payload.scan_id, ScanHistory.user_id == user.id).first():
        raise HTTPException(404, 'Không tìm thấy lượt kiểm tra thuộc tài khoản của bạn.')
    row = db.query(ExplanationRating).filter_by(scan_id=payload.scan_id, user_id=user.id).first()
    if row is None:
        row = ExplanationRating(scan_id=payload.scan_id, user_id=user.id)
        db.add(row)
    row.usefulness, row.note = payload.usefulness, payload.note.strip()
    db.commit()
    return {'scan_id': payload.scan_id, 'usefulness': row.usefulness}


@router.get('/explanation-ratings/summary')
def explanation_rating_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != 'admin':
        raise HTTPException(403, 'Chỉ quản trị viên được xem tổng hợp đánh giá.')
    rows = db.query(ExplanationRating).all()
    return {'count': len(rows), 'mean_usefulness_1_to_5': round(sum(row.usefulness for row in rows) / len(rows), 3) if rows else None,
            'distribution': {str(value): sum(row.usefulness == value for row in rows) for value in range(1, 6)},
            'scope': 'Voluntary ratings across scans/versions; not a controlled human study.'}


@router.post("/scan-feedback", status_code=201)
def create_scan_feedback(
    payload: ScanFeedbackRequest,
    db: Session = Depends(get_db),
):
    if payload.scan_id is not None and not db.get(ScanHistory, payload.scan_id):
        raise HTTPException(status_code=422, detail="Lượt kiểm tra không tồn tại")
    feedback = ScanFeedback(
        scan_id=payload.scan_id,
        client_scan_id=payload.client_scan_id,
        verdict=payload.verdict,
        predicted_level=payload.predicted_level,
        risk_score=payload.risk_score,
        source_type=payload.source_type,
        original_filename=payload.original_filename,
        note=(payload.note or "").strip() or None,
        evidence_snapshot={
            "highlighted_terms": payload.highlighted_terms[:30],
            "urls": payload.urls[:20],
        },
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return {"id": feedback.id, "status": feedback.review_status}


@router.get("/scan-feedback")
def list_scan_feedback(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ admin mới xem phản hồi")
    rows = (
        db.query(ScanFeedback)
        .order_by(ScanFeedback.created_at.desc())
        .limit(500)
        .all()
    )
    return [
        {
            "id": row.id,
            "scan_id": row.scan_id,
            "client_scan_id": row.client_scan_id,
            "verdict": row.verdict,
            "predicted_level": row.predicted_level,
            "risk_score": row.risk_score,
            "source_type": row.source_type,
            "original_filename": row.original_filename,
            "note": row.note,
            "review_status": row.review_status,
            "created_at": row.created_at,
        }
        for row in rows
    ]
