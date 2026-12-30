# Architecture — AI Agent Reliability Demo

## 1. Overview
This project demonstrates why AI agent workflows must **verify tool execution results** and **use idempotency** rather than assuming a tool call succeeded or blindly retrying on failure.

It compares three agent execution modes against a simulated payment gateway:
- **`naive`**: Calls the payment tool and ignores the result, returning `SUCCESS` even when the gateway fails (false success).
- **`retrying`**: Blindly retries up to 3 times on non-200 responses without an idempotency key, causing a **double refund** when the first response is lost (`response_lost`).
- **`verified`**: Uses a deterministic idempotency key (`refund:{order_id}`), inspects the gateway status on uncertain responses, retries safely only when `not_found`, and escalates to `PENDING` when gateway status is unavailable.

---

## 2. High-Level System Architecture

```mermaid
flowchart LR
    Client["Client / Swagger UI / Demo Dashboard (/demo)"]
    API["FastAPI Router (/agent/refund/{mode})"]
    Schema["Pydantic Validation (RefundRequest / RefundResponse)"]
    Graph["Compiled LangGraph (refund_graph)"]
    Ollama["Ollama (Local Llama)"]
    Gateway["Simulated Payment Gateway (Gateway)"]
    Logs["Structured Logging (stdout)"]

    Client -->|POST JSON| API
    API --> Schema
    Schema --> Graph
    Graph --> Ollama
    Graph --> Gateway
    Graph --> Logs
    API --> Logs
    Graph -->|RefundResponse| Client
```

---

## 3. LangGraph Workflow

```mermaid
flowchart TD
    START([START]) --> agent_decide["agent_decide (Local Llama, 10s timeout)\nExtracts order_id & amount"]
    agent_decide -->|OK| execute_refund["execute_refund (Deterministic)\nCalls Gateway.refund"]
    agent_decide -->|FAILED| agent_reply
    execute_refund -->|mode == naive| naive_response["naive_response\n(Ignores tool_result -> SUCCESS)"]
    execute_refund -->|mode == retrying| retrying_response["retrying_response\n(Blind 3x retry, no idempotency key)"]
    execute_refund -->|mode == verified| verify_result["verify_result\n(Checks code & Gateway.status)"]

    verify_result -->|outcome == RETRY| execute_refund
    verify_result -->|SUCCESS / FAILED / PENDING| agent_reply["agent_reply (Local Llama)\nHuman-friendly reply"]
    naive_response --> agent_reply
    retrying_response --> agent_reply
    agent_reply --> END([END])
```

### Shared State (`app/agents/state.py` — `RefundState`)
`RefundState` is fully JSON-serializable and checkpoint-ready (no live client/gateway objects stored in state):
- **Inputs**: `amount`, `simulate_failure`, `execution_mode`, `scenario`, `order_id`, `user_message`
- **Execution tracking**: `attempts` (bounded by `MAX_ATTEMPTS = 3`), `code`, `outcome`
- **Outputs**: `tool_result`, `paid_amount`, `agent_status` (`SUCCESS` | `FAILED` | `PENDING`), `agent_message`, `error`

The `PaymentGateway` (and optional `llm`) instance is injected at runtime via LangGraph `RunnableConfig` (`config={"configurable": {"gateway": gw, "llm": llm}}`).

---

## 4. Simulated Payment Gateway (`app/tools/payment_gateway.py`)
`Gateway` implements the `PaymentGateway(Protocol)` interface, making it straightforward to swap in a real provider (e.g., Stripe or Razorpay) without modifying graph nodes. It maintains an in-memory `ledger` (actual money moved) and `seen` set (processed idempotency keys) across five scenarios:

| Scenario | Gateway Behaviour | `verified` Outcome |
| --- | --- | --- |
| `healthy` | Returns `200`, moves `amount` once | `SUCCESS` (`paid_amount == amount`) |
| `declined` | Returns `402`, moves nothing | `FAILED` (`paid_amount == 0`) |
| `request_lost` | First call returns `500` (nothing moved); retry succeeds | `SUCCESS` (`paid_amount == amount`) |
| `response_lost` | First call moves `amount` then returns `500`; `status()` confirms `refunded` | `SUCCESS` (`paid_amount == amount`) |
| `status_down` | First call moves `amount` then returns `500`; `status()` returns `unavailable` | `PENDING` (`paid_amount == amount`) |

---

## 5. API Endpoints & Schemas
- **`GET /`** (`app/main.py`): Health check returning `{"status": "running", ...}`.
- **`GET /demo`** (`app/main.py`): Serves the interactive comparison dashboard (`app/demo.html`).
- **`POST /agent/refund/naive`** (`app/api/refund_routes.py`): Runs `execution_mode="naive"`.
- **`POST /agent/refund/retrying`** (`app/api/refund_routes.py`): Runs `execution_mode="retrying"`.
- **`POST /agent/refund/verified`** (`app/api/refund_routes.py`): Runs `execution_mode="verified"`.

Request validation (`RefundRequest` in `app/schemas/refund.py`) enforces `amount > 0` (returning `422` on invalid inputs) and accepts optional `scenario` and `order_id`.

---

## 6. Observability & Error Handling
- **Structured Logging with Correlation IDs** (`app/services/logging_config.py`): Configured at startup in `app/main.py` with `%(asctime)s | %(levelname)s | %(name)s | %(message)s` to `stdout`. Every API and agent log line includes `order_id` and `mode` (`execution_mode`).
- **Safe API Error Handling** (`app/api/refund_routes.py`): Wraps `refund_graph.invoke()` in `try/except`, logs full tracebacks server-side via `logger.exception()`, and returns a generic `HTTPException(500)` to callers.

---

## 7. Project Structure
```text
ai-agent-langgraph-demo/
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI app, logging init, /, /demo
│   ├── demo.html                # Side-by-side comparison dashboard
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── state.py             # RefundState TypedDict
│   │   ├── nodes.py             # execute_refund, naive_response, retrying_response, verify_result
│   │   └── graph.py             # StateGraph definition & compiled refund_graph
│   ├── api/
│   │   ├── __init__.py
│   │   └── refund_routes.py     # /agent/refund/{naive,retrying,verified}
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── refund.py            # RefundRequest & RefundResponse
│   ├── services/
│   │   ├── __init__.py
│   │   └── logging_config.py    # Centralised logging configuration
│   └── tools/
│       ├── __init__.py
│       └── payment_gateway.py   # Gateway simulator & process_refund
├── tests/
│   └── test_refund.py           # 12 automated pytest + TestClient tests
├── pyproject.toml
├── uv.lock
└── ARCHITECTURE.md
```

---

## 8. Running & Testing
```powershell
# Pull local Llama model (required for natural-language prompts)
ollama pull llama3.2

# Run automated tests
uv run pytest -v

# Start the API & Demo Dashboard
uv run uvicorn app.main:app --reload
```
- Swagger UI: `http://127.0.0.1:8000/docs`
- Demo Dashboard: `http://127.0.0.1:8000/demo`

