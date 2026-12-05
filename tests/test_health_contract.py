"""The unauthenticated health endpoint must not advertise the stack."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app import create_app


def test_health_reports_status_without_service_name_or_version():
    client = TestClient(create_app(api_token="health-token"))

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "service" not in body
    assert "api_version" not in body
    # Smoke tests read the hosted-library counts from this endpoint.
    assert "reference_library" in body
