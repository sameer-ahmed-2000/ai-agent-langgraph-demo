import logging
from fastapi import APIRouter, HTTPException
from app.schemas.refund import (
    RefundRequest,
    RefundResponse
)
from app.agents.graph import refund_graph

logger = logging.getLogger("ai_agent_demo.api")

router = APIRouter(
    prefix="/agent/refund",
    tags=["AI Agent Refund"]
)


def execute_agent(
    request: RefundRequest,
    execution_mode: str
) -> dict:

    initial_state = {
        "amount": request.amount,
        "simulate_failure": request.simulate_failure,
        "execution_mode": execution_mode,
        "scenario": request.scenario,
        "order_id": request.order_id,
        "gw": None,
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
            "Refund API request | mode=%s | amount=%s | scenario=%s",
            execution_mode,
            request.amount,
            request.scenario
        )

        result = refund_graph.invoke(initial_state)

        logger.info(
            "Refund API completed | mode=%s | status=%s | paid=%s",
            execution_mode,
            result["agent_status"],
            result["paid_amount"]
        )

        return result

    except Exception:
        logger.exception(
            "Unexpected refund workflow error | mode=%s",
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
    return execute_agent(
        request=request,
        execution_mode="verified"
    )
