from typing import Literal, TypedDict


class RefundState(TypedDict):
    # Input
    amount: int
    simulate_failure: bool
    execution_mode: Literal["naive", "verified"]

    # Tool execution result
    tool_result: dict | None

    # Final agent response
    agent_status: str | None
    agent_message: str | None
    error: str | None

