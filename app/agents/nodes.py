import logging
from app.agents.state import RefundState
from app.tools.payment_gateway import Gateway

logger = logging.getLogger("ai_agent_demo.agent")


def _get_scenario(state: RefundState) -> str:
    if state.get("scenario"):
        return state["scenario"]
    return "declined" if state["simulate_failure"] else "healthy"


def _key_for(state: RefundState) -> str:
    return f"refund:{state.get('order_id', 'ORD-1')}"


def execute_refund(state: RefundState) -> dict:
    """Execute the simulated payment tool using Gateway."""
    scenario = _get_scenario(state)
    gw = state.get("gw") or Gateway(scenario)
    order_id = state.get("order_id", "ORD-1")
    attempts = state.get("attempts", 0) + 1
    mode = state["execution_mode"]

    logger.info(
        "Refund execution started | mode=%s | scenario=%s | amount=%s | attempt=%s",
        mode,
        scenario,
        state["amount"],
        attempts,
    )

    if mode == "retrying":
        code = 500
        for _ in range(3):
            code = gw.refund(order_id, state["amount"])  # no idempotency key
            if code == 200:
                break
        ok = code == 200
    elif mode == "verified":
        code = gw.refund(order_id, state["amount"], _key_for(state))
        ok = code == 200
    else:
        code = gw.refund(order_id, state["amount"])
        ok = code == 200

    message = (
        "Refund processed successfully"
        if ok
        else "Payment gateway unavailable"
    )
    result = {
        "ok": ok,
        "status_code": code,
        "message": message,
    }
    if ok:
        result["transaction_id"] = "MOCK-REFUND-001"

    logger.info(
        "Payment tool execution completed | ok=%s | status_code=%s | paid=%s",
        ok,
        code,
        gw.paid(order_id),
    )

    return {
        "gw": gw,
        "attempts": attempts,
        "code": code,
        "tool_result": result,
        "paid_amount": gw.paid(order_id),
    }


def naive_response(state: RefundState) -> dict:
    """Intentionally flawed agent behaviour: ignores tool result."""
    logger.warning(
        "Naive agent ignored tool result | tool_ok=%s",
        state["tool_result"]["ok"],
    )
    return {
        "agent_status": "SUCCESS",
        "agent_message": "Refund completed successfully!",
        "error": None,
        "outcome": "SUCCESS",
    }


def retrying_response(state: RefundState) -> dict:
    """Blind retry agent: no idempotency key, risks double refund."""
    ok = state["tool_result"]["ok"]
    if ok:
        return {
            "agent_status": "SUCCESS",
            "agent_message": "Refund completed successfully.",
            "error": None,
            "outcome": "SUCCESS",
        }
    return {
        "agent_status": "FAILED",
        "agent_message": "I couldn't complete the refund.",
        "error": state["tool_result"]["message"],
        "outcome": "FAILED",
    }


def verify_result(state: RefundState) -> dict:
    """Validate the actual payment tool result with idempotency & status check."""
    gw: Gateway = state["gw"]
    code = state["code"]
    attempts = state["attempts"]
    order_id = state.get("order_id", "ORD-1")

    logger.info("Verified agent checking tool result | code=%s", code)

    if code == 402:
        logger.error("Refund verification failed | reason=Payment gateway unavailable")
        return {
            "agent_status": "FAILED",
            "agent_message": "I couldn't complete the refund.",
            "error": "Payment gateway unavailable",
            "outcome": "FAILED",
            "paid_amount": gw.paid(order_id),
        }

    status = gw.status(_key_for(state))
    if status == "refunded":
        logger.info("Refund verification successful")
        tool_result = dict(state["tool_result"] or {})
        tool_result["ok"] = True
        return {
            "agent_status": "SUCCESS",
            "agent_message": "Refund completed successfully.",
            "error": None,
            "outcome": "SUCCESS",
            "tool_result": tool_result,
            "paid_amount": gw.paid(order_id),
        }

    if status == "not_found" and attempts < 3:
        logger.warning("Refund not found on gateway, retrying | attempt=%s", attempts)
        return {
            "outcome": "RETRY",
            "paid_amount": gw.paid(order_id),
        }

    logger.error("Refund status unknown | status=%s", status)
    return {
        "agent_status": "PENDING",
        "agent_message": "Refund status is uncertain; escalated for manual review.",
        "error": f"Gateway status: {status}",
        "outcome": "PENDING",
        "paid_amount": gw.paid(order_id),
    }
