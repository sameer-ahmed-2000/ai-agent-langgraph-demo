from typing import Literal

from langgraph.graph import StateGraph, START, END

from app.agents.state import RefundState
from app.agents.nodes import (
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


def route_verify(
    state: RefundState
) -> Literal["execute_refund", "__end__"]:
    if state.get("outcome") == "RETRY":
        return "execute_refund"
    return END


def build_refund_graph():
    builder = StateGraph(RefundState)

    builder.add_node("execute_refund", execute_refund)
    builder.add_node("naive_response", naive_response)
    builder.add_node("retrying_response", retrying_response)
    builder.add_node("verify_result", verify_result)

    builder.add_edge(START, "execute_refund")

    builder.add_conditional_edges(
        "execute_refund",
        route_execution_mode,
        {
            "naive_response": "naive_response",
            "retrying_response": "retrying_response",
            "verify_result": "verify_result",
        },
    )

    builder.add_edge("naive_response", END)
    builder.add_edge("retrying_response", END)
    builder.add_conditional_edges(
        "verify_result",
        route_verify,
        {
            "execute_refund": "execute_refund",
            END: END,
        },
    )

    return builder.compile()


refund_graph = build_refund_graph()
