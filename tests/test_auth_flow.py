import uuid
import base64
from io import BytesIO

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from backend.app.main import app


def test_user_can_register_login_and_is_blocked_from_admin_login():
    email = f"demo-{uuid.uuid4().hex}@example.com"

    with TestClient(app) as client:
        register = client.post(
            "/register",
            json={
                "email": email,
                "password": "StrongPass123!",
                "full_name": "Demo User",
            },
        )
        assert register.status_code == 201, register.text
        assert register.json()["user"]["role"] == "user"

        login = client.post(
            "/login",
            json={"email": email, "password": "StrongPass123!"},
        )
        assert login.status_code == 200, login.text
        assert login.json()["token"]

        admin_login = client.post(
            "/admin/login",
            json={"email": email, "password": "StrongPass123!"},
        )
        assert admin_login.status_code == 403, admin_login.text


def register_account(client):
    email = f"profile-{uuid.uuid4().hex}@example.com"
    response = client.post("/register", json={
        "email": email, "password": "StrongPass123!", "full_name": "Profile User",
    })
    assert response.status_code == 201, response.text
    return email, {"Authorization": f"Bearer {response.json()['token']}"}


def test_avatar_is_saved_removed_and_isolated_by_account():
    with TestClient(app) as client:
        email, headers = register_account(client)
        _, other_headers = register_account(client)
        image = BytesIO()
        Image.new("RGB", (400, 300), "green").save(image, "PNG")
        avatar = "data:image/png;base64," + base64.b64encode(image.getvalue()).decode()
        response = client.patch("/me", headers=headers, json={"full_name": "New Name", "avatar_url": avatar})
        assert response.status_code == 200, response.text
        saved = response.json()["avatar_url"]
        assert saved.startswith("data:image/jpeg;base64,")
        with Image.open(BytesIO(base64.b64decode(saved.split(",", 1)[1]))) as normalized:
            assert normalized.size == (256, 256)
        assert client.get("/me", headers=headers).json()["avatar_url"] == saved
        assert client.get("/me", headers=other_headers).json()["avatar_url"] is None
        assert client.post("/login", json={"email": email, "password": "StrongPass123!"}).json()["user"]["avatar_url"] == saved
        rename = client.patch("/me", headers=headers, json={"full_name": "Rename Only"})
        assert rename.json()["avatar_url"] == saved
        removed = client.patch("/me", headers=headers, json={"full_name": "New Name", "avatar_url": None})
        assert removed.status_code == 200
        assert client.get("/me", headers=headers).json()["avatar_url"] is None


@pytest.mark.parametrize("avatar", [
    "https://example.com/avatar.jpg", "data:image/svg+xml;base64,PHN2Zz4=",
    "data:image/png;base64,not-base64", "data:image/png;base64,aGVsbG8=", "x" * 70001,
], ids=["remote-url", "svg", "invalid-base64", "invalid-image", "oversized"])
def test_invalid_avatar_does_not_modify_profile(avatar):
    with TestClient(app) as client:
        _, headers = register_account(client)
        response = client.patch("/me", headers=headers, json={"full_name": "Changed Name", "avatar_url": avatar})
        assert response.status_code == 422, response.text
        assert client.get("/me", headers=headers).json()["full_name"] == "Profile User"


def test_password_change_checks_current_password_and_updates_login():
    with TestClient(app) as client:
        email, headers = register_account(client)
        for current, new, status in [
            ("incorrect", "NewStrongPass456!", 400),
            ("StrongPass123!", "StrongPass123!", 400),
            ("StrongPass123!", "short", 422),
            ("StrongPass123!", "x" * 129, 422),
        ]:
            response = client.post("/me/password", headers=headers, json={"current_password": current, "new_password": new})
            assert response.status_code == status, response.text
        assert client.post("/login", json={"email": email, "password": "StrongPass123!"}).status_code == 200
        response = client.post("/me/password", headers=headers, json={"current_password": "StrongPass123!", "new_password": "NewStrongPass456!"})
        assert response.status_code == 200, response.text
        assert client.post("/login", json={"email": email, "password": "StrongPass123!"}).status_code == 401
        assert client.post("/login", json={"email": email, "password": "NewStrongPass456!"}).status_code == 200


def test_profile_changes_require_sign_in():
    with TestClient(app) as client:
        assert client.patch("/me", json={"full_name": "Anonymous", "avatar_url": None}).status_code == 401
        assert client.post("/me/password", json={"current_password": "StrongPass123!", "new_password": "NewStrongPass456!"}).status_code == 401
