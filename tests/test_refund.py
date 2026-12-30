import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.api.refund_routes import _GATEWAYS

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_shared_gateways():
    _GATEWAYS.clear()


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
            "simulate_failure": True,
            "refund_id": "REQ-FAIL-1",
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
            "simulate_failure": False,
            "refund_id": "REQ-OK-1",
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
            "amount": 1000,
            "scenario": "response_lost"
        }
    )

    assert response.status_code == 200
    data = response.json()

    assert data["agent_status"] == "SUCCESS"
    assert data["paid_amount"] == 2000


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
            "scenario": scenario,
            "refund_id": f"REQ-{scenario}",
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


def test_llm_over_refund_is_blocked():
    from types import SimpleNamespace
    from app.agents.graph import refund_graph
    from app.agents.nodes import RefundIntent
    from app.tools.payment_gateway import Gateway

    class OverRefundingLLM:
        def with_structured_output(self, schema):
            return SimpleNamespace(
                invoke=lambda prompt: RefundIntent(order_id="ORD-42", amount=500000)
            )

    gw = Gateway("healthy", orders={"ORD-42": 500})
    result = refund_graph.invoke(
        {
            "amount": 0,
            "simulate_failure": False,
            "execution_mode": "verified",
            "scenario": "healthy",
            "order_id": "ORD-42",
            "refund_id": "REQ-1",
            "user_message": "refund Rs 500 for ORD-42",
            "attempts": 0,
            "code": None,
            "outcome": None,
            "tool_result": None,
            "paid_amount": 0,
            "agent_status": None,
            "agent_message": None,
            "error": None,
        },
        config={"configurable": {"gateway": gw, "llm": OverRefundingLLM()}},
    )

    assert result["agent_status"] == "FAILED"
    assert result["paid_amount"] == 0


def test_llm_timeout_returns_failed_without_calling_gateway():
    from types import SimpleNamespace
    from app.agents.graph import refund_graph
    from app.tools.payment_gateway import Gateway

    class TimeoutLLM:
        def with_structured_output(self, schema):
            def _raise(prompt):
                raise TimeoutError("Ollama timed out")
            return SimpleNamespace(invoke=_raise)

    gw = Gateway("healthy", orders={"ORD-42": 500})
    result = refund_graph.invoke(
        {
            "amount": 0,
            "simulate_failure": False,
            "execution_mode": "verified",
            "scenario": "healthy",
            "order_id": "ORD-42",
            "refund_id": "REQ-TIMEOUT",
            "request_id": "req-timeout-1",
            "user_message": "refund Rs 500 for ORD-42",
            "attempts": 0,
            "code": None,
            "outcome": None,
            "tool_result": None,
            "paid_amount": 0,
            "agent_status": None,
            "agent_message": None,
            "error": None,
        },
        config={"configurable": {"gateway": gw, "llm": TimeoutLLM()}},
    )

    assert result["agent_status"] == "FAILED"
    assert result["paid_amount"] == 0
    assert gw.calls == 0


def test_duplicate_api_request_with_same_refund_id_is_idempotent():
    payload = {
        "amount": 500,
        "scenario": "healthy",
        "order_id": "ORD-1",
        "refund_id": "REQ-DUP-1",
    }
    r1 = client.post("/agent/refund/verified", json=payload)
    r2 = client.post("/agent/refund/verified", json=payload)

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["agent_status"] == "SUCCESS"
    assert r2.json()["agent_status"] == "SUCCESS"
    assert r2.json()["paid_amount"] == 500


def test_pending_status_uses_fixed_message_not_llm():
    from types import SimpleNamespace
    from app.agents.graph import refund_graph
    from app.agents.nodes import RefundIntent
    from app.tools.payment_gateway import Gateway

    class LyingLLM:
        def with_structured_output(self, schema):
            return SimpleNamespace(
                invoke=lambda prompt: RefundIntent(order_id="ORD-42", amount=500)
            )

        def invoke(self, prompt):
            return SimpleNamespace(content="Great news! Your refund is complete.")

    gw = Gateway("status_down", orders={"ORD-42": 500})
    result = refund_graph.invoke(
        {
            "amount": 0,
            "simulate_failure": False,
            "execution_mode": "verified",
            "scenario": "status_down",
            "order_id": "ORD-42",
            "refund_id": "REQ-2",
            "user_message": "refund Rs 500 for ORD-42",
            "attempts": 0,
            "code": None,
            "outcome": None,
            "tool_result": None,
            "paid_amount": 0,
            "agent_status": None,
            "agent_message": None,
            "error": None,
        },
        config={"configurable": {"gateway": gw, "llm": LyingLLM()}},
    )

    assert result["agent_status"] == "PENDING"
    assert "uncertain" in result["agent_message"].lower()


