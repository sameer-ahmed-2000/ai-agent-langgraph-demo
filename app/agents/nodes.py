import logging
from langchain_core.runnables import RunnableConfig
from app.agents.state import RefundState
from app.tools.payment_gateway import Gateway, PaymentGateway

logger = logging.getLogger("ai_agent_demo.agent")

MAX_ATTEMPTS = 3


def _get_gateway(state: RefundState, config: RunnableConfig) -> PaymentGateway:
    configurable = config.get("configurable", {})
    if "gateway" in configurable and configurable["gateway"] is not None:
        return configurable["gateway"]
    scenario = state.get("scenario") or ("declined" if state["simulate_failure"] else "healthy")
    return Gateway(scenario)


def _key_for(state: RefundState) -> str:
    return f"refund:{state.get('order_id', 'ORD-1')}"


def execute_refund(state: RefundState, config: RunnableConfig) -> dict:
    """Execute the simulated payment tool using Gateway from RunnableConfig."""
    gw = _get_gateway(state, config)
    order_id = state.get("order_id", "ORD-1")
    attempts = state.get("attempts", 0) + 1
    mode = state["execution_mode"]

    logger.info(
        "Refund execution started | order_id=%s | mode=%s | amount=%s | attempt=%s",
        order_id,
        mode,
        state["amount"],
        attempts,
    )

    if mode == "retrying":
        code = 500
        for _ in range(MAX_ATTEMPTS):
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
        "Payment tool execution completed | order_id=%s | mode=%s | ok=%s | status_code=%s | paid=%s",
        order_id,
        mode,
        ok,
        code,
        gw.paid(order_id),
    )

    return {
        "attempts": attempts,
        "code": code,
        "tool_result": result,
        "paid_amount": gw.paid(order_id),
    }


def naive_response(state: RefundState) -> dict:
    """Intentionally flawed agent behaviour: ignores tool result."""
    logger.warning(
        "Naive agent ignored tool result | order_id=%s | mode=%s | tool_ok=%s",
        state.get("order_id", "ORD-1"),
        state["execution_mode"],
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


def verify_result(state: RefundState, config: RunnableConfig) -> dict:
    """Validate the actual payment tool result with idempotency & status check."""
    gw = _get_gateway(state, config)
    code = state["code"]
    attempts = state["attempts"]
    order_id = state.get("order_id", "ORD-1")
    mode = state["execution_mode"]

    logger.info(
        "Verified agent checking tool result | order_id=%s | mode=%s | code=%s",
        order_id,
        mode,
        code,
    )

    if code == 402:
        logger.error(
            "Refund verification failed | order_id=%s | mode=%s | reason=Payment gateway unavailable",
            order_id,
            mode,
        )
        return {
            "agent_status": "FAILED",
            "agent_message": "I couldn't complete the refund.",
            "error": "Payment gateway unavailable",
            "outcome": "FAILED",
            "paid_amount": gw.paid(order_id),
        }

    status = gw.status(_key_for(state))
    if status == "refunded":
        logger.info(
            "Refund verification successful | order_id=%s | mode=%s",
            order_id,
            mode,
        )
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

    if status == "not_found" and attempts < MAX_ATTEMPTS:
        logger.warning(
            "Refund not found on gateway, retrying | order_id=%s | mode=%s | attempt=%s",
            order_id,
            mode,
            attempts,
        )
        return {
            "outcome": "RETRY",
            "paid_amount": gw.paid(order_id),
        }

    logger.error(
        "Refund status unknown | order_id=%s | mode=%s | status=%s",
        order_id,
        mode,
        status,
    )
    return {
        "agent_status": "PENDING",
        "agent_message": "Refund status is uncertain; escalated for manual review.",
        "error": f"Gateway status: {status}",
        "outcome": "PENDING",
        "paid_amount": gw.paid(order_id),
    }
