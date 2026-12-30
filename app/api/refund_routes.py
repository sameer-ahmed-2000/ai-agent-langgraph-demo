import logging
from uuid import uuid4
from fastapi import APIRouter, HTTPException
from app.schemas.refund import (
    RefundRequest,
    RefundResponse
)
from app.agents.graph import refund_graph
from app.tools.payment_gateway import Gateway

logger = logging.getLogger("ai_agent_demo.api")

_GATEWAYS: dict[str, Gateway] = {}


def _get_shared_gateway(scenario: str) -> Gateway:
    if scenario not in _GATEWAYS:
        _GATEWAYS[scenario] = Gateway(scenario)
    return _GATEWAYS[scenario]

router = APIRouter(
    prefix="/agent/refund",
    tags=["AI Agent Refund"]
)


def execute_agent(
    request: RefundRequest,
    execution_mode: str
) -> dict:

    scenario = request.scenario or (
        "declined" if request.simulate_failure else "healthy"
    )
    gw = _get_shared_gateway(scenario)
    request_id = uuid4().hex[:12]

    initial_state = {
        "amount": request.amount or 0,
        "simulate_failure": request.simulate_failure,
        "execution_mode": execution_mode,
        "scenario": scenario,
        "order_id": request.order_id,
        "refund_id": request.refund_id or f"REQ-{uuid4().hex[:8]}",
        "request_id": request_id,
        "user_message": request.user_message,
        "attempts": 0,
        "code": None,
        "outcome": None,
        "tool_result": None,
        "paid_amount": 0,
        "agent_status": None,
        "agent_message": None,
        "error": None
    }

    try:
        logger.info(
            "Refund API request | request_id=%s | order_id=%s | mode=%s | amount=%s | scenario=%s",
            request_id,
            request.order_id,
            execution_mode,
            request.amount,
            scenario
        )

        result = refund_graph.invoke(
            initial_state,
            config={"configurable": {"gateway": gw}},
        )

        logger.info(
            "Refund API completed | request_id=%s | order_id=%s | mode=%s | status=%s | paid=%s",
            request_id,
            request.order_id,
            execution_mode,
            result["agent_status"],
            result["paid_amount"]
        )

        return result

    except Exception:
        logger.exception(
            "Unexpected refund workflow error | order_id=%s | mode=%s",
            request.order_id,
            execution_mode
        )
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during refund processing."
        )


@router.post(
    "/naive",
    response_model=RefundResponse
)
def naive_refund(
    request: RefundRequest
):
    return execute_agent(
        request=request,
        execution_mode="naive"
    )


@router.post(
    "/retrying",
    response_model=RefundResponse
)
def retrying_refund(
    request: RefundRequest
):
    return execute_agent(
        request=request,
        execution_mode="retrying"
    )


@router.post(
    "/verified",
    response_model=RefundResponse
)
def verified_refund(
    request: RefundRequest
):
    if not request.refund_id:
        raise HTTPException(
            status_code=422,
            detail="refund_id is required for verified refunds"
        )
    return execute_agent(
        request=request,
        execution_mode="verified"
    )
