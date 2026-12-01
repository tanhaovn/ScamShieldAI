"""Bounded single-process media jobs with capability-protected status polling."""
from concurrent.futures import ThreadPoolExecutor
import logging
import secrets
from threading import Lock
import time
import uuid

from backend.app.db.database import SessionLocal
from backend.app.db.models import User
from backend.app.services import media_analysis
from backend.app.services.analysis import local_analysis_response
from backend.app.services.history import account_analysis_response, save_scan_history

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='media-job')
_lock = Lock()
_jobs = {}
MAX_ACTIVE_JOBS = 2
MAX_FINISHED_JOBS = 20
RESULT_TTL_SECONDS = 1800
logger = logging.getLogger(__name__)


class MediaQueueFull(RuntimeError):
    pass


def _prune():
    finished = sorted((job for job in _jobs.values() if job['status'] in {'completed', 'failed'}), key=lambda job: job['updated_at'])
    for index, job in enumerate(finished):
        if time.monotonic() - job['updated_at'] > RESULT_TTL_SECONDS or index < len(finished) - MAX_FINISHED_JOBS:
            _jobs.pop(job['job_id'], None)


def _update(job_id, **values):
    with _lock:
        if job_id in _jobs:
            _jobs[job_id].update(**values, updated_at=time.monotonic())


def _run(job_id, data, filename, user_id):
    try:
        _update(job_id, status='processing', stage='Đang chờ lượt xử lý âm thanh…', progress=0)
        analysis = media_analysis.analyze_media(data, filename, wait_for_slot=True,
            progress=lambda stage, percent: _update(job_id, stage=stage, progress=max(0, min(99, int(percent)))))
        _update(job_id, stage='Đang lưu kết quả…', progress=95)
        if user_id is not None:
            # Never reuse the HTTP request's DB session in the worker thread.
            with SessionLocal() as db:
                user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
                if user is None:
                    raise RuntimeError('Tài khoản không còn khả dụng để lưu kết quả.')
                row = save_scan_history(db, user, analysis, source_type='media', original_filename=filename)
                result = account_analysis_response(analysis, row, source_type='media', original_filename=filename)
        else:
            result = local_analysis_response(analysis, 'media', filename)
        _update(job_id, status='completed', stage='Đã hoàn tất', progress=100, result=result)
    except (media_analysis.MediaError, RuntimeError) as error:
        _update(job_id, status='failed', stage='Không xử lý được file', error=str(error))
    except Exception:
        logger.exception('Media job failed: %s', job_id)
        _update(job_id, status='failed', stage='Không xử lý được file', error='Máy chủ gặp lỗi khi xử lý video. Kiểm tra log hoặc thử đoạn ngắn hơn.')


def start_media_job(data: bytes, filename: str, user_id: int | None):
    with _lock:
        _prune()
        if sum(job['status'] in {'queued', 'processing'} for job in _jobs.values()) >= MAX_ACTIVE_JOBS:
            raise MediaQueueFull('Máy chủ đã có file đang xử lý và file chờ. Vui lòng chờ lượt hiện tại hoàn tất.')
        job_id = uuid.uuid4().hex
        access_token = secrets.token_urlsafe(32)
        _jobs[job_id] = {'job_id': job_id, 'access_token': access_token, 'user_id': user_id,
                         'status': 'queued', 'stage': 'Đã nhận file, đang xếp lượt…', 'progress': 0, 'updated_at': time.monotonic()}
    try:
        _executor.submit(_run, job_id, data, filename, user_id)
    except Exception:
        with _lock:
            _jobs.pop(job_id, None)
        raise RuntimeError('Không tạo được lượt xử lý. Vui lòng thử lại.')
    return {'job_id': job_id, 'access_token': access_token, 'status': 'queued'}


def read_media_job(job_id, access_token, user_id):
    with _lock:
        _prune()
        job = _jobs.get(job_id)
        if not job or job['user_id'] != user_id or not access_token or not secrets.compare_digest(job['access_token'], access_token):
            return None
        return {key: value for key, value in job.items() if key not in {'access_token', 'user_id', 'updated_at'}}
