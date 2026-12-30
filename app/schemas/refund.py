from pydantic import BaseModel, Field
from typing import Literal


class RefundRequest(BaseModel):
    amount: int = Field(
        gt=0,
        description="Refund amount in INR"
    )
    simulate_failure: bool = Field(
        default=True,
        description="Simulate payment gateway failure"
    )


class RefundResponse(BaseModel):
    agent_status: Literal["SUCCESS", "FAILED"]
    agent_message: str
    tool_result: dict
    error: str | None = None

