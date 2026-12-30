from pydantic import BaseModel, Field, model_validator
from typing import Literal


class RefundRequest(BaseModel):
    amount: int | None = Field(
        default=None,
        gt=0,
        description="Refund amount in INR"
    )
    simulate_failure: bool = Field(
        default=True,
        description="Simulate payment gateway failure"
    )
    scenario: Literal[
        "healthy",
        "declined",
        "request_lost",
        "response_lost",
        "status_down",
    ] | None = Field(
        default=None,
        description="Optional gateway failure scenario"
    )
    order_id: str = Field(
        default="ORD-1",
        description="Order identifier"
    )
    refund_id: str | None = Field(
        default=None,
        description="Unique refund request ID for idempotency"
    )
    user_message: str | None = Field(
        default=None,
        description="Optional natural-language refund request for Llama"
    )

    @model_validator(mode="after")
    def check_amount_or_message(self):
        if self.amount is None and not self.user_message:
            raise ValueError("Either 'amount' or 'user_message' must be provided.")
        return self


class RefundResponse(BaseModel):
    agent_status: Literal["SUCCESS", "FAILED", "PENDING"]
    agent_message: str
    tool_result: dict
    error: str | None = None
    paid_amount: int = 0
