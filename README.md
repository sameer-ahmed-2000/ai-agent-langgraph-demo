# AI Agent Reliability Demo (LangGraph + FastAPI + Ollama)

Demonstrates why AI agent workflows must verify tool execution results and use idempotency instead of trusting tool calls or blindly retrying.

## Quick Start

```powershell
# 1. Install dependencies
uv sync

# 2. (Optional) Pull local Llama for natural-language prompts
ollama pull llama3.2

# 3. Run offline test suite
uv run pytest -v

# 4. Start the API & Demo Dashboard
uv run uvicorn app.main:app --reload
```

- **Demo Dashboard:** `http://127.0.0.1:8000/demo`
- **Swagger UI:** `http://127.0.0.1:8000/docs`

## Execution Modes
- `naive`: Ignores tool failure and reports `SUCCESS`.
- `retrying`: Blindly retries 3x without an idempotency key (causes double refunds on `response_lost`).
- `verified`: Requires `refund_id`, uses idempotency keys (`refund:{order_id}:{refund_id}`), bounded retries (`MAX_ATTEMPTS = 3`), order-total/existence checks, `request_id` correlation logs, 10s LLM timeout, and `PENDING` escalation when gateway status is `unavailable`.

## Test Coverage
`uv run pytest -v` runs **20 offline tests** covering false success, blind-retry double refunds, idempotent duplicate API requests, over-refunds, unknown orders, `PENDING` escalation, and LLM timeout/stubbed intent extraction.

## Known Limitations (Episode 1 Scope)
- Uses an in-memory `Gateway` simulator (swappable via `PaymentGateway` `Protocol`).
- If `user_message` is used, Llama could extract a wrong amount within the order limit; production systems should require explicit user confirmation before executing.

