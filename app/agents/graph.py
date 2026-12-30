from typing import Literal

from langgraph.graph import StateGraph, START, END

from app.agents.state import RefundState
from app.agents.nodes import (
    agent_decide,
    agent_reply,
    execute_refund,
    naive_response,
    retrying_response,
    verify_result,
)


def route_execution_mode(
    state: RefundState
) -> Literal["naive_response", "retrying_response", "verify_result"]:
    if state["execution_mode"] == "naive":
        return "naive_response"
    if state["execution_mode"] == "retrying":
        return "retrying_response"
    return "verify_result"


def route_decide(
    state: RefundState
) -> Literal["execute_refund", "agent_reply"]:
    if state.get("outcome") == "FAILED":
        return "agent_reply"
    return "execute_refund"


def route_verify(
    state: RefundState
) -> Literal["execute_refund", "agent_reply"]:
    if state.get("outcome") == "RETRY":
        return "execute_refund"
    return "agent_reply"


def build_refund_graph():
    builder = StateGraph(RefundState)

    builder.add_node("agent_decide", agent_decide)
    builder.add_node("execute_refund", execute_refund)
    builder.add_node("naive_response", naive_response)
    builder.add_node("retrying_response", retrying_response)
    builder.add_node("verify_result", verify_result)
    builder.add_node("agent_reply", agent_reply)

    builder.add_edge(START, "agent_decide")
    builder.add_conditional_edges(
        "agent_decide",
        route_decide,
        {
            "execute_refund": "execute_refund",
            "agent_reply": "agent_reply",
        },
    )

    builder.add_conditional_edges(
        "execute_refund",
        route_execution_mode,
        {
            "naive_response": "naive_response",
            "retrying_response": "retrying_response",
            "verify_result": "verify_result",
        },
    )

    builder.add_edge("naive_response", "agent_reply")
    builder.add_edge("retrying_response", "agent_reply")
    builder.add_conditional_edges(
        "verify_result",
        route_verify,
        {
            "execute_refund": "execute_refund",
            "agent_reply": "agent_reply",
        },
    )
    builder.add_edge("agent_reply", END)

    return builder.compile()


refund_graph = build_refund_graph()