def test_two_partial_refunds_succeed_and_reused_key_with_different_amount_fails():
    from app.agents.graph import refund_graph
    from app.tools.payment_gateway import Gateway

    gw = Gateway("healthy", orders={"ORD-1": 2000})

    def invoke_refund(amount: int, refund_id: str):
        return refund_graph.invoke(
            {
                "amount": amount,
                "simulate_failure": False,
                "execution_mode": "verified",
                "scenario": "healthy",
                "order_id": "ORD-1",
                "refund_id": refund_id,
                "user_message": None,
                "attempts": 0,
                "code": None,
                "outcome": None,
                "tool_result": None,
                "paid_amount": 0,
                "agent_status": None,
                "agent_message": None,
                "error": None,
            },
            config={"configurable": {"gateway": gw}},
        )

    r1 = invoke_refund(500, "REQ-A")
    assert r1["agent_status"] == "SUCCESS"
    assert r1["paid_amount"] == 500

    r2 = invoke_refund(300, "REQ-B")
    assert r2["agent_status"] == "SUCCESS"
    assert r2["paid_amount"] == 800

    r3 = invoke_refund(300, "REQ-A")  # reused key with different amount -> 409 FAILED
    assert r3["agent_status"] == "FAILED"
    assert r3["paid_amount"] == 800


def test_cumulative_refunds_cannot_exceed_order_total():
    from app.agents.graph import refund_graph
    from app.tools.payment_gateway import Gateway

    gw = Gateway("healthy", orders={"ORD-1": 2000})

    def invoke_refund(amount: int, refund_id: str):
        return refund_graph.invoke(
            {
                "amount": amount,
                "simulate_failure": False,
                "execution_mode": "verified",
                "scenario": "healthy",
                "order_id": "ORD-1",
                "refund_id": refund_id,
                "user_message": None,
                "attempts": 0,
                "code": None,
                "outcome": None,
                "tool_result": None,
                "paid_amount": 0,
                "agent_status": None,
                "agent_message": None,
                "error": None,
            },
            config={"configurable": {"gateway": gw}},
        )

    r1 = invoke_refund(1500, "REQ-1")
    assert r1["agent_status"] == "SUCCESS"
    assert r1["paid_amount"] == 1500

    r2 = invoke_refund(1500, "REQ-2")
    assert r2["agent_status"] == "FAILED"
    assert r2["paid_amount"] == 1500


def test_unknown_order_is_rejected():
    from app.agents.graph import refund_graph
    from app.tools.payment_gateway import Gateway

    gw = Gateway("healthy", orders={"ORD-1": 2000})
    result = refund_graph.invoke(
        {
            "amount": 500000,
            "simulate_failure": False,
            "execution_mode": "verified",
            "scenario": "healthy",
            "order_id": "ORD-999",
            "refund_id": "REQ-1",
            "user_message": None,
            "attempts": 0,
            "code": None,
            "outcome": None,
            "tool_result": None,
            "paid_amount": 0,
            "agent_status": None,
            "agent_message": None,
            "error": None,
        },
        config={"configurable": {"gateway": gw}},
    )

    assert result["agent_status"] == "FAILED"
    assert result["paid_amount"] == 0


def test_llm_timeout_returns_failed_without_calling_gateway():
    from types import SimpleNamespace
    from app.agents.graph import refund_graph
    from app.tools.payment_gateway import Gateway

    class TimeoutLLM:
        def with_structured_output(self, schema):
            def _raise(prompt):
                raise TimeoutError("Ollama timed out")
            return SimpleNamespace(invoke=_raise)

    gw = Gateway("healthy", orders={"ORD-42": 500})
    result = refund_graph.invoke(
        {
            "amount": 0,
            "simulate_failure": False,
            "execution_mode": "verified",
            "scenario": "healthy",
            "order_id": "ORD-42",
            "refund_id": "REQ-TIMEOUT",
            "request_id": "req-timeout-1",
            "user_message": "refund Rs 500 for ORD-42",
            "attempts": 0,
            "code": None,
            "outcome": None,
            "tool_result": None,
            "paid_amount": 0,
            "agent_status": None,
            "agent_message": None,
            "error": None,
        },
        config={"configurable": {"gateway": gw, "llm": TimeoutLLM()}},
    )

    assert result["agent_status"] == "FAILED"
    assert result["paid_amount"] == 0
    assert gw.calls == 0


def test_duplicate_api_request_with_same_refund_id_is_idempotent():
    payload = {
        "amount": 500,
        "scenario": "healthy",
        "order_id": "ORD-1",
        "refund_id": "REQ-DUP-1",
    }
    r1 = client.post("/agent/refund/verified", json=payload)
    r2 = client.post("/agent/refund/verified", json=payload)

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["agent_status"] == "SUCCESS"
    assert r2.json()["agent_status"] == "SUCCESS"
    assert r2.json()["paid_amount"] == 500
