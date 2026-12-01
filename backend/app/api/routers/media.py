from pathlib import Path

from fastapi import APIRouter, Depends, File, Header, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_optional_current_user
from backend.app.db.database import get_db
from backend.app.db.models import User
from backend.app.services.analysis import local_analysis_response
from backend.app.services.history import account_analysis_response, save_scan_history
from backend.app.services.media_analysis import FORMATS, MAX_MEDIA_BYTES, MediaError, analyze_media
from backend.app.services.media_jobs import MediaQueueFull, read_media_job, start_media_job

router = APIRouter(tags=['Scanning'])


@router.post('/media-jobs', status_code=202)
def create_media_job(response: Response, file: UploadFile = File(...), current_user: User | None = Depends(get_optional_current_user)):
    filename = Path((file.filename or 'recording').replace('\\', '/')).name[:180]
    try:
        if Path(filename).suffix.lower() not in FORMATS:
            raise HTTPException(422, 'Định dạng âm thanh/video không hỗ trợ.')
        data = file.file.read(MAX_MEDIA_BYTES + 1)
        if len(data) > MAX_MEDIA_BYTES:
            raise HTTPException(413, 'File âm thanh/video tối đa 30 MB.')
        if not data:
            raise HTTPException(422, 'File rỗng.')
        try:
            job = start_media_job(data, filename, current_user.id if current_user else None)
        except MediaQueueFull as error:
            raise HTTPException(429, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(503, str(error)) from error
        response.headers['Cache-Control'] = 'no-store'
        return job
    finally:
        file.file.close()


@router.get('/media-jobs/{job_id}')
def get_media_job(job_id: str, response: Response, x_scan_token: str | None = Header(default=None), current_user: User | None = Depends(get_optional_current_user)):
    job = read_media_job(job_id, x_scan_token, current_user.id if current_user else None)
    if job is None:
        raise HTTPException(404, 'Phiên xử lý không tồn tại, đã hết hạn hoặc không thuộc tài khoản hiện tại.')
    response.headers['Cache-Control'] = 'no-store'
    return job


@router.post('/check-media')
def check_media(file: UploadFile = File(...), current_user: User | None = Depends(get_optional_current_user), db: Session = Depends(get_db)):
    filename = Path((file.filename or 'recording').replace('\\', '/')).name[:180]
    try:
        if Path(filename).suffix.lower() not in FORMATS:
            raise HTTPException(422, 'Định dạng âm thanh/video không hỗ trợ.')
        data = file.file.read(MAX_MEDIA_BYTES + 1)
        if len(data) > MAX_MEDIA_BYTES:
            raise HTTPException(413, 'File âm thanh/video tối đa 30 MB.')
        if not data:
            raise HTTPException(422, 'File rỗng.')
        try:
            analysis = analyze_media(data, filename)
        except MediaError as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(503, str(error)) from error
        if current_user:
            row = save_scan_history(db, current_user, analysis, source_type='media', original_filename=filename)
            return account_analysis_response(analysis, row, source_type='media', original_filename=filename)
        return local_analysis_response(analysis, 'media', filename)
    finally:
        file.file.close()
