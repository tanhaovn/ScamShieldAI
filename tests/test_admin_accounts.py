import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.routers import accounts, auth
from backend.app.core.security import create_token, hash_password
from backend.app.db.database import Base, get_db
from backend.app.db.models import (
    AuthIdentity, ExplanationRating, Incident, IncidentEvent, Organization,
    OrganizationMember, ResearchEvaluation, ScanFeedback, ScanHistory,
    SystemActivityLog, TrainingDataset, User, UserProfile,
)


@pytest.fixture
def account_app():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions() as db:
        password = hash_password("TestPass123!")
        rows = [
            User(email="admin@example.test", full_name="System Admin", role="admin", is_active=True, password_hash=password),
            User(email="personal@example.test", full_name="Personal User", role="user", is_active=True, password_hash=password, profile=UserProfile(account_type="personal")),
            User(email="sme@example.test", full_name="SME User", role="user", is_active=True, password_hash=password, profile=UserProfile(account_type="sme")),
            User(email="legacy@example.test", full_name="Legacy User", role="user", is_active=False, password_hash=password),
        ]
        db.add_all(rows)
        db.commit()
        ids = [row.id for row in rows]
    app = FastAPI()
    app.include_router(accounts.router)
    app.include_router(auth.router)

    def test_db():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = test_db
    headers = [{"Authorization": f"Bearer {create_token(user_id)}"} for user_id in ids]
    with TestClient(app) as client:
        yield client, sessions, ids, headers
    engine.dispose()


def update(kind="personal", active=True):
    return {"role": "admin" if kind == "admin" else "user", "account_type": "personal" if kind == "personal" else "sme", "is_active": active}


@pytest.mark.parametrize("index", [None, 1, 2])
def test_account_management_requires_admin(account_app, index):
    client, _, ids, headers = account_app
    auth_headers = headers[index] if index is not None else {}
    expected = 401 if index is None else 403
    assert client.get("/admin/accounts", headers=auth_headers).status_code == expected
    assert client.patch(f"/admin/accounts/{ids[1]}", headers=auth_headers, json=update("admin")).status_code == expected
    assert client.delete(f"/admin/accounts/{ids[1]}", headers=auth_headers).status_code == expected


def test_list_filters_pagination_and_private_fields(account_app):
    client, _, ids, headers = account_app
    response = client.get("/admin/accounts", headers=headers[0]).json()
    assert response["total"] == 4
    assert {row["id"] for row in response["items"]} == set(ids)
    assert all(set(row) == {"id", "email", "full_name", "role", "account_type", "is_active", "created_at"} for row in response["items"])
    assert "password" not in json.dumps(response)
    for kind, wanted in [("admin", [ids[0]]), ("sme", [ids[2]]), ("personal", [ids[3], ids[1]])]:
        data = client.get("/admin/accounts", headers=headers[0], params={"kind": kind}).json()
        assert [row["id"] for row in data["items"]] == wanted
    assert client.get("/admin/accounts?q=SME&status=active", headers=headers[0]).json()["total"] == 1
    assert client.get("/admin/accounts?status=locked", headers=headers[0]).json()["items"][0]["id"] == ids[3]
    assert client.get("/admin/accounts?q=%25", headers=headers[0]).json()["total"] == 0
    first = client.get("/admin/accounts?page_size=2", headers=headers[0]).json()
    second = client.get("/admin/accounts?page=2&page_size=2", headers=headers[0]).json()
    assert len(first["items"]) == len(second["items"]) == 2
    assert not {row["id"] for row in first["items"]} & {row["id"] for row in second["items"]}
    assert client.get("/admin/accounts?page_size=101", headers=headers[0]).status_code == 422


def test_permission_changes_apply_to_existing_tokens_and_are_audited(account_app):
    client, sessions, ids, headers = account_app
    path = f"/admin/accounts/{ids[1]}"
    response = client.patch(path, headers=headers[0], json=update("admin"))
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "admin"
    assert client.get("/admin/accounts", headers=headers[1]).status_code == 200
    assert client.patch(path, headers=headers[0], json=update("sme")).json()["account_type"] == "sme"
    assert client.get("/admin/accounts", headers=headers[1]).status_code == 403
    assert client.get("/me", headers=headers[1]).json()["account_type"] == "sme"
    assert client.patch(path, headers=headers[0], json=update("sme", False)).status_code == 200
    assert client.get("/me", headers=headers[1]).status_code == 401
    assert client.post("/login", json={"email": "personal@example.test", "password": "TestPass123!"}).status_code == 403
    assert client.patch(path, headers=headers[0], json=update("personal")).status_code == 200
    assert client.get("/me", headers=headers[1]).json()["account_type"] == "personal"
    with sessions() as db:
        logs = db.query(SystemActivityLog).all()
        assert len(logs) == 4
        assert all(row.admin_id == ids[0] and row.action_type == "account_permissions_updated" for row in logs)
        assert json.loads(logs[0].description)["after"]["role"] == "admin"
        assert "password" not in logs[0].description


@pytest.mark.parametrize("payload", [update("personal"), update("admin", False)])
def test_admin_cannot_lock_or_demote_self(account_app, payload):
    client, sessions, ids, headers = account_app
    assert client.patch(f"/admin/accounts/{ids[0]}", headers=headers[0], json=payload).status_code == 409
    assert client.get("/admin/accounts", headers=headers[0]).status_code == 200
    with sessions() as db:
        assert db.query(SystemActivityLog).count() == 0


