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
    assert data["error"] == "Refund declined by gateway"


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


def test_llm_agent_decide_and_reply_with_stub_llm():
    from types import SimpleNamespace
    from app.agents.graph import refund_graph
    from app.agents.nodes import RefundIntent
    from app.tools.payment_gateway import Gateway

    class StubLLM:
        def with_structured_output(self, schema):
            return SimpleNamespace(
                invoke=lambda prompt: RefundIntent(order_id="ORD-42", amount=500)
            )

        def invoke(self, prompt):
            return SimpleNamespace(content="Your Rs 500 refund for ORD-42 is complete.")

    gw = Gateway("healthy")
    result = refund_graph.invoke(
        {
            "amount": 2000,
            "simulate_failure": False,
            "execution_mode": "verified",
            "scenario": "healthy",
            "order_id": "ORD-1",
            "user_message": "Hey, my order ORD-42 arrived damaged, please refund Rs 500",
            "attempts": 0,
            "code": None,
            "outcome": None,
            "tool_result": None,
            "paid_amount": 0,
            "agent_status": None,
            "agent_message": None,
            "error": None,
        },
        config={"configurable": {"gateway": gw, "llm": StubLLM()}},
    )

    assert result["order_id"] == "ORD-42"
    assert result["amount"] == 500
    assert result["paid_amount"] == 500
    assert result["agent_status"] == "SUCCESS"
    assert "ORD-42" in result["agent_message"]
