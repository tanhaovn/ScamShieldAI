import uuid

from fastapi.testclient import TestClient

from backend.app.main import app


def test_admin_can_manage_other_accounts_but_not_self():
    email = f"managed-{uuid.uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post("/register", json={
            "email": email, "password": "StrongPass123!", "full_name": "Managed User",
        })
        assert registered.status_code == 201
        user_id = registered.json()["user"]["id"]
        user_headers = {"Authorization": f"Bearer {registered.json()['token']}"}
        assert client.get("/admin/users", headers=user_headers).status_code == 403

        admin = client.post("/admin/login", json={
            "email": "test-admin@scamdetector.local", "password": "TestAdminPass123!",
        })
        assert admin.status_code == 200
        admin_headers = {"Authorization": f"Bearer {admin.json()['token']}"}
        assert any(row["id"] == user_id for row in client.get("/admin/users", headers=admin_headers).json())
        assert client.patch(f"/admin/users/{user_id}", headers=user_headers,
                            json={"role": "admin"}).status_code == 403
        assert client.patch(f"/admin/users/{admin.json()['user']['id']}", headers=admin_headers,
                            json={"is_active": False}).status_code == 400
        changed = client.patch(f"/admin/users/{user_id}", headers=admin_headers,
                               json={"is_active": False})
        assert changed.status_code == 200
        assert changed.json()["is_active"] is False
        assert client.post("/login", json={"email": email, "password": "StrongPass123!"}).status_code == 403
        assert client.patch(f"/admin/users/{user_id}", headers=admin_headers,
                            json={"is_active": None}).status_code == 422
        restored = client.patch(f"/admin/users/{user_id}", headers=admin_headers,
                                json={"is_active": True, "role": "admin"})
        assert restored.status_code == 200
        assert restored.json()["role"] == "admin"
