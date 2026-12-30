"""Simulated payment gateway. No real money moves."""

from typing import Protocol


class PaymentGateway(Protocol):
    """Abstract interface for payment gateways (e.g. Stripe, Razorpay)."""

    def refund(self, order: str, amount: int, key: str | None = None) -> int: ...
    def status(self, key: str) -> str: ...
    def paid(self, order: str) -> int: ...


class Gateway:
    def __init__(
        self,
        scenario: str = "healthy",
        orders: dict[str, int] | None = None,
    ):
        self.scenario = scenario
        self.orders: dict[str, int] = orders or {"ORD-1": 2000, "ORD-42": 500}
        self.ledger: list[tuple[str, int]] = []  # the truth: money that moved
        self.seen: dict[str, int] = {}           # idempotency key -> amount
        self.calls = 0

    def refund(self, order: str, amount: int, key: str | None = None) -> int:
        self.calls += 1
        if amount <= 0:
            return 400
        if key is not None and key in self.seen:
            if self.seen[key] != amount:
                return 409                       # key reused with different amount
            return 200                           # idempotent replay
        if order not in self.orders:
            return 404                           # unknown order
        if self.paid(order) + amount > self.orders[order]:
            return 400                           # cumulative refunds exceed order total
        if self.scenario == "declined":
            return 402
        first = self.calls == 1
        if first and self.scenario == "request_lost":
            return 500                           # nothing happened
        self.ledger.append((order, amount))
        if key is not None:
            self.seen[key] = amount
        if first and self.scenario in ("response_lost", "status_down"):
            return 500                           # money moved, reply lost
        return 200

    def status(self, key: str) -> str:
        if self.scenario == "status_down":
            return "unavailable"
        return "refunded" if key in self.seen else "not_found"

    def paid(self, order: str) -> int:
        return sum(a for o, a in self.ledger if o == order)
