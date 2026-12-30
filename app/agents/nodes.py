import logging
from pydantic import BaseModel, Field
from langchain_core.runnables import RunnableConfig
from langchain_ollama import ChatOllama
from app.agents.state import RefundState
from app.tools.payment_gateway import PaymentGateway

logger = logging.getLogger("ai_agent_demo.agent")

MAX_ATTEMPTS = 3


class RefundIntent(BaseModel):
    order_id: str = Field(description="Order ID extracted from user message, e.g. ORD-42")
    amount: int = Field(gt=0, description="Refund amount in INR")


def _get_llm(config: RunnableConfig):
    llm = config.get("configurable", {}).get("llm")
    if llm is not None:
        return llm
    return ChatOllama(
        model="llama3.2",
        temperature=0,
        client_kwargs={"timeout": 10.0},
    )


def agent_decide(state: RefundState, config: RunnableConfig) -> dict:
    """Use local Llama (via Ollama) to extract order_id & amount from user_message."""
    user_message = state.get("user_message")
    if not user_message:
        return {}

    request_id = state.get("request_id", "-")
    try:
        llm = _get_llm(config)
        logger.info(
            "LLM extracting refund intent | request_id=%s | mode=%s",
            request_id,
            state["execution_mode"],
        )
        intent: RefundIntent = llm.with_structured_output(RefundIntent).invoke(
            f"Extract the order_id and refund amount (integer) from: {user_message}"
        )
        logger.info(
            "LLM extracted intent | request_id=%s | order_id=%s | amount=%s",
            request_id,
            intent.order_id,
            intent.amount,
        )
        return {
            "order_id": intent.order_id,
            "amount": intent.amount,
        }
    except Exception:
        logger.exception(
            "LLM intent extraction failed | request_id=%s | mode=%s",
            request_id,
            state["execution_mode"],
        )
        return {
            "agent_status": "FAILED",
            "agent_message": "I couldn't understand the refund request. Please specify order ID and amount.",
            "error": "LLM intent extraction failed",
            "outcome": "FAILED",
        }


def agent_reply(state: RefundState, config: RunnableConfig) -> dict:
    """Use local Llama (via Ollama) for SUCCESS replies; keep fixed messages for PENDING/FAILED."""
    if not state.get("user_message"):
        return {}
    if state.get("agent_status") in ("PENDING", "FAILED"):
        return {}

    try:
        llm = _get_llm(config)
        prompt = (
            f"Write a brief, polite 1-sentence customer reply for a refund request.\n"
            f"Order: {state.get('order_id', 'ORD-1')}, Amount: Rs {state['amount']}, "
            f"Status: {state['agent_status']}, Error: {state.get('error')}\n"
            f"STRICT RULE: You must strictly reflect Status. "
            f"If Status is PENDING, do NOT promise the refund succeeded; say it is under manual review. "
            f"If Status is FAILED, say the refund could not be completed."
        )
        response = llm.invoke(prompt)
        content = getattr(response, "content", str(response))
        return {"agent_message": content}
    except Exception:
        logger.warning(
            "LLM reply failed, falling back to deterministic message | request_id=%s | order_id=%s",
            state.get("request_id", "-"),
            state.get("order_id", "ORD-1"),
        )
        return {}


def _get_gateway(config: RunnableConfig) -> PaymentGateway:
    gw = config.get("configurable", {}).get("gateway")
    if gw is None:
        raise ValueError(
            "A PaymentGateway instance must be passed via config['configurable']['gateway']"
        )
    return gw


def _key_for(state: RefundState) -> str:
    order_id = state.get("order_id", "ORD-1")
    refund_id = state.get("refund_id") or "default"
    return f"refund:{order_id}:{refund_id}"


def execute_refund(state: RefundState, config: RunnableConfig) -> dict:
    """Execute the simulated payment tool using Gateway from RunnableConfig."""
    gw = _get_gateway(config)
    order_id = state.get("order_id", "ORD-1")
    request_id = state.get("request_id", "-")
    attempts = state.get("attempts", 0) + 1
    mode = state["execution_mode"]

    logger.info(
        "Refund execution started | request_id=%s | order_id=%s | mode=%s | amount=%s | attempt=%s",
        request_id,
        order_id,
        mode,
        state["amount"],
        attempts,
    )

    if mode == "retrying":
        code = 500
        calls_made = 0
        for _ in range(MAX_ATTEMPTS):
            calls_made += 1
            code = gw.refund(order_id, state["amount"])  # no idempotency key
            if code == 200:
                break
        attempts = state.get("attempts", 0) + calls_made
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
        "Payment tool execution completed | request_id=%s | order_id=%s | mode=%s | ok=%s | status_code=%s | paid=%s",
        request_id,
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
        "Naive agent ignored tool result | request_id=%s | order_id=%s | mode=%s | tool_ok=%s",
        state.get("request_id", "-"),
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
    gw = _get_gateway(config)
    code = state["code"]
    attempts = state["attempts"]
    order_id = state.get("order_id", "ORD-1")
    request_id = state.get("request_id", "-")
    mode = state["execution_mode"]

    logger.info(
        "Verified agent checking tool result | request_id=%s | order_id=%s | mode=%s | code=%s",
        request_id,
        order_id,
        mode,
        code,
    )

    if code == 200:
        logger.info(
            "Refund verification successful | order_id=%s | mode=%s",
            order_id,
            mode,
        )
        return {
            "agent_status": "SUCCESS",
            "agent_message": "Refund completed successfully.",
            "error": None,
            "outcome": "SUCCESS",
            "paid_amount": gw.paid(order_id),
        }

    if code is not None and 400 <= code < 500:
        reason = (
            "Refund declined by gateway"
            if code == 402
            else f"Invalid refund request ({code})"
        )
        logger.error(
            "Refund failed | order_id=%s | mode=%s | code=%s | reason=%s",
            order_id,
            mode,
            code,
            reason,
        )
        return {
            "agent_status": "FAILED",
            "agent_message": "I couldn't complete the refund.",
            "error": reason,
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

    if status == "not_found":
        if attempts < MAX_ATTEMPTS:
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
            "Refund failed after max retries | order_id=%s | mode=%s | attempts=%s",
            order_id,
            mode,
            attempts,
        )
        return {
            "agent_status": "FAILED",
            "agent_message": "Refund failed after maximum retry attempts.",
            "error": "Gateway unreachable; no funds moved",
            "outcome": "FAILED",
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
