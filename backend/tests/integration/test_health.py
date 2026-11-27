"""Integration smoke test for the FastAPI /health endpoint."""

from fastapi.testclient import TestClient

from agentflow.adapters.inbound.api.main import create_app


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(create_app())
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "agentflow-studio",
        "version": "0.1.0",
    }
