import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import media_jobs as jobs


class ParkedExecutor:
    def submit(self, function, *args):
        pass


class ImmediateExecutor:
    def submit(self, function, *args):
        function(*args)


@pytest.fixture(autouse=True)
def isolated_jobs(monkeypatch):
    monkeypatch.setattr(jobs, '_jobs', {})
    monkeypatch.setattr(jobs, '_executor', ParkedExecutor())


def test_job_upload_returns_before_slow_analysis_finishes(monkeypatch):
    started, release = threading.Event(), threading.Event()
    def slow_analysis(*args, **kwargs):
        started.set()
        release.wait(5)
        return {'risk_score': 5, 'risk_level': 'an_toan', 'extracted_text': 'Nội dung'}
    monkeypatch.setattr(jobs.media_analysis, 'analyze_media', slow_analysis)
    with ThreadPoolExecutor(max_workers=1) as worker:
        monkeypatch.setattr(jobs, '_executor', worker)
        try:
            with TestClient(app) as client:
                accepted = client.post('/media-jobs', files={'file': ('clip.mp4', b'video bytes')})
                assert accepted.status_code == 202
                assert started.wait(1)
                data = accepted.json()
                assert not release.is_set()
                headers = {'X-Scan-Token': data['access_token']}
                status = client.get(f"/media-jobs/{data['job_id']}", headers=headers)
                assert status.json()['status'] == 'processing'
                assert status.headers['cache-control'] == 'no-store'
        finally:
            release.set()


def test_status_requires_both_capability_and_original_owner():
    job = jobs.start_media_job(b'file', 'clip.wav', 7)
    assert jobs.read_media_job(job['job_id'], None, 7) is None
    assert jobs.read_media_job(job['job_id'], 'wrong', 7) is None
    assert jobs.read_media_job(job['job_id'], job['access_token'], 8) is None
    assert jobs.read_media_job(job['job_id'], job['access_token'], None) is None
    status = jobs.read_media_job(job['job_id'], job['access_token'], 7)
    assert status['status'] == 'queued'
    assert 'access_token' not in status and 'user_id' not in status


def test_queue_has_a_bound_and_rejects_more_work():
    jobs.start_media_job(b'one', 'one.wav', None)
    jobs.start_media_job(b'two', 'two.wav', None)
    with pytest.raises(jobs.MediaQueueFull):
        jobs.start_media_job(b'three', 'three.wav', None)


def test_worker_preserves_processing_errors_without_a_fake_result(monkeypatch):
    monkeypatch.setattr(jobs, '_executor', ImmediateExecutor())
    def fail(*args, **kwargs):
        raise jobs.media_analysis.MediaError('Video không có âm thanh')
    monkeypatch.setattr(jobs.media_analysis, 'analyze_media', fail)
    job = jobs.start_media_job(b'file', 'clip.mp4', None)
    result = jobs.read_media_job(job['job_id'], job['access_token'], None)
    assert result['status'] == 'failed'
    assert result['error'] == 'Video không có âm thanh'
    assert 'result' not in result


def test_progress_and_completed_result_are_available_without_resubmitting(monkeypatch):
    monkeypatch.setattr(jobs, '_executor', ImmediateExecutor())
    def analyze(*args, **kwargs):
        kwargs['progress']('Đã nhận dạng 2/3 đoạn', 65)
        return {'risk_score': 65, 'risk_level': 'nguy_hiem', 'extracted_text': 'Nội dung'}
    monkeypatch.setattr(jobs.media_analysis, 'analyze_media', analyze)
    with TestClient(app) as client:
        accepted = client.post('/media-jobs', files={'file': ('clip.mp4', b'video')}).json()
        path = f"/media-jobs/{accepted['job_id']}"
        assert client.get(path).status_code == 404
        assert client.get(path, headers={'X-Scan-Token': 'wrong'}).status_code == 404
        result = client.get(path, headers={'X-Scan-Token': accepted['access_token']}).json()
        assert result['status'] == 'completed'
        assert result['progress'] == 100
        assert result['result']['source_type'] == 'media'
        assert result['result']['storage'] == 'local_storage'


def test_finished_job_expires_but_running_job_is_retained():
    job = jobs.start_media_job(b'file', 'clip.wav', None)
    jobs._jobs[job['job_id']]['updated_at'] = time.monotonic() - jobs.RESULT_TTL_SECONDS - 5
    assert jobs.read_media_job(job['job_id'], job['access_token'], None)['status'] == 'queued'
    jobs._jobs[job['job_id']]['status'] = 'completed'
    assert jobs.read_media_job(job['job_id'], job['access_token'], None) is None


def test_account_job_saves_history_once_and_rejects_other_accounts(monkeypatch):
    from backend.app.core.security import create_token, hash_password
    from backend.app.db.database import SessionLocal
    from backend.app.db.models import User
    import uuid
    monkeypatch.setattr(jobs, '_executor', ImmediateExecutor())
    monkeypatch.setattr(jobs.media_analysis, 'analyze_media', lambda *a, **k: {
        'risk_score': 25, 'risk_level': 'nghi_ngo', 'extracted_text': 'Nội dung riêng',
        'media_analysis': {'segments': [{'text': 'Nội dung riêng', 'start': 0, 'end': 1}]},
    })
    with TestClient(app) as client:
        with SessionLocal() as db:
            user = User(email=f'{uuid.uuid4().hex}@example.com', password_hash=hash_password('TestPassword123!'), role='user', is_active=True)
            db.add(user); db.commit()
            auth = {'Authorization': f'Bearer {create_token(user.id)}'}
        accepted = client.post('/media-jobs', files={'file': ('clip.mp4', b'video')}, headers=auth).json()
        path = f"/media-jobs/{accepted['job_id']}"
        headers = {**auth, 'X-Scan-Token': accepted['access_token']}
        assert client.get(path, headers={'X-Scan-Token': accepted['access_token']}).status_code == 404
        for _ in range(3):
            result = client.get(path, headers=headers).json()
            assert result['status'] == 'completed'
            assert result['result']['storage'] == 'database'
        history = client.get('/scan-history', headers=auth).json()
        assert len(history) == 1
        assert history[0]['media_analysis']['segments'][0]['text'] == 'Nội dung riêng'
