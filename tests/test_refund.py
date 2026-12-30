import pytest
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


def test_blind_retry_pays_twice_on_response_lost():
    response = client.post(
        "/agent/refund/retrying",
        json={
            "amount": 2000,
            "scenario": "response_lost"
        }
    )

    assert response.status_code == 200
    data = response.json()

    assert data["agent_status"] == "SUCCESS"
    assert data["paid_amount"] == 4000


@pytest.mark.parametrize(
    "scenario,expected_status,expected_paid",
    [
        ("healthy", "SUCCESS", 2000),
        ("declined", "FAILED", 0),
        ("request_lost", "SUCCESS", 2000),
        ("response_lost", "SUCCESS", 2000),
        ("status_down", "PENDING", 2000),
    ],
)
def test_verified_agent_is_safe_across_scenarios(
    scenario, expected_status, expected_paid
):
    response = client.post(
        "/agent/refund/verified",
        json={
            "amount": 2000,
            "scenario": scenario
        }
    )

    assert response.status_code == 200
    data = response.json()

    assert data["agent_status"] == expected_status
    assert data["paid_amount"] == expected_paid
