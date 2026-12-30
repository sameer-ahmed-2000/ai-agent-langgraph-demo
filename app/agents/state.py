from typing import Literal, TypedDict


class RefundState(TypedDict):
    # Input
    amount: int
    simulate_failure: bool
    execution_mode: Literal["naive", "retrying", "verified"]
    scenario: str | None
    order_id: str
    refund_id: str | None
    request_id: str | None
    user_message: str | None

    # Internal retry tracking (serializable)
    attempts: int
    code: int | None
    outcome: str | None

    # Tool execution result
    tool_result: dict | None
    paid_amount: int

    # Final agent response
    agent_status: str | None
    agent_message: str | None
    error: str | None
