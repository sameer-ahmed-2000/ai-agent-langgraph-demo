"""Simulated payment gateway. No real money moves."""

from typing import Protocol


class PaymentGateway(Protocol):
    """Abstract interface for payment gateways (e.g. Stripe, Razorpay)."""

    def refund(self, order: str, amount: int, key: str | None = None) -> int: ...
    def status(self, key: str) -> str: ...
    def paid(self, order: str) -> int: ...


class Gateway:
    def __init__(self, scenario: str = "healthy"):
        self.scenario = scenario
        self.ledger: list[tuple[str, int]] = []  # the truth: money that moved
        self.seen: set[str] = set()              # idempotency keys
        self.calls = 0

    def refund(self, order: str, amount: int, key: str | None = None) -> int:
        self.calls += 1
        if amount <= 0:
            return 400
        if self.scenario == "declined":
            return 402
        first = self.calls == 1
        if first and self.scenario == "request_lost":
            return 500                           # nothing happened
        if key is None or key not in self.seen:
            self.ledger.append((order, amount))
            if key:
                self.seen.add(key)
        if first and self.scenario in ("response_lost", "status_down"):
            return 500                           # money moved, reply lost
        return 200

    def status(self, key: str) -> str:
        if self.scenario == "status_down":
            return "unavailable"
        return "refunded" if key in self.seen else "not_found"

    def paid(self, order: str) -> int:
        return sum(a for o, a in self.ledger if o == order)


def process_refund(
    amount: int,
    simulate_failure: bool = True
) -> dict:
    """
    Simulates a payment gateway refund operation.
    No actual payment is processed.
    """

    if amount <= 0:
        return {
            "ok": False,
            "status_code": 400,
            "message": "Invalid refund amount"
        }

    if simulate_failure:
        return {
            "ok": False,
            "status_code": 500,
            "message": "Payment gateway unavailable"
        }

    return {
        "ok": True,
        "status_code": 200,
        "message": "Refund processed successfully",
        "transaction_id": "MOCK-REFUND-001"
    }
