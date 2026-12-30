from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "running"


def test_naive_agent_reports_false_success():
    response = client.post(
        "/agent/refund/naive",
        json={
            "amount": 2000,
            "simulate_failure": True
        }
    )

    assert response.status_code == 200
    data = response.json()

    assert data["agent_status"] == "SUCCESS"
    assert data["tool_result"]["ok"] is False


def test_verified_agent_detects_failure():
    response = client.post(
        "/agent/refund/verified",
        json={
            "amount": 2000,
            "simulate_failure": True
        }
    )

    assert response.status_code == 200
    data = response.json()

    assert data["agent_status"] == "FAILED"
    assert data["tool_result"]["ok"] is False
    assert data["error"] == "Payment gateway unavailable"


def test_verified_agent_handles_success():
    response = client.post(
        "/agent/refund/verified",
        json={
            "amount": 2000,
            "simulate_failure": False
        }
    )

    assert response.status_code == 200
    data = response.json()

    assert data["agent_status"] == "SUCCESS"
    assert data["tool_result"]["ok"] is True


def test_invalid_refund_amount():
    response = client.post(
        "/agent/refund/verified",
        json={
            "amount": -2000,
            "simulate_failure": True
        }
    )

    assert response.status_code == 422


def test_zero_refund_amount():
    response = client.post(
        "/agent/refund/verified",
        json={
            "amount": 0,
            "simulate_failure": True
        }
    )

    assert response.status_code == 422

