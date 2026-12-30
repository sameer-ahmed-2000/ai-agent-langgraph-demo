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

