import logging
from app.agents.state import RefundState
from app.tools.payment_gateway import process_refund

logger = logging.getLogger("ai_agent_demo.agent")


def execute_refund(state: RefundState) -> dict:
    """Execute the simulated payment tool."""

    logger.info(
        "Refund execution started | amount=%s",
        state["amount"]
    )

    result = process_refund(
        amount=state["amount"],
        simulate_failure=state["simulate_failure"]
    )

    logger.info(
        "Payment tool execution completed | "
        "ok=%s | status_code=%s",
        result["ok"],
        result["status_code"]
    )

    return {
        "tool_result": result
    }


def naive_response(state: RefundState) -> dict:
    """Intentionally flawed agent behaviour."""

    logger.warning(
        "Naive agent ignored tool result | tool_ok=%s",
        state["tool_result"]["ok"]
    )

    return {
        "agent_status": "SUCCESS",
        "agent_message": "Refund completed successfully!",
        "error": None
    }


def verify_result(state: RefundState) -> dict:
    """Validate the actual payment tool result."""

    result = state["tool_result"]

    logger.info("Verified agent checking tool result")

    if not result or not result.get("ok"):
        reason = (
            result.get("message", "Unknown tool failure")
            if result else "No tool result received"
        )

        logger.error(
            "Refund verification failed | reason=%s",
            reason
        )

        return {
            "agent_status": "FAILED",
            "agent_message": "I couldn't complete the refund.",
            "error": reason
        }

    logger.info("Refund verification successful")

    return {
        "agent_status": "SUCCESS",
        "agent_message": "Refund completed successfully.",
        "error": None
    }
