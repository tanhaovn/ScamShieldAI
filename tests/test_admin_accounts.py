import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.routers import accounts, auth
from backend.app.core.security import create_token, hash_password
from backend.app.db.database import Base, get_db
from backend.app.db.models import SystemActivityLog, User, UserProfile


@pytest.fixture
def account_app():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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
