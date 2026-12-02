from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.api.routers.accounts import require_admin
from backend.app.db.database import get_db
from backend.app.db.models import ResearchEvaluation, SystemActivityLog, User
from backend.app.evaluation.research import build_research_report, explanation_summary
from backend.app.schemas.research import ResearchEvaluationInput
from backend.app.services.runtime import runtime_info

router = APIRouter(prefix="/research-evaluations", tags=["Research evaluation"])


@router.get("")
def list_research_evaluations(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(ResearchEvaluation).order_by(ResearchEvaluation.id.desc()).limit(20).all()
    return [{"id": row.id, **{key: value for key, value in row.report.items() if key != "cases"}} for row in rows]


@router.post("", status_code=201)
def import_research_evaluation(payload: ResearchEvaluationInput, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    report = build_research_report(payload)
    report["runtime_at_import"] = runtime_info()
    report["explanation_ratings_at_import"] = explanation_summary(db)
    row = ResearchEvaluation(admin_id=admin.id, report=report)
    db.add(row)
    db.flush()
    db.add(SystemActivityLog(admin_id=admin.id, action_type="research_evaluation_imported", description=f"report={row.id}; samples={report['metrics']['samples']}; provenance={payload.provenance}; sha256={report['dataset_sha256']}"))
    db.commit()
    return {"id": row.id, **{key: value for key, value in report.items() if key != "cases"}}


@router.get("/{evaluation_id}")
def get_research_evaluation(evaluation_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = db.get(ResearchEvaluation, evaluation_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy báo cáo nghiên cứu")
    return {"id": row.id, **row.report}
