from fastapi.testclient import TestClient

from backend.app.main import app


def test_admin_reviews_dataset_and_feedback():
    with TestClient(app) as client:
        admin = client.post("/admin/login", json={
            "email": "test-admin@scamdetector.local", "password": "TestAdminPass123!",
        })
        assert admin.status_code == 200
        headers = {"Authorization": f"Bearer {admin.json()['token']}"}

        dataset = client.post("/training-dataset", headers=headers, json={
            "image_url": "/uploads/sample.jpg", "is_anonymized": False, "is_verified": False,
        })
        assert dataset.status_code == 200
        dataset_id = dataset.json()["id"]
        assert client.patch(f"/training-dataset/{dataset_id}", json={"is_verified": True}).status_code == 401
        reviewed = client.patch(f"/training-dataset/{dataset_id}", headers=headers,
                                json={"is_anonymized": True, "is_verified": True})
        assert reviewed.status_code == 200
        assert reviewed.json()["is_verified"] is True

        feedback = client.post("/scan-feedback", json={
            "verdict": "false_alarm", "predicted_level": "nghi_ngo",
            "risk_score": 50, "source_type": "image",
        })
        assert feedback.status_code == 201
        feedback_id = feedback.json()["id"]
        assert client.patch(f"/scan-feedback/{feedback_id}", headers=headers,
                            json={"review_status": "invalid"}).status_code == 422
        response = client.patch(f"/scan-feedback/{feedback_id}", headers=headers,
                                json={"review_status": "verified"})
        assert response.status_code == 200
        assert response.json()["review_status"] == "verified"
