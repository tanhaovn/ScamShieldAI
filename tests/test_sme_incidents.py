import uuid
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.db.database import SessionLocal
from backend.app.db.models import User, ScanHistory
from backend.app.core.security import create_token


@pytest.fixture
def accounts():
    with TestClient(app) as client:
        with SessionLocal() as db:
            users = [User(email=f'{uuid.uuid4().hex}@example.com', password_hash='unused', role='user', is_active=True) for _ in range(3)]
            db.add_all(users); db.commit()
            ids = [user.id for user in users]
            emails = [user.email for user in users]
            scan = ScanHistory(user_id=ids[0], image_url='', risk_score=85, risk_level='nguy_hiem',
                               original_filename='call.wav', explanation='Đổi tài khoản và giữ kín.',
                               highlighted_regions={'source_type': 'media'})
            db.add(scan); db.commit()
            scan_id = scan.id
        headers = [{'Authorization': f'Bearer {create_token(user_id)}'} for user_id in ids]
        yield client, ids, emails, headers, scan_id


def test_incident_membership_assignment_and_audit(accounts):
    client, ids, emails, headers, scan_id = accounts
    org = client.post('/organizations', headers=headers[0], json={'name': 'SME test'}).json()
    path = f"/organizations/{org['id']}"
    assert client.get(path + '/incidents', headers=headers[2]).status_code == 404
    assert client.post(path + '/members', headers=headers[0], json={'email': emails[1]}).status_code == 201
    assert client.post(path + '/members', headers=headers[1], json={'email': emails[2]}).status_code == 403
    # Even a colleague cannot share someone else's private scan.
    assert client.post(path + '/incidents', headers=headers[1], json={'scan_id': scan_id, 'title': 'Not mine'}).status_code == 404
    response = client.post(path + '/incidents', headers=headers[0], json={'scan_id': scan_id, 'title': 'Đổi tài khoản', 'priority': 'critical'})
    assert response.status_code == 201, response.text
    incident = response.json()
    assert incident['risk_score'] == 85
    assert 'extracted_text' not in incident['evidence']
    case = path + f"/incidents/{incident['id']}"
    assert client.patch(case, headers=headers[0], json={'assignee_id': ids[2]}).status_code == 422
    assert client.patch(case, headers=headers[0], json={'assignee_id': ids[1], 'status': 'investigating'}).status_code == 200
    assert client.patch(case, headers=headers[1], json={'status': 'resolved'}).status_code == 422
    assert client.patch(case, headers=headers[1], json={'status': 'resolved', 'note': 'Đã gọi nhà cung cấp theo hợp đồng để xác minh.'}).status_code == 200
    assert len(client.get(case + '/events', headers=headers[1]).json()) == 3
    assert client.get(case + '/events', headers=headers[2]).status_code == 404


def test_ratings_are_owned_and_replaced_instead_of_inflated(accounts):
    client, ids, emails, headers, scan_id = accounts
    assert client.post('/explanation-ratings', headers=headers[1], json={'scan_id': scan_id, 'usefulness': 5}).status_code == 404
    assert client.post('/explanation-ratings', headers=headers[0], json={'scan_id': scan_id, 'usefulness': 6}).status_code == 422
    assert client.post('/explanation-ratings', headers=headers[0], json={'scan_id': scan_id, 'usefulness': 3}).status_code == 200
    assert client.post('/explanation-ratings', headers=headers[0], json={'scan_id': scan_id, 'usefulness': 5}).json()['usefulness'] == 5
    assert client.get('/explanation-ratings/summary', headers=headers[1]).status_code == 403


def test_register_and_profile_toggle_personal_vs_sme_account_type(accounts):
    client, *_ = accounts
    sme_email = f"{uuid.uuid4().hex}@sme.vn"
    reg = client.post(
        '/register',
        json={
            'email': sme_email,
            'password': 'password123',
            'full_name': 'Công ty TNHH Minh An',
            'account_type': 'sme',
        },
    )
    assert reg.status_code == 201, reg.text
    body = reg.json()
    assert body['user']['account_type'] == 'sme'
    auth_hdr = {'Authorization': f"Bearer {body['token']}"}

    me_res = client.get('/me', headers=auth_hdr)
    assert me_res.status_code == 200
    assert me_res.json()['account_type'] == 'sme'

    switched = client.patch('/me', headers=auth_hdr, json={'full_name': 'Minh An Cá nhân', 'account_type': 'personal'})
    assert switched.status_code == 200
    assert switched.json()['account_type'] == 'personal'