def test_legacy_profile_is_created_and_invalid_updates_do_not_mutate(account_app):
    client, sessions, ids, headers = account_app
    path = f"/admin/accounts/{ids[3]}"
    assert client.patch(path, headers=headers[0], json=update("sme")).json()["account_type"] == "sme"
    for payload in [{**update(), "role": "owner"}, {**update(), "account_type": None}, {**update(), "password_hash": "injected"}]:
        assert client.patch(path, headers=headers[0], json=payload).status_code == 422
    assert client.patch("/admin/accounts/999999", headers=headers[0], json=update()).status_code == 404
    with sessions() as db:
        user = db.get(User, ids[3])
        assert user.is_active and user.profile.account_type == "sme"
        assert db.query(SystemActivityLog).count() == 1


@pytest.mark.parametrize("index", [1, 2, 3])
def test_admin_deletes_non_admin_accounts_and_revokes_sessions(account_app, index):
    client, sessions, ids, headers = account_app
    response = client.delete(f"/admin/accounts/{ids[index]}", headers=headers[0])
    assert response.status_code == 200, response.text
    assert response.json()["id"] == ids[index]
    assert client.get("/me", headers=headers[index]).status_code == 401
    assert client.post("/login", json={"email": response.json()["email"], "password": "TestPass123!"}).status_code == 401
    assert client.get("/admin/accounts", headers=headers[0]).json()["total"] == 3
    with sessions() as db:
        assert db.get(User, ids[index]) is None
        assert db.get(UserProfile, ids[index]) is None
        log = db.query(SystemActivityLog).one()
        assert log.admin_id == ids[0] and log.action_type == "account_deleted"
        assert json.loads(log.description)["user_id"] == ids[index]


def test_admin_accounts_cannot_be_deleted_even_when_locked(account_app):
    client, sessions, ids, headers = account_app
    assert client.delete(f"/admin/accounts/{ids[0]}", headers=headers[0]).status_code == 409
    assert client.patch(f"/admin/accounts/{ids[1]}", headers=headers[0], json=update("admin", False)).status_code == 200
    assert client.delete(f"/admin/accounts/{ids[1]}", headers=headers[0]).status_code == 409
    assert client.delete("/admin/accounts/999999", headers=headers[0]).status_code == 404
    with sessions() as db:
        assert db.query(User).count() == 4
        assert db.query(SystemActivityLog).filter_by(action_type="account_deleted").count() == 0


def test_deleted_account_token_cannot_access_reused_user_id(account_app):
    client, sessions, ids, headers = account_app
    assert client.delete(f"/admin/accounts/{ids[3]}", headers=headers[0]).status_code == 200
    with sessions() as db:
        db.add(User(id=ids[3], email="replacement@example.test", password_hash=hash_password("NewPass123!"), role="user"))
        db.commit()
    assert client.get("/me", headers=headers[3]).status_code == 401
    token = client.post("/login", json={"email": "replacement@example.test", "password": "NewPass123!"}).json()["token"]
    assert client.get("/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_delete_cleans_foreign_keys_and_preserves_shared_incidents(account_app):
    client, sessions, ids, headers = account_app
    with sessions() as db:
        scan = ScanHistory(user_id=ids[1], image_url="/uploads/test.png", risk_score=10, risk_level="an_toan")
        organization = Organization(name="Test company")
        db.add_all([scan, organization])
        db.flush()
        scan_id = scan.id
        incident = Incident(organization_id=organization.id, created_by=ids[0], assignee_id=ids[1], scan_id=scan.id, title="Shared incident", risk_score=10, evidence={})
        db.add_all([
            incident,
            OrganizationMember(organization_id=organization.id, user_id=ids[1]),
            AuthIdentity(user_id=ids[1], provider="google", provider_subject="test-subject"),
            TrainingDataset(uploaded_by=ids[1], image_url="/uploads/training.png"),
            ExplanationRating(scan_id=scan.id, user_id=ids[2], usefulness=4),
            ExplanationRating(scan_id=scan.id, user_id=ids[1], usefulness=5),
            ScanFeedback(scan_id=scan.id, verdict="correct", predicted_level="an_toan", risk_score=10, source_type="image"),
            SystemActivityLog(admin_id=ids[1], action_type="historical_admin_action"),
            ResearchEvaluation(admin_id=ids[1], report={}),
        ])
        db.commit()
    response = client.delete(f"/admin/accounts/{ids[1]}", headers=headers[0])
    assert response.status_code == 200, response.text
    with sessions() as db:
        assert db.get(ScanHistory, scan_id) is None
        assert db.query(ExplanationRating).count() == 0
        assert db.query(AuthIdentity).count() == 0
        assert db.query(TrainingDataset).count() == 0
        assert db.query(OrganizationMember).count() == 0
        assert db.query(ScanFeedback).one().scan_id is None
        retained = db.query(Incident).one()
        assert retained.assignee_id is None and retained.scan_id is None
        assert retained.created_by == ids[0]
        assert db.query(SystemActivityLog).filter_by(action_type="historical_admin_action").one().admin_id is None
        assert db.query(ResearchEvaluation).one().admin_id is None


@pytest.mark.parametrize("is_author", [True, False])
def test_incident_authorship_requires_locking_instead_of_deletion(account_app, is_author):
    client, sessions, ids, headers = account_app
    with sessions() as db:
        organization = Organization(name="Test company")
        db.add(organization)
        db.flush()
        incident = Incident(organization_id=organization.id, created_by=ids[1] if is_author else ids[0], title="Shared incident", risk_score=10, evidence={})
        db.add(incident)
        db.flush()
        if not is_author:
            db.add(IncidentEvent(incident_id=incident.id, user_id=ids[1], action="note", note="Audit history"))
        db.commit()
    response = client.delete(f"/admin/accounts/{ids[1]}", headers=headers[0])
    assert response.status_code == 409
    with sessions() as db:
        assert db.get(User, ids[1]) is not None
        assert db.query(Incident).count() == 1
        assert db.query(SystemActivityLog).filter_by(action_type="account_deleted").count() == 0
