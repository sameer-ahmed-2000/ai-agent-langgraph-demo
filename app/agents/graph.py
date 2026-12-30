from typing import Literal

from langgraph.graph import StateGraph, START, END

from app.agents.state import RefundState
from app.agents.nodes import (
    execute_refund,
    naive_response,
    verify_result
)


def route_execution_mode(
    state: RefundState
) -> Literal["naive_response", "verify_result"]:

    if state["execution_mode"] == "naive":
        return "naive_response"

    return "verify_result"


def build_refund_graph():

    builder = StateGraph(RefundState)

    # Register nodes
    builder.add_node("execute_refund", execute_refund)
    builder.add_node("naive_response", naive_response)
    builder.add_node("verify_result", verify_result)

    # Define graph edges
    builder.add_edge(START, "execute_refund")

    builder.add_conditional_edges(
        "execute_refund",
        route_execution_mode,
        {
            "naive_response": "naive_response",
            "verify_result": "verify_result"
        }
    )

    builder.add_edge("naive_response", END)
    builder.add_edge("verify_result", END)

    return builder.compile()


refund_graph = build_refund_graph()

