from concurrent.futures import ThreadPoolExecutor
import io
import threading
import uuid

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.db.database import Base, SessionLocal
from backend.app.db.models import User
from backend.app.core.security import create_token, hash_password, verify_password
from backend.app.services import startup
from backend.app.api.routers import scans
from backend.app.document import pdf_service


@pytest.fixture
def seed_db():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db
    engine.dispose()


def test_restart_preserves_existing_account_and_password(seed_db, monkeypatch):
    monkeypatch.setattr(startup, 'ADMIN_EMAIL', 'existing@example.com')
    monkeypatch.setattr(startup, 'ADMIN_PASSWORD', 'SeedPassword123!')
    monkeypatch.setattr(startup, 'ADMIN_SEED_ENABLED', True)
    user = User(email='existing@example.com', password_hash=hash_password('ChangedPassword123!'), full_name='Custom Name', role='user', is_active=False)
    seed_db.add(user)
    seed_db.commit()
    startup.seed_default_categories(seed_db)
    startup.seed_default_categories(seed_db)
    seed_db.refresh(user)
    assert user.role == 'user'
    assert not user.is_active
    assert user.full_name == 'Custom Name'
    assert verify_password('ChangedPassword123!', user.password_hash)


def test_seed_does_not_rename_another_admin(seed_db, monkeypatch):
    monkeypatch.setattr(startup, 'ADMIN_EMAIL', 'new-admin@example.com')
    monkeypatch.setattr(startup, 'ADMIN_SEED_ENABLED', True)
    original = User(email='original@example.com', password_hash=hash_password('OriginalPass123!'), role='admin')
    seed_db.add(original)
    seed_db.commit()
    startup.seed_default_categories(seed_db)
    seed_db.refresh(original)
    assert original.email == 'original@example.com'
    assert seed_db.query(User).count() == 2


def test_disabled_account_token_cannot_access_protected_apis():
    with TestClient(app) as client:
        with SessionLocal() as db:
            user = User(email=f'{uuid.uuid4().hex}@example.com', password_hash=hash_password('Password123!'), role='admin', is_active=False)
            db.add(user)
            db.commit()
            token = create_token(user.id)
        for path in ['/me', '/scan-history', '/system-logs', '/admin/devices']:
            assert client.get(path, headers={'Authorization': f'Bearer {token}'}).status_code == 401


def test_invalid_inputs_return_client_errors_instead_of_server_errors():
    with TestClient(app) as client:
        login = client.post('/admin/login', json={'email': startup.ADMIN_EMAIL, 'password': startup.ADMIN_PASSWORD})
        headers = {'Authorization': f"Bearer {login.json()['token']}"}
        version = f'audit-{uuid.uuid4().hex}'
        assert client.post('/ai-models', headers=headers, json={'version_name': version}).status_code == 200
        assert client.post('/ai-models', headers=headers, json={'version_name': version}).status_code == 409
        assert client.post('/model-evaluations', headers=headers, json={'ai_model_id': 2147483647}).status_code == 422
        assert client.post('/model-evaluations', headers=headers, json={'ai_model_id': 1, 'macro_f1': 2}).status_code == 422
        assert client.post('/training-dataset', headers=headers, json={'image_url': '/uploads/example.png', 'scam_category_id': 2147483647}).status_code == 422
        assert client.post('/check-text', json={'text': '   '}).status_code == 422
        assert client.post('/check-urls-batch', json={'urls': ['a' * 4097]}).status_code == 422
        assert client.post('/register', json={'email': 'demo@example.com', 'password': 'Password123!', 'full_name': '   '}).status_code == 422
        assert client.post('/scan-feedback', json={'scan_id': 2147483647, 'verdict': 'correct', 'predicted_level': 'an_toan', 'risk_score': 0, 'source_type': 'text'}).status_code == 422


def test_encrypted_pdf_is_a_client_error():
    document = fitz.open()
    document.new_page()
    content = document.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw='owner', user_pw='password')
    document.close()
    with TestClient(app) as client:
        response = client.post('/check-document', files={'file': ('locked.pdf', io.BytesIO(content), 'application/pdf')})
        assert response.status_code == 400
        assert 'mật khẩu' in response.json()['detail']


def test_short_embedded_pdf_text_survives_missing_ocr(tmp_path, monkeypatch):
    path = tmp_path / 'short.pdf'
    document = fitz.open()
    document.new_page().insert_text((72, 72), 'Hello')
    document.save(path)
    document.close()
    monkeypatch.setattr(pdf_service, 'extract_text', lambda _: '')
    monkeypatch.setattr(pdf_service, 'decode_qr_codes', lambda _: [])
    assert 'Hello' in pdf_service.extract_pdf_content(str(path))['text']


def test_slow_pdf_scan_does_not_block_health(monkeypatch):
    started, release = threading.Event(), threading.Event()

    def slow_extract(*_args, **_kwargs):
        started.set()
        assert release.wait(10)
        return {'text': 'Hello world', 'qr_codes': [], 'page_count': 1, 'processed_pages': 1, 'truncated': False}

    monkeypatch.setattr(scans, 'extract_pdf_content', slow_extract)
    monkeypatch.setattr(scans, 'analyze_content_payload', lambda *_args, **_kwargs: {'risk_score': 0, 'risk_level': 'an_toan'})
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as executor:
        scan = executor.submit(client.post, '/check-document', files={'file': ('slow.pdf', b'%PDF', 'application/pdf')})
        try:
            assert started.wait(5)
            health = executor.submit(client.get, '/health')
            assert health.result(timeout=3).status_code == 200
        finally:
            release.set()
        assert scan.result(timeout=5).status_code == 200


def test_saved_history_keeps_independent_evidence(monkeypatch):
    analysis = {
        'risk_score': 80, 'risk_level': 'nguy_hiem',
        'extracted_text': 'Example', 'explanation': 'Evidence',
        'google_safe_browsing': {'configured': True, 'available': True, 'matches': [{'url': 'https://example.com'}]},
        'domain_intelligence': [{'host': 'example.com', 'score': 50}],
        'phishvn_model': 'test-model', 'text_risk_score': 40,
        'detector': {'app_version': 'test'},
    }
    monkeypatch.setattr(scans, 'analyze_content_payload', lambda *_args, **_kwargs: analysis)
    with TestClient(app) as client:
        auth = client.post('/register', json={'email': f'{uuid.uuid4().hex}@example.com', 'password': 'Password123!', 'full_name': 'History Test'})
        headers = {'Authorization': f"Bearer {auth.json()['token']}"}
        response = client.post('/check-text', headers=headers, json={'text': 'Example'})
        assert response.status_code == 200
        history = client.get('/scan-history', headers=headers).json()
        for key in ['google_safe_browsing', 'domain_intelligence', 'phishvn_model', 'text_risk_score', 'detector']:
            assert history[0][key] == analysis[key]
