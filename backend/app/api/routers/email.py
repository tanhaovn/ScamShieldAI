from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session
from backend.app.api.dependencies import get_optional_current_user
from backend.app.db.database import get_db
from backend.app.db.models import User
from backend.app.services.email_analysis import analyze_email
from backend.app.services.analysis import local_analysis_response
from backend.app.services.history import account_analysis_response, save_scan_history

router = APIRouter(tags=['Scanning'])


@router.post('/check-email')
def check_email(file: UploadFile = File(...), user: User | None = Depends(get_optional_current_user), db: Session = Depends(get_db)):
    filename = Path((file.filename or '').replace('\\', '/')).name[:180]
    try:
        if Path(filename).suffix.lower() != '.eml':
            raise HTTPException(422, 'Chọn email định dạng .eml. File Outlook .msg chưa được hỗ trợ.')
        data = file.file.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            raise HTTPException(413, 'Email tối đa 5 MB.')
        if not data:
            raise HTTPException(422, 'File email rỗng.')
        try:
            analysis = analyze_email(data)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        if user:
            row = save_scan_history(db, user, analysis, source_type='email', original_filename=filename)
            return account_analysis_response(analysis, row, source_type='email', original_filename=filename)
        return local_analysis_response(analysis, 'email', filename)
    finally:
        file.file.close()
